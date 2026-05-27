from __future__ import annotations

import asyncio
import math
import random
from dataclasses import dataclass
from typing import Iterable


@dataclass(slots=True)
class MousePoint:
    x: float
    y: float


@dataclass(slots=True)
class MouseMotionConfig:
    step_delay_min_ms: int = 4
    step_delay_max_ms: int = 18
    noise_px: float = 1.2
    overshoot_chance: float = 0.18


def _distance(a: MousePoint, b: MousePoint) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


def _ease_out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def smooth_mouse_path(
    start: MousePoint,
    target: MousePoint,
    config: MouseMotionConfig,
) -> list[MousePoint]:
    """Generate a smooth visible cursor path for user-supervised automation.

    The path uses eased Bezier motion with small noise and optional overshoot.
    It is intentionally scoped to visible UX-like automation, not detection bypass.
    """

    distance = max(_distance(start, target), 1.0)
    step_count = max(18, min(140, int(distance / 7)))

    control_a = MousePoint(
        start.x + (target.x - start.x) * random.uniform(0.22, 0.45) + random.uniform(-40, 40),
        start.y + (target.y - start.y) * random.uniform(0.22, 0.45) + random.uniform(-30, 30),
    )
    control_b = MousePoint(
        start.x + (target.x - start.x) * random.uniform(0.55, 0.82) + random.uniform(-40, 40),
        start.y + (target.y - start.y) * random.uniform(0.55, 0.82) + random.uniform(-30, 30),
    )

    final_target = target
    overshoot: MousePoint | None = None
    if distance > 160 and random.random() < config.overshoot_chance:
        angle = math.atan2(target.y - start.y, target.x - start.x)
        overshoot_distance = random.uniform(8, min(28, distance * 0.06))
        overshoot = MousePoint(
            target.x + math.cos(angle) * overshoot_distance,
            target.y + math.sin(angle) * overshoot_distance,
        )
        final_target = overshoot

    path: list[MousePoint] = []
    for idx in range(1, step_count + 1):
        t = _ease_out_cubic(idx / step_count)
        x = (
            (1 - t) ** 3 * start.x
            + 3 * (1 - t) ** 2 * t * control_a.x
            + 3 * (1 - t) * t**2 * control_b.x
            + t**3 * final_target.x
        )
        y = (
            (1 - t) ** 3 * start.y
            + 3 * (1 - t) ** 2 * t * control_a.y
            + 3 * (1 - t) * t**2 * control_b.y
            + t**3 * final_target.y
        )
        noise_scale = max(0.15, 1 - idx / step_count)
        path.append(
            MousePoint(
                x + random.uniform(-config.noise_px, config.noise_px) * noise_scale,
                y + random.uniform(-config.noise_px, config.noise_px) * noise_scale,
            )
        )

    if overshoot:
        correction_steps = random.randint(8, 18)
        for idx in range(1, correction_steps + 1):
            t = _ease_out_cubic(idx / correction_steps)
            path.append(
                MousePoint(
                    overshoot.x + (target.x - overshoot.x) * t + random.uniform(-0.35, 0.35),
                    overshoot.y + (target.y - overshoot.y) * t + random.uniform(-0.35, 0.35),
                )
            )

    path.append(target)
    return path


class MouseController:
    def __init__(self, page, config: MouseMotionConfig) -> None:
        self.page = page
        self.config = config
        self.current = MousePoint(40, 40)

    async def move_to(self, x: float, y: float) -> None:
        path = smooth_mouse_path(self.current, MousePoint(x, y), self.config)
        await self.move_path(path)
        self.current = MousePoint(x, y)

    async def move_path(self, points: Iterable[MousePoint]) -> None:
        for point in points:
            await self.page.mouse.move(point.x, point.y)
            delay_ms = random.randint(self.config.step_delay_min_ms, self.config.step_delay_max_ms)
            await asyncio.sleep(delay_ms / 1000)

    async def click(self, x: float, y: float) -> None:
        await self.move_to(x, y)
        await asyncio.sleep(random.uniform(0.05, 0.18))
        await self.page.mouse.down()
        await asyncio.sleep(random.uniform(0.05, 0.16))
        await self.page.mouse.up()

    async def wheel(self, delta_y: float, x: float | None = None, y: float | None = None) -> None:
        if x is not None and y is not None:
            await self.move_to(x, y)
        steps = max(1, min(12, int(abs(delta_y) / 120)))
        per_step = delta_y / steps
        for _ in range(steps):
            await self.page.mouse.wheel(0, per_step)
            await asyncio.sleep(random.uniform(0.08, 0.22))
