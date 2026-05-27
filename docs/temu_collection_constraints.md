# Temu Collection Constraints

This document records operational constraints for Temu validation and product-potential analysis.

## Do Not Open Product Detail Pages For Sales Data

Rule confirmed by the user:

```text
Do not enter Temu product detail pages to inspect sales data.
```

Reason:

- Detail-page visits create extra behavioral signals.
- Repeated product-detail entry is more likely to trigger detection or security verification.
- The first-phase workflow only needs search-result cards and the Temu selection assistant panel.

## Allowed Data Sources

Use only data visible or extractable from the Temu search-results/listing page:

- product card title
- product card main image
- product card price
- product card front-end sold text
- product card rating/review text when visible
- product URL and product ID from card links
- Temu selection assistant panel data on the card
- search-result card count after `See more` loading

## Disallowed First-Phase Actions

- Do not click product cards to open detail pages for sales, reviews, or shop data.
- Do not repeatedly open product URLs in new tabs.
- Do not rely on detail-page-only fields for the first-phase model.

## Implementation Rule

Chrome CDP and future RPA scripts should operate on the search-results page only:

```text
search Temu keyword
  -> load more with See more
  -> parse visible product cards and assistant panels
  -> export JSON/HTML
  -> stop
```

If a required field is unavailable on the listing page, mark it as missing and continue instead of opening product detail pages.
