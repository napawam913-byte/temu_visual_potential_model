"""
WindMouse algorithm — self-contained, zero external dependencies.

Simulates realistic mouse trajectories by combining three forces:
  - Gravity: constant pull toward the destination
  - Wind:    random lateral perturbation that decays near the target
  - Velocity cap: prevents unnaturally fast steps

Ref: original algorithm by Ben J. Land (GPLv3).
This is a clean-room Python re-implementation with extensions:
  - distance-adaptive speed scaling
  - per-step timing jitter
  - optional overshoot + correction maneuver
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

_SQRT3: float = math.sqrt(3)
_SQRT5: float = math.sqrt(5)


@dataclass
class WindMouseConfig:
    # ── Core physics ────────────────────────────────────────────────────────
    gravity: float = 9.0
    """Attraction strength toward target. Higher → straighter path."""

    wind: float = 3.0
    """Max random lateral perturbation per step."""

    max_step: float = 15.0
    """Speed cap: max pixels moved per step. Auto-scaled for long distances."""

    target_area: float = 8.0
    """Pixel radius where wind input stops (natural slowdown zone)."""

    # ── Per-step timing (milliseconds) ──────────────────────────────────────
    min_wait_ms: float = 2.0
    max_wait_ms: float = 10.0

    # ── Overshoot behaviour ──────────────────────────────────────────────────
    overshoot_prob: float = 0.35
    """Probability [0,1] of slightly passing the target before correcting."""

    overshoot_min_px: int = 4
    overshoot_max_px: int = 18


# ── Internal helpers ─────────────────────────────────────────────────────────


def _scale_max_step(cfg: WindMouseConfig, dist: float) -> float:
    """
    Scale max_step for long movements so the mouse covers ground quickly
    but still decelerates naturally near the target.
    """
    if dist <= 150:
        return cfg.max_step
    # Gentle power-law growth, capped at 40 px/step
    return min(cfg.max_step * (dist / 130.0) ** 0.38, 40.0)


def _segment(
    xs: float,
    ys: float,
    xe: float,
    ye: float,
    cfg: WindMouseConfig,
) -> list[tuple[float, float, float]]:
    """
    Core WindMouse loop for a single movement segment.

    Returns a list of ``(x, y, delay_ms)`` steps.
    """
    points: list[tuple[float, float, float]] = []

    dist = math.hypot(xe - xs, ye - ys)
    if dist < 1.0:
        return points

    effective_max_step = _scale_max_step(cfg, dist)
    wind_mag = min(cfg.wind, dist)
    vx = vy = 0.0
    wx = wy = 0.0

    while dist >= 1.0:
        wind_mag = min(wind_mag, dist)

        # ── Wind component ───────────────────────────────────────────────────
        if dist >= cfg.target_area:
            # Outside deceleration zone: add new random wind each step
            wx = wx / _SQRT3 + (random.random() * 2.0 - 1.0) * wind_mag / _SQRT5
            wy = wy / _SQRT3 + (random.random() * 2.0 - 1.0) * wind_mag / _SQRT5
        else:
            # Inside deceleration zone: wind decays without fresh input
            wx /= _SQRT3
            wy /= _SQRT3

        # ── Gravity component ────────────────────────────────────────────────
        vx += wx + cfg.gravity * (xe - xs) / dist
        vy += wy + cfg.gravity * (ye - ys) / dist

        # ── Velocity cap ─────────────────────────────────────────────────────
        velo = math.hypot(vx, vy)
        if velo > effective_max_step:
            # Randomised cap so speed itself varies naturally
            rand_cap = effective_max_step / 2.0 + random.random() * effective_max_step / 2.0
            vx = vx / velo * rand_cap
            vy = vy / velo * rand_cap
            velo = rand_cap

        xs += vx
        ys += vy
        dist = math.hypot(xe - xs, ye - ys)

        # ── Per-step delay ───────────────────────────────────────────────────
        # Fast near peak speed; slower at low speed (approach & start)
        speed_ratio = velo / effective_max_step          # 0 … 1
        base_delay = (
            cfg.min_wait_ms
            + (cfg.max_wait_ms - cfg.min_wait_ms) * (1.0 - speed_ratio)
        )
        delay = base_delay * random.uniform(0.82, 1.18)  # subtle jitter

        points.append((xs, ys, delay))

    return points


# ── Public API ───────────────────────────────────────────────────────────────


def generate_mouse_path(
    x_start: float,
    y_start: float,
    x_end: float,
    y_end: float,
    cfg: WindMouseConfig | None = None,
) -> list[tuple[float, float, float]]:
    """
    Return the full WindMouse path as ``[(x, y, delay_ms), …]``.

    When overshoot fires the path contains two segments:

    1. Start → slightly past target (momentum carry-through)
    2. Overshoot point → exact target (slower correction move)

    This matches the behaviour of real human cursor movements where
    fine motor control kicks in only *after* momentum is arrested.
    """
    if cfg is None:
        cfg = WindMouseConfig()

    dist = math.hypot(x_end - x_start, y_end - y_start)
    if dist < 1.0:
        return []

    do_overshoot = (
        cfg.overshoot_prob > 0.0
        and dist > 25.0           # skip for micro-movements
        and random.random() < cfg.overshoot_prob
    )

    if do_overshoot:
        # ── Segment 1: approach and overshoot ────────────────────────────────
        angle = math.atan2(y_end - y_start, x_end - x_start)
        os_px = random.randint(cfg.overshoot_min_px, cfg.overshoot_max_px)
        # Add slight lateral drift to the overshoot point (±15°)
        os_angle = angle + math.radians(random.uniform(-15, 15))
        ox = x_end + math.cos(os_angle) * os_px
        oy = y_end + math.sin(os_angle) * os_px

        path = _segment(x_start, y_start, ox, oy, cfg)

        # ── Segment 2: correction (higher gravity, less wind, slower) ────────
        correction = WindMouseConfig(
            gravity=cfg.gravity + 2.5,
            wind=max(0.8, cfg.wind * 0.35),
            max_step=max(3.0, cfg.max_step * 0.42),
            target_area=cfg.target_area,
            min_wait_ms=cfg.min_wait_ms * 1.6,
            max_wait_ms=cfg.max_wait_ms * 1.6,
            overshoot_prob=0.0,
        )
        path += _segment(ox, oy, x_end, y_end, correction)

    else:
        path = _segment(x_start, y_start, x_end, y_end, cfg)

    return path
