"""
Complete HumanRPA usage example.

Flow:
  1. Open a search page
  2. Human-like idle scroll to simulate reading
  3. Click the search input
  4. Type a keyword with natural keystroke timing
  5. Submit and wait for results
  6. Scroll through results naturally
  7. Extract product data from result cards
  8. Save to JSON

Run:
    python example_rpa.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from datetime import datetime
from pathlib import Path

from human_rpa import HumanRPA, RpaConfig, WindMouseConfig

logger = logging.getLogger(__name__)


# ── Task function (passed to rpa.run_task for auto-retry) ────────────────────


async def scrape_search_results(rpa: HumanRPA) -> list[dict]:
    """
    Example scrape task: search Amazon for a keyword and collect results.
    Adapt selectors to any target site.
    """
    page = rpa.page

    # ── 1. Navigate ───────────────────────────────────────────────────────────
    await rpa.navigate("https://www.amazon.com")

    # ── 2. Glance around — simulate reading the homepage ─────────────────────
    await rpa.think(1.0, 2.5)
    await rpa.scroll("down", amount=random.randint(150, 350))
    await rpa.think(0.5, 1.5)
    await rpa.scroll("up",   amount=random.randint(80,  200))
    await rpa.idle_drift()

    # ── 3. Move to and click the search box ──────────────────────────────────
    await rpa.think(0.3, 0.8)
    await rpa.click("#twotabsearchtextbox")

    # ── 4. Type keyword ───────────────────────────────────────────────────────
    keyword = "mini food bag sealer"
    await rpa.type("#twotabsearchtextbox", keyword, click_first=False)
    await rpa.think(0.4, 0.9)

    # ── 5. Submit (Enter key) ─────────────────────────────────────────────────
    await rpa.press("Enter")
    await page.wait_for_load_state("domcontentloaded")
    await rpa.think(1.5, 3.0)

    # ── 6. Natural scroll through results ────────────────────────────────────
    for _ in range(random.randint(3, 6)):
        await rpa.scroll("down", amount=random.randint(200, 500))
        await rpa.think(0.8, 2.2)

        # Occasionally hover over a product card
        if random.random() < 0.35:
            try:
                await rpa.hover('[data-component-type="s-search-result"]')
                await rpa.think(0.3, 0.8)
            except Exception:
                pass

    # ── 7. Extract product cards ──────────────────────────────────────────────
    products = await page.evaluate("""() => {
        const cards = document.querySelectorAll('[data-component-type="s-search-result"]');
        return [...cards].slice(0, 20).map(card => ({
            asin:   card.getAttribute('data-asin') || '',
            title:  (card.querySelector('h2 a span') || {}).innerText || '',
            price:  (card.querySelector('.a-price .a-offscreen') || {}).innerText || '',
            rating: (card.querySelector('.a-icon-alt') || {}).innerText || '',
            reviews:(card.querySelector('[aria-label*="stars"] + span') || {}).innerText || '',
            url:    (card.querySelector('h2 a') || {}).href || '',
            image:  (card.querySelector('.s-image') || {}).src || '',
        }));
    }""")

    logger.info("Extracted %d products", len(products))

    # ── 8. Screenshot ─────────────────────────────────────────────────────────
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    await rpa.screenshot(f"outputs/search_result_{ts}.png")

    return products


# ── Minimal standalone example (no retry, direct single-page scrape) ─────────


async def simple_example() -> None:
    """
    Bare-minimum example that demonstrates the core API.
    Does NOT hit a real website — uses a local test page.
    """
    cfg = RpaConfig(
        headless=False,
        think_time_min_s=0.8,
        think_time_max_s=2.5,
        random_scroll_on_load=True,
        wind_mouse_cfg=WindMouseConfig(
            gravity=9.0,
            wind=3.0,
            max_step=15.0,
            overshoot_prob=0.35,
        ),
    )

    async with HumanRPA(cfg) as rpa:
        # Navigate
        await rpa.navigate("https://example.com")

        # Natural scroll
        await rpa.scroll("down", amount=200, steps=5)
        await rpa.think(0.5, 1.2)

        # Click a link
        try:
            await rpa.click("a")
        except Exception:
            pass  # example.com may not have a clickable link in the right place

        # Extract data
        title = await rpa.get_text("h1")
        logger.info("Page title: %s", title)

        await rpa.screenshot("outputs/example_screenshot.png")


# ── Full scrape with profile persistence and retry ───────────────────────────


async def full_example() -> None:
    cfg = RpaConfig(
        url="https://www.amazon.com",
        # Persistent profile — reuses cookies / login state across runs
        profile_dir=".runtime/rpa_profile_amazon",
        headless=False,
        think_time_min_s=1.0,
        think_time_max_s=3.5,
        random_scroll_on_load=True,
        idle_move_prob=0.30,
        max_retries=3,
        retry_delay_s=3.0,
        wind_mouse_cfg=WindMouseConfig(
            gravity=9.0,
            wind=3.0,
            max_step=15.0,
            min_wait_ms=2.0,
            max_wait_ms=10.0,
            overshoot_prob=0.35,
            overshoot_min_px=4,
            overshoot_max_px=18,
        ),
        # Optional proxy
        # proxy={"server": "http://proxy-host:8080", "username": "u", "password": "p"},
    )

    Path("outputs").mkdir(exist_ok=True)

    async with HumanRPA(cfg) as rpa:
        # run_task handles retry + re-navigate automatically
        products = await rpa.run_task(scrape_search_results)

    # Save results
    out_path = Path("outputs") / f"products_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_path.write_text(json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved %d products → %s", len(products), out_path)


# ── Entry point ───────────────────────────────────────────────────────────────


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  [%(levelname)-8s]  %(message)s",
    )

    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "simple"

    if mode == "full":
        asyncio.run(full_example())
    else:
        asyncio.run(simple_example())
