from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split

from temu_visual_potential_model.config import (
    MODEL_DIR,
    OUTPUT_DIR,
    PROJECT_ROOT,
    ensure_project_dirs,
)
from temu_visual_potential_model.data_io import read_product_table
from temu_visual_potential_model.features import build_feature_frame
from temu_visual_potential_model.labels import build_high_potential_label
from temu_visual_potential_model.modeling import (
    create_lightgbm_pipeline,
    evaluate_classifier,
    feature_importance_frame,
)
from temu_visual_potential_model.prediction_output import make_prediction_output
from temu_visual_potential_model.utils import ensure_inside_project


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train a Temu high-potential product proxy classifier."
    )
    parser.add_argument("--input", required=True, help="Input Excel or CSV file.")
    parser.add_argument("--sheet-name", default=0, help="Excel sheet name or index.")
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--top-quantile", type=float, default=0.8)
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    parser.add_argument("--clip-model", default="ViT-B-32")
    parser.add_argument("--clip-pretrained", default="laion2b_s34b_b79k")
    parser.add_argument(
        "--embedding-mode",
        default="open_clip",
        choices=["open_clip", "zero"],
        help="Use zero only for plumbing smoke tests, not for real scoring.",
    )
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--limit", type=int, default=None, help="Optional row limit.")
    parser.add_argument("--model-dir", default=str(MODEL_DIR))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    return parser.parse_args()


def _stratify_or_none(y: pd.Series):
    counts = y.value_counts()
    if len(counts) == 2 and counts.min() >= 2:
        return y
    return None


def main() -> None:
    args = parse_args()
    ensure_project_dirs()

    model_dir = ensure_inside_project(Path(args.model_dir), PROJECT_ROOT)
    output_dir = ensure_inside_project(Path(args.output_dir), PROJECT_ROOT)
    model_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    table = read_product_table(args.input, sheet_name=args.sheet_name)
    df = table.df
    if args.limit:
        df = df.head(args.limit).copy()

    label_result = build_high_potential_label(
        df,
        top_quantile=args.top_quantile,
    )
    train_df = df.loc[label_result.valid_mask].copy()
    y = label_result.labels.loc[train_df.index]

    if y.nunique(dropna=True) < 2:
        raise ValueError(
            "The generated label contains only one class. Add more rows or adjust "
            "--top-quantile."
        )

    X, feature_metadata = build_feature_frame(
        train_df,
        model_name=args.clip_model,
        pretrained=args.clip_pretrained,
        device=args.device,
        embedding_mode=args.embedding_mode,
        batch_size=args.batch_size,
    )

    dropped_leakage_features = []
    if label_result.source_column in feature_metadata["feature_columns"]:
        dropped_leakage_features.append(label_result.source_column)

    if dropped_leakage_features:
        for feature_name in dropped_leakage_features:
            feature_metadata["feature_columns"].remove(feature_name)
            if feature_name in feature_metadata["numeric_features"]:
                feature_metadata["numeric_features"].remove(feature_name)
            if feature_name in feature_metadata["categorical_features"]:
                feature_metadata["categorical_features"].remove(feature_name)
        feature_metadata["dropped_leakage_features"] = dropped_leakage_features

    X = X[feature_metadata["feature_columns"]]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=args.test_size,
        random_state=args.random_state,
        stratify=_stratify_or_none(y),
    )

    pipeline = create_lightgbm_pipeline(feature_metadata, random_state=args.random_state)
    pipeline.fit(X_train, y_train)

    metrics = evaluate_classifier(pipeline, X_test, y_test)
    full_probabilities = pipeline.predict_proba(X)[:, 1]

    label_config = label_result.to_dict()
    label_config["column_mapping"] = table.column_mapping
    label_config["header_row_index"] = table.header_row_index

    feature_metadata["column_mapping"] = table.column_mapping
    feature_metadata["label_source_column"] = label_result.source_column

    bundle = {
        "pipeline": pipeline,
        "feature_metadata": feature_metadata,
        "label_config": label_config,
    }

    model_path = model_dir / "model.pkl"
    feature_columns_path = model_dir / "feature_columns.json"
    label_config_path = model_dir / "label_config.json"

    joblib.dump(bundle, model_path)
    feature_columns_path.write_text(
        json.dumps(feature_metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    label_config_path.write_text(
        json.dumps(label_config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    metrics_path = output_dir / "metrics.json"
    metrics_path.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    importance = feature_importance_frame(pipeline)
    importance_path = output_dir / "feature_importance.csv"
    importance.to_csv(importance_path, index=False, encoding="utf-8-sig")

    prediction_output = make_prediction_output(
        train_df,
        probabilities=full_probabilities,
        labels=y,
    )
    predictions_path = output_dir / "training_predictions.xlsx"
    prediction_output.to_excel(predictions_path, index=False)

    print("Training complete.")
    print(f"Rows used: {len(train_df)}")
    print(f"Label source: {label_result.source_column}")
    print(f"Positive threshold: {label_result.threshold}")
    print(f"AUC: {metrics['auc']}")
    print(f"Accuracy: {metrics['accuracy']}")
    print(f"Precision: {metrics['precision']}")
    print(f"Recall: {metrics['recall']}")
    print(f"Model: {model_path}")
    print(f"Predictions: {predictions_path}")


if __name__ == "__main__":
    main()
