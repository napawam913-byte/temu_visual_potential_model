# Temu Frontend Collector

This folder contains the Chrome extension used to collect Temu frontend listing data for the product opportunity model.

## Folder Layout

- `temu_frontend_collector/`: unpacked Chrome extension source.
- `temu_frontend_collector/manifest.json`: Chrome MV3 manifest.
- `temu_frontend_collector/content.js`: page parser, assistant panel parser, unified schema exporter, and competition context builder.
- `temu_frontend_collector/panel.css`: floating panel styles.
- `temu_frontend_collector/blacklist.json`: optional blacklist data.
- `temu_frontend_collector/icons/`: extension icons.

## How To Load

1. Open Chrome extension page: `chrome://extensions/`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select this folder:
   `D:\learning\temu_visual_potential_model\browser_extension\temu_frontend_collector`

## Export Location

Save exported Temu files into:
`D:\learning\temu_visual_potential_model\data\raw\temu_frontend_exports`

Raw exported CSV/JSONL/XLSX files are ignored by Git by default. Keep only stable code, docs, model files, and curated outputs in Git.

## Export Buttons

- `关键词CSV`: keyword frequency and rough demand signals.
- `Temu数据CSV`: backward-compatible raw Temu listing export.
- `Unified CSV`: flat table using the project schema prefixes, such as `platform_listings.*`, `listing_metrics.*`, `listing_images.*`, `listing_embeddings.*`, and `temu_competition_features.*`.
- `Schema JSONL`: one JSON object per listing, preserving the five logical tables from `FULL_PIPELINE_DESIGN.md`.

The extension can collect frontend fields and page-level competition features. Image downloading, image processing, SigLIP/open_clip embeddings, and vector similarity are still handled by the Python pipeline after export.

## Data Purpose

This collector is the first Temu frontend data source for the opportunity model. It captures listing, sales, price, assistant panel, shop, category, promotion, and page-level competition signals. These records are exported in the unified cross-platform listing schema before vector matching and model scoring.
