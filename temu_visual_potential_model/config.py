from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = PROJECT_ROOT / "cache"
IMAGE_CACHE_DIR = CACHE_DIR / "images"
EMBEDDING_CACHE_DIR = CACHE_DIR / "embeddings"
MODEL_DIR = PROJECT_ROOT / "models"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

SAME_PRODUCT_SCORE_WEIGHTS = {
    "image_similarity": 0.45,
    "title_similarity": 0.35,
    "category_similarity": 0.20,
}

SIMILARITY_THRESHOLDS = {
    "strong_same_product": 0.90,
    "possible_same_product_review": 0.85,
    "similar_product": 0.75,
    "same_category_demand": 0.55,
}


def ensure_project_dirs() -> None:
    for directory in [
        DATA_DIR,
        IMAGE_CACHE_DIR,
        EMBEDDING_CACHE_DIR,
        MODEL_DIR,
        OUTPUT_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)
