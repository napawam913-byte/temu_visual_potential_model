from __future__ import annotations

import argparse
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "outputs"

DEFAULT_TASKS = OUTPUT_DIR / "1688_temu_validation_tasks_with_terms_20260526_160644.xlsx"
DEFAULT_TEMU_ROWS = OUTPUT_DIR / "temu_core_validation_20260526082736.csv"

STOPWORDS = {
    "pet",
    "dog",
    "cat",
    "for",
    "and",
    "with",
    "the",
    "a",
    "an",
    "outdoor",
    "travel",
    "portable",
}

SYNONYMS = {
    "collapsible": {"collapsible", "foldable", "folding", "retractable"},
    "foldable": {"collapsible", "foldable", "folding", "retractable"},
    "feeding": {"feeding", "food", "feeder", "eat", "bowl"},
    "feeder": {"feeder", "feeding", "food", "bowl"},
    "mat": {"mat", "placemat", "pad", "tray"},
    "bowl": {"bowl", "bowls", "dish", "feeder"},
    "water": {"water", "drinking", "drink"},
    "double": {"double", "dual", "2-in-1", "2in1", "two"},
    "silicone": {"silicone", "rubber"},
}


def norm_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return re.sub(r"\s+", " ", str(value).strip().lower())


def split_tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", norm_text(text)) if token not in STOPWORDS]


def token_hit(token: str, text: str) -> bool:
    words = set(split_tokens(text))
    choices = SYNONYMS.get(token, {token})
    return any(choice in words or choice in text for choice in choices)


def relevance_score(search_term: str, title: str) -> float:
    tokens = split_tokens(search_term)
    if not tokens:
        return 0.0
    hits = sum(1 for token in tokens if token_hit(token, title))
    base = hits / len(tokens)
    title_text = norm_text(title)
    if "bowl" in tokens and token_hit("bowl", title_text):
        base += 0.10
    if "mat" in tokens and token_hit("mat", title_text):
        base += 0.10
    if "collapsible" in tokens and token_hit("collapsible", title_text):
        base += 0.10
    return min(base, 1.0)


def parse_money(value: Any) -> float | None:
    text = norm_text(value)
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text.replace(",", ""))
    return float(match.group(1)) if match else None


def classify(summary: dict[str, Any]) -> tuple[str, str, str]:
    relevant_count = summary["relevant_competitor_count"]
    high_sold_count = summary["high_sold_competitor_count"]
    max_sold = summary["max_sold_estimate"]
    median_price = summary["median_price_usd"]
    supply = summary["unit_price_with_shipping_cny"] or summary["supply_price_max_cny"]

    price_note = ""
    if median_price and supply:
        rough_revenue_cny = median_price * 7.1
        gross_gap = rough_revenue_cny - supply
        summary["rough_price_gap_cny"] = round(gross_gap, 2)
        if gross_gap < 8:
            price_note = "价格空间偏薄"
        elif gross_gap < 18:
            price_note = "价格空间一般"
        else:
            price_note = "价格空间尚可"

    if relevant_count >= 12 and high_sold_count >= 3:
        return (
            "不建议直接上",
            "high_competition",
            f"Temu 前端已找到 {relevant_count} 个相关竞品，其中 {high_sold_count} 个销量较高，最高销量约 {max_sold:g}；{price_note}，直接上容易进入红海竞争。",
        )
    if relevant_count >= 8 and max_sold >= 5000:
        return (
            "谨慎，需差异化",
            "medium_high_competition",
            f"需求已经存在，最高销量约 {max_sold:g}，但相关竞品有 {relevant_count} 个；需要靠图片、套装、价格或供应链差异化切入。",
        )
    if relevant_count <= 4 and max_sold >= 1000:
        return (
            "优先复核",
            "low_competition_with_demand",
            f"相关竞品数量不多，但已有销量信号，最高销量约 {max_sold:g}；适合进一步查利润和同款相似度。",
        )
    if relevant_count <= 3 and max_sold < 300:
        return (
            "暂不建议",
            "weak_demand_signal",
            f"Temu 前端相关竞品少，但销量信号也弱，最高销量约 {max_sold:g}；可能是需求不足或搜索词需调整。",
        )
    return (
        "候选观察",
        "needs_more_validation",
        f"当前相关竞品 {relevant_count} 个，最高销量约 {max_sold:g}；需要补充更多搜索词或向量相似度后再定。",
    )


def summarize(tasks_path: Path, temu_rows_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    tasks = pd.read_excel(tasks_path)
    rows = pd.read_csv(temu_rows_path)
    details: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []

    for _, task in tasks.iterrows():
        product_id = str(task["product_id_1688"])
        product_rows = rows[rows["product_id_1688"].astype(str) == product_id].copy()
        for _, item in product_rows.iterrows():
            score = relevance_score(item.get("search_term", ""), item.get("temu_title", ""))
            details.append(
                {
                    "product_id_1688": product_id,
                    "source_title_cn": task.get("title_cn", ""),
                    "search_term": item.get("search_term", ""),
                    "search_rank": item.get("search_rank", ""),
                    "temu_product_id": item.get("temu_product_id", ""),
                    "temu_title": item.get("temu_title", ""),
                    "relevance_score_rule": round(score, 3),
                    "is_relevant_competitor_rule": score >= 0.60,
                    "temu_price_usd": parse_money(item.get("temu_price_usd_text", "")),
                    "temu_sold_estimate": item.get("temu_sold_estimate", 0) or 0,
                    "temu_sold_text": item.get("temu_sold_text", ""),
                    "rating_text": item.get("rating_text", ""),
                    "review_text": item.get("review_text", ""),
                    "image_url": item.get("image_url", ""),
                    "product_url": item.get("product_url", ""),
                }
            )

        product_details = [item for item in details if item["product_id_1688"] == product_id]
        relevant = [item for item in product_details if item["is_relevant_competitor_rule"]]
        prices = [item["temu_price_usd"] for item in relevant if item["temu_price_usd"]]
        sold_values = [float(item["temu_sold_estimate"] or 0) for item in relevant]
        high_sold = [value for value in sold_values if value >= 1000]
        top_titles = sorted(relevant, key=lambda x: float(x["temu_sold_estimate"] or 0), reverse=True)[:3]

        summary = {
            "product_id_1688": product_id,
            "title_cn": task.get("title_cn", ""),
            "main_image_url": task.get("main_image_url", ""),
            "product_url_1688": task.get("product_url_1688", ""),
            "supply_price_min_cny": task.get("supply_price_min_cny", ""),
            "supply_price_max_cny": task.get("supply_price_max_cny", ""),
            "unit_price_with_shipping_cny": task.get("unit_price_with_shipping_cny", ""),
            "codex_core_category": task.get("codex_core_category", ""),
            "temu_search_term_1": task.get("temu_search_term_1", ""),
            "temu_rows_captured": len(product_rows),
            "relevant_competitor_count": len(relevant),
            "high_sold_competitor_count": len(high_sold),
            "max_sold_estimate": max(sold_values) if sold_values else 0,
            "median_price_usd": round(float(pd.Series(prices).median()), 2) if prices else "",
            "top_competitor_examples": " | ".join(
                f"{item['temu_title'][:70]} ({item['temu_sold_text']})" for item in top_titles
            ),
            "validation_method": "Temu search-result cards only; no product detail pages opened.",
        }
        recommendation, competition_level, reason = classify(summary)
        summary["recommendation"] = recommendation
        summary["temu_competition_level"] = competition_level
        summary["reason"] = reason
        summary["risk_notes"] = "当前为规则初筛，尚未接入图片/标题向量 same_product_score。"
        summaries.append(summary)

    return pd.DataFrame(summaries), pd.DataFrame(details)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize 1688 candidates with Temu listing-card validation data.")
    parser.add_argument("--tasks", default=str(DEFAULT_TASKS))
    parser.add_argument("--temu-rows", default=str(DEFAULT_TEMU_ROWS))
    parser.add_argument("--output", default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    tasks_path = Path(args.tasks)
    temu_rows_path = Path(args.temu_rows)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = Path(args.output) if args.output else OUTPUT_DIR / f"1688_candidate_potential_review_{stamp}.xlsx"

    summary, details = summarize(tasks_path, temu_rows_path)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="candidate_summary", index=False)
        details.to_excel(writer, sheet_name="temu_card_details", index=False)

    latest = OUTPUT_DIR / "1688_candidate_potential_review_latest.xlsx"
    with pd.ExcelWriter(latest, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="candidate_summary", index=False)
        details.to_excel(writer, sheet_name="temu_card_details", index=False)

    print(json.dumps({"output": str(output), "latest": str(latest), "rows": len(summary)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
