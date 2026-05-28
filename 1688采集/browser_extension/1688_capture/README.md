# 1688 Supply Pool Capture

This is the copied development extension for manually building a 1688 supply pool. It does not modify the original extension at:

```text
D:\learning\temu_visual_potential_model\1688采集\browser_extension\1688_capture
```

## Workbook Rule

The extension should write durable capture results into one workbook only:

```text
D:\learning\temu_visual_potential_model\workbench\storage\exports\1688_supply_pool.xlsx
```

The backend writes one sheet per date and category:

```text
YYYY-MM-DD_商品类目
```

Example:

```text
2026-05-27_宠物用品
```

If the same 1688 product URL or offer ID is captured again on the same sheet, the row is updated instead of duplicated.

## Workflow

1. Start the workbench backend at `http://127.0.0.1:8000`.
2. Open a 1688 product detail page.
3. Open the extension side panel.
4. Set `采集类目`, for example `宠物用品`.
5. Click `预抓当前页` to preview.
6. Click `加入商品池` to write the product into the single backend workbook.
7. Use `同步总表` only when cached browser rows need to be replayed into the workbook.

The old behavior of downloading a new Excel file for every export is intentionally disabled from the UI.

## Backend Endpoint

The extension posts captures to:

```text
POST http://127.0.0.1:8000/api/sourcing/1688/workbook-capture
```

The response includes:

```text
workbook_path
sheet_name
action
row_number
row_count
```
