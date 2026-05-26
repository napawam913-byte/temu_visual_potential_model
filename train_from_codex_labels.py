from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split

from temu_visual_potential_model.config import MODEL_DIR, OUTPUT_DIR, ensure_project_dirs
from temu_visual_potential_model.data_io import read_product_table
from temu_visual_potential_model.features import build_feature_frame
from temu_visual_potential_model.modeling import (
    create_lightgbm_pipeline,
    evaluate_classifier,
    feature_importance_frame,
)
from temu_visual_potential_model.prediction_output import make_prediction_output


def read_labels(label_dir: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(label_dir.glob("labels_*.jsonl")):
        with path.open("r", encoding="utf-8-sig") as file:
            for line in file:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    if not rows:
        raise ValueError(f"No label JSONL files found in {label_dir}")
    labels = pd.DataFrame(rows)
    labels["row_index"] = labels["row_index"].astype(int)
    labels["opportunity_label"] = labels["opportunity_label"].astype(int)
    labels["opportunity_score"] = pd.to_numeric(labels["opportunity_score"], errors="coerce")
    return labels.sort_values("row_index").drop_duplicates("row_index", keep="last")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--label-dir", default="data/codex_labeling/labels")
    parser.add_argument("--model-dir", default=str(MODEL_DIR))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    parser.add_argument("--device", default="cpu", choices=["auto", "cpu", "cuda"])
    parser.add_argument("--clip-model", default="ViT-B-32")
    parser.add_argument("--clip-pretrained", default="openai")
    parser.add_argument("--embedding-mode", default="open_clip", choices=["open_clip", "zero"])
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--random-state", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_project_dirs()
    model_dir = Path(args.model_dir)
    output_dir = Path(args.output_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    table = read_product_table(args.input)
    df = table.df.copy()
    df.insert(0, "row_index", df.index)
    labels = read_labels(Path(args.label_dir))
    merged = df.merge(labels, on="row_index", how="inner", suffixes=("", "_label"))
    if merged.empty:
        raise ValueError(f"No labels matched products from {args.input}")
    if len(merged) != len(labels):
        raise ValueError(
            f"Some label rows do not match products: {len(merged)} matched for {len(labels)} labels"
        )

    y = merged["opportunity_label"].astype(int)
    if y.nunique() < 2:
        raise ValueError("Codex labels contain only one class.")

    X, feature_metadata = build_feature_frame(
        merged,
        model_name=args.clip_model,
        pretrained=args.clip_pretrained,
        device=args.device,
        embedding_mode=args.embedding_mode,
        batch_size=args.batch_size,
    )
    X = X[feature_metadata["feature_columns"]]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=args.test_size,
        random_state=args.random_state,
        stratify=y,
    )
    pipeline = create_lightgbm_pipeline(feature_metadata, random_state=args.random_state)
    pipeline.fit(X_train, y_train)

    metrics = evaluate_classifier(pipeline, X_test, y_test)
    probabilities = pipeline.predict_proba(X)[:, 1]

    feature_metadata["label_source"] = "codex_gpt55_opportunity_labels"
    feature_metadata["column_mapping"] = table.column_mapping

    label_config = {
        "label_name": "codex_opportunity_label",
        "source": "Codex GPT-5.5 sub-agent per-row judgment",
        "positive_count": int(y.sum()),
        "labeled_count": int(len(y)),
        "original_product_count": int(len(df)),
        "positive_rate": float(y.mean()),
        "score_column": "opportunity_score",
        "rubric": "data/codex_labeling/LABELING_GUIDE.md",
    }

    joblib.dump(
        {
            "pipeline": pipeline,
            "feature_metadata": feature_metadata,
            "label_config": label_config,
        },
        model_dir / "model.pkl",
    )
    (model_dir / "feature_columns.json").write_text(
        json.dumps(feature_metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (model_dir / "label_config.json").write_text(
        json.dumps(label_config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    feature_importance_frame(pipeline).to_csv(
        output_dir / "feature_importance.csv",
        index=False,
        encoding="utf-8-sig",
    )

    prediction_output = make_prediction_output(
        merged,
        probabilities=probabilities,
        labels=y,
    )
    codex_notes = merged[
        ["product_id", "opportunity_score", "tier", "reason"]
    ].rename(
        columns={
            "opportunity_score": "codex_opportunity_score",
            "tier": "codex_tier",
            "reason": "codex_reason",
        }
    )
    product_id_column = prediction_output.columns[0]
    prediction_output = prediction_output.merge(
        codex_notes,
        left_on=product_id_column,
        right_on="product_id",
        how="left",
    ).drop(columns=["product_id"])
    prediction_output.to_excel(output_dir / "training_predictions.xlsx", index=False)
    labels.to_csv(output_dir / "codex_labels_merged.csv", index=False, encoding="utf-8-sig")

    print("Training complete with Codex opportunity labels.")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"Labels: {len(labels)} rows, positive_rate={y.mean():.4f}")


if __name__ == "__main__":
    main()
