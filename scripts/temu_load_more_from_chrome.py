from __future__ import annotations

import argparse
import asyncio
import base64
import json
import random
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import websockets
from PIL import Image


CDP_DEFAULT = "http://127.0.0.1:9222"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "outputs"

# First-phase Temu validation intentionally stays on search-result pages.
# Do not open product detail pages for sales data; use listing cards and the
# Temu selection assistant panel only.


@dataclass
class ButtonSnapshot:
    strategy: str
    tag: str = ""
    role: str = ""
    aria_label: str = ""
    text: str = ""
    class_name: str = ""
    id: str = ""
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0
    viewport_height: float = 0
    score: float = 0
    outer_html: str = ""


class CdpClient:
    def __init__(self, websocket_url: str) -> None:
        self.websocket_url = websocket_url
        self.next_id = 1
        self.pending: dict[int, asyncio.Future] = {}

    async def __aenter__(self) -> "CdpClient":
        self.ws = await websockets.connect(self.websocket_url, max_size=64 * 1024 * 1024)
        self.reader = asyncio.create_task(self._read_loop())
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self.reader.cancel()
        await self.ws.close()

    async def _read_loop(self) -> None:
        async for raw in self.ws:
            msg = json.loads(raw)
            msg_id = msg.get("id")
            if msg_id in self.pending:
                future = self.pending.pop(msg_id)
                if "error" in msg:
                    future.set_exception(RuntimeError(msg["error"]))
                else:
                    future.set_result(msg.get("result", {}))

    async def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg_id = self.next_id
        self.next_id += 1
        future = asyncio.get_running_loop().create_future()
        self.pending[msg_id] = future
        await self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        return await future


def get_json(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def find_temu_target(cdp_url: str) -> dict[str, Any]:
    targets = get_json(f"{cdp_url}/json/list")
    for item in targets:
        url = item.get("url", "")
        if item.get("type") == "page" and "temu.com/search_result" in url:
            return item
    for item in targets:
        url = item.get("url", "")
        if item.get("type") == "page" and "temu.com" in url and "bgn_verification.html" not in url:
            return item
    raise RuntimeError("No Temu page found on Chrome remote debugging port.")


async def eval_json(cdp: CdpClient, expression: str) -> Any:
    result = await cdp.send(
        "Runtime.evaluate",
        {"expression": expression, "returnByValue": True, "awaitPromise": True},
    )
    value = result.get("result", {})
    if "value" not in value:
        return None
    return json.loads(value["value"])


FIND_SEE_MORE_JS = r"""
(() => {
  const norm = (value) => (value || "").replace(/\s+/g, " ").trim();
  const candidates = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'))
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = norm(el.innerText || el.textContent);
      const aria = norm(el.getAttribute("aria-label"));
      const className = typeof el.className === "string" ? el.className : "";
      const html = el.outerHTML || "";
      const haystack = `${text} ${aria} ${className} ${html.slice(0, 500)}`.toLowerCase();
      let score = 0;
      if (text.toLowerCase() === "see more") score += 100;
      if (aria.toLowerCase() === "see more items") score += 90;
      if (haystack.includes("see more")) score += 50;
      if (el.getAttribute("role") === "button") score += 20;
      if (rect.width >= 120 && rect.width <= 360 && rect.height >= 36 && rect.height <= 80) score += 20;
      if (rect.y > window.innerHeight * 0.35) score += 10;
      return {
        tag: el.tagName.toLowerCase(),
        role: el.getAttribute("role") || "",
        aria_label: aria,
        text,
        class_name: className,
        id: el.id || "",
        x: rect.x,
        y: rect.y,
        width: rect.width,
        height: rect.height,
        outer_html: html.slice(0, 2200),
        viewport_height: window.innerHeight,
        score
      };
    })
    .filter((item) => item.score > 0 && item.width > 0 && item.height > 0)
    .sort((a, b) => b.score - a.score);
  return JSON.stringify(candidates[0] || null);
})()
"""

SCROLL_SEE_MORE_INTO_VIEW_JS = r"""
(() => {
  const norm = (value) => (value || "").replace(/\s+/g, " ").trim();
  const candidates = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'))
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = norm(el.innerText || el.textContent);
      const aria = norm(el.getAttribute("aria-label"));
      const html = el.outerHTML || "";
      const haystack = `${text} ${aria} ${html.slice(0, 500)}`.toLowerCase();
      let score = 0;
      if (text.toLowerCase() === "see more") score += 100;
      if (aria.toLowerCase() === "see more items") score += 90;
      if (haystack.includes("see more")) score += 50;
      if (el.getAttribute("role") === "button") score += 20;
      if (rect.width >= 120 && rect.width <= 360 && rect.height >= 36 && rect.height <= 80) score += 20;
      return { el, score };
    })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score);
  if (!candidates.length) return false;
  candidates[0].el.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
  return true;
})()
"""


COLLECT_PAGE_JS = r"""
(() => {
  const norm = (value) => (value || "").replace(/\s+/g, " ").trim();
  const cards = Array.from(document.querySelectorAll('div[role="group"][aria-label]'))
    .map((card, idx) => {
      const link = card.querySelector('a[href*="-g-"]');
      const url = link ? new URL(link.getAttribute("href"), location.origin).href : "";
      const id = (url.match(/-g-(\d+)\.html/) || [])[1] || "";
      const img = card.querySelector("img");
      return {
        rank: idx + 1,
        product_id: id,
        title: norm(card.getAttribute("aria-label")),
        text: norm(card.innerText || card.textContent).slice(0, 1200),
        image_url: img ? (img.currentSrc || img.src || "") : "",
        product_url: url
      };
    })
    .filter((item) => item.product_id && item.title);
  return JSON.stringify({
    url: location.href,
    title: document.title,
    scroll_y: Math.round(window.scrollY),
    document_height: Math.round(document.documentElement.scrollHeight),
    card_count: cards.length,
    cards
  });
})()
"""

PAGE_STATE_JS = r"""
JSON.stringify({
  url: location.href,
  title: document.title,
  is_verification: location.href.includes("bgn_verification") || /security verification/i.test(document.title)
})
"""


async def click(cdp: CdpClient, x: float, y: float) -> None:
    await cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await asyncio.sleep(random.uniform(0.08, 0.16))
    await cdp.send(
        "Input.dispatchMouseEvent",
        {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
    )
    await asyncio.sleep(random.uniform(0.08, 0.18))
    await cdp.send(
        "Input.dispatchMouseEvent",
        {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1},
    )


async def wheel(cdp: CdpClient, delta_y: float) -> None:
    await cdp.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": 900, "y": 650, "deltaY": delta_y, "deltaX": 0})


async def find_button_by_html(cdp: CdpClient, max_scrolls: int = 10) -> ButtonSnapshot | None:
    for index in range(max_scrolls + 1):
        data = await eval_json(cdp, FIND_SEE_MORE_JS)
        if data:
            viewport_height = data.get("viewport_height") or 900
            if data["y"] < 0 or data["y"] + data["height"] > viewport_height:
                await cdp.send("Runtime.evaluate", {"expression": SCROLL_SEE_MORE_INTO_VIEW_JS, "returnByValue": True})
                await asyncio.sleep(random.uniform(0.7, 1.1))
                data = await eval_json(cdp, FIND_SEE_MORE_JS)
                if not data:
                    continue
            return ButtonSnapshot(strategy=f"html_scroll_{index}", **data)
        await wheel(cdp, 650)
        await asyncio.sleep(random.uniform(0.8, 1.4))
    return None


def locate_orange_button(image_bytes: bytes) -> tuple[float, float] | None:
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    width, height = image.size
    visited: set[tuple[int, int]] = set()
    step = 4

    def is_button_pixel(x: int, y: int) -> bool:
        r, g, b = image.getpixel((x, y))
        orange = r > 210 and 75 <= g <= 150 and b < 55
        disabled_gray = 135 <= r <= 190 and 125 <= g <= 180 and 115 <= b <= 170
        return orange or disabled_gray

    best: tuple[int, int, int, int, int] | None = None
    for y in range(int(height * 0.35), height - 8, step):
        for x in range(8, width - 8, step):
            if (x, y) in visited or not is_button_pixel(x, y):
                continue
            stack = [(x, y)]
            visited.add((x, y))
            xs: list[int] = []
            ys: list[int] = []
            while stack:
                px, py = stack.pop()
                xs.append(px)
                ys.append(py)
                for nx, ny in ((px + step, py), (px - step, py), (px, py + step), (px, py - step)):
                    if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in visited and is_button_pixel(nx, ny):
                        visited.add((nx, ny))
                        stack.append((nx, ny))
            if not xs:
                continue
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            region_w = max_x - min_x
            region_h = max_y - min_y
            area = len(xs) * step * step
            if 120 <= region_w <= 380 and 32 <= region_h <= 90 and area > 2500:
                candidate = (area, min_x, max_x, min_y, max_y)
                if best is None or candidate[0] > best[0]:
                    best = candidate
    if not best:
        return None
    _, min_x, max_x, min_y, max_y = best
    return ((min_x + max_x) / 2, (min_y + max_y) / 2)


async def find_button_by_image(cdp: CdpClient) -> ButtonSnapshot | None:
    for index in range(10):
        screenshot = await cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        image_bytes = base64.b64decode(screenshot["data"])
        point = locate_orange_button(image_bytes)
        if point:
            x, y = point
            return ButtonSnapshot(strategy=f"image_scroll_{index}", x=x, y=y, width=0, height=0)
        await wheel(cdp, 650)
        await asyncio.sleep(random.uniform(0.8, 1.4))
    return None


async def get_assistant_texts(cdp: CdpClient) -> list[str]:
    ax = await cdp.send("Accessibility.getFullAXTree")
    texts: list[str] = []
    needles = (
        "Temu选品助手",
        "商品",
        "销量",
        "销售额",
        "上架时间",
        "供货价",
        "品类",
        "剩余库存",
        "评分",
        "评论",
        "店铺",
        "店铺类型",
        "开店时间",
        "商品数",
        "总销量",
        "粉丝数",
        "图搜同款",
    )
    for node in ax.get("nodes", []):
        name = node.get("name", {}).get("value")
        if not isinstance(name, str):
            continue
        text = " ".join(name.split())
        if text and text not in texts and any(item in text for item in needles):
            texts.append(text)
    return texts[:400]


async def run(args: argparse.Namespace) -> dict[str, Any]:
    target = find_temu_target(args.cdp_url)
    async with CdpClient(target["webSocketDebuggerUrl"]) as cdp:
        await cdp.send("Page.enable")
        await cdp.send("Runtime.enable")
        await cdp.send("Accessibility.enable")
        await cdp.send("Page.bringToFront")
        await cdp.send(
            "Emulation.setDeviceMetricsOverride",
            {"width": args.width, "height": args.height, "deviceScaleFactor": 1, "mobile": False},
        )
        await asyncio.sleep(1)

        clicks: list[dict[str, Any]] = []
        button_samples: list[dict[str, Any]] = []
        last_successful_page: dict[str, Any] | None = await eval_json(cdp, COLLECT_PAGE_JS)
        blocked_by_security = False
        for attempt in range(args.clicks):
            state = await eval_json(cdp, PAGE_STATE_JS)
            if state and state.get("is_verification"):
                clicks.append({"attempt": attempt + 1, "clicked": False, "reason": "security_verification", "url": state.get("url")})
                blocked_by_security = True
                break
            button = await find_button_by_html(cdp, max_scrolls=args.html_scrolls)
            if button is None:
                button = await find_button_by_image(cdp)
            if button is None:
                clicks.append({"attempt": attempt + 1, "clicked": False, "reason": "button_not_found"})
                break

            button_samples.append(asdict(button))
            x = button.x + button.width / 2 if button.width else button.x
            y = button.y + button.height / 2 if button.height else button.y
            await click(cdp, x, y)
            wait_seconds = random.uniform(args.wait_min, args.wait_max)
            await asyncio.sleep(wait_seconds)
            state = await eval_json(cdp, PAGE_STATE_JS)
            if state and state.get("is_verification"):
                clicks.append(
                    {
                        "attempt": attempt + 1,
                        "clicked": True,
                        "strategy": button.strategy,
                        "x": round(x, 1),
                        "y": round(y, 1),
                        "reason": "security_verification_after_click",
                        "url": state.get("url"),
                    }
                )
                blocked_by_security = True
                break
            page = await eval_json(cdp, COLLECT_PAGE_JS)
            if page and page.get("card_count", 0) > 0:
                last_successful_page = page
            clicks.append(
                {
                    "attempt": attempt + 1,
                    "clicked": True,
                    "strategy": button.strategy,
                    "x": round(x, 1),
                    "y": round(y, 1),
                    "card_count_after_click": page.get("card_count", 0) if page else 0,
                }
            )

        page_data = await eval_json(cdp, COLLECT_PAGE_JS)
        if (not page_data or page_data.get("card_count", 0) == 0) and last_successful_page:
            page_data = last_successful_page
        assistant_texts = await get_assistant_texts(cdp)

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_url": target.get("url", ""),
        "clicks_requested": args.clicks,
        "blocked_by_security": blocked_by_security,
        "clicks": clicks,
        "button_samples": button_samples,
        "button_rule_summary": {
            "primary": "Prefer elements where text is exactly 'See more' or aria-label is 'See more items'.",
            "stable_attributes": ["role=button", "aria-label=See more items", "visible rectangle about 220x52 or 34x34 child icon"],
            "observed_structure": "Temu often uses a parent div/a with role='button' and aria-label='See more items', containing span text 'See more' plus a small arrow span/svg.",
            "fallback": "If the DOM selector fails, scroll down and detect the large orange rounded button in the lower half of the viewport, then click its center.",
        },
        "page": page_data,
        "assistant_accessibility_texts": assistant_texts,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Click Temu 'See more' in Chrome and export loaded product data.")
    parser.add_argument("--cdp-url", default=CDP_DEFAULT)
    parser.add_argument("--clicks", type=int, default=5)
    parser.add_argument("--html-scrolls", type=int, default=10)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--wait-min", type=float, default=3.0)
    parser.add_argument("--wait-max", type=float, default=5.0)
    parser.add_argument("--output", default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = Path(args.output) if args.output else OUTPUT_DIR / "temu_see_more_latest.json"
    result = asyncio.run(run(args))
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "card_count": result.get("page", {}).get("card_count", 0)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
