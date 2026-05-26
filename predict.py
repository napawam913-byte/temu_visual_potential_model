from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import joblib

from temu_visual_potential_model.config import (
    MODEL_DIR,
    OUTPUT_DIR,
    PROJECT_ROOT,
    ensure_project_dirs,
)
from temu_visual_potential_model.data_io import read_product_table
from temu_visual_potential_model.features import build_feature_frame
from temu_visual_potential_model.labels import labels_from_saved_config
from temu_visual_potential_model.prediction_output import make_prediction_output
from temu_visual_potential_model.utils import ensure_inside_project


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Predict Temu high-potential product probabilities."
    )
    parser.add_argument("--input", required=True, help="Input Excel or CSV file.")
    parser.add_argument("--sheet-name", default=0, help="Excel sheet name or index.")
    parser.add_argument("--model-dir", default=str(MODEL_DIR))
    parser.add_argument("--output", default=None)
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    parser.add_argument("--batch-size", type=int, default=32)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_project_dirs()

    model_dir = Path(args.model_dir)
    model_path = model_dir / "model.pkl"
    feature_columns_path = model_dir / "feature_columns.json"
    label_config_path = model_dir / "label_config.json"

    if not model_path.exists():
        raise FileNotFoundError(f"Model file not found: {model_path}")
    if not feature_columns_path.exists():
        raise FileNotFoundError(f"Feature metadata not found: {feature_columns_path}")

    bundle = joblib.load(model_path)
    pipeline = bundle["pipeline"] if isinstance(bundle, dict) else bundle

    feature_metadata = json.loads(
        feature_columns_path.read_text(encoding="utf-8")
    )
    label_config = None
    if label_config_path.exists():
        label_config = json.loads(label_config_path.read_text(encoding="utf-8"))

    table = read_product_table(args.input, sheet_name=args.sheet_name)
    df = table.df

    X, _ = build_feature_frame(
        df,
        model_name=feature_metadata.get("clip_model", "ViT-B-32"),
        pretrained=feature_metadata.get("clip_pretrained", "laion2b_s34b_b79k"),
        device=args.device,
        embedding_mode=feature_metadata.get("embedding_mode", "open_clip"),
        batch_size=args.batch_size,
        expected_embedding_dim=feature_metadata.get("embedding_dim"),
    )

    feature_columns = feature_metadata["feature_columns"]
    for column in feature_columns:
        if column not in X.columns:
            X[column] = None
    X = X[feature_columns]

    probabilities = pipeline.predict_proba(X)[:, 1]
    labels = labels_from_saved_config(df, label_config) if label_config else None
    output = make_prediction_output(df, probabilities=probabilities, labels=labels)

    if args.output:
        output_path = ensure_inside_project(Path(args.output), PROJECT_ROOT)
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        input_stem = Path(args.input).stem
        output_path = OUTPUT_DIR / f"predictions_{input_stem}_{timestamp}.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_excel(output_path, index=False)

    print(f"Prediction complete: {output_path}")


if __name__ == "__main__":
    main()
