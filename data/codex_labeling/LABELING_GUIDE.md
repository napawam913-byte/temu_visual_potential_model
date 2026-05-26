# Codex Opportunity Labeling Guide

Goal: label every product record by human-like Codex judgment, not by a Python rule.

The label should answer:

> Is this product worth prioritizing for listing because it shows demand or early growth while competition/saturation risk appears manageable?

## Required Output Per Row

Write one JSON object per input row:

```json
{
  "row_index": 0,
  "product_id": "606339656966496",
  "opportunity_label": 1,
  "opportunity_score": 78,
  "tier": "A",
  "demand_signal": "strong",
  "trend_signal": "rising",
  "competition_signal": "low_or_unclear",
  "saturation_risk": "medium",
  "quality_risk": "low",
  "reason": "Short Chinese explanation."
}
```

## Label Meaning

- `opportunity_label = 1`: worth prioritizing. The item has clear demand or rising momentum, and does not look heavily saturated/overcrowded from the available record.
- `opportunity_label = 0`: not worth prioritizing now. It is either already too mature/saturated, weak demand, low quality, or competitive with little upside.

## Tier Meaning

- `A`: priority opportunity. Already rising or validated, competition/saturation appears not too bad.
- `B`: watchlist opportunity. Promising, but has one meaningful uncertainty.
- `C`: weak opportunity. Some demand but too mature, risky, or not enough momentum.
- `D`: avoid. Weak sales/trend, poor quality, or likely crowded/low upside.

Usually label `A` and strong `B` as `1`; label `C` and `D` as `0`.

## Judgment Dimensions

Use the fields and helper percentiles as context. Do not mechanically compute a score.

1. Demand: daily/weekly/monthly sales, GMV, total sales.
2. Trend: daily vs weekly average, weekly vs monthly average, recently listed but already selling.
3. Competition scarcity: exact duplicate title/main image counts, category density. If exact duplicates are high or the category is crowded, be stricter.
4. Saturation: very high total sales/reviews/monthly sales can mean the item is already mature. Mature is not bad by itself, but mature plus crowded is not a good opportunity.
5. Quality: rating, review count, shop rating, shop history, follower count.

## Important Distinction

Do not label a product as high opportunity just because it has the highest sales. The target is not "best seller"; it is "worth entering".

Prefer:

- already rising but not obviously crowded
- strong recent sales compared with older sales
- meaningful sales with relatively modest review saturation
- category/product direction that looks validated but not overrun

Penalize:

- high sales but high saturation and many duplicates
- low sales and no momentum
- many competitors with weak sales
- poor rating/shop quality

## Output Rules

- Output JSONL only in the assigned label file.
- One line per input row.
- Preserve every `row_index` and `product_id`.
- Do not skip rows.
- Do not use local LLMs, APIs, or Python rules to assign labels.
- Python may only be used for reading/writing/checking JSON shape, not deciding labels.
