from __future__ import annotations

import argparse
import csv
import html
import re
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable


ASSISTANT_MARKER = "\u0054\u0065\u006d\u0075\u9009\u54c1\u52a9\u624b"

LABELS = {
    "sold": "\u9500\u91cf",
    "revenue": "\u9500\u552e\u989d",
    "listed_at": "\u4e0a\u67b6\u65f6\u95f4",
    "supply_price": "\u4f9b\u8d27\u4ef7",
    "category": "\u54c1\u7c7b",
    "stock": "\u5269\u4f59\u5e93\u5b58",
    "rating_review": "\u8bc4\u5206/\u8bc4\u8bba\u6570",
    "shop": "\u5e97\u94fa",
    "shop_name": "\u5e97\u94fa\u540d\u79f0",
    "shop_type": "\u5e97\u94fa\u7c7b\u578b",
    "shop_opened_at": "\u5f00\u5e97\u65f6\u95f4",
    "shop_product_count": "\u5546\u54c1\u6570",
    "shop_total_sales": "\u603b\u9500\u91cf",
    "follower_count": "\u7c89\u4e1d\u6570",
}

NEXT_PRODUCT_LABELS = [
    LABELS["revenue"],
    LABELS["listed_at"],
    LABELS["supply_price"],
    LABELS["category"],
    LABELS["stock"],
    LABELS["rating_review"],
    LABELS["shop"],
]

NEXT_SHOP_LABELS = [
    LABELS["shop_type"],
    LABELS["shop_opened_at"],
    LABELS["shop_product_count"],
    LABELS["shop_total_sales"],
    LABELS["follower_count"],
    "\u67e5\u770b\u8be6\u60c5",
]


@dataclass
class AssistantRecord:
    product_id: str
    source_html: str
    assistant_daily_sales: str = ""
    assistant_weekly_sales: str = ""
    assistant_monthly_sales: str = ""
    assistant_total_sales: str = ""
    assistant_daily_revenue: str = ""
    assistant_weekly_revenue: str = ""
    assistant_monthly_revenue: str = ""
    assistant_total_revenue: str = ""
    listed_at: str = ""
    supply_price: str = ""
    supply_price_min: str = ""
    supply_price_max: str = ""
    category: str = ""
    stock: str = ""
    rating: str = ""
    review_count: str = ""
    shop_name: str = ""
    shop_type: str = ""
    shop_opened_at: str = ""
    shop_product_count: str = ""
    shop_total_sales: str = ""
    follower_count: str = ""
    raw_text: str = ""


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def strip_tags(block: str) -> str:
    title_values = " ".join(re.findall(r'\btitle=["\']([^"\']+)["\']', block, flags=re.I))
    block = re.sub(r"<script\b[\s\S]*?</script>", " ", block, flags=re.I)
    block = re.sub(r"<style\b[\s\S]*?</style>", " ", block, flags=re.I)
    block = re.sub(r"<svg\b[\s\S]*?</svg>", " ", block, flags=re.I)
    block = re.sub(r"<canvas\b[\s\S]*?</canvas>", " ", block, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", block)
    return normalize_space(html.unescape(f"{title_values} {text}"))


def compact_number(value: str) -> str:
    text = normalize_space(value).replace(",", "")
    text = re.sub(r"[\$\uffe5\u00a5\u20ac\u00a3]", "", text)
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*([KkMmWw\u4e07\u4ebf])?", text)
    if not match:
        return ""
    number = float(match.group(1))
    unit = match.group(2) or ""
    if unit in ("K", "k"):
        number *= 1_000
    elif unit in ("M", "m"):
        number *= 1_000_000
    elif unit in ("W", "w", "\u4e07"):
        number *= 10_000
    elif unit == "\u4ebf":
        number *= 100_000_000
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def price_range(value: str) -> tuple[str, str]:
    numbers = [float(item) for item in re.findall(r"\d+(?:\.\d+)?", value or "")]
    if not numbers:
        return "", ""
    lo = min(numbers)
    hi = max(numbers)
    return f"{lo:g}", f"{hi:g}"


def field_after_label(text: str, label: str, next_labels: Iterable[str]) -> str:
    stops = [re.escape(item) + r"\s*[:\uff1a]?" for item in next_labels]
    stops.append("$")
    pattern = re.compile(
        re.escape(label) + r"\s*[:\uff1a]?\s*(.+?)(?=\s*(?:" + "|".join(stops) + r"))"
    )
    match = pattern.search(text)
    return normalize_space(match.group(1)) if match else ""


def series_segment(text: str, label: str, next_labels: Iterable[str]) -> str:
    return field_after_label(text, label, next_labels)


def value_for_marker(segment: str, marker: str) -> str:
    match = re.search(
        re.escape(marker)
        + r"\s*([\$\uffe5\u00a5\u20ac\u00a3]?\s*\d+(?:[,.]\d+)?\s*(?:[KkMmWw\u4e07\u4ebf])?)",
        segment or "",
    )
    return normalize_space(match.group(1)) if match else ""


def parse_series(text: str, label: str, next_labels: Iterable[str]) -> dict[str, str]:
    segment = series_segment(text, label, next_labels)
    values = {
        "daily": value_for_marker(segment, "\u65e5"),
        "weekly": value_for_marker(segment, "\u5468"),
        "monthly": value_for_marker(segment, "\u6708"),
        "total": value_for_marker(segment, "\u603b"),
    }
    if any(values.values()):
        return values

    title_patterns = {
        "daily": r"\u6628\u65e5" + re.escape(label) + r"\s*[:\uff1a]\s*([^\s]+)",
        "weekly": r"\u8fc7\u53bb7\u5929" + re.escape(label) + r"\s*[:\uff1a]\s*([^\s]+)",
        "monthly": r"\u8fc7\u53bb30\u5929" + re.escape(label) + r"\s*[:\uff1a]\s*([^\s]+)",
        "total": r"\u603b" + re.escape(label) + r"\s*[:\uff1a]\s*([^\s]+)",
    }
    for key, pattern in title_patterns.items():
        match = re.search(pattern, text)
        if match:
            values[key] = normalize_space(match.group(1))
    return values


def parse_assistant_text(product_id: str, source_html: str, text: str) -> AssistantRecord:
    record = AssistantRecord(product_id=product_id, source_html=source_html)
    record.raw_text = text[:2000]

    sold = parse_series(text, LABELS["sold"], NEXT_PRODUCT_LABELS)
    record.assistant_daily_sales = compact_number(sold["daily"])
    record.assistant_weekly_sales = compact_number(sold["weekly"])
    record.assistant_monthly_sales = compact_number(sold["monthly"])
    record.assistant_total_sales = compact_number(sold["total"])

    revenue = parse_series(text, LABELS["revenue"], [LABELS["listed_at"], LABELS["supply_price"]])
    record.assistant_daily_revenue = compact_number(revenue["daily"])
    record.assistant_weekly_revenue = compact_number(revenue["weekly"])
    record.assistant_monthly_revenue = compact_number(revenue["monthly"])
    record.assistant_total_revenue = compact_number(revenue["total"])

    record.listed_at = field_after_label(text, LABELS["listed_at"], [LABELS["supply_price"], LABELS["category"], LABELS["stock"], LABELS["rating_review"], LABELS["shop"]])
    record.supply_price = field_after_label(text, LABELS["supply_price"], [LABELS["category"], LABELS["stock"], LABELS["rating_review"], LABELS["shop"]])
    record.supply_price_min, record.supply_price_max = price_range(record.supply_price)
    record.category = field_after_label(text, LABELS["category"], [LABELS["stock"], LABELS["rating_review"], LABELS["shop"]])
    record.stock = compact_number(field_after_label(text, LABELS["stock"], [LABELS["rating_review"], LABELS["shop"]]))

    rating_match = re.search(re.escape(LABELS["rating_review"]) + r"\s*[:\uff1a]?\s*([\d.]+)\s*/\s*([\d,]+)", text)
    if rating_match:
        record.rating = rating_match.group(1)
        record.review_count = compact_number(rating_match.group(2))

    shop_text = field_after_label(text, LABELS["shop"], ["\u67e5\u770b\u8be6\u60c5"])
    record.shop_name = field_after_label(shop_text, LABELS["shop_name"], NEXT_SHOP_LABELS)
    record.shop_type = field_after_label(shop_text, LABELS["shop_type"], NEXT_SHOP_LABELS)
    record.shop_opened_at = field_after_label(shop_text, LABELS["shop_opened_at"], NEXT_SHOP_LABELS)
    record.shop_product_count = compact_number(field_after_label(shop_text, LABELS["shop_product_count"], NEXT_SHOP_LABELS))
    record.shop_total_sales = compact_number(field_after_label(shop_text, LABELS["shop_total_sales"], [LABELS["follower_count"], "\u67e5\u770b\u8be6\u60c5"]))
    record.follower_count = compact_number(field_after_label(shop_text, LABELS["follower_count"], ["\u67e5\u770b\u8be6\u60c5"]))
    return record


def product_id_before(html_text: str, position: int) -> str:
    before = html_text[max(0, position - 80_000):position]
    ids = re.findall(r"-g-(\d+)\.html", before, flags=re.I)
    if ids:
        return ids[-1]
    tooltips = re.findall(r"(?:goodContainer|goodsImage|goodName)-(\d+)", before)
    return tooltips[-1] if tooltips else ""


def extract_assistant_records(path: Path) -> list[AssistantRecord]:
    html_text = path.read_text(encoding="utf-8", errors="ignore")
    records: list[AssistantRecord] = []
    seen: set[tuple[str, str]] = set()
    pattern = re.compile(r"<template\b[^>]*shadowrootmode=[\"']closed[\"'][^>]*>([\s\S]*?)</template>", re.I)
    for match in pattern.finditer(html_text):
        block = match.group(1)
        if ASSISTANT_MARKER not in block:
            continue
        product_id = product_id_before(html_text, match.start())
        text = strip_tags(block)
        key = (product_id, text[:120])
        if key in seen:
            continue
        seen.add(key)
        records.append(parse_assistant_text(product_id, str(path), text))
    return records


def write_records(records: list[AssistantRecord], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(asdict(records[0]).keys()) if records else list(AssistantRecord("", "").__dataclass_fields__.keys())
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))


def merge_flat(flat_path: Path, records: list[AssistantRecord], output_path: Path) -> tuple[int, int]:
    by_id = {record.product_id: record for record in records if record.product_id}
    with flat_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])

    extra_fields = [
        "assistant_html.raw_text",
        "assistant_html.source_html",
        "listing_metrics.shop_total_sales",
        "listing_metrics.shop_product_count",
        "listing_metrics.follower_count",
    ]
    for field in extra_fields:
        if field not in fieldnames:
            fieldnames.append(field)

    matched = 0
    for row in rows:
        product_id = row.get("platform_listings.source_product_id", "")
        record = by_id.get(product_id)
        if not record:
            continue
        matched += 1
        updates = {
            "listing_metrics.daily_sales": record.assistant_daily_sales,
            "listing_metrics.weekly_sales": record.assistant_weekly_sales,
            "listing_metrics.monthly_sales": record.assistant_monthly_sales,
            "listing_metrics.total_sales": record.assistant_total_sales,
            "listing_metrics.daily_revenue": record.assistant_daily_revenue,
            "listing_metrics.weekly_revenue": record.assistant_weekly_revenue,
            "listing_metrics.monthly_revenue": record.assistant_monthly_revenue,
            "listing_metrics.total_revenue": record.assistant_total_revenue,
            "listing_metrics.supply_price_min": record.supply_price_min,
            "listing_metrics.supply_price_max": record.supply_price_max,
            "listing_metrics.category_text": record.category,
            "listing_metrics.stock": record.stock,
            "listing_metrics.rating": record.rating,
            "listing_metrics.review_count": record.review_count,
            "listing_metrics.shop_type": record.shop_type,
            "listing_metrics.listed_at": record.listed_at,
            "platform_listings.seller_name": record.shop_name,
            "platform_listings.shop_type": record.shop_type,
            "assistant_html.raw_text": record.raw_text,
            "assistant_html.source_html": record.source_html,
            "listing_metrics.shop_total_sales": record.shop_total_sales,
            "listing_metrics.shop_product_count": record.shop_product_count,
            "listing_metrics.follower_count": record.follower_count,
        }
        for key, value in updates.items():
            if key not in fieldnames:
                fieldnames.append(key)
            if value != "":
                row[key] = value

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return matched, len(rows)


def collect_html_paths(paths: list[str]) -> list[Path]:
    result: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            result.extend(sorted(path.glob("*.html")))
            result.extend(sorted(path.glob("*.htm")))
        elif path.exists():
            result.append(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract Temu assistant fields from saved complete HTML files.")
    parser.add_argument("--html", nargs="+", required=True, help="Saved Temu HTML file(s) or directories.")
    parser.add_argument("--flat", help="Optional temu-unified-flat CSV to enrich.")
    parser.add_argument("--output-dir", default="outputs", help="Directory for extracted CSV outputs.")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    html_paths = collect_html_paths(args.html)
    if not html_paths:
        raise SystemExit("No saved HTML files found.")

    records: list[AssistantRecord] = []
    for path in html_paths:
        records.extend(extract_assistant_records(path))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extracted_path = output_dir / f"temu_saved_html_assistant_{stamp}.csv"
    write_records(records, extracted_path)

    print(f"html_files={len(html_paths)}")
    print(f"assistant_records={len(records)}")
    print(f"assistant_csv={extracted_path}")

    if args.flat:
        merged_path = output_dir / f"temu_unified_flat_with_assistant_{stamp}.csv"
        matched, total = merge_flat(Path(args.flat), records, merged_path)
        print(f"flat_rows={total}")
        print(f"matched_rows={matched}")
        print(f"merged_csv={merged_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
