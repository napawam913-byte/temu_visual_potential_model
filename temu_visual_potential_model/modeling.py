from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


def _one_hot_encoder() -> OneHotEncoder:
    try:
        return OneHotEncoder(handle_unknown="ignore", sparse_output=True)
    except TypeError:  # pragma: no cover - older sklearn
        return OneHotEncoder(handle_unknown="ignore", sparse=True)


def create_lightgbm_pipeline(
    feature_metadata: dict[str, object],
    random_state: int = 42,
) -> Pipeline:
    try:
        from lightgbm import LGBMClassifier
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "LightGBM is required for training. Install with: pip install lightgbm"
        ) from exc

    numeric_features = list(feature_metadata["numeric_features"])
    categorical_features = list(feature_metadata["categorical_features"])

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "num",
                SimpleImputer(strategy="median"),
                numeric_features,
            ),
            (
                "cat",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("onehot", _one_hot_encoder()),
                    ]
                ),
                categorical_features,
            ),
        ],
        remainder="drop",
    )

    classifier = LGBMClassifier(
        objective="binary",
        n_estimators=500,
        learning_rate=0.03,
        num_leaves=31,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=random_state,
        n_jobs=-1,
        class_weight="balanced",
    )

    return Pipeline(
        steps=[
            ("preprocess", preprocessor),
            ("model", classifier),
        ]
    )


def evaluate_classifier(pipeline: Pipeline, X_test: pd.DataFrame, y_test: pd.Series) -> dict:
    probabilities = pipeline.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)

    if len(set(y_test)) == 2:
        auc = float(roc_auc_score(y_test, probabilities))
    else:
        auc = math.nan

    return {
        "auc": auc,
        "accuracy": float(accuracy_score(y_test, predictions)),
        "precision": float(precision_score(y_test, predictions, zero_division=0)),
        "recall": float(recall_score(y_test, predictions, zero_division=0)),
        "positive_rate": float(np.mean(y_test)),
        "test_rows": int(len(y_test)),
    }


def feature_importance_frame(pipeline: Pipeline) -> pd.DataFrame:
    preprocessor = pipeline.named_steps["preprocess"]
    model = pipeline.named_steps["model"]
    try:
        names = preprocessor.get_feature_names_out()
    except Exception:
        names = [f"feature_{index}" for index in range(len(model.feature_importances_))]

    importance = pd.DataFrame(
        {
            "feature": names,
            "importance": model.feature_importances_,
        }
    )
    return importance.sort_values("importance", ascending=False).reset_index(drop=True)
