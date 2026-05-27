from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.temu_categories import load_temu_categories, save_temu_categories


router = APIRouter(prefix="/api/temu-categories", tags=["temu-categories"])


class TemuCategoryItem(BaseModel):
    name: str
    parent: str | None = None
    path: str | None = None
    level: int | None = None
    filter_id: str | None = None
    source_type: str | None = None


class TemuCategorySyncRequest(BaseModel):
    page_url: str | None = None
    search_keyword: str | None = None
    source: str = "temu_category_collector"
    categories: list[TemuCategoryItem]


@router.get("")
def get_temu_categories():
    return load_temu_categories()


@router.post("/sync")
def sync_temu_categories(payload: TemuCategorySyncRequest) -> dict[str, Any]:
    return save_temu_categories(payload.model_dump())
