from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


REQUIRED_KEYS = {
    "row_index",
    "product_id",
    "opportunity_label",
    "opportunity_score",
    "tier",
    "demand_signal",
    "trend_signal",
    "competition_signal",
    "saturation_risk",
    "quality_risk",
    "reason",
}


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number} invalid JSON: {exc}") from exc
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label-dir", required=True)
    parser.add_argument("--expected-total", type=int, default=10000)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    label_dir = Path(args.label_dir)
    all_rows = []
    errors = []
    for path in sorted(label_dir.glob("labels_*.jsonl")):
        try:
            rows = read_jsonl(path)
        except Exception as exc:
            errors.append(str(exc))
            continue
        for row in rows:
            missing = REQUIRED_KEYS - set(row)
            if missing:
                errors.append(f"{path}: row {row.get('row_index')} missing {sorted(missing)}")
            all_rows.append(row)

    frame = pd.DataFrame(all_rows)
    if frame.empty:
        errors.append("No labels found.")
    else:
        duplicate_count = frame["row_index"].duplicated().sum()
        if duplicate_count:
            errors.append(f"Duplicate row_index count: {duplicate_count}")
        if len(frame) != args.expected_total:
            errors.append(f"Expected {args.expected_total} rows, found {len(frame)}")
        invalid_labels = sorted(set(frame["opportunity_label"].dropna()) - {0, 1})
        if invalid_labels:
            errors.append(f"Invalid opportunity_label values: {invalid_labels}")
        bad_scores = frame[
            (pd.to_numeric(frame["opportunity_score"], errors="coerce") < 0)
            | (pd.to_numeric(frame["opportunity_score"], errors="coerce") > 100)
        ]
        if len(bad_scores):
            errors.append(f"Invalid opportunity_score rows: {len(bad_scores)}")

    if args.output and not frame.empty:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        frame.sort_values("row_index").to_csv(output, index=False, encoding="utf-8-sig")

    print(json.dumps({"rows": len(frame), "errors": errors}, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
