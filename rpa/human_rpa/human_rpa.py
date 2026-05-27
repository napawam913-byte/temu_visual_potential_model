from __future__ import annotations

import asyncio
import json
import random
from pathlib import Path
from typing import Any

from playwright.async_api import BrowserContext, Page, async_playwright

from .config import HumanRPAConfig
from .exceptions import ActionFailed, HumanVerificationRequired
from .logger import JsonlLogger
from .mouse import MouseController, MouseMotionConfig
from .status import StatusReporter


VERIFICATION_MARKERS = (
    "captcha",
    "verify you are human",
    "security check",
    "unusual traffic",
    "robot",
)


class HumanRPA:
    def __init__(self, config: HumanRPAConfig) -> None:
        self.config = config
        self.logger = JsonlLogger(config.log_path)
        self.status = StatusReporter(config.status_path)
        self.playwright = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.mouse: MouseController | None = None
        self.extracted: dict[str, Any] = {}

    async def __aenter__(self) -> "HumanRPA":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def start(self) -> None:
        self.status.update("starting", job_id=self.config.job_id)
        self.logger.event("start", job_id=self.config.job_id)

        self.playwright = await async_playwright().start()
        browser = self.config.browser
        user_data_dir = Path(browser.user_data_dir)
        user_data_dir.mkdir(parents=True, exist_ok=True)

        launch_options: dict[str, Any] = {
            "headless": browser.headless,
            "viewport": {"width": browser.viewport_width, "height": browser.viewport_height},
            "locale": browser.locale,
            "timezone_id": browser.timezone_id,
            "slow_mo": browser.slow_mo_ms,
            "args": ["--start-maximized"] if not browser.headless else [],
        }
        if browser.executable_path:
            launch_options["executable_path"] = browser.executable_path
        if browser.user_agent:
            launch_options["user_agent"] = browser.user_agent
        elif browser.channel and not browser.executable_path:
            launch_options["channel"] = browser.channel

        self.context = await self.playwright.chromium.launch_persistent_context(
            str(user_data_dir),
            **launch_options,
        )
        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        self.mouse = MouseController(
            self.page,
            MouseMotionConfig(
                step_delay_min_ms=self.config.human.mouse_step_delay_min_ms,
                step_delay_max_ms=self.config.human.mouse_step_delay_max_ms,
                noise_px=self.config.human.mouse_noise_px,
                overshoot_chance=self.config.human.overshoot_chance,
            ),
        )
        self.status.update("running", job_id=self.config.job_id)

    async def close(self) -> None:
        self.write_output()
        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()
        self.status.update("closed", job_id=self.config.job_id, output_path=self.config.output_path)
        self.logger.event("closed", output_path=self.config.output_path)

    async def run(self) -> dict[str, Any]:
        if not self.page:
            raise ActionFailed("Browser page is not initialized")
        try:
            for idx, action in enumerate(self.config.task.actions):
                self.status.update("running", job_id=self.config.job_id, action_index=idx, action=action.get("type"))
                await self.run_action_with_retry(action)
                await self.check_human_verification()
            self.status.update("completed", job_id=self.config.job_id, output_path=self.config.output_path)
            return self.extracted
        except HumanVerificationRequired as exc:
            self.status.update("human_verification_required", job_id=self.config.job_id, message=str(exc))
            self.logger.event("human_verification_required", message=str(exc))
            raise
        except Exception as exc:
            self.status.update("failed", job_id=self.config.job_id, error=repr(exc))
            self.logger.event("failed", error=repr(exc))
            raise
        finally:
            self.write_output()

    async def run_action_with_retry(self, action: dict[str, Any]) -> None:
        retries = int(action.get("retries", self.config.task.max_retries))
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                self.logger.event("action_start", action=action, attempt=attempt)
                await self.run_action(action)
                self.logger.event("action_ok", action=action, attempt=attempt)
                return
            except HumanVerificationRequired:
                raise
            except Exception as exc:
                last_error = exc
                self.logger.event("action_retry", action=action, attempt=attempt, error=repr(exc))
                await self.idle(0.8, 1.8)
        raise ActionFailed(f"Action failed after retries: {action}") from last_error

    async def run_action(self, action: dict[str, Any]) -> None:
        action_type = action.get("type")
        if action_type == "goto":
            await self.goto(str(action.get("url") or self.config.task.target_url))
        elif action_type == "idle":
            await self.idle(float(action.get("min_sec", 0.3)), float(action.get("max_sec", 2.5)))
        elif action_type == "click":
            await self.click_selector(str(action["selector"]))
        elif action_type == "type":
            await self.type_selector(str(action["selector"]), str(action.get("text", "")))
        elif action_type == "scroll":
            await self.scroll(float(action.get("delta_y", 500)))
        elif action_type == "extract_text":
            await self.extract_text(str(action["name"]), str(action["selector"]))
        elif action_type == "extract_attr":
            await self.extract_attr(str(action["name"]), str(action["selector"]), str(action["attr"]))
        elif action_type == "screenshot":
            await self.screenshot(str(action["path"]))
        else:
            raise ActionFailed(f"Unknown action type: {action_type}")

    async def goto(self, url: str) -> None:
        assert self.page is not None
        self.logger.event("goto", url=url)
        await self.page.goto(url, wait_until="domcontentloaded")
        await self.idle()

    async def idle(self, min_sec: float | None = None, max_sec: float | None = None) -> None:
        human = self.config.human
        low = human.idle_min_sec if min_sec is None else min_sec
        high = human.idle_max_sec if max_sec is None else max_sec
        await asyncio.sleep(random.uniform(low, max(high, low)))

    async def element_center(self, selector: str) -> tuple[float, float]:
        assert self.page is not None
        locator = self.page.locator(selector).first
        await locator.wait_for(state="visible", timeout=12000)
        box = await locator.bounding_box()
        if not box:
            raise ActionFailed(f"Element has no visible box: {selector}")
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    async def click_selector(self, selector: str) -> None:
        assert self.mouse is not None
        x, y = await self.element_center(selector)
        await self.idle(0.1, 0.7)
        await self.mouse.click(x, y)
        await self.idle()

    async def type_selector(self, selector: str, text: str) -> None:
        assert self.page is not None
        await self.click_selector(selector)
        for char in text:
            await self.page.keyboard.type(char)
            delay_ms = random.randint(self.config.human.typing_delay_min_ms, self.config.human.typing_delay_max_ms)
            await asyncio.sleep(delay_ms / 1000)
        await self.idle(0.2, 0.9)

    async def scroll(self, delta_y: float) -> None:
        assert self.page is not None
        assert self.mouse is not None
        viewport = self.page.viewport_size or {"width": self.config.browser.viewport_width, "height": self.config.browser.viewport_height}
        x = random.uniform(viewport["width"] * 0.45, viewport["width"] * 0.75)
        y = random.uniform(viewport["height"] * 0.45, viewport["height"] * 0.75)
        await self.mouse.wheel(delta_y, x=x, y=y)
        await self.idle()

    async def extract_text(self, name: str, selector: str) -> None:
        assert self.page is not None
        locator = self.page.locator(selector).first
        await locator.wait_for(state="attached", timeout=10000)
        self.extracted[name] = (await locator.inner_text()).strip()
        self.logger.event("extract_text", name=name, selector=selector)

    async def extract_attr(self, name: str, selector: str, attr: str) -> None:
        assert self.page is not None
        locator = self.page.locator(selector).first
        await locator.wait_for(state="attached", timeout=10000)
        self.extracted[name] = await locator.get_attribute(attr)
        self.logger.event("extract_attr", name=name, selector=selector, attr=attr)

    async def screenshot(self, path: str) -> None:
        assert self.page is not None
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        await self.page.screenshot(path=str(out), full_page=True)
        self.logger.event("screenshot", path=str(out))

    async def check_human_verification(self) -> None:
        assert self.page is not None
        title = (await self.page.title()).lower()
        body_text = (await self.page.locator("body").inner_text(timeout=2000)).lower()[:5000]
        if any(marker in title or marker in body_text for marker in VERIFICATION_MARKERS):
            raise HumanVerificationRequired("Human verification or security page detected. Manual action is required.")

    def write_output(self) -> None:
        output = Path(self.config.output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "job_id": self.config.job_id,
            "data": self.extracted,
        }
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
