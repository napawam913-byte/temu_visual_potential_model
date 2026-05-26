from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .schema import LABEL_CANDIDATES
from .utils import parse_numeric_series


@dataclass
class LabelResult:
    labels: pd.Series
    valid_mask: pd.Series
    source_column: str
    threshold: float
    top_quantile: float
    positive_count: int
    total_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "label_name": "high_potential",
            "source_column": self.source_column,
            "rule": f"{self.source_column} >= quantile({self.top_quantile})",
            "top_quantile": self.top_quantile,
            "threshold": self.threshold,
            "positive_count": self.positive_count,
            "total_count": self.total_count,
            "fallback_order": LABEL_CANDIDATES,
        }


def build_high_potential_label(
    df: pd.DataFrame,
    top_quantile: float = 0.8,
    min_rows: int = 10,
) -> LabelResult:
    if not 0 < top_quantile < 1:
        raise ValueError("top_quantile must be between 0 and 1.")

    selected_column = None
    selected_values = None
    for column in LABEL_CANDIDATES:
        if column not in df.columns:
            continue
        values = parse_numeric_series(df[column], index=df.index)
        non_null = values.dropna()
        if len(non_null) >= min_rows and non_null.nunique() >= 2:
            selected_column = column
            selected_values = values
            break

    if selected_column is None or selected_values is None:
        raise ValueError(
            "No usable label source found. Expected one of: "
            + ", ".join(LABEL_CANDIDATES)
        )

    valid_mask = selected_values.notna()
    threshold = float(selected_values.loc[valid_mask].quantile(top_quantile))
    labels = (selected_values >= threshold).astype("Int64")
    labels.loc[~valid_mask] = pd.NA

    valid_labels = labels.loc[valid_mask].astype(int)
    return LabelResult(
        labels=valid_labels,
        valid_mask=valid_mask,
        source_column=selected_column,
        threshold=threshold,
        top_quantile=top_quantile,
        positive_count=int(valid_labels.sum()),
        total_count=int(valid_mask.sum()),
    )


def labels_from_saved_config(
    df: pd.DataFrame,
    label_config: dict[str, object] | None,
) -> pd.Series | None:
    if not label_config:
        return None
    source_column = str(label_config.get("source_column", ""))
    threshold = label_config.get("threshold")
    if not source_column or source_column not in df.columns or threshold is None:
        return None
    values = parse_numeric_series(df[source_column], index=df.index)
    labels = (values >= float(threshold)).astype("Int64")
    labels.loc[values.isna()] = pd.NA
    return labels
