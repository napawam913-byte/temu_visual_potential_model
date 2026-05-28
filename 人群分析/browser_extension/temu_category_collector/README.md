# Temu Category Collector

轻量 Chrome 插件，只采集 Temu 页面里的类目文本，不采集商品图片。

## 使用方式

1. 打开 Chrome 扩展程序页面。
2. 开启开发者模式。
3. 加载已解压的扩展程序，选择：

```text
D:\learning\temu_visual_potential_model\人群分析\browser_extension\temu_category_collector
```

4. 打开 Temu 搜索结果页。
5. 点击插件按钮，再点“采集并同步类目”。
6. 回到本地前端刷新，类目筛选中会出现 `Temu采集类目`。

## 采集范围

- `Categories` 菜单中当前可见的类目文本。
- 搜索结果页 HTML 中的 `Filters -> Category` 类目。

如果 Temu 页面未加载类目菜单，插件会尝试自动点击 `Categories` 按钮后再采集。
