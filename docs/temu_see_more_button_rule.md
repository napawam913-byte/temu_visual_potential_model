# Temu See More Button Rule

Purpose: load more Temu search-result cards before HTML/product analysis.

Current browser automation route: **Chrome CDP** controls the user's real logged-in Chrome profile, so it can use the existing Temu selection assistant extension and visible page state.

## Observed Button HTML

Current observed sample:

```html
<div class="_2ugbvrpI _3E4sGl93 _28_m8Owy R8mNGZXv _2rMaxXAr" aria-label="See more items" tabindex="0" role="button">
  <span class="_3cgghkPI"></span>
  <span class="_3LqgzxHv">
    See more
    <svg class="mcZy82VG" alt="" aria-hidden="true">...</svg>
  </span>
</div>
```

## Stable Matching Rule

Use these signals in priority order:

1. `aria-label="See more items"`
2. `role="button"`
3. visible text exactly equals `See more`
4. approximate visible size around `220 x 52`
5. contains a child span with `See more` and a down-arrow `svg`

Class names such as `_2ugbvrpI`, `_3E4sGl93`, `_3cgghkPI`, and `_3LqgzxHv` should be treated as unstable generated names.

## Click Flow

1. Search Temu keyword and wait for product cards to load.
2. Find the button by DOM:
   - `button, [role="button"], a, div, span`
   - score higher when text is `See more` or aria-label is `See more items`
3. If found but outside the viewport, call `scrollIntoView({ block: "center" })`.
4. Click the center of the button.
5. Wait 3-5 seconds.
6. Repeat up to 4-5 times.
7. Stop immediately if Temu redirects to `bgn_verification.html`.
8. Stop if product card count no longer increases after repeated clicks.

## Image Fallback

If the DOM rule fails:

1. Scroll down in chunks.
2. Screenshot the viewport.
3. Detect a large rounded orange/gray region in the lower half of the page.
4. Match expected button size: width `120-380`, height `32-90`.
5. Click the detected center.

This fallback is only for changed HTML names. DOM matching should remain the primary path.

## Current Test Result

On `collapsible silicone dog bowl`, the loader reached about 240 visible product cards before Temu triggered security verification on further loading.
