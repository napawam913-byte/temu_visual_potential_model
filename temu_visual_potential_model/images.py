from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import mimetypes
import re
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests
from tqdm import tqdm

from .config import IMAGE_CACHE_DIR
from .utils import safe_identifier, sha1_text


URL_RE = re.compile(r"https?://[^\s,;，；]+", re.IGNORECASE)


def first_url(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    match = URL_RE.search(text)
    return match.group(0) if match else None


def _extension_from_response(url: str, response: requests.Response) -> str:
    content_type = response.headers.get("content-type", "").split(";")[0].strip()
    extension = mimetypes.guess_extension(content_type) if content_type else None
    if extension:
        return ".jpg" if extension == ".jpe" else extension

    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}:
        return suffix
    return ".jpg"


def download_image(
    url: str | None,
    product_id: object,
    cache_dir: Path = IMAGE_CACHE_DIR,
    timeout: int = 20,
    session: requests.Session | None = None,
) -> tuple[Path | None, str]:
    if not url:
        return None, "missing_url"

    cache_dir.mkdir(parents=True, exist_ok=True)
    product_key = safe_identifier(product_id, fallback="product")
    url_hash = sha1_text(url)[:16]
    existing = list(cache_dir.glob(f"{product_key}_{url_hash}.*"))
    if existing:
        return existing[0], "cached"

    client = session or requests.Session()
    headers = {"User-Agent": "Mozilla/5.0 temu-visual-potential-model/0.1"}

    try:
        response = client.get(url, timeout=timeout, headers=headers)
        response.raise_for_status()
        extension = _extension_from_response(url, response)
        image_path = cache_dir / f"{product_key}_{url_hash}{extension}"
        image_path.write_bytes(response.content)
        return image_path, "downloaded"
    except Exception as exc:  # pragma: no cover - depends on network
        return None, f"download_failed: {exc}"


def cache_main_images(
    df: pd.DataFrame,
    cache_dir: Path = IMAGE_CACHE_DIR,
    timeout: int = 20,
    max_workers: int = 16,
) -> pd.DataFrame:
    rows: list[dict[str, object] | None] = [None] * len(df)

    def fetch(position: int, index, row: pd.Series) -> tuple[int, dict[str, object]]:
        session = requests.Session()
        url = first_url(row.get("main_image"))
        image_path, status = download_image(
            url=url,
            product_id=row.get("product_id", index),
            cache_dir=cache_dir,
            timeout=timeout,
            session=session,
        )
        return position, (
            {
                "image_path": str(image_path) if image_path else None,
                "image_url": url,
                "image_cache_status": status,
                "main_image_available": 1.0 if image_path else 0.0,
            }
        )

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(fetch, position, index, row)
            for position, (index, row) in enumerate(df.iterrows())
        ]
        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc="Caching main images",
        ):
            position, result = future.result()
            rows[position] = result

    return pd.DataFrame(rows, index=df.index)
