from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pandas as pd


STANDARD_COLUMNS = [
    "source_platform",
    "product_id_1688",
    "title_cn",
    "title_en",
    "product_url_1688",
    "main_image_url",
    "image_urls",
    "supply_price_min_cny",
    "supply_price_max_cny",
    "unit_price_with_shipping_cny",
    "moq",
    "shop_name",
    "shop_url",
    "category_cn",
    "sales_text",
    "transaction_count",
    "is_dropship",
    "weight_kg",
    "sku_count",
    "sku_image_count",
    "captured_at",
    "notes",
    "codex_core_category",
    "codex_function_terms",
    "codex_scenario_terms",
    "codex_differentiation_terms",
    "temu_search_term_1",
    "temu_search_term_2",
    "temu_search_term_3",
    "temu_search_term_4",
    "temu_search_term_5",
    "temu_search_term_6",
    "temu_search_term_7",
    "temu_search_term_8",
    "validation_status",
]

VALIDATION_TASK_COLUMNS = [
    "product_id_1688",
    "title_cn",
    "title_en",
    "product_url_1688",
    "main_image_url",
    "supply_price_min_cny",
    "supply_price_max_cny",
    "unit_price_with_shipping_cny",
    "moq",
    "shop_name",
    "category_cn",
    "codex_core_category",
    "codex_function_terms",
    "codex_scenario_terms",
    "codex_differentiation_terms",
    "temu_search_term_1",
    "temu_search_term_2",
    "temu_search_term_3",
    "temu_search_term_4",
    "temu_search_term_5",
    "temu_search_term_6",
    "temu_search_term_7",
    "temu_search_term_8",
    "temu_same_product_count",
    "temu_similar_product_count",
    "temu_same_category_count",
    "temu_price_min_usd",
    "temu_price_max_usd",
    "temu_sales_signal",
    "temu_competition_level",
    "temu_validation_links",
    "recommendation",
    "reason",
    "risk_notes",
]

ALIASES = {
    "product_id_1688": ["product_id_1688", "1688商品ID", "1688商品id", "offer_id", "offerId"],
    "title_cn": ["title_cn", "1688标题", "商品标题", "title", "标题"],
    "title_en": ["title_en", "英文标题"],
    "product_url_1688": ["product_url_1688", "1688链接", "1688商品链接", "product_url", "url"],
    "main_image_url": ["main_image_url", "主图URL", "主图", "main_image", "image_url"],
    "image_urls": ["image_urls", "图片URL列表", "轮播图", "商品图片", "gallery_image_urls"],
    "supply_price_min_cny": ["supply_price_min_cny", "供货价最低(CNY)", "供货价", "采购价", "price", "goods_price"],
    "supply_price_max_cny": ["supply_price_max_cny", "供货价最高(CNY)", "最高供货价"],
    "unit_price_with_shipping_cny": ["unit_price_with_shipping_cny", "含运费单价(CNY)", "含运费单价", "unit_price_with_shipping"],
    "moq": ["moq", "起批量", "MOQ"],
    "shop_name": ["shop_name", "店铺名", "店铺名称"],
    "shop_url": ["shop_url", "店铺链接"],
    "category_cn": ["category_cn", "类目", "1688类目"],
    "sales_text": ["sales_text", "销量/成交文本", "销量/成交", "成交", "销量"],
    "transaction_count": ["transaction_count", "成交数", "销量数"],
    "is_dropship": ["is_dropship", "是否一件代发", "一件代发"],
    "weight_kg": ["weight_kg", "重量kg", "重量"],
    "sku_count": ["sku_count", "SKU数量"],
    "sku_image_count": ["sku_image_count", "SKU图片数量"],
    "captured_at": ["captured_at", "采集时间"],
    "notes": ["notes", "备注"],
    "codex_core_category": ["codex_core_category", "Codex核心品类词"],
    "codex_function_terms": ["codex_function_terms", "Codex功能词"],
    "codex_scenario_terms": ["codex_scenario_terms", "Codex场景词"],
    "codex_differentiation_terms": ["codex_differentiation_terms", "Codex差异化词"],
    "temu_search_term_1": ["temu_search_term_1", "Temu搜索词1"],
    "temu_search_term_2": ["temu_search_term_2", "Temu搜索词2"],
    "temu_search_term_3": ["temu_search_term_3", "Temu搜索词3"],
    "temu_search_term_4": ["temu_search_term_4", "Temu搜索词4"],
    "temu_search_term_5": ["temu_search_term_5", "Temu搜索词5"],
    "temu_search_term_6": ["temu_search_term_6", "Temu搜索词6"],
    "temu_search_term_7": ["temu_search_term_7", "Temu搜索词7"],
    "temu_search_term_8": ["temu_search_term_8", "Temu搜索词8"],
    "validation_status": ["validation_status", "验证状态"],
}


class SimpleTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.current_row: list[str] | None = None
        self.current_cell: list[str] | None = None
        self.in_cell = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "tr":
            self.current_row = []
        elif tag.lower() in {"td", "th"} and self.current_row is not None:
            self.current_cell = []
            self.in_cell = True

    def handle_data(self, data: str) -> None:
        if self.in_cell and self.current_cell is not None:
            self.current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"td", "th"} and self.current_row is not None and self.current_cell is not None:
            self.current_row.append(normalize_text("".join(self.current_cell)))
            self.current_cell = None
            self.in_cell = False
        elif tag == "tr" and self.current_row is not None:
            if any(cell != "" for cell in self.current_row):
                self.rows.append(self.current_row)
            self.current_row = None


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def first_value(row: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        if name in row and normalize_text(row.get(name)) != "":
            return row.get(name)
    return ""


def parse_jsonish(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = normalize_text(value)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def compact_number(value: Any) -> str:
    text = normalize_text(value).replace(",", "")
    if not text:
        return ""
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*([KkMmWw万亿])?", text)
    if not match:
        return ""
    number = float(match.group(1))
    unit = match.group(2) or ""
    if unit in ("K", "k"):
        number *= 1_000
    elif unit in ("M", "m"):
        number *= 1_000_000
    elif unit in ("W", "w", "万"):
        number *= 10_000
    elif unit == "亿":
        number *= 100_000_000
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def parse_price_range(value: Any) -> tuple[str, str]:
    text = normalize_text(value).replace(",", "")
    numbers = [float(item) for item in re.findall(r"\d+(?:\.\d+)?", text)]
    if not numbers:
        return "", ""
    return f"{min(numbers):g}", f"{max(numbers):g}"


def normalize_bool_text(value: Any) -> str:
    text = normalize_text(value).lower()
    if text in {"1", "true", "yes", "y", "是", "支持"}:
        return "yes"
    if text in {"0", "false", "no", "n", "否", "不支持"}:
        return "no"
    return normalize_text(value)


def infer_id_from_url(url: str) -> str:
    match = re.search(r"/offer/(\d+)\.html", url or "", re.I)
    return match.group(1) if match else ""


def read_input(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        try:
            return pd.read_excel(path)
        except ValueError:
            return read_html_table(path)
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix == ".jsonl":
        rows = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return pd.DataFrame(rows)
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("items") or data.get("rows") or [data]
        return pd.DataFrame(data)
    raise ValueError(f"Unsupported input file type: {path}")


def read_html_table(path: Path) -> pd.DataFrame:
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    parser = SimpleTableParser()
    parser.feed(text)
    rows = parser.rows
    if not rows:
        raise ValueError(f"No HTML table rows found in {path}")

    header = rows[0]
    data_rows = rows[1:]
    width = len(header)
    normalized_rows = []
    for row in data_rows:
        padded = row[:width] + [""] * max(0, width - len(row))
        normalized_rows.append(padded)
    return pd.DataFrame(normalized_rows, columns=header)


def raw_data_value(raw_data: Any, key: str) -> Any:
    data = parse_jsonish(raw_data)
    if isinstance(data, dict):
        return data.get(key, "")
    return ""


def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = {column: "" for column in STANDARD_COLUMNS}
    normalized["source_platform"] = "1688"

    for target, aliases in ALIASES.items():
        normalized[target] = first_value(row, aliases)

    raw_data = row.get("raw_data") or row.get("raw_data_json") or {}
    sku_list = parse_jsonish(row.get("sku_list") or row.get("sku_list_json")) or []

    if not normalized["product_id_1688"]:
        normalized["product_id_1688"] = infer_id_from_url(normalized["product_url_1688"])
    if not normalized["image_urls"]:
        gallery = raw_data_value(raw_data, "gallery_image_urls")
        if isinstance(gallery, list):
            normalized["image_urls"] = "|".join(str(item) for item in gallery if item)
    if not normalized["unit_price_with_shipping_cny"]:
        normalized["unit_price_with_shipping_cny"] = raw_data_value(raw_data, "unit_price_with_shipping")
    if not normalized["weight_kg"]:
        normalized["weight_kg"] = raw_data_value(raw_data, "weight_kg")
    if not normalized["sku_count"] and isinstance(sku_list, list):
        normalized["sku_count"] = len(sku_list)
    if not normalized["sku_image_count"]:
        raw_sku_image_count = raw_data_value(raw_data, "sku_image_count")
        if raw_sku_image_count != "":
            normalized["sku_image_count"] = raw_sku_image_count
        elif isinstance(sku_list, list):
            normalized["sku_image_count"] = sum(1 for item in sku_list if isinstance(item, dict) and item.get("image_url"))

    if not normalized["supply_price_min_cny"] or not normalized["supply_price_max_cny"]:
        lo, hi = parse_price_range(normalized["supply_price_min_cny"] or row.get("price_range") or raw_data_value(raw_data, "price_text"))
        normalized["supply_price_min_cny"] = normalized["supply_price_min_cny"] or lo
        normalized["supply_price_max_cny"] = normalized["supply_price_max_cny"] or hi or normalized["supply_price_min_cny"]

    numeric_fields = [
        "supply_price_min_cny",
        "supply_price_max_cny",
        "unit_price_with_shipping_cny",
        "moq",
        "transaction_count",
        "weight_kg",
        "sku_count",
        "sku_image_count",
    ]
    for field in numeric_fields:
        normalized[field] = compact_number(normalized[field])

    normalized["is_dropship"] = normalize_bool_text(normalized["is_dropship"])
    normalized["validation_status"] = normalize_text(normalized["validation_status"]) or "pending"
    return {key: normalize_text(value) for key, value in normalized.items()}


def normalize_supply_pool(input_path: Path) -> pd.DataFrame:
    df = read_input(input_path)
    rows = [normalize_row(row) for row in df.to_dict(orient="records")]
    result = pd.DataFrame(rows, columns=STANDARD_COLUMNS)
    result = result.drop_duplicates(subset=["product_id_1688", "product_url_1688"], keep="first")
    return result


def build_validation_tasks(df: pd.DataFrame) -> pd.DataFrame:
    tasks = pd.DataFrame(columns=VALIDATION_TASK_COLUMNS)
    for column in VALIDATION_TASK_COLUMNS:
        if column in df.columns:
            tasks[column] = df[column]
        else:
            tasks[column] = ""
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize a 1688 supply pool file into the project schema.")
    parser.add_argument("--input", required=True, help="CSV, XLSX, JSON, or JSONL 1688 product pool file.")
    parser.add_argument("--output-dir", default="outputs", help="Project output directory.")
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    normalized = normalize_supply_pool(input_path)
    tasks = build_validation_tasks(normalized)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    normalized_path = output_dir / f"1688_supply_pool_normalized_{stamp}.xlsx"
    tasks_path = output_dir / f"1688_temu_validation_tasks_{stamp}.xlsx"
    normalized.to_excel(normalized_path, index=False)
    tasks.to_excel(tasks_path, index=False)

    print(f"input={input_path}")
    print(f"rows={len(normalized)}")
    print(f"normalized={normalized_path}")
    print(f"validation_tasks={tasks_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
