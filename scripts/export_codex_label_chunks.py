from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from temu_visual_potential_model.data_io import read_product_table
from temu_visual_potential_model.utils import parse_date_series, parse_numeric_series


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = PROJECT_ROOT / "data" / "codex_labeling"


def percentile(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.rank(pct=True).fillna(0).round(4)


def safe_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    numerator = pd.to_numeric(numerator, errors="coerce")
    denominator = pd.to_numeric(denominator, errors="coerce")
    ratio = numerator / denominator.replace(0, np.nan)
    return ratio.replace([np.inf, -np.inf], np.nan).round(4)


def build_labeling_frame(input_path: str) -> pd.DataFrame:
    table = read_product_table(input_path)
    df = table.df.copy()
    df.insert(0, "row_index", df.index)

    for column in [
        "price_usd",
        "gmv_usd",
        "total_sales",
        "daily_sales",
        "weekly_sales",
        "monthly_sales",
        "rating",
        "review_count",
        "shop_product_count",
        "shop_total_sales",
        "shop_rating",
        "follower_count",
    ]:
        df[column] = parse_numeric_series(df.get(column), index=df.index)

    listed = parse_date_series(df.get("listed_time"), index=df.index)
    collected = parse_date_series(df.get("collected_time"), index=df.index)
    reference = collected.fillna(pd.Timestamp.now().normalize())
    df["listed_days"] = (reference - listed).dt.days.clip(lower=0)

    category = (
        df.get("backend_category", pd.Series("", index=df.index))
        .fillna(df.get("front_category_en", pd.Series("", index=df.index)))
        .fillna("unknown")
        .astype(str)
    )
    df["category_for_density"] = category
    df["category_count"] = category.map(category.value_counts()).astype(int)
    df["exact_title_count"] = (
        df["title_en"].fillna("").astype(str).map(df["title_en"].fillna("").astype(str).value_counts())
    )
    df["exact_main_image_count"] = (
        df["main_image"].fillna("").astype(str).map(df["main_image"].fillna("").astype(str).value_counts())
    )

    df["daily_sales_pct"] = percentile(df["daily_sales"])
    df["weekly_sales_pct"] = percentile(df["weekly_sales"])
    df["monthly_sales_pct"] = percentile(df["monthly_sales"])
    df["review_count_pct"] = percentile(df["review_count"])
    df["category_density_pct"] = percentile(df["category_count"])
    df["daily_vs_weekly_avg"] = safe_ratio(df["daily_sales"], df["weekly_sales"] / 7)
    df["weekly_vs_monthly_avg"] = safe_ratio(df["weekly_sales"], df["monthly_sales"] / 4.345)
    df["review_to_total_sales"] = safe_ratio(df["review_count"], df["total_sales"])

    columns = [
        "row_index",
        "product_id",
        "title_en",
        "front_category_en",
        "backend_category",
        "price_usd",
        "gmv_usd",
        "total_sales",
        "daily_sales",
        "weekly_sales",
        "monthly_sales",
        "daily_sales_pct",
        "weekly_sales_pct",
        "monthly_sales_pct",
        "daily_vs_weekly_avg",
        "weekly_vs_monthly_avg",
        "rating",
        "review_count",
        "review_count_pct",
        "review_to_total_sales",
        "listed_time",
        "listed_days",
        "shop_id",
        "shop_type",
        "shop_product_count",
        "shop_total_sales",
        "shop_rating",
        "follower_count",
        "category_count",
        "category_density_pct",
        "exact_title_count",
        "exact_main_image_count",
        "main_image",
        "product_url",
    ]
    return df[columns]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--chunk-size", type=int, default=100)
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    chunk_dir = output_dir / "chunks"
    label_dir = output_dir / "labels"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)

    frame = build_labeling_frame(args.input)
    frame.to_csv(output_dir / "all_products_for_codex_labeling.csv", index=False, encoding="utf-8-sig")

    manifest = []
    for start in range(0, len(frame), args.chunk_size):
        end = min(start + args.chunk_size, len(frame))
        chunk = frame.iloc[start:end]
        chunk_name = f"chunk_{start:05d}_{end - 1:05d}.csv"
        label_name = f"labels_{start:05d}_{end - 1:05d}.jsonl"
        chunk_path = chunk_dir / chunk_name
        label_path = label_dir / label_name
        chunk.to_csv(chunk_path, index=False, encoding="utf-8-sig")
        manifest.append(
            {
                "start": start,
                "end": end - 1,
                "rows": len(chunk),
                "chunk_path": str(chunk_path),
                "label_path": str(label_path),
                "status": "pending",
            }
        )

    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Exported {len(frame)} rows into {len(manifest)} chunks at {chunk_dir}")


if __name__ == "__main__":
    main()
