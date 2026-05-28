from __future__ import annotations

import argparse
import asyncio
import ctypes
import ctypes.wintypes
import json
import math
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import websockets

CDP_DEFAULT = "http://127.0.0.1:9222"
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Make human_rpa importable when the script is launched as a subprocess
# (Python adds the script's own directory to sys.path, not the project root).
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from human_rpa.wind_mouse import WindMouseConfig, generate_mouse_path  # noqa: E402

# WindMouse config used by NativeVisualInput — mirrors the Playwright-level settings
# in human_rpa/actions.py so both automation paths share the same motion profile.
_WIND_MOUSE_CFG = WindMouseConfig(
    gravity=9.0,
    wind=3.0,
    max_step=12.0,
    min_wait_ms=3.0,
    max_wait_ms=12.0,
    overshoot_prob=0.25,
    overshoot_min_px=3,
    overshoot_max_px=14,
)
OUTPUT_DIR = PROJECT_ROOT / "outputs"
STORAGE_DIR = PROJECT_ROOT / "workbench" / "storage"
SELECTOR_REGISTRY = STORAGE_DIR / "selector_registry.json"
REPAIR_QUEUE = STORAGE_DIR / "selector_repair_queue.jsonl"
RPA_CONTROL_STATE = STORAGE_DIR / "rpa_control_state.json"
MOUSE_INTERVENTION_DISTANCE_PX = 18
MOUSE_INTERVENTION_PROMPT_THRESHOLD = 2

DEFAULT_CANDIDATES = OUTPUT_DIR / "1688_temu_validation_tasks_with_terms_20260526_160644.xlsx"

REC_RECOMMEND = "\u63a8\u8350\u4e0a\u67b6"
REC_CAUTION = "\u8c28\u614e\u4e0a\u67b6"
REC_AVOID = "\u4e0d\u5efa\u8bae"
REC_WATCH = "\u7ee7\u7eed\u89c2\u5bdf"


STOPWORDS = {
    "pet",
    "dog",
    "cat",
    "for",
    "and",
    "with",
    "the",
    "a",
    "an",
    "of",
    "to",
    "in",
    "one",
    "pc",
    "piece",
    "supplies",
    "suitable",
    "available",
}

SYNONYMS = {
    "mat": {"mat", "placemat", "pad", "tray"},
    "feeding": {"feeding", "feeder", "food", "bowl", "meal"},
    "bowl": {"bowl", "bowls", "dish", "feeder"},
    "double": {"double", "dual", "2-in-1", "2in1", "two"},
    "water": {"water", "drinking", "drink"},
    "collapsible": {"collapsible", "foldable", "folding", "portable"},
    "silicone": {"silicone", "rubber"},
    "licking": {"licking", "lick", "licker", "slow"},
    "slow": {"slow", "licking", "feeder"},
    "toy": {"toy", "toys", "teaser", "ball"},
}


@dataclass
class Candidate:
    product_id: str
    title_cn: str
    main_image_url: str
    product_url_1688: str
    supply_price_min_cny: float | None
    supply_price_max_cny: float | None
    unit_price_with_shipping_cny: float | None
    search_terms: list[str]


@dataclass
class ButtonMatch:
    strategy: str
    tag: str = ""
    role: str = ""
    aria_label: str = ""
    text: str = ""
    class_name: str = ""
    selector_hint: str = ""
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0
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


class NativeVisualInput:
    """Small Windows-only visual input helper for foreground Chrome."""

    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_WHEEL = 0x0800
    KEYEVENTF_KEYUP = 0x0002
    SW_MAXIMIZE = 3

    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.user32.SetProcessDPIAware()
        self.viewport_origin = (0, 0)

    def bring_chrome_to_front(self) -> None:
        hwnds: list[int] = []
        enum_windows_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd: int, _lparam: int) -> bool:
            if not self.user32.IsWindowVisible(hwnd):
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value
            if "Google Chrome" in title and ("Temu" in title or "temu" in title.lower()):
                hwnds.append(hwnd)
            return True

        self.user32.EnumWindows(enum_windows_proc(callback), 0)
        if hwnds:
            hwnd = hwnds[0]
            self.user32.ShowWindow(hwnd, self.SW_MAXIMIZE)
            time.sleep(0.2)
            self.user32.SetForegroundWindow(hwnd)
            time.sleep(0.4)

    async def refresh_viewport_origin(self, cdp: CdpClient) -> None:
        raw = await eval_json(
            cdp,
            r"""
JSON.stringify({
  screenX: window.screenX,
  screenY: window.screenY,
  outerWidth: window.outerWidth,
  outerHeight: window.outerHeight,
  innerWidth: window.innerWidth,
  innerHeight: window.innerHeight,
  devicePixelRatio: window.devicePixelRatio || 1
})
""",
        )
        if not raw:
            return
        chrome_left = float(raw.get("screenX", 0))
        chrome_top = float(raw.get("screenY", 0))
        left_border = max(0.0, (float(raw.get("outerWidth", 0)) - float(raw.get("innerWidth", 0))) / 2)
        top_chrome = max(0.0, float(raw.get("outerHeight", 0)) - float(raw.get("innerHeight", 0)) - left_border)
        self.viewport_origin = (int(chrome_left + left_border), int(chrome_top + top_chrome))

    def viewport_to_screen(self, x: float, y: float) -> tuple[int, int]:
        ox, oy = self.viewport_origin
        return int(ox + x), int(oy + y)

    def move_to(self, x: int, y: int, duration: float | None = None) -> None:  # noqa: ARG002
        # WindMouse path — replaces the previous single-control-point Bézier curve.
        # `duration` is accepted for API compatibility but WindMouse controls its own
        # timing via _WIND_MOUSE_CFG.min/max_wait_ms.
        point = ctypes.wintypes.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        path = generate_mouse_path(
            float(point.x), float(point.y), float(x), float(y), _WIND_MOUSE_CFG
        )
        for px, py, delay_ms in path:
            self.user32.SetCursorPos(int(px), int(py))
            time.sleep(delay_ms / 1000.0)
        self.user32.SetCursorPos(x, y)  # final pixel-perfect arrival
        # Tell the human-mouse monitor where RPA last placed the cursor so it
        # doesn't count this RPA move as a human intervention at the next checkpoint.
        if HUMAN_MOUSE_MONITOR is not None:
            HUMAN_MOUSE_MONITOR.update_rpa_position()

    def click_screen(self, x: int, y: int) -> None:
        self.move_to(x, y)
        time.sleep(random.uniform(0.08, 0.18))
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(random.uniform(0.07, 0.16))
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(random.uniform(0.25, 0.55))

    def drag_screen(self, start: tuple[int, int], end: tuple[int, int]) -> None:
        self.move_to(start[0], start[1], random.uniform(0.3, 0.55))
        time.sleep(random.uniform(0.12, 0.25))
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        steps = random.randint(18, 30)
        for idx in range(1, steps + 1):
            t = idx / steps
            x = int(start[0] + (end[0] - start[0]) * t + random.uniform(-1.2, 1.2))
            y = int(start[1] + (end[1] - start[1]) * t + random.uniform(-1.2, 1.2))
            self.user32.SetCursorPos(x, y)
            time.sleep(random.uniform(0.012, 0.028))
        time.sleep(random.uniform(0.08, 0.16))
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(random.uniform(0.4, 0.8))
        # Drag moved the cursor to `end` via raw SetCursorPos calls; sync the
        # monitor so the drag endpoint is treated as an RPA position, not human drift.
        if HUMAN_MOUSE_MONITOR is not None:
            HUMAN_MOUSE_MONITOR.update_rpa_position()

    def wheel_down(self, notches: int = 4) -> None:
        for _ in range(notches):
            self.user32.mouse_event(self.MOUSEEVENTF_WHEEL, 0, 0, -120, 0)
            time.sleep(random.uniform(0.08, 0.18))

    def key(self, vk: int, shift: bool = False, ctrl: bool = False) -> None:
        if ctrl:
            self.user32.keybd_event(0x11, 0, 0, 0)
        if shift:
            self.user32.keybd_event(0x10, 0, 0, 0)
        self.user32.keybd_event(vk, 0, 0, 0)
        time.sleep(random.uniform(0.015, 0.04))
        self.user32.keybd_event(vk, 0, self.KEYEVENTF_KEYUP, 0)
        if shift:
            self.user32.keybd_event(0x10, 0, self.KEYEVENTF_KEYUP, 0)
        if ctrl:
            self.user32.keybd_event(0x11, 0, self.KEYEVENTF_KEYUP, 0)
        time.sleep(random.uniform(0.025, 0.075))

    def ctrl_a(self) -> None:
        self.key(ord("A"), ctrl=True)

    def type_text_stream(self, text: str) -> None:
        # Mirrors the Gaussian inter-key timing in human_rpa/actions.py::human_type()
        # so both automation paths produce the same keystroke rhythm.
        for char in text:
            vk_scan = self.user32.VkKeyScanW(ord(char))
            if vk_scan == -1:
                continue
            vk = vk_scan & 0xFF
            shift = bool((vk_scan >> 8) & 1)
            self.key(vk, shift=shift)
            delay = random.gauss(0.110, 0.035)
            delay = max(0.030, min(0.40, delay))
            if random.random() < 0.07:          # burst: fast consecutive keys
                delay = random.uniform(0.025, 0.060)
            time.sleep(delay)
            if random.random() < 0.008:         # rare distraction pause mid-word
                time.sleep(random.uniform(0.5, 1.6))


def get_json(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def read_rpa_control_state() -> dict[str, Any]:
    if not RPA_CONTROL_STATE.exists():
        return {"status": "running"}
    try:
        payload = json.loads(RPA_CONTROL_STATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"status": "running"}
    return payload if isinstance(payload, dict) else {"status": "running"}


def get_rpa_control_status() -> str:
    payload = read_rpa_control_state()
    status = str(payload.get("status", "running")).lower()
    return status if status in {"running", "paused"} else "running"


def request_human_mouse_pause_prompt(checkpoint: str, movement_count: int) -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    state = read_rpa_control_state()
    if state.get("status") == "paused" or state.get("pause_prompt") == "human_mouse_move":
        return
    state.update(
        {
            "pause_prompt": "human_mouse_move",
            "pause_prompt_at": datetime.now().isoformat(timespec="seconds"),
            "pause_prompt_checkpoint": checkpoint,
            "human_mouse_move_count": movement_count,
            "source": "mouse-intervention-monitor",
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "note": "Human mouse movement was detected during Temu analysis. Frontend should ask whether to pause.",
        }
    )
    RPA_CONTROL_STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


class HumanMouseInterventionMonitor:
    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.last_position = self.current_position()
        self.movement_count = 0
        self.prompt_requested = False

    def current_position(self) -> tuple[int, int]:
        point = ctypes.wintypes.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def update_rpa_position(self) -> None:
        """Sync baseline to where RPA just placed the cursor.

        Must be called after every NativeVisualInput cursor move so that
        sample() only counts *human-initiated* deltas, not the RPA's own
        movement.  Without this, RPA moves between checkpoints look exactly
        like human interference and trigger the pause prompt immediately.
        """
        self.last_position = self.current_position()

    def sample(self, checkpoint: str) -> None:
        if self.prompt_requested or get_rpa_control_status() == "paused":
            return
        current = self.current_position()
        dx = abs(current[0] - self.last_position[0])
        dy = abs(current[1] - self.last_position[1])
        if dx + dy >= MOUSE_INTERVENTION_DISTANCE_PX:
            self.movement_count += 1
            self.last_position = current
        if self.movement_count >= MOUSE_INTERVENTION_PROMPT_THRESHOLD:
            request_human_mouse_pause_prompt(checkpoint, self.movement_count)
            self.prompt_requested = True


HUMAN_MOUSE_MONITOR: HumanMouseInterventionMonitor | None = None


def check_human_mouse_intervention(checkpoint: str) -> None:
    if HUMAN_MOUSE_MONITOR is not None:
        HUMAN_MOUSE_MONITOR.sample(checkpoint)


async def wait_if_rpa_paused(checkpoint: str) -> None:
    check_human_mouse_intervention(checkpoint)
    prompt_announced = False
    while get_rpa_control_status() == "running" and read_rpa_control_state().get("pause_prompt") == "human_mouse_move":
        if not prompt_announced:
            print(json.dumps({"rpa_status": "pause_prompt", "checkpoint": checkpoint}, ensure_ascii=False))
            prompt_announced = True
        await asyncio.sleep(1.0)
    announced = False
    while get_rpa_control_status() == "paused":
        if not announced:
            print(json.dumps({"rpa_status": "paused", "checkpoint": checkpoint}, ensure_ascii=False))
            announced = True
        await asyncio.sleep(1.0)


def find_or_create_temu_target(cdp_url: str, wait_secs: int = 20) -> dict[str, Any]:
    """
    Return a CDP target for a Temu page.  Retries for up to *wait_secs* so the
    script survives a short Chrome startup delay after the backend auto-launches it.
    """
    deadline = time.monotonic() + wait_secs
    last_exc: Exception = RuntimeError("CDP not reachable")
    while time.monotonic() < deadline:
        try:
            targets = get_json(f"{cdp_url}/json/list")
            temu_pages: list[dict[str, Any]] = [
                item for item in targets
                if item.get("type") == "page"
                and "temu.com" in item.get("url", "")
                and "bgn_verification" not in item.get("url", "")
            ]
            for item in temu_pages:
                if "search_result" in item.get("url", ""):
                    return item
            if temu_pages:
                return temu_pages[0]
            # Chrome is up but no Temu tab yet — open one via CDP REST API
            try:
                req = urllib.request.Request(f"{cdp_url}/json/new?https://www.temu.com", method="PUT")
                urllib.request.urlopen(req, timeout=3)
                time.sleep(3)
            except Exception:
                time.sleep(2)
            continue
        except (urllib.error.URLError, OSError) as exc:
            last_exc = exc
            time.sleep(1.5)
    raise RuntimeError(
        f"Chrome 调试端口（{cdp_url}）在 {wait_secs} 秒内无法连接。\n"
        "请确认 Chrome 已通过 --remote-debugging-port=9222 启动，且没有其他 Chrome 占用该端口。\n"
        f"原始错误：{last_exc}"
    )


async def eval_json(cdp: CdpClient, expression: str) -> Any:
    result = await cdp.send(
        "Runtime.evaluate",
        {"expression": expression, "returnByValue": True, "awaitPromise": True},
    )
    value = result.get("result", {})
    if "value" not in value:
        return None
    return json.loads(value["value"])


PAGE_STATE_JS = r"""
JSON.stringify({
  url: location.href,
  title: document.title,
  text: (document.body && document.body.innerText || "").slice(0, 1500),
  is_verification:
    location.href.includes("bgn_verification") ||
    /captcha|verification|unusual traffic|security check/i.test(document.title) ||
    /captcha|verification|unusual traffic|security check/i.test(document.body && document.body.innerText || "")
})
"""


FIND_SEARCH_UI_JS = r"""
(() => {
  const norm = (value) => (value || "").replace(/\s+/g, " ").trim();
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 30 && rect.height > 20 && style.display !== "none" && style.visibility !== "hidden";
  };
  const rectOf = (el) => {
    const rect = el.getBoundingClientRect();
    return { x: rect.x, y: rect.y, width: rect.width, height: rect.height };
  };
  const inputs = Array.from(document.querySelectorAll("input, textarea"))
    .filter(visible)
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = `${el.value || ""} ${el.placeholder || ""} ${el.getAttribute("aria-label") || ""}`.toLowerCase();
      let score = 0;
      if (text.includes("search")) score += 40;
      if (rect.y < 180) score += 25;
      if (rect.width > 200) score += 25;
      return { el, score };
    })
    .sort((a, b) => b.score - a.score);
  const input = inputs[0] && inputs[0].el;
  if (!input) return JSON.stringify(null);
  const inputRect = input.getBoundingClientRect();
  const buttons = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'))
    .filter(visible)
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = norm(el.innerText || el.textContent || el.getAttribute("aria-label"));
      let score = 0;
      if (/search/i.test(text)) score += 45;
      if (rect.y >= inputRect.y - 20 && rect.y <= inputRect.y + inputRect.height + 20) score += 35;
      if (rect.x > inputRect.x + inputRect.width - 10) score += 35;
      if (rect.width >= 35 && rect.width <= 140 && rect.height >= 30 && rect.height <= 80) score += 20;
      return { el, score };
    })
    .filter((item) => item.score > 45)
    .sort((a, b) => b.score - a.score);
  return JSON.stringify({
    input: rectOf(input),
    button: buttons[0] ? rectOf(buttons[0].el) : null,
    button_text: buttons[0] ? norm(buttons[0].el.innerText || buttons[0].el.textContent || buttons[0].el.getAttribute("aria-label")) : ""
  });
})()
"""


DISMISS_OVERLAYS_JS = r"""
(() => {
  let clicked = 0;

  // Layer 1: click OK / Close / Got-it text buttons inside any modal
  const allBtns = Array.from(document.querySelectorAll(
    'button, [role="button"], a[role="button"]'
  ));
  for (const el of allBtns) {
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    const txt = (el.textContent || el.getAttribute("aria-label") || "").trim().toLowerCase();
    if (/^(ok|okay|got it|confirm|close|dismiss|continue|accept|确定|关闭|好的|我知道了)$/.test(txt)) {
      el.click();
      clicked++;
    }
  }

  // Layer 1b: click ✕ / × close-icon buttons (small, top-right of modals)
  if (clicked === 0) {
    const closeEls = Array.from(document.querySelectorAll(
      '[class*="close"], [class*="Close"], [class*="dismiss"], [class*="Dismiss"]'
    ));
    for (const el of closeEls) {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.width < 60 && rect.height > 0 && rect.height < 60) {
        el.click();
        clicked++;
        break;
      }
    }
  }

  // Layer 2: restore body scroll (modals set overflow:hidden)
  document.body.style.overflow = "";
  document.documentElement.style.overflow = "";

  // Layer 3: if nothing worked, hide fixed high-z-index overlays
  let hidden = 0;
  if (clicked === 0) {
    Array.from(document.body.children).forEach(el => {
      const s = getComputedStyle(el);
      if (s.position === "fixed" && parseInt(s.zIndex || "0") > 100) {
        el.style.display = "none";
        hidden++;
      }
    });
  }

  return JSON.stringify({ clicked, hidden });
})()
"""


FIND_TOP_CARD_IMAGE_JS = r"""
(() => {
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 120 && rect.height > 120 && rect.top > 120 && rect.top < window.innerHeight - 80 &&
      style.display !== "none" && style.visibility !== "hidden";
  };
  const img = Array.from(document.querySelectorAll("img")).find(visible);
  if (!img) return JSON.stringify(null);
  const rect = img.getBoundingClientRect();
  return JSON.stringify({ x: rect.x, y: rect.y, width: rect.width, height: rect.height });
})()
"""


COLLECT_ASSISTANT_PANELS_JS = r"""
(() => {
  const norm = (value) => (value || "")
    .replace(/[\u200B-\u200D\uFEFF]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  const rectOf = (el) => {
    const rect = el.getBoundingClientRect();
    return { x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height) };
  };
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 80 && rect.height > 70 && style.display !== "none" && style.visibility !== "hidden";
  };
  const roots = [document];
  for (let i = 0; i < roots.length; i++) {
    const root = roots[i];
    for (const el of root.querySelectorAll("*")) {
      if (el.shadowRoot) roots.push(el.shadowRoot);
      if (el.tagName === "IFRAME") {
        try {
          if (el.contentDocument) roots.push(el.contentDocument);
        } catch (_) {}
      }
    }
  }
  const candidates = [];
  const seen = new Set();
  for (const root of roots) {
    for (const el of root.querySelectorAll("div,section,article")) {
      if (!visible(el)) continue;
      const text = norm(el.innerText || el.textContent);
      if (!text) continue;
      const hasAssistant = text.includes("\u0054\u0065\u006d\u0075\u9009\u54c1\u52a9\u624b");
      const hasProductMetrics =
        text.includes("\u5546\u54c1") &&
        (text.includes("\u9500\u91cf") || text.includes("\u603b\u9500\u91cf")) &&
        (text.includes("\u9500\u552e\u989d") || text.includes("\u603b\u9500\u552e\u989d"));
      if (!hasAssistant && !hasProductMetrics) continue;
      if (text.length > 1600) continue;
      const rect = rectOf(el);
      const key = `${rect.x}|${rect.y}|${rect.w}|${rect.h}|${text.slice(0,80)}`;
      if (seen.has(key)) continue;
      seen.add(key);
      candidates.push({ text, rect, tag: el.tagName.toLowerCase(), class_name: String(el.className || "").slice(0, 120) });
    }
  }
  candidates.sort((a, b) => (a.rect.y - b.rect.y) || (a.rect.x - b.rect.x) || (a.text.length - b.text.length));
  const panels = [];
  for (const item of candidates) {
    const contained = panels.some((prev) =>
      item.rect.x >= prev.rect.x - 3 &&
      item.rect.y >= prev.rect.y - 3 &&
      item.rect.x + item.rect.w <= prev.rect.x + prev.rect.w + 3 &&
      item.rect.y + item.rect.h <= prev.rect.y + prev.rect.h + 3 &&
      prev.text.includes(item.text.slice(0, 80))
    );
    if (!contained) panels.push(item);
  }
  return JSON.stringify({ panel_count: panels.length, panels: panels.slice(0, 120) });
})()
"""


FIND_SEE_MORE_JS = r"""
(() => {
  const norm = (value) => (value || "").replace(/\s+/g, " ").trim();
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 8 && rect.height > 8 && style.display !== "none" && style.visibility !== "hidden";
  };
  const cssPath = (el) => {
    if (el.getAttribute("aria-label")) {
      return `[aria-label="${el.getAttribute("aria-label").replace(/"/g, '\\"')}"]`;
    }
    if (el.getAttribute("role")) {
      return `${el.tagName.toLowerCase()}[role="${el.getAttribute("role")}"]`;
    }
    return el.tagName.toLowerCase();
  };
  const candidates = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'))
    .filter(visible)
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = norm(el.innerText || el.textContent);
      const aria = norm(el.getAttribute("aria-label"));
      const role = el.getAttribute("role") || "";
      const className = typeof el.className === "string" ? el.className : "";
      const html = el.outerHTML || "";
      const haystack = `${text} ${aria} ${role} ${className} ${html.slice(0, 500)}`.toLowerCase();
      let score = 0;
      if (text.toLowerCase() === "see more") score += 100;
      if (aria.toLowerCase() === "see more items") score += 95;
      if (haystack.includes("see more")) score += 45;
      if (role === "button") score += 20;
      if (rect.width >= 120 && rect.width <= 380 && rect.height >= 32 && rect.height <= 90) score += 20;
      if (rect.y > window.innerHeight * 0.35) score += 8;
      return {
        tag: el.tagName.toLowerCase(),
        role,
        aria_label: aria,
        text,
        class_name: className,
        selector_hint: cssPath(el),
        x: rect.x,
        y: rect.y,
        width: rect.width,
        height: rect.height,
        score,
        outer_html: html.slice(0, 1600)
      };
    })
    .filter((item) => item.score > 0)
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
      let score = 0;
      if (text.toLowerCase() === "see more") score += 100;
      if (aria.toLowerCase() === "see more items") score += 95;
      if ((el.outerHTML || "").toLowerCase().includes("see more")) score += 45;
      if (el.getAttribute("role") === "button") score += 20;
      if (rect.width >= 120 && rect.width <= 380 && rect.height >= 32 && rect.height <= 90) score += 20;
      return { el, score };
    })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score);
  if (!candidates.length) return false;
  candidates[0].el.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
  return true;
})()
"""


COLLECT_CARDS_JS = r"""
(() => {
  const norm = (value) => (value || "")
    .replace(/[\u200B-\u200D\uFEFF]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  const abs = (value) => {
    try { return new URL(value, location.origin).href; } catch { return value || ""; }
  };
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 40 && rect.height > 40 && style.display !== "none" && style.visibility !== "hidden";
  };
  const candidates = [];
  for (const node of document.querySelectorAll('div[role="group"], article, div')) {
    if (!visible(node)) continue;
    const text = norm(node.innerText || node.textContent);
    if (!text.includes("$") || !/sold/i.test(text) || text.length < 80 || text.length > 2500) continue;
    const img = node.querySelector("img");
    const link = node.querySelector('a[href*="-g-"], a[href*="/goods"], a[href*="/product"]');
    const aria = norm(node.getAttribute("aria-label"));
    const title = aria || text.split(" Open in new tab. ")[0].replace(/^Quick look\s*/i, "").slice(0, 350);
    const rect = node.getBoundingClientRect();
    const url = link ? abs(link.getAttribute("href")) : "";
    const productId = (url.match(/-g-(\d+)\.html/) || url.match(/[?&](?:goods_id|product_id)=(\d+)/) || [])[1] || "";
    candidates.push({
      title,
      text: text.slice(0, 1800),
      product_id: productId,
      product_url: url,
      image_url: img ? (img.currentSrc || img.src || "") : "",
      rect: { x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height) }
    });
  }
  const seen = new Set();
  const cards = [];
  for (const item of candidates) {
    const key = item.product_id || `${item.title}|${item.image_url}`;
    if (seen.has(key)) continue;
    seen.add(key);
    item.rank = cards.length + 1;
    cards.push(item);
  }
  return JSON.stringify({
    url: location.href,
    title: document.title,
    scroll_y: Math.round(window.scrollY),
    document_height: Math.round(document.documentElement.scrollHeight),
    card_count: cards.length,
    cards: cards.slice(0, 120)
  });
})()
"""


HTML_FOR_REPAIR_JS = r"""
JSON.stringify({
  url: location.href,
  title: document.title,
  html: document.documentElement.outerHTML.slice(0, 250000),
  text: (document.body && document.body.innerText || "").slice(0, 20000)
})
"""


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).replace(",", "").strip()
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group(0)) if match else None


def load_candidates(path: Path, limit: int | None) -> list[Candidate]:
    df = pd.read_excel(path)
    candidates: list[Candidate] = []
    for _, row in df.iterrows():
        terms = []
        for col in [
            "temu_search_term_1",
            "temu_search_term_2",
            "temu_search_term_3",
            "temu_search_term_4",
            "temu_search_term_5",
            "codex_core_category",
        ]:
            value = str(row.get(col, "") or "").strip()
            if value and value.lower() != "nan" and value not in terms:
                terms.append(value)
        if not terms:
            continue
        candidates.append(
            Candidate(
                product_id=str(row.get("product_id_1688", "")).strip(),
                title_cn=str(row.get("title_cn", "") or "").strip(),
                main_image_url=str(row.get("main_image_url", "") or "").strip(),
                product_url_1688=str(row.get("product_url_1688", "") or "").strip(),
                supply_price_min_cny=to_float(row.get("supply_price_min_cny")),
                supply_price_max_cny=to_float(row.get("supply_price_max_cny")),
                unit_price_with_shipping_cny=to_float(row.get("unit_price_with_shipping_cny")),
                search_terms=terms,
            )
        )
        if limit and len(candidates) >= limit:
            break
    return candidates


def parse_sold(text: str) -> tuple[float, str]:
    clean = text.replace(",", "")
    clean = re.sub(r"\$\s*[0-9]+(?:\.[0-9]+)?", " ", clean)
    clean = re.sub(r"CN¥\s*[0-9]+(?:\.[0-9]+)?", " ", clean, flags=re.I)
    patterns = [
        r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*K\+\s*sold",
        r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*M\+\s*sold",
        r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*\+\s*sold",
        r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*sold",
    ]
    for pattern in patterns:
        match = re.search(pattern, clean, flags=re.I)
        if not match:
            continue
        value = float(match.group(1))
        raw = match.group(0)
        if "M" in raw.upper():
            value *= 1_000_000
        elif "K" in raw.upper():
            value *= 1_000
        return value, raw
    return 0.0, ""


def parse_price(text: str) -> tuple[float | None, str]:
    match = re.search(r"\$\s*([0-9]+(?:\.[0-9]+)?)", text.replace(",", ""))
    if not match:
        return None, ""
    return float(match.group(1)), match.group(0)


def parse_rating(text: str) -> tuple[float | None, str]:
    match = re.search(r"([0-9](?:\.[0-9])?)\s*out of five stars", text, flags=re.I)
    if not match:
        return None, ""
    return float(match.group(1)), match.group(0)


def parse_metric_number(value: str) -> float | None:
    text = value.replace(",", "").strip()
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMW\u4e07]?)", text, flags=re.I)
    if not match:
        return None
    number = float(match.group(1))
    suffix = match.group(2).upper()
    if suffix == "K":
        number *= 1_000
    elif suffix in {"W", "\u4e07"}:
        number *= 10_000
    elif suffix == "M":
        number *= 1_000_000
    return number


ASSISTANT_FIELD_WEIGHTS = {
    "assistant_total_sales": 18,
    "assistant_total_gmv_usd": 18,
    "assistant_weekly_sales": 10,
    "assistant_monthly_sales": 10,
    "assistant_weekly_gmv_usd": 8,
    "assistant_monthly_gmv_usd": 8,
    "assistant_listed_time": 8,
    "assistant_supply_price_text": 6,
    "assistant_category": 4,
    "assistant_inventory": 4,
    "assistant_rating": 3,
    "assistant_review_count": 3,
}


ASSISTANT_FIELD_LABELS = {
    "assistant_total_sales": "\u603b\u9500\u91cf",
    "assistant_total_gmv_usd": "\u603b\u9500\u552e\u989d",
    "assistant_weekly_sales": "\u5468\u9500\u91cf",
    "assistant_monthly_sales": "\u6708\u9500\u91cf",
    "assistant_weekly_gmv_usd": "\u5468\u9500\u552e\u989d",
    "assistant_monthly_gmv_usd": "\u6708\u9500\u552e\u989d",
    "assistant_listed_time": "\u4e0a\u67b6\u65f6\u95f4",
    "assistant_supply_price_text": "\u4f9b\u8d27\u4ef7",
    "assistant_category": "\u54c1\u7c7b",
    "assistant_inventory": "\u5269\u4f59\u5e93\u5b58",
    "assistant_rating": "\u8bc4\u5206",
    "assistant_review_count": "\u8bc4\u8bba\u6570",
}


def value_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    if isinstance(value, str):
        clean = value.strip()
        return bool(clean) and clean not in {"-", "\u70b9\u51fb\u67e5\u8be2", "N/A", "na"}
    return True


def enrich_assistant_quality(metrics: dict[str, Any]) -> dict[str, Any]:
    present_score = 0
    missing: list[str] = []
    for field, weight in ASSISTANT_FIELD_WEIGHTS.items():
        if value_present(metrics.get(field)):
            present_score += weight
        else:
            missing.append(ASSISTANT_FIELD_LABELS[field])
    completeness = min(100, present_score)
    if completeness >= 75:
        quality = "complete"
    elif completeness >= 45:
        quality = "partial"
    elif completeness >= 20:
        quality = "thin"
    else:
        quality = "very_thin"
    return {
        "assistant_data_completeness_score": completeness,
        "assistant_data_quality_level": quality,
        "missing_fields": ", ".join(missing),
        "missing_field_count": len(missing),
    }


def signal_level(total: float | None, weekly: float | None, monthly: float | None, daily: float | None = None) -> str:
    values = [value for value in (total, weekly, monthly, daily) if value is not None]
    if not values:
        return "unknown"
    total_value = float(total or 0)
    weekly_value = float(weekly or 0)
    monthly_value = float(monthly or 0)
    daily_value = float(daily or 0)
    if weekly_value >= 500 or monthly_value >= 1500 or daily_value >= 80 or total_value >= 10000:
        return "high"
    if weekly_value >= 100 or monthly_value >= 400 or daily_value >= 20 or total_value >= 1000:
        return "medium"
    if total_value > 0 or weekly_value > 0 or monthly_value > 0 or daily_value > 0:
        return "low"
    return "none"


def competitor_strength_level(metrics: dict[str, Any], relevance: float) -> str:
    if relevance < 0.55:
        return "not_relevant"
    completeness = float(metrics.get("assistant_data_completeness_score") or 0)
    total_sales = float(metrics.get("assistant_total_sales") or 0)
    weekly_sales = float(metrics.get("assistant_weekly_sales") or 0)
    monthly_sales = float(metrics.get("assistant_monthly_sales") or 0)
    total_gmv = float(metrics.get("assistant_total_gmv_usd") or 0)
    weekly_gmv = float(metrics.get("assistant_weekly_gmv_usd") or 0)

    if completeness < 20:
        return "unknown"
    if total_sales >= 3000 or weekly_sales >= 300 or monthly_sales >= 1200 or total_gmv >= 10000 or weekly_gmv >= 1000:
        return "strong"
    if total_sales >= 500 or weekly_sales >= 50 or monthly_sales >= 200 or total_gmv >= 1500:
        return "medium"
    if total_sales > 0 or total_gmv > 0:
        return "weak"
    return "unknown"


def is_full_managed_shop(shop_type: Any) -> bool:
    text = str(shop_type or "").strip().lower()
    return "\u5168\u6258" in text or ("full" in text and ("managed" in text or "service" in text))


def rect_center(rect: dict[str, Any]) -> tuple[float, float]:
    return (float(rect.get("x") or 0) + float(rect.get("w") or 0) / 2, float(rect.get("y") or 0) + float(rect.get("h") or 0) / 2)


def horizontal_overlap_ratio(a: dict[str, Any], b: dict[str, Any]) -> float:
    a_left, a_right = float(a.get("x") or 0), float(a.get("x") or 0) + float(a.get("w") or 0)
    b_left, b_right = float(b.get("x") or 0), float(b.get("x") or 0) + float(b.get("w") or 0)
    overlap = max(0.0, min(a_right, b_right) - max(a_left, b_left))
    width = max(1.0, min(float(a.get("w") or 0), float(b.get("w") or 0)))
    return min(1.0, overlap / width)


def bind_assistant_panels_to_cards(panels: list[dict[str, Any]], cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bound: list[dict[str, Any]] = []
    used_cards: set[int] = set()
    for panel_index, panel in enumerate(panels, start=1):
        panel_rect = panel.get("rect") or {}
        panel_cx, panel_cy = rect_center(panel_rect)
        best_card: dict[str, Any] | None = None
        best_score = -1.0
        best_method = "unbound"

        for card in cards:
            card_rect = card.get("rect") or {}
            card_rank = int(card.get("rank") or 0)
            card_cx, card_cy = rect_center(card_rect)
            card_w = max(float(card_rect.get("w") or 1), 1.0)
            card_h = max(float(card_rect.get("h") or 1), 1.0)
            x_overlap = horizontal_overlap_ratio(panel_rect, card_rect)
            center_penalty = min(1.0, abs(panel_cx - card_cx) / card_w)
            vertical_delta = panel_cy - card_cy
            below_or_inside_bonus = 0.18 if -card_h * 0.25 <= vertical_delta <= card_h * 1.2 else 0.0
            reuse_penalty = 0.12 if card_rank in used_cards else 0.0
            score = 0.62 * x_overlap + 0.28 * (1 - center_penalty) + below_or_inside_bonus - reuse_penalty
            if score > best_score:
                best_score = score
                best_card = card
                best_method = "rect_overlap"

        if best_card is None or best_score < 0.35:
            fallback = cards[panel_index - 1] if panel_index - 1 < len(cards) else {}
            best_card = fallback
            best_score = 0.2 if fallback else 0.0
            best_method = "rank_fallback" if fallback else "unbound"

        if best_card:
            used_cards.add(int(best_card.get("rank") or 0))

        binding_level = "high" if best_score >= 0.72 else "medium" if best_score >= 0.5 else "low" if best_score > 0 else "unbound"
        bound.append(
            {
                "panel": panel,
                "card": best_card or {},
                "binding_score": round(max(0.0, min(best_score, 1.0)), 3),
                "binding_level": binding_level,
                "binding_method": best_method,
            }
        )
    return bound


def parse_assistant_panel(text: str) -> dict[str, Any]:
    clean = re.sub(r"\s+", " ", text).strip()

    def metric_by_period(noun: str, label: str) -> float | None:
        patterns = [
            rf"{label}\s*{noun}[:\uff1a]?\s*\$?\s*([0-9.,]+(?:[KMWk\u4e07])?)",
            rf"{noun}[:\uff1a]?\s*.*?{label}\s*\$?\s*([0-9.,]+(?:[KMWk\u4e07])?)",
        ]
        for pattern in patterns:
            match = re.search(pattern, clean)
            if match:
                return parse_metric_number(match.group(1))
        return None

    sales_noun = "\u9500\u91cf"
    gmv_noun = "\u9500\u552e\u989d"
    day_label = "\u65e5"
    week_label = "\u5468"
    month_label = "\u6708"
    total_label = "\u603b"
    supply_match = re.search(r"\u4f9b\u8d27\u4ef7[:\uff1a]?\s*([^ ]+)", clean)
    category_match = re.search(r"\u54c1\u7c7b[:\uff1a]?\s*([^ ]+)", clean)
    inventory_match = re.search(r"\u5269\u4f59\u5e93\u5b58[:\uff1a]?\s*([0-9,]+)", clean)
    rating_match = re.search(r"\u8bc4\u5206/\u8bc4\u8bba\u6570[:\uff1a]?\s*([0-9.]+)\s*/\s*([0-9,]+)", clean)
    listed_match = re.search(r"\u4e0a\u67b6\u65f6\u95f4[:\uff1a]?\s*([^ ]+)", clean)
    shop_type_match = re.search(r"\u5e97\u94fa\u7c7b\u578b[:\uff1a]?\s*([^ ]+)", clean)
    shop_name_match = re.search(r"\u5e97\u94fa\u540d\u79f0[:\uff1a]?\s*(.*?)\s+\u5e97\u94fa\u7c7b\u578b", clean)
    shop_age_match = re.search(r"\u5f00\u5e97\u65f6\u95f4[:\uff1a]?\s*([^ ]+)", clean)

    metrics = {
        "assistant_raw_text": clean,
        "assistant_daily_sales": metric_by_period(sales_noun, day_label),
        "assistant_weekly_sales": metric_by_period(sales_noun, week_label),
        "assistant_monthly_sales": metric_by_period(sales_noun, month_label),
        "assistant_total_sales": metric_by_period(sales_noun, total_label),
        "assistant_daily_gmv_usd": metric_by_period(gmv_noun, day_label),
        "assistant_weekly_gmv_usd": metric_by_period(gmv_noun, week_label),
        "assistant_monthly_gmv_usd": metric_by_period(gmv_noun, month_label),
        "assistant_total_gmv_usd": metric_by_period(gmv_noun, total_label),
        "assistant_supply_price_text": supply_match.group(1) if supply_match else "",
        "assistant_category": category_match.group(1) if category_match else "",
        "assistant_inventory": parse_metric_number(inventory_match.group(1)) if inventory_match else None,
        "assistant_rating": float(rating_match.group(1)) if rating_match else None,
        "assistant_review_count": parse_metric_number(rating_match.group(2)) if rating_match else None,
        "assistant_listed_time": listed_match.group(1) if listed_match else "",
        "assistant_shop_name": shop_name_match.group(1).strip() if shop_name_match else "",
        "assistant_shop_type": shop_type_match.group(1) if shop_type_match else "",
        "assistant_shop_age": shop_age_match.group(1) if shop_age_match else "",
    }
    metrics.update(enrich_assistant_quality(metrics))
    metrics.update(
        {
            "sales_signal_level": signal_level(
                metrics.get("assistant_total_sales"),
                metrics.get("assistant_weekly_sales"),
                metrics.get("assistant_monthly_sales"),
                metrics.get("assistant_daily_sales"),
            ),
            "gmv_signal_level": signal_level(
                metrics.get("assistant_total_gmv_usd"),
                metrics.get("assistant_weekly_gmv_usd"),
                metrics.get("assistant_monthly_gmv_usd"),
                metrics.get("assistant_daily_gmv_usd"),
            ),
        }
    )
    return metrics


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())
    return [word for word in words if word not in STOPWORDS and len(word) > 1]


def token_hit(token: str, title: str) -> bool:
    haystack = title.lower()
    title_tokens = set(tokenize(title))
    choices = SYNONYMS.get(token, {token})
    return any(choice in title_tokens or choice in haystack for choice in choices)


def relevance_score(search_term: str, title: str) -> float:
    tokens = tokenize(search_term)
    if not tokens:
        return 0.0
    hits = sum(1 for token in tokens if token_hit(token, title))
    score = hits / len(tokens)
    important = {"mat", "bowl", "feeding", "collapsible", "silicone", "toy", "water"}
    important_tokens = [token for token in tokens if token in important]
    if important_tokens:
        important_hits = sum(1 for token in important_tokens if token_hit(token, title))
        score = 0.65 * score + 0.35 * (important_hits / len(important_tokens))
    return round(min(score, 1.0), 3)


def choose_recommendation(summary: dict[str, Any]) -> tuple[str, int, str, str]:
    relevant = int(summary["relevant_competitor_count"])
    strong = int(summary["strong_competitor_count"])
    full_managed_relevant = int(summary.get("full_managed_relevant_competitor_count") or 0)
    full_managed_strong = int(summary.get("full_managed_strong_competitor_count") or 0)
    full_managed_ratio = float(summary.get("full_managed_relevant_ratio") or 0)
    total_sold = float(summary["relevant_total_sold_estimate"])
    max_sold = float(summary["max_sold_estimate"])
    median_price = summary.get("median_price_usd") or 0
    unit_cost = summary.get("unit_price_with_shipping_cny") or summary.get("supply_price_max_cny") or 0
    price_gap = ""
    price_score = 0
    if median_price and unit_cost:
        gross_gap = median_price * 7.1 - float(unit_cost)
        summary["rough_price_gap_cny"] = round(gross_gap, 2)
        if gross_gap >= 25:
            price_score = 15
            price_gap = "price gap is strong"
        elif gross_gap >= 12:
            price_score = 9
            price_gap = "price gap is acceptable"
        else:
            price_score = 2
            price_gap = "price gap is thin"

    demand_score = min(35, int(math.log10(total_sold + 1) * 9)) if total_sold > 0 else 0
    competition_penalty = min(35, relevant * 2 + strong * 5)
    opportunity_bonus = 25 if total_sold >= 10_000 and relevant <= 8 and strong <= 2 else 0
    score = max(0, min(100, 45 + demand_score + price_score + opportunity_bonus - competition_penalty))

    if full_managed_strong >= 2 or full_managed_relevant >= 4 or (full_managed_relevant >= 2 and full_managed_ratio >= 0.5):
        return REC_AVOID, min(score, 35), "full_managed_price_advantage_blocked", (
            f"Cut directly: many relevant competitors are fully managed, so a 1688-sourced listing has little "
            f"price advantage. Fully managed relevant links: {full_managed_relevant}/{relevant}, "
            f"fully managed strong competitors: {full_managed_strong}. {price_gap}."
        )
    if relevant >= 12 and strong >= 4:
        return REC_AVOID, min(score, 45), "red_ocean", (
            f"Demand exists, but competition is already dense: {relevant} relevant links, "
            f"{strong} strong competitors, max sold about {max_sold:g}. {price_gap}."
        )
    if total_sold >= 10_000 and relevant <= 8 and strong <= 2:
        return REC_RECOMMEND, max(score, 76), "high_demand_low_frontend_competition", (
            f"Good front-end opportunity: related demand is high, but strong same-product "
            f"competition is limited ({strong} strong among {relevant} relevant links). {price_gap}."
        )
    if total_sold >= 3_000 and relevant <= 10:
        return REC_CAUTION, max(score, 62), "demand_exists_needs_differentiation", (
            f"Demand is visible, but the listing should rely on image/package/price "
            f"differentiation. Relevant links: {relevant}, strong competitors: {strong}. {price_gap}."
        )
    if relevant <= 4 and total_sold < 800:
        return REC_WATCH, min(score, 55), "weak_demand_signal", (
            f"Competition is low, but demand signal is also weak. Use broader or alternative "
            f"keywords before deciding. Relevant links: {relevant}, total sold about {total_sold:g}."
        )
    return REC_CAUTION, score, "mixed_signal", (
        f"Mixed signal: {relevant} relevant links, {strong} strong competitors, total sold about "
        f"{total_sold:g}. More keywords or image/title embedding should be used for final call."
    )


async def click(cdp: CdpClient, x: float, y: float) -> None:
    await cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await asyncio.sleep(random.uniform(0.12, 0.25))
    await cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
    await asyncio.sleep(random.uniform(0.08, 0.18))
    await cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})


async def press_key(
    cdp: CdpClient,
    key: str,
    code: str,
    windows_virtual_key_code: int,
    modifiers: int = 0,
) -> None:
    payload = {
        "key": key,
        "code": code,
        "windowsVirtualKeyCode": windows_virtual_key_code,
        "nativeVirtualKeyCode": windows_virtual_key_code,
        "modifiers": modifiers,
    }
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", **payload})
    await asyncio.sleep(random.uniform(0.03, 0.08))
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", **payload})


async def clear_focused_input(cdp: CdpClient) -> None:
    ctrl_payload = {
        "key": "Control",
        "code": "ControlLeft",
        "windowsVirtualKeyCode": 17,
        "nativeVirtualKeyCode": 17,
        "modifiers": 2,
    }
    a_payload = {
        "key": "a",
        "code": "KeyA",
        "windowsVirtualKeyCode": 65,
        "nativeVirtualKeyCode": 65,
        "modifiers": 2,
    }
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", **ctrl_payload})
    await asyncio.sleep(random.uniform(0.03, 0.08))
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", **a_payload})
    await asyncio.sleep(random.uniform(0.03, 0.08))
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", **a_payload})
    await cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", **ctrl_payload})
    await asyncio.sleep(random.uniform(0.08, 0.16))
    await press_key(cdp, "Backspace", "Backspace", 8)


async def type_text_stream_cdp(cdp: CdpClient, text: str) -> None:
    for char in text:
        await cdp.send("Input.insertText", {"text": char})
        await asyncio.sleep(random.uniform(0.045, 0.16))


async def wheel(cdp: CdpClient, delta_y: float) -> None:
    await cdp.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": 900, "y": 650, "deltaY": delta_y, "deltaX": 0})


async def dismiss_overlays(cdp: CdpClient) -> dict[str, int]:
    """
    Three-layer popup dismissal:
      1. Click OK/Close/× text buttons (polite)
      2. Restore body scroll (modals often set overflow:hidden)
      3. Force-hide fixed high-z-index elements if nothing else worked

    Also sends an Escape keypress via CDP for dialogs that respond to it.
    Safe to call at any point; silently ignores errors.
    """
    try:
        # Escape key first — many Temu dialogs close on Escape
        await press_key(cdp, "Escape", "Escape", 27)
        await asyncio.sleep(0.3)
        result = await cdp.send(
            "Runtime.evaluate",
            {"expression": DISMISS_OVERLAYS_JS, "returnByValue": True},
        )
        val = result.get("result", {}).get("value")
        if val:
            return json.loads(val)
    except Exception:
        pass
    return {"clicked": 0, "hidden": 0}


async def visual_search_term(cdp: CdpClient, visual: NativeVisualInput, term: str) -> None:
    await wait_if_rpa_paused(f"before_search:{term}")
    await cdp.send("Page.bringToFront")
    await visual.refresh_viewport_origin(cdp)
    state = await eval_json(cdp, PAGE_STATE_JS)
    if not state or "temu.com" not in str(state.get("url", "")):
        raise RuntimeError(f"Refusing to type into a non-Temu page: {(state or {}).get('url', '')}")

    # Dismiss any popup/overlay before trying to interact with the search bar
    await dismiss_overlays(cdp)
    await asyncio.sleep(0.4)

    ui = await eval_json(cdp, FIND_SEARCH_UI_JS)
    if not ui:
        await cdp.send("Page.navigate", {"url": "https://www.temu.com/"})
        await asyncio.sleep(random.uniform(4.0, 6.0))
        await visual.refresh_viewport_origin(cdp)
        await dismiss_overlays(cdp)
        await asyncio.sleep(0.4)
        ui = await eval_json(cdp, FIND_SEARCH_UI_JS)
    if not ui:
        raise RuntimeError("Could not locate the visible Temu search input.")

    await wait_if_rpa_paused(f"before_type:{term}")
    input_rect = ui["input"]
    input_x = input_rect["x"] + min(input_rect["width"] * 0.5, input_rect["width"] - 30)
    input_y = input_rect["y"] + input_rect["height"] / 2
    # Physical mouse click on the search bar so isTrusted=true
    sx, sy = visual.viewport_to_screen(input_x, input_y)
    visual.click_screen(sx, sy)
    await clear_focused_input(cdp)
    await asyncio.sleep(random.uniform(0.15, 0.35))
    visual.type_text_stream(term)
    await asyncio.sleep(random.uniform(0.25, 0.6))

    await wait_if_rpa_paused(f"before_submit:{term}")
    button_rect = ui.get("button")
    if button_rect:
        bx = button_rect["x"] + button_rect["width"] / 2
        by = button_rect["y"] + button_rect["height"] / 2
        sbx, sby = visual.viewport_to_screen(bx, by)
        visual.click_screen(sbx, sby)
    else:
        await press_key(cdp, "Enter", "Enter", 13)
    await asyncio.sleep(random.uniform(4.0, 6.5))


async def visual_drag_top_card_image(cdp: CdpClient, visual: NativeVisualInput) -> bool:
    await wait_if_rpa_paused("before_optional_image_drag")
    await visual.refresh_viewport_origin(cdp)
    image_rect = await eval_json(cdp, FIND_TOP_CARD_IMAGE_JS)
    if not image_rect:
        return False
    y = image_rect["y"] + image_rect["height"] * random.uniform(0.42, 0.58)
    start_x = image_rect["x"] + image_rect["width"] * random.uniform(0.72, 0.82)
    end_x = image_rect["x"] + image_rect["width"] * random.uniform(0.28, 0.38)
    start = visual.viewport_to_screen(start_x, y)
    end = visual.viewport_to_screen(end_x, y + random.uniform(-4, 4))
    visual.drag_screen(start, end)
    return True


async def find_see_more(cdp: CdpClient, max_scrolls: int, visual: NativeVisualInput | None = None) -> ButtonMatch | None:
    for attempt in range(max_scrolls + 1):
        await wait_if_rpa_paused(f"before_find_see_more:{attempt + 1}")
        # Dismiss any popup that may have appeared during/after scroll
        await dismiss_overlays(cdp)
        data = await eval_json(cdp, FIND_SEE_MORE_JS)
        if data:
            if data["y"] < 0 or data["y"] + data["height"] > 860:
                await cdp.send("Runtime.evaluate", {"expression": SCROLL_SEE_MORE_INTO_VIEW_JS, "returnByValue": True})
                await asyncio.sleep(random.uniform(0.6, 1.0))
                data = await eval_json(cdp, FIND_SEE_MORE_JS)
            if data:
                return ButtonMatch(strategy=f"dom_scroll_{attempt}", **data)
        if visual:
            await wait_if_rpa_paused(f"before_visual_scroll:{attempt + 1}")
            await visual.refresh_viewport_origin(cdp)
            cx, cy = visual.viewport_to_screen(900, 650)
            visual.move_to(cx, cy, random.uniform(0.25, 0.45))
            visual.wheel_down(random.randint(3, 6))
        else:
            await wheel(cdp, random.uniform(520, 780))
        await asyncio.sleep(random.uniform(0.7, 1.2))
    return None


async def save_repair_payload(cdp: CdpClient, reason: str, context: dict[str, Any]) -> None:
    payload = await eval_json(cdp, HTML_FOR_REPAIR_JS)
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    record = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "reason": reason,
        "context": context,
        "page": payload,
    }
    with REPAIR_QUEUE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def update_selector_registry(buttons: list[dict[str, Any]]) -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    registry: dict[str, Any]
    if SELECTOR_REGISTRY.exists():
        registry = json.loads(SELECTOR_REGISTRY.read_text(encoding="utf-8"))
    else:
        registry = {"temu_search_page": {"see_more_button": []}}
    bucket = registry.setdefault("temu_search_page", {}).setdefault("see_more_button", [])
    seen = {json.dumps({k: item.get(k, "") for k in ("role", "aria_label", "text", "selector_hint")}, sort_keys=True) for item in bucket}
    for button in buttons:
        key_payload = {k: button.get(k, "") for k in ("role", "aria_label", "text", "selector_hint")}
        key = json.dumps(key_payload, sort_keys=True)
        if key in seen:
            continue
        bucket.append(
            {
                "name": f"observed_see_more_{len(bucket) + 1}",
                "type": "semantic_dom",
                "role": button.get("role", ""),
                "aria_label": button.get("aria_label", ""),
                "text": button.get("text", ""),
                "selector_hint": button.get("selector_hint", ""),
                "priority": 100 - min(len(bucket), 50),
                "last_success_at": datetime.now().isoformat(timespec="seconds"),
                "outer_html_sample": button.get("outer_html", "")[:600],
            }
        )
        seen.add(key)
    SELECTOR_REGISTRY.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")


async def search_and_collect(
    cdp: CdpClient,
    term: str,
    clicks: int,
    html_scrolls: int,
    wait_min: float,
    wait_max: float,
    visual: NativeVisualInput | None = None,
    drag_card_image: bool = False,
) -> dict[str, Any]:
    await wait_if_rpa_paused(f"before_collect:{term}")
    if visual:
        await visual_search_term(cdp, visual, term)
        if drag_card_image:
            await visual_drag_top_card_image(cdp, visual)
    else:
        url = f"https://www.temu.com/search_result.html?search_key={urllib.parse.quote(term)}&search_method=user"
        await cdp.send("Page.navigate", {"url": url})
        await asyncio.sleep(random.uniform(4.0, 6.5))
        await dismiss_overlays(cdp)
    state = await eval_json(cdp, PAGE_STATE_JS)
    if state and state.get("is_verification"):
        return {"term": term, "blocked_by_security": True, "state": state, "clicks": [], "page": None, "buttons": []}

    observed_buttons: list[dict[str, Any]] = []
    click_log: list[dict[str, Any]] = []
    last_page = await eval_json(cdp, COLLECT_CARDS_JS)
    for index in range(clicks):
        await wait_if_rpa_paused(f"before_see_more_click:{term}:{index + 1}")
        button = await find_see_more(cdp, html_scrolls, visual=visual)
        if not button:
            await save_repair_payload(cdp, "see_more_button_not_found", {"term": term, "attempt": index + 1})
            click_log.append({"attempt": index + 1, "clicked": False, "reason": "see_more_not_found"})
            break
        observed_buttons.append(asdict(button))
        x = button.x + button.width / 2
        y = button.y + button.height / 2
        if visual:
            await visual.refresh_viewport_origin(cdp)
            await wait_if_rpa_paused(f"before_visible_click:{term}:{index + 1}")
            # Physical mouse click on See More so isTrusted=true
            sx, sy = visual.viewport_to_screen(x, y)
            visual.click_screen(sx, sy)
        else:
            await wait_if_rpa_paused(f"before_cdp_click:{term}:{index + 1}")
            await click(cdp, x, y)
        await asyncio.sleep(random.uniform(wait_min, wait_max))
        state = await eval_json(cdp, PAGE_STATE_JS)
        if state and state.get("is_verification"):
            click_log.append({"attempt": index + 1, "clicked": True, "reason": "security_after_click"})
            assistant = await eval_json(cdp, COLLECT_ASSISTANT_PANELS_JS)
            return {
                "term": term,
                "blocked_by_security": True,
                "state": state,
                "clicks": click_log,
                "page": last_page,
                "assistant": assistant,
                "buttons": observed_buttons,
            }
        page = await eval_json(cdp, COLLECT_CARDS_JS)
        if page and page.get("card_count", 0) >= (last_page or {}).get("card_count", 0):
            last_page = page
        click_log.append({"attempt": index + 1, "clicked": True, "strategy": button.strategy, "card_count": (page or {}).get("card_count", 0)})

    assistant = await eval_json(cdp, COLLECT_ASSISTANT_PANELS_JS)
    return {
        "term": term,
        "blocked_by_security": False,
        "state": state,
        "clicks": click_log,
        "page": last_page,
        "assistant": assistant,
        "buttons": observed_buttons,
    }


def analyze_candidate(candidate: Candidate, term_results: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    details: list[dict[str, Any]] = []
    assistant_details: list[dict[str, Any]] = []
    for result in term_results:
        term = result["term"]
        page = result.get("page") or {}
        cards_for_term = page.get("cards") or []
        for raw in page.get("cards") or []:
            price, price_text = parse_price(raw.get("text", ""))
            sold, sold_text = parse_sold(raw.get("text", ""))
            rating, rating_text = parse_rating(raw.get("text", ""))
            relevance = relevance_score(term, raw.get("title", ""))
            is_relevant = relevance >= 0.55
            is_strong = is_relevant and sold >= 1000 and relevance >= 0.70
            details.append(
                {
                    "source_product_id": candidate.product_id,
                    "source_title_cn": candidate.title_cn,
                    "search_term": term,
                    "temu_rank": raw.get("rank", ""),
                    "temu_product_id": raw.get("product_id", ""),
                    "temu_title": raw.get("title", ""),
                    "temu_price_usd": price,
                    "temu_price_text": price_text,
                    "temu_sold_estimate": sold,
                    "temu_sold_text": sold_text,
                    "rating": rating,
                    "rating_text": rating_text,
                    "relevance_score_rule": relevance,
                    "is_relevant_competitor_rule": is_relevant,
                    "is_strong_competitor_rule": is_strong,
                    "image_url": raw.get("image_url", ""),
                    "product_url": raw.get("product_url", ""),
                }
            )
        assistant = result.get("assistant") or {}
        bound_panels = bind_assistant_panels_to_cards(assistant.get("panels") or [], cards_for_term)
        for idx, bound in enumerate(bound_panels, start=1):
            panel = bound["panel"]
            metrics = parse_assistant_panel(panel.get("text", ""))
            nearest_card = bound.get("card") or {}
            card_title = nearest_card.get("title", "")
            relevance = relevance_score(term, card_title) if card_title else 0.45
            strength_level = competitor_strength_level(metrics, relevance)
            confidence = round(
                min(
                    1.0,
                    0.42 * float(bound.get("binding_score") or 0)
                    + 0.34 * (float(metrics.get("assistant_data_completeness_score") or 0) / 100)
                    + 0.24 * relevance,
                ),
                3,
            )
            is_relevant = relevance >= 0.55 and confidence >= 0.35
            is_strong = is_relevant and strength_level == "strong" and confidence >= 0.45
            assistant_details.append(
                {
                    "source_product_id": candidate.product_id,
                    "source_title_cn": candidate.title_cn,
                    "search_term": term,
                    "data_source": "temu_selection_assistant",
                    "assistant_panel_rank": idx,
                    "bound_card_rank": nearest_card.get("rank", ""),
                    "binding_method": bound.get("binding_method", ""),
                    "binding_score": bound.get("binding_score", 0),
                    "binding_level": bound.get("binding_level", "unbound"),
                    "temu_title": card_title,
                    "temu_product_id": nearest_card.get("product_id", ""),
                    "image_url": nearest_card.get("image_url", ""),
                    "product_url": nearest_card.get("product_url", ""),
                    "panel_x": panel.get("rect", {}).get("x"),
                    "panel_y": panel.get("rect", {}).get("y"),
                    "relevance_score_rule": relevance,
                    "analysis_confidence": confidence,
                    "competitor_strength_level": strength_level,
                    "is_relevant_competitor_rule": is_relevant,
                    "is_strong_competitor_rule": is_strong,
                    **metrics,
                }
            )

    unique: dict[str, dict[str, Any]] = {}
    for item in details:
        key = item["temu_product_id"] or item["temu_title"]
        prev = unique.get(key)
        if not prev or item["relevance_score_rule"] > prev["relevance_score_rule"]:
            unique[key] = item
    details = list(unique.values())
    assistant_unique: dict[str, dict[str, Any]] = {}
    for item in assistant_details:
        key = item.get("temu_product_id") or item.get("assistant_raw_text", "")[:180]
        prev = assistant_unique.get(key)
        if not prev or (item.get("assistant_total_sales") or 0) > (prev.get("assistant_total_sales") or 0):
            assistant_unique[key] = item
    assistant_details = list(assistant_unique.values())
    relevant_assistant = [item for item in assistant_details if item["is_relevant_competitor_rule"]]
    strong_assistant = [item for item in assistant_details if item["is_strong_competitor_rule"]]
    full_managed_relevant = [item for item in relevant_assistant if is_full_managed_shop(item.get("assistant_shop_type"))]
    full_managed_strong = [item for item in strong_assistant if is_full_managed_shop(item.get("assistant_shop_type"))]
    sold_values = [float(item.get("assistant_total_sales") or 0) for item in relevant_assistant]
    gmv_values = [float(item.get("assistant_total_gmv_usd") or 0) for item in relevant_assistant]
    weekly_sales = [float(item.get("assistant_weekly_sales") or 0) for item in relevant_assistant]
    full_managed_sold_values = [float(item.get("assistant_total_sales") or 0) for item in full_managed_relevant]
    full_managed_gmv_values = [float(item.get("assistant_total_gmv_usd") or 0) for item in full_managed_relevant]
    completeness_values = [float(item.get("assistant_data_completeness_score") or 0) for item in assistant_details]
    confidence_values = [float(item.get("analysis_confidence") or 0) for item in assistant_details]
    binding_values = [float(item.get("binding_score") or 0) for item in assistant_details]
    low_completeness_count = sum(1 for item in assistant_details if float(item.get("assistant_data_completeness_score") or 0) < 45)
    unbound_count = sum(1 for item in assistant_details if item.get("binding_level") in {"low", "unbound"})
    missing_counter: dict[str, int] = {}
    for item in assistant_details:
        for field in str(item.get("missing_fields") or "").split(","):
            label = field.strip()
            if label:
                missing_counter[label] = missing_counter.get(label, 0) + 1
    missing_summary = " | ".join(f"{label}:{count}" for label, count in sorted(missing_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:8])
    prices = [float(item["temu_price_usd"]) for item in details if item.get("is_relevant_competitor_rule") and item.get("temu_price_usd")]
    top = sorted(relevant_assistant, key=lambda item: float(item.get("assistant_total_sales") or 0), reverse=True)[:5]
    full_managed_top = sorted(full_managed_relevant, key=lambda item: float(item.get("assistant_total_sales") or 0), reverse=True)[:5]

    summary = {
        "source_product_id": candidate.product_id,
        "source_title_cn": candidate.title_cn,
        "source_main_image_url": candidate.main_image_url,
        "source_product_url": candidate.product_url_1688,
        "supply_price_min_cny": candidate.supply_price_min_cny,
        "supply_price_max_cny": candidate.supply_price_max_cny,
        "unit_price_with_shipping_cny": candidate.unit_price_with_shipping_cny,
        "search_terms": " | ".join(candidate.search_terms),
        "terms_searched": len(term_results),
        "temu_cards_captured": len(details),
        "assistant_panels_captured": len(assistant_details),
        "avg_assistant_data_completeness_score": round(float(pd.Series(completeness_values).mean()), 2) if completeness_values else 0,
        "low_completeness_panel_count": low_completeness_count,
        "unbound_or_low_binding_panel_count": unbound_count,
        "avg_panel_binding_score": round(float(pd.Series(binding_values).mean()), 3) if binding_values else 0,
        "avg_analysis_confidence": round(float(pd.Series(confidence_values).mean()), 3) if confidence_values else 0,
        "assistant_missing_field_summary": missing_summary,
        "relevant_competitor_count": len(relevant_assistant),
        "strong_competitor_count": len(strong_assistant),
        "full_managed_relevant_competitor_count": len(full_managed_relevant),
        "full_managed_strong_competitor_count": len(full_managed_strong),
        "full_managed_relevant_ratio": round(len(full_managed_relevant) / len(relevant_assistant), 3) if relevant_assistant else 0,
        "full_managed_total_sold_estimate": round(sum(full_managed_sold_values), 2),
        "full_managed_total_gmv_usd_estimate": round(sum(full_managed_gmv_values), 2),
        "relevant_total_sold_estimate": round(sum(sold_values), 2),
        "relevant_weekly_sales_estimate": round(sum(weekly_sales), 2),
        "relevant_total_gmv_usd_estimate": round(sum(gmv_values), 2),
        "max_sold_estimate": max(sold_values) if sold_values else 0,
        "median_price_usd": round(float(pd.Series(prices).median()), 2) if prices else None,
        "top_competitor_examples": " | ".join(
            f"{(item.get('temu_title') or item.get('assistant_category') or 'assistant panel')[:90]} "
            f"(assistant total sales: {item.get('assistant_total_sales') or 0:g}, total GMV: ${item.get('assistant_total_gmv_usd') or 0:g})"
            for item in top
        ),
        "full_managed_competitor_examples": " | ".join(
            f"{(item.get('temu_title') or item.get('assistant_category') or 'assistant panel')[:90]} "
            f"(shop type: {item.get('assistant_shop_type') or '-'}, assistant total sales: {item.get('assistant_total_sales') or 0:g}, total GMV: ${item.get('assistant_total_gmv_usd') or 0:g})"
            for item in full_managed_top
        ),
        "blocked_by_security": any(result.get("blocked_by_security") for result in term_results),
        "analysis_method": "Temu search-result page only; sales/GMV signals come from Temu selection assistant panels. No product detail pages opened.",
        "reviewed_at": datetime.now().isoformat(timespec="seconds"),
    }
    recommendation, potential_score, level, reason = choose_recommendation(summary)
    summary.update(
        {
            "recommendation": recommendation,
            "potential_score": potential_score,
            "competition_level": level,
            "reason": reason,
            "risk_notes": "Rule-based text matching only. Final same-product judgment should add image/title embeddings later.",
        }
    )
    return summary, details + assistant_details


async def run(args: argparse.Namespace) -> dict[str, Any]:
    global HUMAN_MOUSE_MONITOR
    candidates = load_candidates(Path(args.candidates), args.limit)
    if not candidates:
        raise RuntimeError(f"No candidates found in {args.candidates}")
    target = find_or_create_temu_target(args.cdp_url)
    summaries: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    run_log: list[dict[str, Any]] = []
    observed_buttons: list[dict[str, Any]] = []
    visual = NativeVisualInput() if args.visual_human else None
    HUMAN_MOUSE_MONITOR = HumanMouseInterventionMonitor() if args.visual_human else None

    async with CdpClient(target["webSocketDebuggerUrl"]) as cdp:
        await cdp.send("Page.enable")
        await cdp.send("Runtime.enable")
        await cdp.send("Page.bringToFront")
        await cdp.send(
            "Emulation.setDeviceMetricsOverride",
            {"width": args.width, "height": args.height, "deviceScaleFactor": 1, "mobile": False},
        )
        for index, candidate in enumerate(candidates, start=1):
            term_results = []
            for term in candidate.search_terms[: args.terms_per_product]:
                result = await search_and_collect(
                    cdp,
                    term,
                    args.clicks,
                    args.html_scrolls,
                    args.wait_min,
                    args.wait_max,
                    visual=visual,
                    drag_card_image=args.drag_card_image,
                )
                term_results.append(result)
                observed_buttons.extend(result.get("buttons") or [])
                run_log.append(
                    {
                        "source_product_id": candidate.product_id,
                        "product_index": index,
                        "search_term": term,
                        "blocked_by_security": result.get("blocked_by_security", False),
                        "cards": ((result.get("page") or {}).get("card_count", 0)),
                        "clicks": json.dumps(result.get("clicks") or [], ensure_ascii=False),
                    }
                )
                if result.get("blocked_by_security"):
                    summary, candidate_details = analyze_candidate(candidate, term_results)
                    summaries.append(summary)
                    details.extend(candidate_details)
                    update_selector_registry(observed_buttons)
                    return {
                        "blocked_by_security": True,
                        "summaries": summaries,
                        "details": details,
                        "run_log": run_log,
                        "selector_samples": observed_buttons,
                    }
            summary, candidate_details = analyze_candidate(candidate, term_results)
            summaries.append(summary)
            details.extend(candidate_details)

    update_selector_registry(observed_buttons)
    return {
        "blocked_by_security": False,
        "summaries": summaries,
        "details": details,
        "run_log": run_log,
        "selector_samples": observed_buttons,
    }


def write_outputs(result: dict[str, Any], output_prefix: str | None) -> tuple[Path, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = output_prefix or f"temu_competitor_validation_{stamp}"
    xlsx_path = OUTPUT_DIR / f"{base}.xlsx"
    json_path = OUTPUT_DIR / f"{base}.json"
    latest_xlsx = OUTPUT_DIR / "temu_competitor_validation_latest.xlsx"
    latest_json = OUTPUT_DIR / "temu_competitor_validation_latest.json"

    summary_df = pd.DataFrame(result["summaries"])
    detail_df = pd.DataFrame(result["details"])
    log_df = pd.DataFrame(result["run_log"])
    selector_df = pd.DataFrame(result["selector_samples"])

    for path in (xlsx_path, latest_xlsx):
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="candidate_summary", index=False)
            detail_df.to_excel(writer, sheet_name="temu_card_details", index=False)
            log_df.to_excel(writer, sheet_name="run_log", index=False)
            selector_df.to_excel(writer, sheet_name="selector_samples", index=False)

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "blocked_by_security": result["blocked_by_security"],
        "summary_count": len(result["summaries"]),
        "detail_count": len(result["details"]),
        "summaries": result["summaries"],
        "run_log": result["run_log"],
    }
    json_text = json.dumps(payload, ensure_ascii=False, indent=2)
    json_path.write_text(json_text, encoding="utf-8")
    latest_json.write_text(json_text, encoding="utf-8")
    return xlsx_path, latest_xlsx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Temu front-end competitor analysis using visible Chrome/CDP.")
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES))
    parser.add_argument("--cdp-url", default=CDP_DEFAULT)
    parser.add_argument("--limit", type=int, default=4)
    parser.add_argument("--terms-per-product", type=int, default=1)
    parser.add_argument("--clicks", type=int, default=2)
    parser.add_argument("--html-scrolls", type=int, default=8)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--wait-min", type=float, default=2.5)
    parser.add_argument("--wait-max", type=float, default=4.5)
    parser.add_argument("--output-prefix", default="")
    parser.add_argument("--visual-human", action="store_true", help="Use foreground Chrome, streaming typing, visible mouse movement, wheel scrolling, and visible button clicks.")
    parser.add_argument("--drag-card-image", action="store_true", help="Optional visual drag on the first product image. Keep disabled for Temu risk-sensitive runs.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = asyncio.run(run(args))
    output, latest = write_outputs(result, args.output_prefix or None)
    print(
        json.dumps(
            {
                "output": str(output),
                "latest": str(latest),
                "summary_count": len(result["summaries"]),
                "detail_count": len(result["details"]),
                "blocked_by_security": result["blocked_by_security"],
                "selector_registry": str(SELECTOR_REGISTRY),
                "repair_queue": str(REPAIR_QUEUE),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
