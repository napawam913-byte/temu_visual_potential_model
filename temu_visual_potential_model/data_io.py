from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .schema import ALIAS_TO_CANONICAL, normalize_name


@dataclass
class ProductTable:
    df: pd.DataFrame
    original_columns: list[str]
    column_mapping: dict[str, str]
    header_row_index: int


def _looks_like_excel(path: Path) -> bool:
    with path.open("rb") as file:
        magic = file.read(8)
    return magic.startswith(b"PK") or magic.startswith(b"\xd0\xcf\x11\xe0")


def _read_raw_excel(path: Path, sheet_name: str | int) -> pd.DataFrame:
    return pd.read_excel(
        path,
        sheet_name=sheet_name,
        header=None,
        dtype=object,
        engine="openpyxl",
    )


def _read_raw_csv(path: Path) -> pd.DataFrame:
    encodings = ["utf-8-sig", "utf-8", "gb18030", "latin1"]
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return pd.read_csv(path, header=None, dtype=object, encoding=encoding)
        except Exception as exc:  # pragma: no cover - diagnostic path
            last_error = exc
    raise ValueError(f"Could not read CSV file {path}: {last_error}") from last_error


def _read_raw_table(path: Path, sheet_name: str | int) -> pd.DataFrame:
    if _looks_like_excel(path):
        return _read_raw_excel(path, sheet_name)
    return _read_raw_csv(path)


def _stringify_header(value: Any, position: int) -> str:
    if value is None or pd.isna(value):
        return f"unnamed_{position}"
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return f"unnamed_{position}"
    return text


def _dedupe_columns(columns: list[str]) -> list[str]:
    counts: dict[str, int] = {}
    result: list[str] = []
    for column in columns:
        counts[column] = counts.get(column, 0) + 1
        if counts[column] == 1:
            result.append(column)
        else:
            result.append(f"{column}__{counts[column]}")
    return result


def _detect_header_row(raw: pd.DataFrame, max_scan_rows: int = 20) -> int:
    best_row = 0
    best_score = -1
    scan_count = min(max_scan_rows, len(raw))

    for row_index in range(scan_count):
        row = raw.iloc[row_index]
        matched = {
            ALIAS_TO_CANONICAL[normalize_name(value)]
            for value in row
            if normalize_name(value) in ALIAS_TO_CANONICAL
        }
        score = len(matched)
        if score > best_score:
            best_score = score
            best_row = row_index

    return best_row


def _apply_column_aliases(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    new_columns: list[str] = []
    mapping: dict[str, str] = {}
    used: dict[str, int] = {}

    for original in df.columns:
        normalized = normalize_name(original)
        canonical = ALIAS_TO_CANONICAL.get(normalized)
        if canonical:
            used[canonical] = used.get(canonical, 0) + 1
            if used[canonical] == 1:
                new_name = canonical
                mapping[str(original)] = canonical
            else:
                new_name = f"{canonical}__duplicate_{used[canonical]}"
        else:
            new_name = str(original)
        new_columns.append(new_name)

    renamed = df.copy()
    renamed.columns = new_columns
    return renamed, mapping


def _coerce_sheet_name(sheet_name: str | int) -> str | int:
    if isinstance(sheet_name, int):
        return sheet_name
    if str(sheet_name).isdigit():
        return int(sheet_name)
    return sheet_name


def read_product_table(path: str | Path, sheet_name: str | int = 0) -> ProductTable:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    raw = _read_raw_table(path, _coerce_sheet_name(sheet_name))
    raw = raw.dropna(how="all").dropna(axis=1, how="all")
    if raw.empty:
        raise ValueError(f"No rows found in {path}")

    header_row_index = _detect_header_row(raw)
    header_values = [
        _stringify_header(value, index)
        for index, value in enumerate(raw.iloc[header_row_index].tolist())
    ]
    columns = _dedupe_columns(header_values)

    df = raw.iloc[header_row_index + 1 :].copy()
    df.columns = columns
    df = df.dropna(how="all").reset_index(drop=True)
    original_columns = list(df.columns)
    df, mapping = _apply_column_aliases(df)

    return ProductTable(
        df=df,
        original_columns=original_columns,
        column_mapping=mapping,
        header_row_index=header_row_index,
    )
