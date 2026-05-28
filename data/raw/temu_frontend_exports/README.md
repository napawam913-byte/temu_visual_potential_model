# Temu Frontend Exports

Put CSV or JSONL files exported by the Chrome extension here.

Expected source:
`D:\learning\temu_visual_potential_model\temu采集\browser_extension\temu_frontend_collector`

Recommended exports:

- `temu-unified-flat-*.csv` for Excel checks and quick model ingestion.
- `temu-unified-schema-*.jsonl` for preserving the full unified data structure.
- `temu-data-*.csv` only when backward compatibility with the older raw export is needed.

This directory is for raw local collection files. Exported CSV/JSONL/XLSX files are intentionally ignored by Git unless they are promoted into a curated dataset.
