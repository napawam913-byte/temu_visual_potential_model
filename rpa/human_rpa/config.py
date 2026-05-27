from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class BrowserConfig:
    headless: bool = False
    channel: str = "chromium"
    executable_path: str | None = None
    user_data_dir: str = "rpa/profiles/default"
    viewport_width: int = 1365
    viewport_height: int = 900
    locale: str = "en-US"
    timezone_id: str = "America/Los_Angeles"
    slow_mo_ms: int = 0
    user_agent: str | None = None


@dataclass(slots=True)
class HumanConfig:
    profile: str = "cautious"
    idle_min_sec: float = 0.4
    idle_max_sec: float = 1.8
    typing_delay_min_ms: int = 45
    typing_delay_max_ms: int = 160
    mouse_step_delay_min_ms: int = 4
    mouse_step_delay_max_ms: int = 18
    mouse_noise_px: float = 1.2
    overshoot_chance: float = 0.18


@dataclass(slots=True)
class TaskConfig:
    target_url: str
    actions: list[dict[str, Any]] = field(default_factory=list)
    max_retries: int = 2


@dataclass(slots=True)
class HumanRPAConfig:
    job_id: str
    status_path: str = "rpa/output/status.json"
    log_path: str = "rpa/logs/run.jsonl"
    output_path: str = "rpa/output/extract.json"
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    human: HumanConfig = field(default_factory=HumanConfig)
    task: TaskConfig = field(default_factory=lambda: TaskConfig(target_url="about:blank"))


def _merge_dataclass(cls: type, data: dict[str, Any]) -> Any:
    allowed = {field_name for field_name in cls.__dataclass_fields__}
    return cls(**{key: value for key, value in data.items() if key in allowed})


def apply_personality(config: HumanConfig) -> HumanConfig:
    profile = (config.profile or "cautious").lower()
    if profile == "aggressive":
        config.idle_min_sec = min(config.idle_min_sec, 0.25)
        config.idle_max_sec = min(config.idle_max_sec, 1.0)
        config.typing_delay_min_ms = min(config.typing_delay_min_ms, 30)
        config.typing_delay_max_ms = min(config.typing_delay_max_ms, 95)
    elif profile == "slow":
        config.idle_min_sec = max(config.idle_min_sec, 0.9)
        config.idle_max_sec = max(config.idle_max_sec, 2.5)
        config.typing_delay_min_ms = max(config.typing_delay_min_ms, 85)
        config.typing_delay_max_ms = max(config.typing_delay_max_ms, 240)
        config.mouse_step_delay_min_ms = max(config.mouse_step_delay_min_ms, 8)
        config.mouse_step_delay_max_ms = max(config.mouse_step_delay_max_ms, 28)
    return config


def load_config(path: str | Path) -> HumanRPAConfig:
    config_path = Path(path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    browser = _merge_dataclass(BrowserConfig, data.get("browser") or {})
    human = apply_personality(_merge_dataclass(HumanConfig, data.get("human") or {}))
    task = _merge_dataclass(TaskConfig, data.get("task") or {})
    return HumanRPAConfig(
        job_id=str(data.get("job_id") or config_path.stem),
        status_path=str(data.get("status_path") or "rpa/output/status.json"),
        log_path=str(data.get("log_path") or f"rpa/logs/{config_path.stem}.jsonl"),
        output_path=str(data.get("output_path") or "rpa/output/extract.json"),
        browser=browser,
        human=human,
        task=task,
    )
