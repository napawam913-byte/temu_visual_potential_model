from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import EMBEDDING_CACHE_DIR, IMAGE_CACHE_DIR
from .embeddings import create_embedder, embed_images_with_cache, embed_texts_with_cache
from .images import cache_main_images
from .schema import CATEGORICAL_FEATURES, NUMERIC_FEATURES
from .utils import parse_date_series, parse_numeric_series


def prepare_tabular_features(df: pd.DataFrame) -> pd.DataFrame:
    features = pd.DataFrame(index=df.index)

    for column in NUMERIC_FEATURES:
        if column == "listed_days":
            continue
        features[column] = parse_numeric_series(df.get(column), index=df.index)

    listed = parse_date_series(df.get("listed_time"), index=df.index)
    collected = parse_date_series(df.get("collected_time"), index=df.index)
    today = pd.Timestamp.now().normalize()
    reference = collected.fillna(today)
    reference = reference.where((listed.isna()) | (reference >= listed), today)
    listed_days = (reference - listed).dt.days
    features["listed_days"] = listed_days.clip(lower=0).astype(float)

    front_category = df.get("front_category_en")
    backend_category = df.get("backend_category")
    if front_category is not None:
        category = front_category.copy()
        if backend_category is not None:
            category = category.fillna(backend_category)
    elif backend_category is not None:
        category = backend_category.copy()
    else:
        category = pd.Series("unknown", index=df.index)

    features["category"] = category.fillna("unknown").astype(str)
    if "shop_type" in df.columns:
        features["shop_type"] = df["shop_type"].fillna("unknown").astype(str)
    else:
        features["shop_type"] = "unknown"

    return features


def _embedding_columns(prefix: str, dimension: int) -> list[str]:
    return [f"{prefix}_{index:03d}" for index in range(dimension)]


def _as_embedding_frame(
    values: np.ndarray,
    prefix: str,
    index: pd.Index,
) -> pd.DataFrame:
    columns = _embedding_columns(prefix, values.shape[1])
    return pd.DataFrame(values, columns=columns, index=index)


def build_feature_frame(
    df: pd.DataFrame,
    model_name: str = "ViT-B-32",
    pretrained: str = "laion2b_s34b_b79k",
    device: str = "auto",
    embedding_mode: str = "open_clip",
    batch_size: int = 32,
    expected_embedding_dim: int | None = None,
    image_cache_dir: Path = IMAGE_CACHE_DIR,
    embedding_cache_dir: Path = EMBEDDING_CACHE_DIR,
) -> tuple[pd.DataFrame, dict[str, object]]:
    tabular = prepare_tabular_features(df)
    image_info = cache_main_images(df, cache_dir=image_cache_dir)

    embedder = create_embedder(
        embedding_mode=embedding_mode,
        model_name=model_name,
        pretrained=pretrained,
        device=device,
        expected_embedding_dim=expected_embedding_dim,
    )

    model_key = f"{embedding_mode}|{model_name}|{pretrained}|dim={embedder.embedding_dim}"
    titles = df.get("title_en", pd.Series("", index=df.index)).fillna("").astype(str).tolist()
    image_paths = image_info["image_path"].tolist()

    title_embeddings = embed_texts_with_cache(
        embedder,
        titles,
        cache_root=embedding_cache_dir,
        model_key=model_key,
        batch_size=batch_size,
    )
    image_embeddings = embed_images_with_cache(
        embedder,
        image_paths,
        cache_root=embedding_cache_dir,
        model_key=model_key,
        batch_size=batch_size,
    )

    image_frame = _as_embedding_frame(image_embeddings, "image_emb", df.index)
    title_frame = _as_embedding_frame(title_embeddings, "title_emb", df.index)
    availability = image_info[["main_image_available"]].astype(float)

    features = pd.concat([tabular, availability, image_frame, title_frame], axis=1)
    feature_columns = features.columns.tolist()

    metadata: dict[str, object] = {
        "feature_columns": feature_columns,
        "numeric_features": [
            column for column in feature_columns if column not in CATEGORICAL_FEATURES
        ],
        "categorical_features": CATEGORICAL_FEATURES,
        "image_embedding_features": image_frame.columns.tolist(),
        "title_embedding_features": title_frame.columns.tolist(),
        "embedding_dim": embedder.embedding_dim,
        "embedding_mode": embedding_mode,
        "clip_model": model_name,
        "clip_pretrained": pretrained,
    }
    return features, metadata
