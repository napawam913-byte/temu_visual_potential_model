from __future__ import annotations

import numpy as np
import pandas as pd


def recommendation_from_probability(probability: float) -> str:
    if probability >= 0.8:
        return "重点验证"
    if probability >= 0.6:
        return "候选观察"
    if probability >= 0.4:
        return "低优先级"
    return "暂不优先"


def _series_or_blank(df: pd.DataFrame, column: str) -> pd.Series:
    if column in df.columns:
        return df[column]
    return pd.Series("", index=df.index)


def make_prediction_output(
    df: pd.DataFrame,
    probabilities,
    labels: pd.Series | None = None,
) -> pd.DataFrame:
    probability_series = pd.Series(probabilities, index=df.index).astype(float)
    rank = probability_series.rank(method="first", ascending=False).astype(int)

    if labels is None:
        label_values = pd.Series(pd.NA, index=df.index, dtype="Int64")
    else:
        label_values = labels.reindex(df.index)

    output = pd.DataFrame(
        {
            "商品ID": _series_or_blank(df, "product_id"),
            "商品标题（英文）": _series_or_blank(df, "title_en"),
            "商品主图": _series_or_blank(df, "main_image"),
            "周销量": _series_or_blank(df, "weekly_sales"),
            "high_potential_label": label_values,
            "predicted_high_potential_probability": np.round(probability_series, 6),
            "prediction_rank": rank,
            "recommendation": probability_series.apply(recommendation_from_probability),
        }
    )
    return output.sort_values("prediction_rank").reset_index(drop=True)
