from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.core.config import EXPORTS_DIR, ensure_runtime_dirs


WORKBOOK_PATH = EXPORTS_DIR / "1688_supply_pool.xlsx"
_WORKBOOK_LOCK = threading.Lock()

COLUMNS: list[tuple[str, str]] = [
    ("source_platform", "来源平台"),
    ("product_id_1688", "1688商品ID"),
    ("title_cn", "1688标题"),
    ("title_en", "英文标题"),
    ("product_url_1688", "1688链接"),
    ("main_image_url", "主图URL"),
    ("image_urls", "图片URL列表"),
    ("supply_price_min_cny", "供货价最低(CNY)"),
    ("supply_price_max_cny", "供货价最高(CNY)"),
    ("unit_price_with_shipping_cny", "含运费单价(CNY)"),
    ("moq", "起批量"),
    ("shop_name", "店铺名"),
    ("shop_url", "店铺链接"),
    ("category_cn", "商品类目"),
    ("sales_text", "销量/成交文本"),
    ("transaction_count", "成交数"),
    ("is_dropship", "是否一件代发"),
    ("weight_kg", "重量kg"),
    ("sku_count", "SKU数量"),
    ("sku_image_count", "SKU图片数量"),
    ("captured_at", "采集时间"),
    ("notes", "备注"),
    ("codex_core_category", "Codex核心品类词"),
    ("codex_function_terms", "Codex功能词"),
    ("codex_scenario_terms", "Codex场景词"),
    ("codex_differentiation_terms", "Codex差异化词"),
    ("temu_search_term_1", "Temu搜索词1"),
    ("temu_search_term_2", "Temu搜索词2"),
    ("temu_search_term_3", "Temu搜索词3"),
    ("temu_search_term_4", "Temu搜索词4"),
    ("temu_search_term_5", "Temu搜索词5"),
    ("temu_search_term_6", "Temu搜索词6"),
    ("temu_search_term_7", "Temu搜索词7"),
    ("temu_search_term_8", "Temu搜索词8"),
    ("validation_status", "验证状态"),
    ("sku_json", "SKU JSON"),
    ("raw_json", "原始JSON"),
]


def append_1688_capture_to_workbook(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_runtime_dirs()
    row = normalize_capture_row(payload)
    sheet_name = build_sheet_name(row["captured_at"], row["category_cn"])

    with _WORKBOOK_LOCK:
        workbook = load_or_create_workbook(WORKBOOK_PATH)
        sheet = get_or_create_sheet(workbook, sheet_name)
        ensure_header(sheet)
        action, row_number = upsert_row(sheet, row)
        workbook.save(WORKBOOK_PATH)

    return {
        "workbook_path": str(WORKBOOK_PATH),
        "sheet_name": sheet_name,
        "action": action,
        "row_number": row_number,
        "row_count": max(0, sheet.max_row - 1),
    }


def load_or_create_workbook(path: Path):
    if path.exists():
        return load_workbook(path)

    workbook = Workbook()
    default_sheet = workbook.active
    workbook.remove(default_sheet)
    return workbook


def get_or_create_sheet(workbook, sheet_name: str) -> Worksheet:
    if sheet_name in workbook.sheetnames:
        return workbook[sheet_name]
    return workbook.create_sheet(sheet_name)


def ensure_header(sheet: Worksheet) -> None:
    expected = [label for _, label in COLUMNS]
    current = [sheet.cell(row=1, column=col).value for col in range(1, len(COLUMNS) + 1)]
    if current == expected:
        return
    for col, label in enumerate(expected, start=1):
        cell = sheet.cell(row=1, column=col)
        cell.value = label
        cell.style = "Headline 3"
    sheet.freeze_panes = "A2"


def upsert_row(sheet: Worksheet, row: dict[str, Any]) -> tuple[str, int]:
    existing_row = find_existing_row(sheet, row)
    target_row = existing_row or sheet.max_row + 1

    for col, (key, _) in enumerate(COLUMNS, start=1):
        sheet.cell(row=target_row, column=col).value = stringify(row.get(key))

    return ("updated" if existing_row else "inserted", target_row)


def find_existing_row(sheet: Worksheet, row: dict[str, Any]) -> int | None:
    product_url = stringify(row.get("product_url_1688"))
    product_id = stringify(row.get("product_id_1688"))

    for row_number in range(2, sheet.max_row + 1):
        existing_id = stringify(sheet.cell(row=row_number, column=2).value)
        existing_url = stringify(sheet.cell(row=row_number, column=5).value)
        if product_url and existing_url == product_url:
            return row_number
        if product_id and existing_id == product_id:
            return row_number
    return None


def normalize_capture_row(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("raw_data") or {}
    gallery_images = raw.get("gallery_image_urls") if isinstance(raw.get("gallery_image_urls"), list) else []
    sku_list = payload.get("sku_list") if isinstance(payload.get("sku_list"), list) else []
    price_range = parse_price_range(payload.get("price_range") or raw.get("price_text") or payload.get("price") or raw.get("goods_price"))
    category = payload.get("category_cn") or raw.get("category_cn") or raw.get("category") or "未分类"

    return {
        "source_platform": "1688",
        "product_id_1688": payload.get("offer_id") or infer_offer_id(payload.get("product_url")),
        "title_cn": payload.get("title") or "",
        "title_en": "",
        "product_url_1688": payload.get("product_url") or "",
        "main_image_url": payload.get("main_image_url") or (gallery_images[0] if gallery_images else ""),
        "image_urls": "|".join(stringify(image) for image in gallery_images),
        "supply_price_min_cny": price_range[0] or payload.get("price") or raw.get("goods_price") or "",
        "supply_price_max_cny": price_range[1] or payload.get("price") or raw.get("goods_price") or "",
        "unit_price_with_shipping_cny": raw.get("unit_price_with_shipping") or "",
        "moq": payload.get("moq") or "",
        "shop_name": payload.get("shop_name") or "",
        "shop_url": payload.get("shop_url") or "",
        "category_cn": category,
        "sales_text": raw.get("sales_text") or "",
        "transaction_count": raw.get("transaction_count") or "",
        "is_dropship": raw.get("is_dropship") or "",
        "weight_kg": raw.get("weight_kg") or "",
        "sku_count": len(sku_list) or raw.get("sku_text_count") or "",
        "sku_image_count": raw.get("sku_image_count") or "",
        "captured_at": normalize_captured_at(payload.get("captured_at")),
        "notes": "",
        "codex_core_category": "",
        "codex_function_terms": "",
        "codex_scenario_terms": "",
        "codex_differentiation_terms": "",
        "temu_search_term_1": "",
        "temu_search_term_2": "",
        "temu_search_term_3": "",
        "temu_search_term_4": "",
        "temu_search_term_5": "",
        "temu_search_term_6": "",
        "temu_search_term_7": "",
        "temu_search_term_8": "",
        "validation_status": "pending",
        "sku_json": json.dumps(sku_list, ensure_ascii=False),
        "raw_json": json.dumps(raw, ensure_ascii=False),
    }


def build_sheet_name(captured_at: str, category: str) -> str:
    date_part = parse_datetime(captured_at).strftime("%Y-%m-%d")
    safe_category = sanitize_sheet_text(category or "未分类")
    max_category_len = max(1, 31 - len(date_part) - 1)
    return f"{date_part}_{safe_category[:max_category_len]}"


def sanitize_sheet_text(value: str) -> str:
    text = re.sub(r"[:\\/?*\[\]]+", "", str(value)).strip()
    return text or "未分类"


def normalize_captured_at(value: Any) -> str:
    return parse_datetime(value).replace(microsecond=0).isoformat(sep=" ")


def parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if value:
        text = str(value).strip().replace("T", " ").replace("Z", "")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
    return datetime.now()


def parse_price_range(value: Any) -> tuple[str, str]:
    numbers = [float(number) for number in re.findall(r"\d+(?:\.\d+)?", stringify(value).replace(",", ""))]
    if not numbers:
        return "", ""
    return format_number(min(numbers)), format_number(max(numbers))


def infer_offer_id(url: Any) -> str:
    match = re.search(r"offer/(\d+)\.html", stringify(url), flags=re.I)
    return match.group(1) if match else ""


def format_number(value: float) -> str:
    return str(int(value)) if value.is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def stringify(value: Any) -> str:
    if value is None:
        return ""
    return str(value)
