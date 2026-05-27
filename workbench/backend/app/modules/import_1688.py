from __future__ import annotations

import json
import math
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, BinaryIO

import pandas as pd

from app.core.config import UPLOADS_DIR, ensure_runtime_dirs
from app.core.database import insert_upload_batch, replace_products


class Import1688Error(Exception):
    pass


FIELD_ALIASES = {
    "product_id_1688": ["product_id_1688", "1688商品ID", "offer_id"],
    "title_cn": ["title_cn", "1688标题", "商品标题", "title"],
    "title_en": ["title_en", "英文标题"],
    "product_url_1688": ["product_url_1688", "1688链接", "product_url", "url"],
    "main_image_url": ["main_image_url", "主图URL", "主图", "image_url"],
    "image_urls": ["image_urls", "图片URL列表", "gallery_image_urls"],
    "supply_price_min_cny": ["supply_price_min_cny", "供货价最低(CNY)", "供货价最低", "price"],
    "supply_price_max_cny": ["supply_price_max_cny", "供货价最高(CNY)", "供货价最高", "price_range"],
    "unit_price_with_shipping_cny": ["unit_price_with_shipping_cny", "含运费单价(CNY)", "含运费单价"],
    "moq": ["moq", "起批量", "MOQ"],
    "shop_name": ["shop_name", "店铺名", "店铺名称"],
    "category_cn": ["category_cn", "商品类目", "1688类目", "类目"],
    "captured_at": ["captured_at", "采集时间"],
    "codex_core_category": ["codex_core_category", "Codex核心品类词"],
    "codex_function_terms": ["codex_function_terms", "Codex功能词"],
    "codex_scenario_terms": ["codex_scenario_terms", "Codex场景词"],
    "codex_differentiation_terms": ["codex_differentiation_terms", "Codex差异化词"],
    "validation_status": ["validation_status", "验证状态"],
}


for index in range(1, 9):
    FIELD_ALIASES[f"temu_search_term_{index}"] = [f"temu_search_term_{index}", f"Temu搜索词{index}"]


def import_1688_file(file_obj: BinaryIO, filename: str) -> dict[str, object]:
    ensure_runtime_dirs()
    batch_id = uuid.uuid4().hex
    safe_filename = Path(filename).name
    saved_path = UPLOADS_DIR / f"{batch_id}_{safe_filename}"

    with saved_path.open("wb") as target:
        shutil.copyfileobj(file_obj, target)

    file_type = detect_file_type(saved_path)
    df = read_dataframe(saved_path, file_type)
    products, errors = normalize_1688_dataframe(df)

    insert_upload_batch(
        batch_id=batch_id,
        source_filename=safe_filename,
        saved_path=saved_path,
        file_type=f"1688_{file_type}",
        total_rows=len(df),
        imported_count=len(products),
        failed_count=len(errors),
        status="imported",
        error_message="\n".join(errors[:20]) if errors else None,
    )
    replace_products(batch_id, products)

    return {
        "batch_id": batch_id,
        "source_filename": safe_filename,
        "file_type": f"1688_{file_type}",
        "total_rows": len(df),
        "imported_count": len(products),
        "failed_count": len(errors),
        "errors": errors[:20],
    }


def detect_file_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return "xlsx"
    if suffix == ".csv":
        return "csv"
    with path.open("rb") as file:
        magic = file.read(4)
    return "xlsx" if magic.startswith(b"PK\x03\x04") else "csv"


def read_dataframe(path: Path, file_type: str) -> pd.DataFrame:
    if file_type == "xlsx":
        return pd.read_excel(path, engine="openpyxl")

    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise Import1688Error(f"无法读取 1688 CSV 文件：{last_error}")


def normalize_1688_dataframe(df: pd.DataFrame) -> tuple[list[dict[str, Any]], list[str]]:
    column_map = build_column_map(df)
    products: list[dict[str, Any]] = []
    errors: list[str] = []

    for index, row in df.iterrows():
        source_row_index = int(index) + 2
        try:
            raw = {str(column): clean_scalar(row[column]) for column in df.columns}
            product_id = normalize_product_id(get_value(row, column_map, "product_id_1688"))
            product_url = to_text(get_value(row, column_map, "product_url_1688"))
            if not product_id:
                product_id = infer_offer_id(product_url)
            if not product_id:
                errors.append(f"第 {source_row_index} 行缺少 1688 商品ID，已跳过")
                continue

            title_cn = to_text(get_value(row, column_map, "title_cn"))
            title_en = to_text(get_value(row, column_map, "title_en"))
            search_terms = collect_search_terms(row, column_map)
            title = title_en or title_cn or (search_terms[0] if search_terms else f"1688商品 {product_id}")
            main_image_url = to_text(get_value(row, column_map, "main_image_url"))
            gallery_images = split_list_text(get_value(row, column_map, "image_urls"))
            if main_image_url and main_image_url not in gallery_images:
                gallery_images.insert(0, main_image_url)

            category = to_text(get_value(row, column_map, "category_cn")) or "1688候选商品"
            price_cny = first_number(
                get_value(row, column_map, "unit_price_with_shipping_cny"),
                get_value(row, column_map, "supply_price_min_cny"),
            )

            raw["temu_search_terms"] = search_terms
            raw["source_platform"] = "1688"
            raw["supply_price_min_cny"] = to_float(get_value(row, column_map, "supply_price_min_cny"))
            raw["supply_price_max_cny"] = to_float(get_value(row, column_map, "supply_price_max_cny"))
            raw["unit_price_with_shipping_cny"] = price_cny

            products.append(
                {
                    "id": product_id,
                    "source_row_index": source_row_index,
                    "source_product_id": product_id,
                    "title_cn": title_cn,
                    "title_en": title_en,
                    "title": title,
                    "main_image_url": main_image_url,
                    "gallery_image_urls": gallery_images,
                    "video_url": None,
                    "source_url": product_url or None,
                    "category_path": category,
                    "category_level1": category,
                    "category_level2": None,
                    "tags": ["1688", "待Temu验证"],
                    "price_usd": round(price_cny / 7.2, 2) if price_cny else 0.0,
                    "gmv_usd": 0.0,
                    "weekly_sales": 0,
                    "monthly_sales": 0,
                    "review_count": 0,
                    "listing_time": None,
                    "status": "active",
                    "raw_data": raw,
                }
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"第 {source_row_index} 行导入失败：{exc}")

    return products, errors


def build_column_map(df: pd.DataFrame) -> dict[str, str | None]:
    columns = [str(column).strip() for column in df.columns]
    result: dict[str, str | None] = {}
    for field, aliases in FIELD_ALIASES.items():
        result[field] = next((column for column in columns if column in aliases), None)
    return result


def get_value(row: pd.Series, column_map: dict[str, str | None], field: str) -> Any:
    column = column_map.get(field)
    if not column:
        return None
    return row.get(column)


def collect_search_terms(row: pd.Series, column_map: dict[str, str | None]) -> list[str]:
    terms: list[str] = []
    for index in range(1, 9):
        value = to_text(get_value(row, column_map, f"temu_search_term_{index}"))
        if value and value not in terms:
            terms.append(value)
    core = to_text(get_value(row, column_map, "codex_core_category"))
    if core and core not in terms:
        terms.append(core)
    return terms


def split_list_text(value: Any) -> list[str]:
    text = to_text(value)
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    parts = re.split(r"[|,]", text)
    return [part.strip().strip("'\"") for part in parts if part.strip().strip("'\"")]


def clean_scalar(value: Any) -> Any:
    if is_empty(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return bool(pd.isna(value)) if not isinstance(value, (list, tuple, dict)) else False


def to_text(value: Any) -> str:
    if is_empty(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def normalize_product_id(value: Any) -> str:
    if is_empty(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    text = str(value).strip()
    return text[:-2] if text.endswith(".0") else text


def first_number(*values: Any) -> float:
    for value in values:
        parsed = to_float(value)
        if parsed:
            return parsed
    return 0.0


def to_float(value: Any) -> float:
    text = to_text(value).replace(",", "")
    if not text:
        return 0.0
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group(0)) if match else 0.0


def infer_offer_id(url: str) -> str:
    match = re.search(r"/offer/(\d+)\.html", url or "", re.I)
    return match.group(1) if match else ""
