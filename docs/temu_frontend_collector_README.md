# Temu Frontend Collector

This folder contains the Chrome extension used to collect Temu frontend listing data for the product opportunity model.

## Folder Layout

- `temu采集/browser_extension/temu_frontend_collector/`: unpacked Chrome extension source.
- `temu采集/browser_extension/temu_frontend_collector/manifest.json`: Chrome MV3 manifest.
- `temu采集/browser_extension/temu_frontend_collector/content.js`: page parser, assistant panel parser, unified schema exporter, and competition context builder.
- `temu采集/browser_extension/temu_frontend_collector/panel.css`: floating panel styles.
- `temu采集/browser_extension/temu_frontend_collector/blacklist.json`: optional blacklist data.
- `temu采集/browser_extension/temu_frontend_collector/icons/`: extension icons.

## How To Load

1. Open Chrome extension page: `chrome://extensions/`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select this folder:
   `D:\learning\temu_visual_potential_model\temu采集\browser_extension\temu_frontend_collector`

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

If assistant fields such as weekly sales, monthly sales, supply price, rating, or shop type are empty, reload the unpacked extension and refresh the Temu page before exporting again. The collector injects a small `document_start` hook for `Temu选品助手` closed shadow DOM, then uses DOM proximity and on-screen geometry to match assistant blocks back to product cards. The hook only works for assistant cards created after the page refresh.

The schema export also includes a low-competition high-GMV signal. It estimates page/category GMV from assistant total sales when available, otherwise from `front_sold_num * price`, then compares that demand pool against same/similar/related competitor counts.

## Data Purpose

This collector is the first Temu frontend data source for the opportunity model. It captures listing, sales, price, assistant panel, shop, category, promotion, and page-level competition signals. These records are exported in the unified cross-platform listing schema before vector matching and model scoring.
