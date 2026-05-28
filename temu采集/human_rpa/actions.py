"""
Human-like Playwright actions built on the WindMouse trajectory engine.

All coordinate-level interactions flow through ``human_move`` so every
click, hover, and drag follows a natural, non-linear mouse path.
"""

from __future__ import annotations

import asyncio
import math
import random
import logging
from typing import Literal

from playwright.async_api import Page

from .wind_mouse import WindMouseConfig, generate_mouse_path

logger = logging.getLogger(__name__)

# ── Low-level movement ────────────────────────────────────────────────────────


async def human_move(
    page: Page,
    x: int,
    y: int,
    *,
    cfg: WindMouseConfig | None = None,
    current_pos: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """
    Move the mouse from ``current_pos`` (or an inferred position) to ``(x, y)``
    along a WindMouse trajectory.

    Steps:
    1. Generate the full path with overshoot logic.
    2. Replay each step via ``page.mouse.move`` with per-step delays.
    3. Finish with a precise move to the exact target pixel.

    Returns the final ``(x, y)`` as floats for caller tracking.
    """
    if cfg is None:
        cfg = WindMouseConfig()

    # ── Determine starting position ──────────────────────────────────────────
    if current_pos is None:
        vp = page.viewport_size or {"width": 1280, "height": 800}
        cx: float = random.randint(100, vp["width"] - 100)
        cy: float = random.randint(100, vp["height"] - 100)
    else:
        cx, cy = current_pos

    # ── Small natural imprecision in the target ──────────────────────────────
    tx = x + random.randint(-1, 1)
    ty = y + random.randint(-1, 1)

    path = generate_mouse_path(cx, cy, tx, ty, cfg)

    for px, py, delay_ms in path:
        await page.mouse.move(px, py)
        await asyncio.sleep(delay_ms / 1000.0)

    # Final pixel-perfect arrival
    await page.mouse.move(x, y)
    await asyncio.sleep(random.uniform(0.018, 0.065))

    return float(x), float(y)


# ── Click ─────────────────────────────────────────────────────────────────────


async def human_click(
    page: Page,
    selector: str,
    *,
    button: Literal["left", "right", "middle"] = "left",
    current_pos: tuple[float, float] | None = None,
    cfg: WindMouseConfig | None = None,
    double: bool = False,
) -> tuple[float, float]:
    """
    Move to the element's center region and perform a natural click.

    Differences from robotic clicks:
    - Target point is randomised within the center 30 % of the element,
      not dead-centre.
    - mousedown + mouseup are separate with a random press duration.
    - A short pre-click pause simulates human reaction time.
    """
    element = await page.wait_for_selector(selector, timeout=10_000)
    if element is None:
        raise RuntimeError(f"Selector not found: {selector}")

    box = await element.bounding_box()
    if box is None:
        raise RuntimeError(f"Element has no bounding box: {selector}")

    # Random landing point inside the central ~60 % of the element
    tx = int(box["x"] + box["width"]  * random.uniform(0.30, 0.70))
    ty = int(box["y"] + box["height"] * random.uniform(0.30, 0.70))

    pos = await human_move(page, tx, ty, cfg=cfg, current_pos=current_pos)

    # Pre-click micro-pause (motor reaction, not instant)
    await asyncio.sleep(random.uniform(0.045, 0.160))

    if double:
        await page.mouse.dblclick(tx, ty, button=button)
    else:
        await page.mouse.down(button=button)
        await asyncio.sleep(random.uniform(0.035, 0.115))  # press duration
        await page.mouse.up(button=button)

    # Post-click pause (human reads feedback before next action)
    await asyncio.sleep(random.uniform(0.08, 0.28))

    return pos


# ── Typing ────────────────────────────────────────────────────────────────────


async def human_type(
    page: Page,
    selector: str,
    text: str,
    *,
    click_first: bool = True,
    clear_first: bool = True,
    current_pos: tuple[float, float] | None = None,
    cfg: WindMouseConfig | None = None,
) -> tuple[float, float]:
    """
    Type ``text`` into the element with randomised inter-key delays.

    Keystroke timing is drawn from a Gaussian centred at ~120 ms/key,
    with occasional bursts and rare mid-word pauses to mimic distractions.
    If ``clear_first`` is True the field is triple-clicked to select-all
    before typing begins.
    """
    pos = current_pos

    if click_first:
        pos = await human_click(page, selector, current_pos=current_pos, cfg=cfg)
        await asyncio.sleep(random.uniform(0.10, 0.35))

    if clear_first:
        # Triple-click selects all text in most input fields
        await page.keyboard.press("Control+a")
        await asyncio.sleep(random.uniform(0.06, 0.14))

    for char in text:
        # Base inter-key delay (ms) sampled from truncated normal
        delay = random.gauss(0.115, 0.038)
        delay = max(0.035, min(0.42, delay))

        # Occasional burst (fast consecutive keys, e.g. common word endings)
        if random.random() < 0.07:
            delay = random.uniform(0.028, 0.065)

        await page.keyboard.type(char)
        await asyncio.sleep(delay)

        # Very rare distraction pause mid-word
        if random.random() < 0.008:
            await asyncio.sleep(random.uniform(0.55, 1.8))

    return pos or (0.0, 0.0)


# ── Scrolling ─────────────────────────────────────────────────────────────────


async def human_scroll(
    page: Page,
    *,
    direction: Literal["down", "up"] = "down",
    amount: int | None = None,
    steps: int | None = None,
    x: int | None = None,
    y: int | None = None,
) -> None:
    """
    Scroll with a bell-curve speed profile: accelerates, then decelerates.

    The scroll position can be aimed at a specific viewport coordinate
    (defaults to page centre so scroll events are captured by most sites).
    """
    vp = page.viewport_size or {"width": 1280, "height": 800}

    if amount is None:
        amount = random.randint(180, int(vp["height"] * 1.4))
    if steps is None:
        steps = random.randint(4, 10)

    scroll_x = x if x is not None else vp["width"] // 2
    scroll_y = y if y is not None else vp["height"] // 2

    sign = 1 if direction == "down" else -1
    per_step = (amount / steps) * sign

    for i in range(steps):
        # Bell-curve multiplier peaks at mid-scroll
        t = i / max(steps - 1, 1)
        bell = 1.0 + math.sin(math.pi * t) * 0.55
        delta = per_step * bell * random.uniform(0.88, 1.12)

        await page.mouse.wheel(scroll_x, scroll_y, delta_x=0, delta_y=delta)
        await asyncio.sleep(random.uniform(0.035, 0.130))

        # Occasional reading pause (longer stop between scroll bursts)
        if random.random() < 0.10:
            await asyncio.sleep(random.uniform(0.28, 1.0))


# ── Hover ─────────────────────────────────────────────────────────────────────


async def human_hover(
    page: Page,
    selector: str,
    *,
    current_pos: tuple[float, float] | None = None,
    cfg: WindMouseConfig | None = None,
) -> tuple[float, float]:
    """Move over an element without clicking."""
    element = await page.wait_for_selector(selector, timeout=10_000)
    if element is None:
        raise RuntimeError(f"Selector not found: {selector}")

    box = await element.bounding_box()
    if box is None:
        raise RuntimeError(f"Element has no bounding box: {selector}")

    tx = int(box["x"] + box["width"]  * random.uniform(0.25, 0.75))
    ty = int(box["y"] + box["height"] * random.uniform(0.25, 0.75))
    return await human_move(page, tx, ty, cfg=cfg, current_pos=current_pos)


# ── Idle drift ────────────────────────────────────────────────────────────────


async def random_idle_move(
    page: Page,
    *,
    current_pos: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """
    Simulate small aimless mouse drift — call occasionally between actions
    to break up long static periods that can trigger bot detection.
    """
    vp = page.viewport_size or {"width": 1280, "height": 800}

    if current_pos is None:
        cx: float = random.randint(200, vp["width"] - 200)
        cy: float = random.randint(200, vp["height"] - 200)
        current_pos = (cx, cy)

    cx, cy = current_pos
    dx = random.randint(-90, 90)
    dy = random.randint(-70, 70)
    tx = int(max(10, min(vp["width"]  - 10, cx + dx)))
    ty = int(max(10, min(vp["height"] - 10, cy + dy)))

    idle_cfg = WindMouseConfig(
        gravity=7.0,
        wind=4.5,
        max_step=7.0,
        min_wait_ms=4.0,
        max_wait_ms=14.0,
        overshoot_prob=0.0,
    )
    return await human_move(page, tx, ty, cfg=idle_cfg, current_pos=current_pos)
