"""
HumanRPA — high-stealth Playwright automation with human-like behaviour.

Architecture overview
─────────────────────
  RpaConfig         dataclass — all tuneable knobs in one place
  HumanRPA          main class — lifecycle, navigation, actions, extraction

Every interactive action (click / type / hover / scroll) routes through
the WindMouse engine so mouse paths are always organic.  The class also
manages a persistent browser context, stealth JS injection, and a simple
retry wrapper for flaky tasks.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from .actions import (
    human_click,
    human_hover,
    human_move,
    human_scroll,
    human_type,
    random_idle_move,
)
from .stealth import build_stealth_js
from .wind_mouse import WindMouseConfig

logger = logging.getLogger(__name__)

# ── Fingerprint pools ─────────────────────────────────────────────────────────

_USER_AGENTS: list[str] = [
    # Chrome Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    # Chrome macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Firefox
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    # Edge
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
]

_SCREEN_RESOLUTIONS: list[tuple[int, int]] = [
    (1920, 1080),
    (1440, 900),
    (1536, 864),
    (1366, 768),
    (2560, 1440),
    (1280, 800),
]

_TIMEZONES: list[str] = [
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
    "America/Denver",
    "Europe/London",
    "Europe/Berlin",
    "Asia/Shanghai",
    "Asia/Tokyo",
]


# ── Configuration ─────────────────────────────────────────────────────────────


@dataclass
class RpaConfig:
    """All tuneable parameters for a HumanRPA session."""

    # ── Target ──────────────────────────────────────────────────────────────
    url: str = ""
    proxy: dict[str, str] | None = None  # e.g. {"server": "http://host:port"}

    # ── Browser / profile ────────────────────────────────────────────────────
    profile_dir: str = ""
    """Persistent Chromium profile directory.  Empty → fresh ephemeral context."""

    headless: bool = False
    slow_mo: int = 0                  # extra ms between Playwright ops (debug)
    user_agent: str = ""              # empty → random from pool
    viewport_width: int = 0           # 0 → random from pool
    viewport_height: int = 0

    # ── Timeouts ─────────────────────────────────────────────────────────────
    page_load_timeout_ms: int = 30_000
    action_timeout_ms: int = 10_000

    # ── Post-load human behaviour ────────────────────────────────────────────
    think_time_min_s: float = 1.2
    think_time_max_s: float = 3.8
    random_scroll_on_load: bool = True
    idle_move_prob: float = 0.30      # probability of idle drift after load

    # ── Retry ────────────────────────────────────────────────────────────────
    max_retries: int = 3
    retry_delay_s: float = 2.0

    # ── Mouse physics ─────────────────────────────────────────────────────────
    wind_mouse_cfg: WindMouseConfig = field(default_factory=WindMouseConfig)

    # ── Extra Chromium flags ──────────────────────────────────────────────────
    extra_args: list[str] = field(default_factory=list)


# ── Main class ────────────────────────────────────────────────────────────────


class HumanRPA:
    """
    High-stealth Playwright automation with human-like mouse behaviour.

    Typical usage (async context manager)::

        async with HumanRPA(config) as rpa:
            await rpa.navigate("https://example.com")
            await rpa.click("#search-input")
            await rpa.type("#search-input", "keyword")
            data = await rpa.get_text(".result-title")

    Or manual lifecycle::

        rpa = await HumanRPA(config).start()
        ...
        await rpa.stop()
    """

    def __init__(self, config: RpaConfig | None = None) -> None:
        self.cfg = config or RpaConfig()
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._mouse_pos: tuple[float, float] = (640.0, 400.0)
        self._viewport: dict[str, int] = {"width": 1280, "height": 800}
        self._configure_logging()

    # ── Logging ───────────────────────────────────────────────────────────────

    def _configure_logging(self) -> None:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s  [%(levelname)-8s]  %(name)s — %(message)s",
        )

    # ── Fingerprint helpers ───────────────────────────────────────────────────

    def _pick_user_agent(self) -> str:
        return self.cfg.user_agent or random.choice(_USER_AGENTS)

    def _pick_viewport(self) -> dict[str, int]:
        if self.cfg.viewport_width and self.cfg.viewport_height:
            return {"width": self.cfg.viewport_width, "height": self.cfg.viewport_height}
        w, h = random.choice(_SCREEN_RESOLUTIONS)
        return {
            "width":  w + random.randint(-48, 48),
            "height": h + random.randint(-32, 32),
        }

    def _build_launch_args(self) -> list[str]:
        return [
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--no-first-run",
            "--no-service-autorun",
            "--disable-dev-shm-usage",
            "--disable-gpu-sandbox",
            "--no-sandbox",
            "--disable-features=IsolateOrigins,site-per-process",
            *self.cfg.extra_args,
        ]

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    async def start(self) -> "HumanRPA":
        """Launch Chromium, create context, inject stealth, open first page."""
        self._playwright = await async_playwright().start()

        ua       = self._pick_user_agent()
        viewport = self._pick_viewport()
        timezone = random.choice(_TIMEZONES)
        self._viewport = viewport

        launch_kwargs: dict[str, Any] = {
            "headless": self.cfg.headless,
            "slow_mo":  self.cfg.slow_mo,
            "args":     self._build_launch_args(),
        }

        context_kwargs: dict[str, Any] = {
            "user_agent":          ua,
            "viewport":            viewport,
            "locale":              "en-US",
            "timezone_id":         timezone,
            "has_touch":           False,
            "is_mobile":           False,
            "java_script_enabled": True,
            "ignore_https_errors": True,
            "accept_downloads":    True,
            "extra_http_headers": {
                "Accept-Language": "en-US,en;q=0.9",
            },
        }

        if self.cfg.proxy:
            context_kwargs["proxy"] = self.cfg.proxy

        if self.cfg.profile_dir:
            profile = Path(self.cfg.profile_dir)
            profile.mkdir(parents=True, exist_ok=True)
            self._context = await self._playwright.chromium.launch_persistent_context(
                str(profile),
                **launch_kwargs,
                **context_kwargs,
            )
            self._browser = None
            logger.info("Persistent profile: %s", profile)
        else:
            self._browser  = await self._playwright.chromium.launch(**launch_kwargs)
            self._context  = await self._browser.new_context(**context_kwargs)

        # Inject stealth before any page navigation
        stealth_js = build_stealth_js(viewport["width"], viewport["height"])
        await self._context.add_init_script(stealth_js)

        self._page = await self._context.new_page()
        self._page.set_default_timeout(self.cfg.action_timeout_ms)
        self._page.set_default_navigation_timeout(self.cfg.page_load_timeout_ms)

        # Start mouse from a plausible position (not 0,0)
        self._mouse_pos = (
            float(random.randint(200, viewport["width"]  - 200)),
            float(random.randint(200, viewport["height"] - 200)),
        )

        logger.info(
            "Browser ready  UA=…%s  VP=%dx%d  TZ=%s",
            ua[-40:], viewport["width"], viewport["height"], timezone,
        )
        return self

    async def stop(self) -> None:
        """Graceful shutdown — closes context and browser."""
        for obj in (self._context, self._browser, self._playwright):
            if obj is None:
                continue
            try:
                await obj.close()  # type: ignore[union-attr]
            except Exception as exc:
                logger.debug("Shutdown error (ignored): %s", exc)
        logger.info("Browser stopped.")

    async def __aenter__(self) -> "HumanRPA":
        return await self.start()

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    # ── Page property ─────────────────────────────────────────────────────────

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("Call start() (or use 'async with') before accessing page.")
        return self._page

    # ── Navigation ────────────────────────────────────────────────────────────

    async def navigate(self, url: str | None = None) -> None:
        """
        Go to ``url`` (or ``config.url``) with retry and post-load human behaviour.
        """
        target = url or self.cfg.url
        if not target:
            raise ValueError("No URL provided.")

        logger.info("→ %s", target)

        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                await self.page.goto(target, wait_until="domcontentloaded")
                logger.info("Page loaded (attempt %d)", attempt)
                break
            except Exception as exc:
                logger.warning("Navigation attempt %d/%d failed: %s", attempt, self.cfg.max_retries, exc)
                if attempt == self.cfg.max_retries:
                    raise
                await asyncio.sleep(self.cfg.retry_delay_s * attempt)

        await self._post_load_human_behaviour()

    async def _post_load_human_behaviour(self) -> None:
        """Mimic the few seconds of reading/scanning after a page loads."""

        # 1. Think time (reading the page)
        think = random.uniform(self.cfg.think_time_min_s, self.cfg.think_time_max_s)
        await asyncio.sleep(think)

        # 2. Optional exploratory scroll
        if self.cfg.random_scroll_on_load:
            n_scrolls = random.randint(1, 3)
            for _ in range(n_scrolls):
                await human_scroll(
                    self.page,
                    direction="down",
                    amount=random.randint(120, 380),
                )
                await asyncio.sleep(random.uniform(0.25, 1.1))

            # Sometimes partially scroll back up (re-reading)
            if random.random() < 0.38:
                await human_scroll(
                    self.page,
                    direction="up",
                    amount=random.randint(60, 180),
                )
                await asyncio.sleep(random.uniform(0.15, 0.55))

        # 3. Idle mouse drift
        if random.random() < self.cfg.idle_move_prob:
            self._mouse_pos = await random_idle_move(
                self.page,
                current_pos=self._mouse_pos,
            )

    # ── Actions ───────────────────────────────────────────────────────────────

    async def move(self, x: int, y: int) -> None:
        """Move mouse to absolute viewport coordinates."""
        self._mouse_pos = await human_move(
            self.page, x, y,
            cfg=self.cfg.wind_mouse_cfg,
            current_pos=self._mouse_pos,
        )

    async def click(
        self,
        selector: str,
        *,
        button: str = "left",
        double: bool = False,
    ) -> None:
        """Click an element via natural mouse movement."""
        logger.debug("click(%s)", selector)
        self._mouse_pos = await human_click(
            self.page, selector,
            button=button,          # type: ignore[arg-type]
            double=double,
            current_pos=self._mouse_pos,
            cfg=self.cfg.wind_mouse_cfg,
        )

    async def type(
        self,
        selector: str,
        text: str,
        *,
        click_first: bool = True,
        clear_first: bool = True,
    ) -> None:
        """Focus an input element and type text with human keystroke timing."""
        logger.debug("type(%s) len=%d", selector, len(text))
        pos = await human_type(
            self.page, selector, text,
            click_first=click_first,
            clear_first=clear_first,
            current_pos=self._mouse_pos,
            cfg=self.cfg.wind_mouse_cfg,
        )
        self._mouse_pos = pos

    async def hover(self, selector: str) -> None:
        """Move mouse over element without clicking."""
        self._mouse_pos = await human_hover(
            self.page, selector,
            current_pos=self._mouse_pos,
            cfg=self.cfg.wind_mouse_cfg,
        )

    async def scroll(
        self,
        direction: str = "down",
        amount: int | None = None,
        steps: int | None = None,
    ) -> None:
        """Scroll the page with a natural bell-curve speed profile."""
        await human_scroll(
            self.page,
            direction=direction,    # type: ignore[arg-type]
            amount=amount,
            steps=steps,
        )

    async def press(self, key: str) -> None:
        """Press a keyboard key (e.g. 'Enter', 'Escape', 'Tab')."""
        await self.page.keyboard.press(key)
        await asyncio.sleep(random.uniform(0.05, 0.15))

    async def think(self, min_s: float = 0.5, max_s: float = 2.0) -> None:
        """Pause for a random duration — simulates reading / thinking."""
        await asyncio.sleep(random.uniform(min_s, max_s))

    async def idle_drift(self) -> None:
        """Small random mouse movement to break static-cursor patterns."""
        self._mouse_pos = await random_idle_move(
            self.page,
            current_pos=self._mouse_pos,
        )

    # ── Data extraction ───────────────────────────────────────────────────────

    async def get_text(self, selector: str, timeout: int | None = None) -> str:
        """Return inner text of the first matching element."""
        el = await self.page.wait_for_selector(
            selector, timeout=timeout or self.cfg.action_timeout_ms
        )
        if el is None:
            return ""
        return (await el.inner_text()).strip()

    async def get_attribute(self, selector: str, attr: str) -> str:
        """Return an attribute value of the first matching element."""
        el = await self.page.wait_for_selector(selector, timeout=self.cfg.action_timeout_ms)
        if el is None:
            return ""
        return (await el.get_attribute(attr)) or ""

    async def get_all_texts(self, selector: str) -> list[str]:
        """Return inner text of every element matching ``selector``."""
        elements = await self.page.query_selector_all(selector)
        return [(await el.inner_text()).strip() for el in elements]

    async def get_all_attributes(self, selector: str, attr: str) -> list[str]:
        """Return an attribute value from every matching element."""
        elements = await self.page.query_selector_all(selector)
        return [(await el.get_attribute(attr)) or "" for el in elements]

    async def extract_table(self, table_selector: str) -> list[dict[str, str]]:
        """Parse an HTML ``<table>`` into a list of row dicts keyed by header."""
        await self.page.wait_for_selector(table_selector)
        return await self.page.evaluate(
            """(sel) => {
                const table = document.querySelector(sel);
                if (!table) return [];
                const ths = [...(table.querySelector('thead') || table)
                    .querySelectorAll('th, td')]
                    .map(el => el.innerText.trim());
                return [...table.querySelectorAll('tbody tr')].map(row => {
                    const cells = [...row.querySelectorAll('td, th')]
                        .map(el => el.innerText.trim());
                    return Object.fromEntries(ths.map((h, i) => [h, cells[i] ?? '']));
                });
            }""",
            table_selector,
        )

    async def eval(self, script: str, *args: Any) -> Any:
        """Run arbitrary JavaScript in the page context."""
        return await self.page.evaluate(script, *args)

    async def wait(self, selector: str, timeout: int | None = None) -> None:
        """Wait for a selector to appear in the DOM."""
        await self.page.wait_for_selector(
            selector, timeout=timeout or self.cfg.action_timeout_ms
        )

    async def screenshot(self, path: str, *, full_page: bool = False) -> None:
        await self.page.screenshot(path=path, full_page=full_page)
        logger.info("Screenshot → %s", path)

    # ── High-level task runner ────────────────────────────────────────────────

    async def run_task(
        self,
        task_fn: Callable[["HumanRPA"], Any],
        max_retries: int | None = None,
    ) -> Any:
        """
        Execute ``task_fn(rpa)`` with automatic retry and re-navigation on failure.

        Example::

            result = await rpa.run_task(scrape_page)
        """
        retries = max_retries if max_retries is not None else self.cfg.max_retries
        last_exc: Exception | None = None

        for attempt in range(1, retries + 1):
            try:
                logger.info("Task attempt %d/%d", attempt, retries)
                return await task_fn(self)
            except Exception as exc:
                last_exc = exc
                logger.warning("Attempt %d failed: %s", attempt, exc)
                if attempt < retries:
                    delay = self.cfg.retry_delay_s * attempt
                    logger.info("Retrying in %.1f s …", delay)
                    await asyncio.sleep(delay)
                    try:
                        await self.navigate()
                    except Exception:
                        pass  # best-effort re-navigate

        raise RuntimeError(f"Task failed after {retries} attempt(s).") from last_exc
