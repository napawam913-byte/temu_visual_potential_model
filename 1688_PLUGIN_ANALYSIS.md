# 1688 Capture 插件分析

分析对象：

```text
D:\learning\temu_listing_workbench\browser_extension\1688_capture
```

## 1. 当前插件定位

这个插件当前不是批量采集搜索页工具，而是：

```text
打开一个 1688 商品详情页
  -> 插件读取当前详情页字段
  -> 预览价格、图片、SKU、运费、重量
  -> POST 到本地工作台接口
```

接口地址：

```text
http://127.0.0.1:8000/api/sourcing/1688/capture
```

当前流程更适合“单个货源候选采集”，不适合直接构建大规模 1688 商品池。

## 2. 已经可以采集的字段

插件 `content.js` 当前会返回这些核心字段：

```text
offer_id
product_url
title
main_image_url
price
price_range
moq
shop_name
shop_url
sku_list
captured_at
raw_data.page_title
raw_data.url
raw_data.goods_price
raw_data.shipping_fee
raw_data.unit_price_with_shipping
raw_data.weight_kg
raw_data.price_text
raw_data.gallery_image_urls
raw_data.product_image_count
raw_data.sku_text_count
raw_data.sku_image_count
```

SKU 内部可能包含：

```text
sku_id
specs
price
stock
image_url
weight_kg
```

这些字段已经覆盖第一版 1688 商品池的大部分基础字段。

## 3. 与新方案模板的匹配关系

| 商品池字段 | 当前插件是否支持 | 来源 |
|---|---|---|
| product_id_1688 | 支持 | offer_id |
| title_cn | 支持 | title |
| product_url_1688 | 支持 | product_url |
| main_image_url | 支持 | main_image_url |
| image_urls | 支持 | raw_data.gallery_image_urls |
| supply_price_min_cny | 部分支持 | price / price_range / raw_data.goods_price |
| supply_price_max_cny | 部分支持 | price_range |
| unit_price_with_shipping_cny | 支持 | raw_data.unit_price_with_shipping |
| moq | 支持 | moq |
| shop_name | 支持 | shop_name |
| shop_url | 支持 | shop_url |
| sku_count | 支持 | sku_list length |
| sku_image_count | 支持 | raw_data.sku_image_count |
| weight_kg | 支持 | raw_data.weight_kg |
| category_cn | 不稳定 | 需要后续增强 |
| transaction_count | 暂不支持 | 需要后续增强 |
| is_dropship | 暂不支持 | 需要后续增强 |

## 4. 当前短板

1. 只采集详情页，不采集 1688 搜索结果页。
2. 采集结果默认发送到旧工作台，不直接导出 CSV / JSONL。
3. 需要绑定旧工作台里的 Temu 商品，和新的“1688 货源池先行”路线不完全匹配。
4. 没有记录“采集关键词、采集页码、搜索排名”。
5. 没有直接输出新项目需要的 `1688_supply_pool` 标准表。
6. 类目、成交、回头率、一件代发等字段还不稳定。

## 5. 第一版建议改造方向

不要马上重写插件。第一版先复用现有详情页采集能力，然后增加离线导出能力：

```text
1688 商品详情页
  -> 插件采集当前商品
  -> 本地保存 JSON / CSV
  -> 导入 temu_visual_potential_model
  -> 1688采集/normalize_1688_supply_pool.py 标准化
  -> Codex 生成 Temu 验证任务
```

后续再做：

```text
1. 增加“导出当前商品 JSON”按钮
2. 增加“加入本地 1688 商品池”按钮
3. 增加搜索词、页码、排名字段
4. 增加 1688 搜索页批量卡片采集
5. 增加 CSV / JSONL 批量导出
```

## 6. 当前结论

这个插件可以继续用，但它现在更适合作为：

```text
1688 单品详情页采集器
```

不适合作为：

```text
1688 全流程商品池采集器
```

下一步应该先建立标准商品池模板和规范化脚本，让这个插件采到的数据可以并入统一结构。
