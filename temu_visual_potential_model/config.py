from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = PROJECT_ROOT / "cache"
IMAGE_CACHE_DIR = CACHE_DIR / "images"
EMBEDDING_CACHE_DIR = CACHE_DIR / "embeddings"
MODEL_DIR = PROJECT_ROOT / "models"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def ensure_project_dirs() -> None:
    for directory in [
        DATA_DIR,
        IMAGE_CACHE_DIR,
        EMBEDDING_CACHE_DIR,
        MODEL_DIR,
        OUTPUT_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)
