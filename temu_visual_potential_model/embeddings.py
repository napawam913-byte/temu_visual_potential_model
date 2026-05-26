from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from tqdm import tqdm

from .config import EMBEDDING_CACHE_DIR
from .utils import sha1_text


class ClipInstallError(RuntimeError):
    pass


class OpenCLIPEmbedder:
    def __init__(
        self,
        model_name: str = "ViT-B-32",
        pretrained: str = "laion2b_s34b_b79k",
        device: str = "auto",
    ) -> None:
        try:
            import open_clip
            import torch
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise ClipInstallError(
                "open_clip_torch and torch are required for real embeddings. "
                "Install with: pip install torch torchvision open_clip_torch"
            ) from exc

        self.torch = torch
        self.open_clip = open_clip
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.model_name = model_name
        self.pretrained = pretrained

        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            model_name,
            pretrained=pretrained,
        )
        self.model.to(self.device)
        self.model.eval()
        self.tokenizer = open_clip.get_tokenizer(model_name)

        with torch.no_grad():
            dummy = self.tokenizer([""]).to(self.device)
            encoded = self.model.encode_text(dummy)
        self.embedding_dim = int(encoded.shape[-1])

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        outputs: list[np.ndarray] = []
        with self.torch.no_grad():
            for start in tqdm(range(0, len(texts), batch_size), desc="Embedding titles"):
                batch = texts[start : start + batch_size]
                tokens = self.tokenizer(batch).to(self.device)
                features = self.model.encode_text(tokens)
                features = features / features.norm(dim=-1, keepdim=True)
                outputs.append(features.cpu().numpy().astype(np.float32))
        return np.vstack(outputs)

    def embed_images(self, image_paths: list[str | None], batch_size: int = 32) -> np.ndarray:
        result = np.zeros((len(image_paths), self.embedding_dim), dtype=np.float32)
        valid_tensors = []
        valid_indices = []

        for index, image_path in enumerate(image_paths):
            if not image_path:
                continue
            path = Path(image_path)
            if not path.exists():
                continue
            try:
                image = Image.open(path).convert("RGB")
                valid_tensors.append(self.preprocess(image))
                valid_indices.append(index)
            except Exception:
                continue

        with self.torch.no_grad():
            for start in tqdm(
                range(0, len(valid_tensors), batch_size),
                desc="Embedding images",
            ):
                tensors = valid_tensors[start : start + batch_size]
                indices = valid_indices[start : start + batch_size]
                batch = self.torch.stack(tensors).to(self.device)
                features = self.model.encode_image(batch)
                features = features / features.norm(dim=-1, keepdim=True)
                result[indices, :] = features.cpu().numpy().astype(np.float32)

        return result


class ZeroEmbedder:
    def __init__(self, embedding_dim: int = 512) -> None:
        self.embedding_dim = embedding_dim

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        return np.zeros((len(texts), self.embedding_dim), dtype=np.float32)

    def embed_images(self, image_paths: list[str | None], batch_size: int = 32) -> np.ndarray:
        return np.zeros((len(image_paths), self.embedding_dim), dtype=np.float32)


def create_embedder(
    embedding_mode: str,
    model_name: str,
    pretrained: str,
    device: str,
    expected_embedding_dim: int | None = None,
):
    if embedding_mode == "zero":
        return ZeroEmbedder(embedding_dim=expected_embedding_dim or 512)
    if embedding_mode == "open_clip":
        return OpenCLIPEmbedder(model_name=model_name, pretrained=pretrained, device=device)
    raise ValueError(f"Unsupported embedding mode: {embedding_mode}")


def _load_cached_embeddings(
    cache_dir: Path,
    keys: list[str],
    embedding_dim: int,
) -> tuple[np.ndarray, list[int], list[str]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    result = np.zeros((len(keys), embedding_dim), dtype=np.float32)
    missing_indices: list[int] = []
    missing_keys: list[str] = []

    for index, key in enumerate(keys):
        path = cache_dir / f"{key}.npy"
        if path.exists():
            result[index, :] = np.load(path)
        else:
            missing_indices.append(index)
            missing_keys.append(key)
    return result, missing_indices, missing_keys


def embed_texts_with_cache(
    embedder,
    texts: list[str],
    cache_root: Path = EMBEDDING_CACHE_DIR,
    model_key: str = "open_clip",
    batch_size: int = 32,
) -> np.ndarray:
    keys = [sha1_text(f"{model_key}|text|{text}") for text in texts]
    cache_dir = cache_root / "text"
    result, missing_indices, missing_keys = _load_cached_embeddings(
        cache_dir,
        keys,
        embedder.embedding_dim,
    )
    if missing_indices:
        missing_texts = [texts[index] for index in missing_indices]
        vectors = embedder.embed_texts(missing_texts, batch_size=batch_size)
        for local_index, vector in enumerate(vectors):
            global_index = missing_indices[local_index]
            key = missing_keys[local_index]
            result[global_index, :] = vector
            np.save(cache_dir / f"{key}.npy", vector)
    return result


def embed_images_with_cache(
    embedder,
    image_paths: list[str | None],
    cache_root: Path = EMBEDDING_CACHE_DIR,
    model_key: str = "open_clip",
    batch_size: int = 32,
) -> np.ndarray:
    key_inputs = [str(path) if path else "" for path in image_paths]
    keys = [sha1_text(f"{model_key}|image|{value}") for value in key_inputs]
    cache_dir = cache_root / "image"
    result, missing_indices, missing_keys = _load_cached_embeddings(
        cache_dir,
        keys,
        embedder.embedding_dim,
    )
    if missing_indices:
        missing_paths = [image_paths[index] for index in missing_indices]
        vectors = embedder.embed_images(missing_paths, batch_size=batch_size)
        for local_index, vector in enumerate(vectors):
            global_index = missing_indices[local_index]
            key = missing_keys[local_index]
            result[global_index, :] = vector
            np.save(cache_dir / f"{key}.npy", vector)
    return result
