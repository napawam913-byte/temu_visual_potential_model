function normalizeText(value) {
  return String(value || "").replace(/[\u200B-\u200D\uFEFF]/g, "").replace(/\s+/g, " ").trim();
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isVisible(el) {
  const rect = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return rect.width > 20 && rect.height > 14 && style.display !== "none" && style.visibility !== "hidden";
}

function extractJsonObjectAfterKey(text, key) {
  const keyIndex = text.indexOf(key);
  if (keyIndex < 0) return null;
  const start = text.indexOf("{", keyIndex);
  if (start < 0) return null;
  let depth = 0;
  let inString = false;
  let escaped = false;
  for (let i = start; i < text.length; i += 1) {
    const char = text[i];
    if (inString) {
      if (escaped) {
        escaped = false;
      } else if (char === "\\") {
        escaped = true;
      } else if (char === '"') {
        inString = false;
      }
      continue;
    }
    if (char === '"') {
      inString = true;
    } else if (char === "{") {
      depth += 1;
    } else if (char === "}") {
      depth -= 1;
      if (depth === 0) return text.slice(start, i + 1);
    }
  }
  return null;
}

function collectFilterCategories() {
  const html = document.documentElement.innerHTML;
  const objectText = extractJsonObjectAfterKey(html, '"completeFilter"');
  if (!objectText) return [];
  try {
    const completeFilter = JSON.parse(objectText);
    const filterGroup = (completeFilter.filterList || []).find((group) => {
      const name = normalizeText(group.sideName || group.name).toLowerCase();
      return name === "category";
    });
    return (filterGroup?.filterList || [])
      .map((item) => ({
        name: normalizeText(item.name),
        parent: "Temu筛选类目",
        path: `Temu筛选类目/${normalizeText(item.name)}`,
        level: 2,
        filter_id: normalizeText(item.filter),
        source_type: "filter_category",
      }))
      .filter((item) => item.name);
  } catch {
    return [];
  }
}

function findCategoriesButton() {
  const candidates = Array.from(document.querySelectorAll('button, [role="button"], div, span'))
    .filter(isVisible)
    .map((el) => ({ el, text: normalizeText(el.innerText || el.textContent || el.getAttribute("aria-label")) }))
    .filter((item) => /^Categories\b/i.test(item.text));
  return candidates[0]?.el || null;
}

async function openCategoriesMenu() {
  const button = findCategoriesButton();
  if (!button) return false;
  button.click();
  await sleep(800);
  return true;
}

function collectVisibleMenuCategories() {
  const roots = Array.from(document.querySelectorAll("div, section, nav, aside"))
    .filter(isVisible)
    .map((el) => {
      const rect = el.getBoundingClientRect();
      const text = (el.innerText || el.textContent || "").trim();
      return { el, rect, text };
    })
    .filter((item) => {
      const text = item.text;
      if (text.length < 80 || text.length > 5000) return false;
      const signalCount = [
        "Featured",
        "Pet Supplies",
        "Home & Kitchen",
        "Women's Clothing",
        "Men's Shoes",
        "Sports & Outdoors",
        "Beauty & Health",
      ].filter((word) => text.includes(word)).length;
      return signalCount >= 2 && item.rect.top < 180;
    })
    .sort((a, b) => b.rect.width * b.rect.height - a.rect.width * a.rect.height);

  const menu = roots[0];
  if (!menu) return [];

  const blocked = new Set(["Categories", "Open in new tab.", "HOT"]);
  const lines = menu.text
    .split(/\n+/)
    .map(normalizeText)
    .filter((line) => line && !blocked.has(line) && line.length <= 80)
    .filter((line) => !/^\d+$/.test(line));

  const unique = [];
  const seen = new Set();
  for (const line of lines) {
    const key = line.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    unique.push({
      name: line,
      parent: "Temu类目菜单",
      path: `Temu类目菜单/${line}`,
      level: 2,
      source_type: "category_menu",
    });
  }
  return unique;
}

function uniqueCategories(categories) {
  const seen = new Set();
  const result = [];
  for (const item of categories) {
    const key = `${item.source_type}|${item.parent}|${item.name}`.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(item);
  }
  return result;
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type !== "collectTemuCategories") return false;
  (async () => {
    await openCategoriesMenu();
    const categories = uniqueCategories([...collectVisibleMenuCategories(), ...collectFilterCategories()]);
    sendResponse({
      source: "temu_category_collector",
      page_url: location.href,
      search_keyword: new URL(location.href).searchParams.get("search_key") || "",
      categories,
    });
  })();
  return true;
});
