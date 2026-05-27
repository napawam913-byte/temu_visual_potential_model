const API_BASE_URL = "http://127.0.0.1:8000";

const collectBtn = document.getElementById("collectBtn");
const statusEl = document.getElementById("status");
const categoryList = document.getElementById("categoryList");

function setStatus(text) {
  statusEl.textContent = text;
}

function renderCategories(categories) {
  categoryList.innerHTML = "";
  for (const item of categories.slice(0, 80)) {
    const li = document.createElement("li");
    const source = item.source_type === "category_menu" ? "类目菜单" : "筛选类目";
    li.innerHTML = `<strong>${item.name}</strong><br><span class="source">${source}</span>`;
    categoryList.appendChild(li);
  }
}

async function getActiveTemuTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !/^https:\/\/www\.temu\.com\//.test(tab.url || "")) {
    throw new Error("请先切换到 Temu 页面再采集。");
  }
  return tab;
}

async function collectFromPage(tabId) {
  return chrome.tabs.sendMessage(tabId, { type: "collectTemuCategories" });
}

async function syncToWorkbench(payload) {
  const response = await fetch(`${API_BASE_URL}/api/temu-categories/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

collectBtn.addEventListener("click", async () => {
  collectBtn.disabled = true;
  try {
    setStatus("正在打开类目菜单并采集...");
    const tab = await getActiveTemuTab();
    const payload = await collectFromPage(tab.id);
    if (!payload || !payload.categories?.length) {
      throw new Error("当前页面没有采集到类目，请先展开 Temu 的 Categories 或 Filters。");
    }
    renderCategories(payload.categories);
    setStatus(`已采集 ${payload.categories.length} 个类目，正在同步到前端...`);
    const result = await syncToWorkbench(payload);
    setStatus(`同步完成：本地已保存 ${result.total_count} 个 Temu 类目。刷新前端即可看到。`);
  } catch (error) {
    setStatus(error instanceof Error ? error.message : String(error));
  } finally {
    collectBtn.disabled = false;
  }
});
