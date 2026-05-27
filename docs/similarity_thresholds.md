# Similarity Thresholds

This file records the first-phase matching rules for judging whether a Temu product is a same-product competitor for a 1688 or external-platform candidate.

## Score Formula

First-phase weighted score:

```text
same_product_score =
  0.45 * image_similarity
+ 0.35 * title_similarity
+ 0.20 * category_similarity
```

The weights are stored in `temu_visual_potential_model/config.py` as `SAME_PRODUCT_SCORE_WEIGHTS`.

## Thresholds

| Score range | Meaning | Action |
| --- | --- | --- |
| `>= 0.90` | Highly suspected same product / strong competitor | Count as `temu_same_product_count`; avoid direct competition unless there is clear differentiation or margin. |
| `0.85 - 0.90` | Possible same product | Send to Codex/human review or stricter image inspection. |
| `0.75 - 0.85` | Similar product / same use case | Count as `temu_similar_product_count`; use for competition and demand analysis. |
| `0.55 - 0.75` | Same category demand, not necessarily same product | Count as related demand only. |
| `< 0.55` | Weak or unrelated | Do not count as direct competition. |

User decision: **highly suspected same product / strong competitor starts at `same_product_score >= 0.90`**.

## Notes

- The `0.90` threshold is intentionally strict to avoid over-counting weakly similar products as direct competitors.
- Similarity scores should be calibrated later with a labeled test set from Temu and 1688 pairs.
- Codex should only review products in the uncertain zone or cases where title, image, and category disagree.
