const STORAGE_KEY = "temuVisualPotential1688SupplyPool";
const CATEGORY_STORAGE_KEY = "temuVisualPotential1688CaptureCategory";
const DEFAULT_CATEGORY = "宠物用品";
const BACKEND_WORKBOOK_CAPTURE_URL = "http://127.0.0.1:8000/api/sourcing/1688/workbook-capture";
const RETRY_DELAYS_MS = [0, 400, 1200, 2500];

const statusEl = document.getElementById("status");
const previewButtonEl = document.getElementById("previewButton");
const captureButtonEl = document.getElementById("captureButton");
const exportButtonEl = document.getElementById("exportButton");
const clearButtonEl = document.getElementById("clearButton");
const categoryInputEl = document.getElementById("categoryInput");
const previewEl = document.getElementById("preview");
const storedListEl = document.getElementById("storedList");
const itemCountEl = document.getElementById("itemCount");

let latestPayload = null;
let activeCollectToken = 0;

previewButtonEl.addEventListener("click", () => {
  void previewCurrentPage({ reason: "manual" });
});

captureButtonEl.addEventListener("click", async () => {
  setBusy(true);
  setStatus("正在采集当前 1688 商品...", false);

  try {
    const payload = await collectCurrentPageWithRetry();
    payload.category_cn = getCategoryValue();
    const workbookResult = await syncProductToWorkbook(payload);
    const result = await upsertStoredProduct(payload);
    latestPayload = payload;
    renderPreview(payload);
    await refreshStoredList();
    const actionText = result === "updated" ? "已更新商品池" : "已加入商品池";
    setStatus(`${actionText}，并写入总表 ${workbookResult.sheet_name}。`, false);
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "采集失败", true);
  } finally {
    setBusy(false);
  }
});

exportButtonEl.addEventListener("click", async () => {
  try {
    const items = await getStoredProducts();
    if (!items.length) {
      throw new Error("商品池为空，先加入至少 1 条商品。");
    }
    const result = await syncStoredProductsToWorkbook(items);
    setStatus(`已同步 ${result.count} 条缓存商品到总表，最近写入 ${result.sheetName}。`, false);
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "同步失败", true);
  }
});

categoryInputEl.addEventListener("change", () => {
  void saveCategoryValue(getCategoryValue());
});

clearButtonEl.addEventListener("click", async () => {
  const items = await getStoredProducts();
  if (!items.length) {
    setStatus("商品池已经是空的。", false);
    return;
  }
  const confirmed = window.confirm(`确认清空当前暂存的 ${items.length} 条商品吗？`);
  if (!confirmed) {
    return;
  }
  await chrome.storage.local.set({ [STORAGE_KEY]: [] });
  await refreshStoredList();
  setStatus("已清空本地商品池。", false);
});

chrome.runtime.onMessage.addListener((message) => {
  if (message?.type !== "ACTIVE_1688_TAB_CHANGED") return;

  void previewCurrentPage({
    reason: "tab-changed",
    tab: {
      id: message.tabId,
      url: message.url || "",
    },
  });
});

document.addEventListener("DOMContentLoaded", () => {
  void restoreCategoryValue();
  void refreshStoredList();
  void previewCurrentPage({ reason: "init" });
});

async function previewCurrentPage({ reason, tab = null } = {}) {
  const token = Date.now();
  activeCollectToken = token;

  try {
    const payload = await collectCurrentPageWithRetry({ tab, token });
    latestPayload = payload;
    renderPreview(payload);
    const completeText = getCompletionHint(payload);
    setStatus(reason === "manual" ? `已预抓当前页。${completeText}` : `已自动预抓当前 1688 页面。${completeText}`, false);
  } catch (error) {
    if (reason === "tab-changed" || reason === "init") {
      setStatus("请打开 1688 商品详情页，插件会自动预抓数据。", false);
      return;
    }
    setStatus(error instanceof Error ? error.message : "预抓失败", true);
  }
}

async function collectCurrentPageWithRetry({ tab = null, token = null } = {}) {
  const activeTab = tab ?? (await getActiveTab());
  if (!activeTab?.id || !activeTab.url?.includes("1688.com")) {
    throw new Error("请先打开 1688 商品详情页。");
  }

  let lastPayload = null;
  let lastError = null;
  for (const delay of RETRY_DELAYS_MS) {
    if (delay > 0) {
      await new Promise((resolve) => window.setTimeout(resolve, delay));
    }
    if (token && activeCollectToken !== token) {
      throw new Error("已切换到新的页面采集任务。");
    }

    try {
      const payload = await collectFromTab(activeTab.id);
      lastPayload = payload;
      if (isPayloadComplete(payload)) {
        return payload;
      }
    } catch (error) {
      lastError = error;
    }
  }

  if (lastPayload) return lastPayload;
  throw lastError || new Error("当前页面无法采集。");
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab ?? null;
}

async function collectFromTab(tabId) {
  try {
    return await sendCollectMessage(tabId);
  } catch {
    await chrome.scripting.executeScript({ target: { tabId }, files: ["content.js"] });
    return sendCollectMessage(tabId);
  }
}

function sendCollectMessage(tabId) {
  return new Promise((resolve, reject) => {
    chrome.tabs.sendMessage(tabId, { type: "COLLECT_1688_PRODUCT" }, (response) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      if (!response?.ok) {
        reject(new Error(response?.error || "当前页面无法采集。"));
        return;
      }
      resolve(response.payload);
    });
  });
}

function isPayloadComplete(payload) {
  const raw = payload?.raw_data || {};
  return Boolean(payload?.title && (payload?.price || raw.unit_price_with_shipping || payload?.price_range) && payload?.main_image_url);
}

function getCompletionHint(payload) {
  const raw = payload?.raw_data || {};
  const parts = [];
  if (payload?.price || payload?.price_range || raw.goods_price) parts.push("价格");
  if (raw.unit_price_with_shipping) parts.push("含运费单价");
  if (raw.weight_kg) parts.push("重量");
  if (payload?.sku_list?.length) parts.push("SKU");
  return parts.length ? `已抓到：${parts.join("、")}。` : "如果价格或图片为空，可以停留 1-2 秒后再预抓。";
}

async function restoreCategoryValue() {
  const data = await chrome.storage.local.get(CATEGORY_STORAGE_KEY);
  categoryInputEl.value = data[CATEGORY_STORAGE_KEY] || DEFAULT_CATEGORY;
}

async function saveCategoryValue(category) {
  await chrome.storage.local.set({ [CATEGORY_STORAGE_KEY]: category || DEFAULT_CATEGORY });
}

function getCategoryValue() {
  return (categoryInputEl.value || DEFAULT_CATEGORY).trim() || DEFAULT_CATEGORY;
}

async function syncProductToWorkbook(payload) {
  const response = await fetch(BACKEND_WORKBOOK_CAPTURE_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, category_cn: payload.category_cn || getCategoryValue() }),
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`后端总表写入失败，请确认 workbench 后端已启动。${text ? ` ${text}` : ""}`);
  }

  return response.json();
}

async function syncStoredProductsToWorkbook(items) {
  let latest = null;
  for (const item of items) {
    latest = await syncProductToWorkbook(productExportRowToCapturePayload(item));
  }
  return {
    count: items.length,
    sheetName: latest?.sheet_name || "-",
  };
}

function productExportRowToCapturePayload(item) {
  return {
    offer_id: item.product_id_1688 || "",
    product_url: item.product_url_1688 || "",
    title: item.title_cn || "",
    main_image_url: item.main_image_url || "",
    price: Number(item.supply_price_min_cny) || null,
    price_range: buildPriceRangeText(item),
    moq: Number(item.moq) || null,
    shop_name: item.shop_name || "",
    shop_url: item.shop_url || "",
    category_cn: item.category_cn || getCategoryValue(),
    sku_list: safeJsonParse(item.sku_json, []),
    captured_at: item.captured_at || new Date().toISOString().slice(0, 19).replace("T", " "),
    raw_data: safeJsonParse(item.raw_json, {}),
  };
}

function buildPriceRangeText(item) {
  if (item.supply_price_min_cny && item.supply_price_max_cny && item.supply_price_min_cny !== item.supply_price_max_cny) {
    return `¥${item.supply_price_min_cny}-${item.supply_price_max_cny}`;
  }
  return item.supply_price_min_cny ? `¥${item.supply_price_min_cny}` : "";
}

function safeJsonParse(value, fallback) {
  try {
    return value ? JSON.parse(value) : fallback;
  } catch {
    return fallback;
  }
}

async function getStoredProducts() {
  const data = await chrome.storage.local.get(STORAGE_KEY);
  return Array.isArray(data[STORAGE_KEY]) ? data[STORAGE_KEY] : [];
}

async function upsertStoredProduct(payload) {
  const items = await getStoredProducts();
  const row = normalizeProductForExport(payload);
  const key = row.product_url_1688 || row.product_id_1688;
  const index = items.findIndex((item) => {
    const itemKey = item.product_url_1688 || item.product_id_1688;
    return itemKey && itemKey === key;
  });

  if (index >= 0) {
    items[index] = row;
    await chrome.storage.local.set({ [STORAGE_KEY]: items });
    return "updated";
  }

  items.push(row);
  await chrome.storage.local.set({ [STORAGE_KEY]: items });
  return "inserted";
}

async function refreshStoredList() {
  const items = await getStoredProducts();
  itemCountEl.textContent = String(items.length);

  if (!items.length) {
    storedListEl.hidden = true;
    storedListEl.innerHTML = "";
    return;
  }

  storedListEl.hidden = false;
  const latest = items.slice(-4).reverse();
  storedListEl.innerHTML = latest
    .map((item) => {
      return `
        <article class="stored-item">
          ${item.main_image_url ? `<img src="${escapeHtml(item.main_image_url)}" alt="">` : ""}
          <div>
            <div class="stored-title">${escapeHtml(item.title_cn || "1688 商品")}</div>
            <div class="stored-meta">供货价：${escapeHtml(formatPriceRange(item))}</div>
            <div class="stored-meta">店铺：${escapeHtml(item.shop_name || "-")}</div>
          </div>
        </article>
      `;
    })
    .join("");
}

function normalizeProductForExport(payload) {
  const raw = payload.raw_data || {};
  const priceRange = parsePriceRange(payload.price_range || raw.price_text || payload.price || raw.goods_price);
  const galleryImages = Array.isArray(raw.gallery_image_urls) ? raw.gallery_image_urls : [];
  const skuList = Array.isArray(payload.sku_list) ? payload.sku_list : [];
  const skuImageCount = raw.sku_image_count ?? skuList.filter((sku) => sku?.image_url).length;

  return {
    source_platform: "1688",
    product_id_1688: payload.offer_id || inferOfferId(payload.product_url),
    title_cn: payload.title || "",
    title_en: "",
    product_url_1688: payload.product_url || "",
    main_image_url: payload.main_image_url || galleryImages[0] || "",
    image_urls: galleryImages.join("|"),
    supply_price_min_cny: numberText(priceRange.min || payload.price || raw.goods_price),
    supply_price_max_cny: numberText(priceRange.max || payload.price || raw.goods_price),
    unit_price_with_shipping_cny: numberText(raw.unit_price_with_shipping),
    moq: numberText(payload.moq),
    shop_name: payload.shop_name || "",
    shop_url: payload.shop_url || "",
    category_cn: payload.category_cn || raw.category_cn || getCategoryValue(),
    sales_text: "",
    transaction_count: "",
    is_dropship: "",
    weight_kg: numberText(raw.weight_kg),
    sku_count: String(skuList.length || raw.sku_text_count || ""),
    sku_image_count: String(skuImageCount || ""),
    captured_at: payload.captured_at || new Date().toISOString(),
    notes: "",
    codex_core_category: "",
    codex_function_terms: "",
    codex_scenario_terms: "",
    codex_differentiation_terms: "",
    temu_search_term_1: "",
    temu_search_term_2: "",
    temu_search_term_3: "",
    temu_search_term_4: "",
    temu_search_term_5: "",
    temu_search_term_6: "",
    temu_search_term_7: "",
    temu_search_term_8: "",
    validation_status: "pending",
    sku_json: JSON.stringify(skuList),
    raw_json: JSON.stringify(raw),
  };
}

function parsePriceRange(value) {
  const numbers = String(value ?? "")
    .replace(/,/g, "")
    .match(/\d+(?:\.\d+)?/g)
    ?.map(Number)
    .filter(Number.isFinite) || [];
  if (!numbers.length) return { min: "", max: "" };
  return { min: Math.min(...numbers), max: Math.max(...numbers) };
}

function inferOfferId(url) {
  const match = String(url || "").match(/offer\/(\d+)\.html/i);
  return match ? match[1] : "";
}

function numberText(value) {
  if (value === null || value === undefined || value === "") return "";
  const number = Number(value);
  return Number.isFinite(number) ? String(number) : String(value);
}

function formatPriceRange(item) {
  if (item.supply_price_min_cny && item.supply_price_max_cny && item.supply_price_min_cny !== item.supply_price_max_cny) {
    return `¥${item.supply_price_min_cny}-${item.supply_price_max_cny}`;
  }
  if (item.supply_price_min_cny) return `¥${item.supply_price_min_cny}`;
  return "-";
}

function exportExcel(items) {
  const columns = [
    ["source_platform", "来源平台"],
    ["product_id_1688", "1688商品ID"],
    ["title_cn", "1688标题"],
    ["title_en", "英文标题"],
    ["product_url_1688", "1688链接"],
    ["main_image_url", "主图URL"],
    ["image_urls", "图片URL列表"],
    ["supply_price_min_cny", "供货价最低(CNY)"],
    ["supply_price_max_cny", "供货价最高(CNY)"],
    ["unit_price_with_shipping_cny", "含运费单价(CNY)"],
    ["moq", "起批量"],
    ["shop_name", "店铺名"],
    ["shop_url", "店铺链接"],
    ["category_cn", "类目"],
    ["sales_text", "销量/成交文本"],
    ["transaction_count", "成交数"],
    ["is_dropship", "是否一件代发"],
    ["weight_kg", "重量kg"],
    ["sku_count", "SKU数量"],
    ["sku_image_count", "SKU图片数量"],
    ["captured_at", "采集时间"],
    ["notes", "备注"],
    ["codex_core_category", "Codex核心品类词"],
    ["codex_function_terms", "Codex功能词"],
    ["codex_scenario_terms", "Codex场景词"],
    ["codex_differentiation_terms", "Codex差异化词"],
    ["temu_search_term_1", "Temu搜索词1"],
    ["temu_search_term_2", "Temu搜索词2"],
    ["temu_search_term_3", "Temu搜索词3"],
    ["temu_search_term_4", "Temu搜索词4"],
    ["temu_search_term_5", "Temu搜索词5"],
    ["temu_search_term_6", "Temu搜索词6"],
    ["temu_search_term_7", "Temu搜索词7"],
    ["temu_search_term_8", "Temu搜索词8"],
    ["validation_status", "验证状态"],
    ["sku_json", "SKU JSON"],
    ["raw_json", "原始JSON"],
  ];

  const header = columns.map(([, label]) => `<th>${escapeHtml(label)}</th>`).join("");
  const body = items
    .map((item) => {
      const cells = columns.map(([key]) => `<td>${escapeHtml(item[key] ?? "")}</td>`).join("");
      return `<tr>${cells}</tr>`;
    })
    .join("");

  const html = `
    <html>
      <head>
        <meta charset="UTF-8" />
        <style>
          table { border-collapse: collapse; font-family: Arial, "Microsoft YaHei", sans-serif; }
          th, td { border: 1px solid #d9d9d9; padding: 6px; mso-number-format: "\\@"; vertical-align: top; }
          th { background: #f1f5f9; font-weight: 700; }
        </style>
      </head>
      <body>
        <table>
          <thead><tr>${header}</tr></thead>
          <tbody>${body}</tbody>
        </table>
      </body>
    </html>
  `;

  const blob = new Blob(["\ufeff", html], { type: "application/vnd.ms-excel;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `1688_supply_pool_${timestampForFilename()}.xls`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function timestampForFilename() {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, "0");
  return [
    now.getFullYear(),
    pad(now.getMonth() + 1),
    pad(now.getDate()),
    "_",
    pad(now.getHours()),
    pad(now.getMinutes()),
    pad(now.getSeconds()),
  ].join("");
}

function renderPreview(candidate) {
  const raw = candidate.raw_data || {};
  previewEl.hidden = false;
  previewEl.innerHTML = `
    <div class="preview-layout">
      ${candidate.main_image_url ? `<img src="${escapeHtml(candidate.main_image_url)}" alt="">` : ""}
      <div>
        <div class="preview-title">${escapeHtml(candidate.title || "1688 商品")}</div>
        <div class="preview-meta">货值：${escapeHtml(formatMoney(candidate.price ?? raw.goods_price))}</div>
        <div class="preview-meta">运费：${escapeHtml(formatMoney(raw.shipping_fee))}</div>
        <div class="preview-meta">含运费单价：${escapeHtml(formatMoney(raw.unit_price_with_shipping))}</div>
        <div class="preview-meta">重量：${escapeHtml(formatWeight(raw.weight_kg))}</div>
        <div class="preview-meta">商品图片：${escapeHtml(raw.product_image_count || raw.gallery_image_urls?.length || (candidate.main_image_url ? 1 : 0))}</div>
        <div class="preview-meta">SKU：${candidate.sku_list?.length || 0}</div>
        <div class="preview-meta">SKU 图片：${candidate.sku_list?.filter((sku) => sku.image_url).length || 0}</div>
      </div>
    </div>
  `;
}

function setBusy(isBusy) {
  previewButtonEl.disabled = isBusy;
  captureButtonEl.disabled = isBusy;
  exportButtonEl.disabled = isBusy;
  clearButtonEl.disabled = isBusy;
}

function setStatus(text, isError) {
  statusEl.textContent = text;
  statusEl.style.color = isError ? "#dc2626" : "#64748b";
}

function formatMoney(value) {
  const number = Number(value);
  return Number.isFinite(number) ? `¥${number.toFixed(2)}` : "待采集";
}

function formatWeight(value) {
  const number = Number(value);
  return Number.isFinite(number) && number > 0 ? `${number} kg` : "待采集";
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
