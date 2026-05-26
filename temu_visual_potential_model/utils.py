from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd


def sha1_text(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8", errors="ignore")).hexdigest()


def safe_identifier(value: object, fallback: str = "item") -> str:
    text = str(value).strip() if value is not None else ""
    if text.lower() in {"", "nan", "none", "null"}:
        text = fallback
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", text)
    return text[:80] or fallback


def parse_number(value: object) -> float:
    if value is None:
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)):
        if isinstance(value, float) and math.isnan(value):
            return np.nan
        return float(value)

    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "--"}:
        return np.nan

    multiplier = 1.0
    lowered = text.lower()
    if "万" in text:
        multiplier = 10000.0
    elif "千" in text:
        multiplier = 1000.0
    elif "m" in lowered:
        multiplier = 1000000.0
    elif "k" in lowered:
        multiplier = 1000.0

    cleaned = (
        text.replace(",", "")
        .replace("$", "")
        .replace("￥", "")
        .replace("¥", "")
        .replace("+", "")
        .replace("%", "")
    )
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return np.nan
    return float(match.group(0)) * multiplier


def parse_numeric_series(series: pd.Series | None, index=None) -> pd.Series:
    if series is None:
        return pd.Series(np.nan, index=index)
    return series.apply(parse_number).astype(float)


def parse_date_series(series: pd.Series | None, index=None) -> pd.Series:
    if series is None:
        return pd.Series(pd.NaT, index=index, dtype="datetime64[ns]")

    as_text = series.astype(str).str.strip()
    compact_mask = as_text.str.match(r"^\d{8}$", na=False)

    parsed = pd.to_datetime(series, errors="coerce")
    if compact_mask.any():
        parsed.loc[compact_mask] = pd.to_datetime(
            as_text.loc[compact_mask],
            format="%Y%m%d",
            errors="coerce",
        )
    return parsed


def ensure_inside_project(path: Path, project_root: Path) -> Path:
    resolved = path.resolve()
    project_root = project_root.resolve()
    if project_root not in [resolved, *resolved.parents]:
        raise ValueError(f"Path must stay inside project directory: {resolved}")
    return resolved
