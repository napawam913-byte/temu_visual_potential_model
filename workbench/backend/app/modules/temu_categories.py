from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import STORAGE_DIR


TEMU_CATEGORIES_PATH = STORAGE_DIR / "temu_categories.json"
TEMU_CATEGORY_GROUP_VALUE = "temu-collected-categories"
TEMU_CATEGORY_GROUP_LABEL = "Temu采集类目"


def normalize_text(value: Any) -> str:
    return " ".join(str(value or "").replace("\u200b", "").split()).strip()


def load_temu_categories() -> dict[str, Any]:
    if not TEMU_CATEGORIES_PATH.exists():
        return {"updated_at": "", "items": []}
    try:
        payload = json.loads(TEMU_CATEGORIES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"updated_at": "", "items": []}
    if not isinstance(payload, dict):
        return {"updated_at": "", "items": []}
    items = payload.get("items")
    if not isinstance(items, list):
        payload["items"] = []
    return payload


def save_temu_categories(payload: dict[str, Any]) -> dict[str, Any]:
    incoming = payload.get("categories") or []
    if not isinstance(incoming, list):
        incoming = []

    existing = load_temu_categories()
    items_by_key: dict[str, dict[str, Any]] = {}
    for item in existing.get("items") or []:
        if not isinstance(item, dict):
            continue
        name = normalize_text(item.get("name"))
        if not name:
            continue
        source_type = normalize_text(item.get("source_type")) or "unknown"
        parent = normalize_text(item.get("parent"))
        key = f"{source_type}|{parent}|{name}".lower()
        items_by_key[key] = item

    page_url = normalize_text(payload.get("page_url"))
    search_keyword = normalize_text(payload.get("search_keyword"))
    source = normalize_text(payload.get("source")) or "temu_category_collector"
    now = datetime.now().isoformat(timespec="seconds")

    for raw in incoming:
        if not isinstance(raw, dict):
            continue
        name = normalize_text(raw.get("name") or raw.get("label"))
        if not name or len(name) > 120:
            continue
        source_type = normalize_text(raw.get("source_type")) or "filter_category"
        parent = normalize_text(raw.get("parent")) or ("Temu筛选类目" if source_type == "filter_category" else "")
        key = f"{source_type}|{parent}|{name}".lower()
        item = dict(items_by_key.get(key) or {})
        item.update(
            {
                "name": name,
                "label": name,
                "parent": parent,
                "path": normalize_text(raw.get("path")) or (f"{parent}/{name}" if parent else name),
                "level": int(raw.get("level") or (2 if parent else 1)),
                "filter_id": normalize_text(raw.get("filter_id") or raw.get("filter")),
                "source_type": source_type,
                "source": source,
                "page_url": page_url or normalize_text(raw.get("page_url")),
                "search_keyword": search_keyword or normalize_text(raw.get("search_keyword")),
                "captured_at": normalize_text(raw.get("captured_at")) or now,
                "updated_at": now,
            }
        )
        items_by_key[key] = item

    items = sorted(items_by_key.values(), key=lambda row: (str(row.get("parent") or ""), str(row.get("name") or "")))
    result = {
        "updated_at": now,
        "source": source,
        "page_url": page_url,
        "search_keyword": search_keyword,
        "items": items,
    }
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    TEMU_CATEGORIES_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "saved_count": len(incoming),
        "total_count": len(items),
        "updated_at": now,
        "items": items,
    }


def load_temu_category_options() -> list[dict[str, Any]]:
    payload = load_temu_categories()
    items = [item for item in payload.get("items") or [] if isinstance(item, dict) and normalize_text(item.get("name"))]
    if not items:
        return []

    children = []
    for item in items:
        label = normalize_text(item.get("name"))
        parent = normalize_text(item.get("parent"))
        path = normalize_text(item.get("path")) or (f"{parent}/{label}" if parent else label)
        children.append(
            {
                "value": f"temu-category::{path}",
                "label": label,
                "count": 0,
                "level": 2,
                "source": "temu_category_collector",
            }
        )

    return [
        {
            "value": TEMU_CATEGORY_GROUP_VALUE,
            "label": TEMU_CATEGORY_GROUP_LABEL,
            "count": len(children),
            "level": 1,
            "source": "temu_category_collector",
            "children": children,
        }
    ]
