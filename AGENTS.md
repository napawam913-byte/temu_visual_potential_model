# AGENTS.md

## Fixed Workflow Rules

This project follows the user's fixed operating rules:

1. Before creating any new file, inspect `D:\learning\temu_visual_potential_model` for obvious junk files.
2. Remove only clearly unrelated junk, such as Python cache folders outside `.venv`, `.pyc` files, `.log` files, temporary files, and duplicate intermediate artifacts that are not needed for training, prediction, audit, or documentation.
3. Do not delete `.venv`, source code, documentation, training labels, model artifacts, official outputs, image/vector caches, or user-provided data unless the user explicitly asks.
4. Keep all generated project artifacts inside `D:\learning\temu_visual_potential_model`.
5. After each completed operation, ask the user whether they need the changes uploaded to Git.
6. GitHub repository: `https://github.com/napawam913-byte/temu_visual_potential_model.git`.

## Project Notes

The project is for Temu product opportunity scoring. It uses pretrained visual/text embeddings plus tabular features and a LightGBM classifier. The current strategy treats "high potential" as a product opportunity judgment, not a simple weekly-sales ranking or CTR prediction.
