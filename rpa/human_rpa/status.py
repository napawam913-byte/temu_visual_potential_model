from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class StatusReporter:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def update(self, status: str, **payload: Any) -> None:
        record = {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "status": status,
            **payload,
        }
        self.path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
