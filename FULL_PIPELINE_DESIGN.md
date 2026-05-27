# Temu 选品机会模型全链路方案

版本：v1.0  
目标：从 Temu 前端数据开始，逐步扩展到 Amazon、1688、TikTok Shop、独立站等多平台商品来源，最终判断商品放到 Temu 上是否还有进入窗口。  
核心定位：训练的是 **Temu 产品进入机会判断模型**，不是单纯销量预测模型，也不是 CTR 模型。

## 0. 当前主路线更新：1688 货源驱动

当前优先路线详见：

```text
1688_TEMU_VALIDATION_ROADMAP.md
```

新的开发顺序是：

```text
先建立 1688 候选货源池
再用 Codex 生成 Temu 搜索词并做高质量验证
然后沉淀判断标签
最后逐步用 RPA、插件、HTML 解析、SigLIP/CLIP、bge/e5、LightGBM/XGBoost、本地大模型 Agent 替代高成本 Codex 环节
```

原有 Temu 前端采集、向量库、LightGBM 训练和 HTML 看板方案不废弃，而是作为后续节流阶段和规模化阶段继续使用。

## 1. 总原则

```text
商品来源可以多平台
竞争判断永远看 Temu
```

含义：

```text
Temu 数据用于建立竞争库和验证 Temu 市场环境
Amazon / 1688 / TikTok / 独立站用于发现外部商品机会
外部商品是否值得搬到 Temu，必须回到 Temu 上查相似竞品
```

最终判断问题：

```text
这个商品现在放到 Temu 上，还有没有机会赚钱？
```

## 2. 全链路流程总览

```text
1. 采集 Temu 前端商品数据
2. 标准化跨平台商品结构
3. 下载并标准化商品主图
4. 使用 SigLIP / open_clip 生成图片和标题向量
5. 建立 Temu 商品向量知识库
6. 对任意商品检索 Temu 相似竞品
7. 计算 Temu 竞争字段
8. 使用 Codex / GPT 按判断逻辑逐条标记训练标签
9. 使用 LightGBM 训练高潜分类模型
10. 对新商品预测高潜概率
11. HTML 看板展示主图、推荐原因、竞争证据
12. 人工复核后小批量上架测试
13. 用真实点击、收藏、加购、订单反馈继续迭代
```

一句话：

```text
多平台发现商品
Temu 前端建立竞争库
向量检索判断同类竞品
GPT/Codex 生成高质量标签
LightGBM 批量学习判断逻辑
HTML 看板输出推荐和原因
```

## 3. 各流程节点需要的模型 / 工具

| 流程节点 | 是否需要大模型 | 使用工具 / 模型 | 说明 |
|---|---|---|---|
| Temu 前端采集 | 不需要 | Chrome 插件 + JavaScript DOM 解析 | 采集商品卡片和选品助手字段 |
| 图片下载与标准化 | 不需要 | Python + requests + Pillow | 下载、校验、转 RGB、铺白底、缩放 |
| 标题/图片向量生成 | 需要预训练多模态模型，但不需要自己训练 | SigLIP / open_clip / CLIP | 提取 image_embedding、title_embedding |
| 向量库检索 | 不需要大模型 | hnswlib + numpy + parquet | 快速查 Temu 相似商品 |
| 竞争字段计算 | 不需要 | Python + pandas + numpy | 计算同款数、Top3 占比、低价竞品等 |
| 高质量标签标注 | 需要 | Codex / GPT | 按你的选品逻辑逐条标记 A/B/C/D |
| 高潜模型训练 | 不需要大模型，但需要训练机器学习模型 | LightGBM | 学习“商品特征 -> 是否高潜” |
| 新商品批量预测 | 通常不需要 GPT | SigLIP + hnswlib + LightGBM | 自动打分 |
| 推荐理由生成 | 可选 | 规则模板或 GPT | Top 商品可用 GPT 做更自然解释 |
| 多平台适配判断 | 建议使用 GPT 复核 | GPT / Codex | 判断外部商品是否适合 Temu 用户和场景 |

## 4. 统一数据结构

为了后续支持 Temu、Amazon、1688、TikTok Shop 等多平台，数据结构不应该叫“Temu 商品表”，而应该统一为：

```text
platform_listings
listing_metrics
listing_images
listing_embeddings
temu_competition_features
```

### 4.1 platform_listings

跨平台商品标准主表。

```text
listing_uid
platform
source_product_id
source_url
source_keyword
search_rank
title
title_original_language
main_image_url
image_urls
video_url
category_text
brand
seller_id
seller_name
shop_type
captured_at
raw_payload
```

### 4.2 listing_metrics

动态指标表。价格、销量、评分、库存会变化，所以单独存。

```text
listing_uid
captured_at
price
original_price
currency
discount_rate
front_sold_text
front_sold_num
daily_sales
weekly_sales
monthly_sales
total_sales
daily_revenue
weekly_revenue
monthly_revenue
total_revenue
rating
review_count
stock
listed_at
listed_days
promo_tags
has_mega_sale
has_last_day
has_star_store
supply_price_min
supply_price_max
```

### 4.3 listing_images

图片缓存和处理状态。

```text
listing_uid
platform
source_image_url
original_image_path
processed_image_path
image_width
image_height
processed_size
download_status
processed_status
created_at
```

### 4.4 listing_embeddings

跨平台统一向量表。

```text
listing_uid
platform
embedding_model
image_embedding
title_embedding
combined_embedding
image_embedding_dim
title_embedding_dim
created_at
```

### 4.5 temu_competition_features

无论商品来自哪里，最终竞争都回到 Temu。

```text
listing_uid
source_platform
temu_best_match_id
temu_best_image_similarity
temu_best_title_similarity
temu_best_combined_similarity
temu_same_product_count
temu_similar_product_count
temu_related_product_count
temu_top10_similarity_avg
temu_top20_similar_sales
temu_total_gmv_proxy
temu_top20_gmv_proxy
temu_top50_gmv_proxy
temu_top20_review_median
temu_top20_price_median
temu_low_price_competitor_count
temu_star_store_competitor_count
temu_old_listing_competitor_count
temu_competitor_count_proxy
low_competition_high_gmv_score
low_competition_high_gmv_signal
temu_top3_sales_share
competition_level
temu_gap_type
computed_at
```

## 5. Temu 前端采集字段

Chrome 插件应采集：

```text
searchKeyword
pageUrl
resultCountCaptured
soldListingCount
rank
id
title
url
imageUrl
sold
salesText
price
originalPrice
discountRate
promoTags
savedText
hasMegaSale
hasLastDay
hasStarStore
assistantDailySold
assistantWeekSold
assistantMonthSold
assistantTotalSold
assistantDailySales
assistantWeekSales
assistantMonthSales
assistantTotalSales
listedAt
supplyPrice
category
remainingStock
assistantRating
assistantReviewCount
shopType
shopOpenedAt
```

页面内竞争字段：

```text
pageTotalSold
pageTop20Sold
pageTop50Sold
pageTotalGmv
pageTop20Gmv
pageTop50Gmv
pageTop3SoldShare
pageMedianPrice
sameImageCount
sameExactTitleCount
similarTitleCount
sameAssistantCategoryCount
cheaperCompetitorCount
competitorCountProxy
lowCompetitionHighGmvScore
lowCompetitionHighGmvSignal
```

## 6. 图片标准化处理

这一步只需要 Python，不需要大模型。

```text
远程图片 URL
  ↓
下载原图
  ↓
打开校验
  ↓
透明图铺白底
  ↓
转 RGB
  ↓
缩放到 512x512
  ↓
保存 processed image
```

推荐目录：

```text
data/images/original/
data/images/processed/
```

推荐依赖：

```text
requests
Pillow
```

不要做：

```text
不要抠图
不要换背景
不要锐化
不要美化
不要去水印
不要裁掉边缘
```

目的只是：

```text
稳定、统一、可复现地生成图片向量
```

## 7. 向量模型方案

第一版推荐：

```text
google/siglip-base-patch16-224
```

也可继续使用当前已跑通的：

```text
open_clip ViT-B-32
```

分工：

```text
SigLIP / open_clip：生成图片和标题向量
hnswlib：检索相似向量
LightGBM：训练高潜判断模型
Codex / GPT：高质量标注和复杂解释
```

不需要自己先训练一个“标题和图片相似拟合大模型”。

### 7.1 向量类型

```text
image_embedding
图片向量，判断视觉相似、同图、近似图、同款外观。

title_embedding
标题向量，判断功能、用途、品类语义相似。

combined_embedding
综合向量，判断整体是否同款/同类竞品。
```

### 7.2 综合向量

第一版：

```text
combined_embedding = normalize(
  0.55 * image_embedding
  +
  0.45 * title_embedding
)
```

原因：

```text
电商同款判断里，主图通常比标题更接近商品实体
标题容易堆关键词，所以图片权重略高
但标题能补充功能和用途，所以仍然保留较高权重
```

## 8. 向量数据库方案

第一版采用：

```text
hnswlib + numpy + parquet
```

不要第一版就上复杂向量数据库。

推荐文件：

```text
data/vector_kb/temu_image_hnsw.index
data/vector_kb/temu_title_hnsw.index
data/vector_kb/temu_combined_hnsw.index

data/vector_kb/temu_image_embeddings.npy
data/vector_kb/temu_title_embeddings.npy
data/vector_kb/temu_combined_embeddings.npy
data/vector_kb/temu_metadata.parquet
```

三个索引：

```text
image_hnsw：查图片相似
title_hnsw：查标题语义相似
combined_hnsw：查综合相似
```

后续升级路线：

```text
本地验证：hnswlib
大规模离线：FAISS
线上服务：Qdrant / Milvus
```

## 9. Temu 竞争检索

对任意商品，无论来自 Temu、Amazon、1688 还是 TikTok：

```text
生成 image_embedding
生成 title_embedding
生成 combined_embedding
  ↓
在 Temu 向量库中检索 Top K
  ↓
返回相似 Temu 商品
  ↓
计算竞争字段
```

输出：

```text
temu_best_image_similarity
temu_best_title_similarity
temu_best_combined_similarity
temu_same_product_count
temu_similar_product_count
temu_related_product_count
temu_top20_similar_sales
temu_top20_review_median
temu_top20_price_median
temu_low_price_competitor_count
temu_top3_sales_share
competition_level
temu_gap_type
```

## 10. 竞争分层

### low

```text
同款少
同类少
评论壁垒低
价格没有被打穿
Top3 没有严重垄断
```

### medium

```text
已有一定相似竞品
但还没饱和
仍可能通过差异化进入
```

### high

```text
相似商品多
评论数较高
低价竞品不少
进入需要明显优势
```

### saturated

```text
同款极多
价格被打穿
评论壁垒高
头部链接垄断
不建议普通上架
```

## 11. Temu Gap 类型

```text
validated_but_not_saturated
Temu 已有需求验证，但竞争未饱和，最优机会。

white_space
Temu 几乎没有同类商品，需要判断是否适合 Temu。

saturated
Temu 已充分竞争。

price_war
Temu 有需求，但低价内卷。

head_monopoly
销量被头部链接垄断。

weak_demand
需求弱。
```

## 12. 高潜判断逻辑

最终模型不是找销量最高，而是判断：

```text
这个商品现在上 Temu，还有没有进入窗口？
```

核心公式：

```text
高潜 = 需求强度 + 趋势强度 + Temu竞争空隙 + 低竞品高GMV机会密度 + 利润空间 - 风险
```

判断维度：

```text
需求是否真实
销量是否上升
Temu 同类竞争是否少
前端竞品少但同类总GMV是否高
价格是否有利润
评分/评论/库存是否健康
是否被头部垄断
是否陷入价格战
```

## 13. GPT / Codex 标注

高质量标签由 Codex / GPT 按你的判断逻辑逐条标记。

输出字段：

```text
opportunity_label
opportunity_score
tier
demand_signal
trend_signal
competition_signal
profit_signal
saturation_risk
quality_risk
recommendation
reason
```

标签分层：

```text
A：强高潜，优先验证
B：有机会，复核后进入
C：观察，不急着上
D：不建议
```

二分类：

```text
A/B = high_potential 1
C/D = high_potential 0
```

## 14. LightGBM 训练

LightGBM 需要训练，但它不是大模型。

它学习的是：

```text
商品特征 -> 是否高潜
```

输入：

```text
价格 / 销量 / 评分 / 评论 / 库存 / 供货价
趋势字段
Temu 竞争字段
image_embedding
title_embedding
combined_embedding
Codex / GPT 标签
```

输出：

```text
高潜概率
特征重要性
模型文件 model.pkl
```

## 15. 预测与看板

新商品预测流程：

```text
读取新商品
下载并处理主图
生成标题和图片向量
检索 Temu 相似竞品
计算竞争字段
LightGBM 输出高潜概率
生成推荐等级和原因
```

HTML 看板展示：

```text
商品主图
标题
来源平台
销量 / 价格 / 评分 / 评论
Temu 相似竞品数量
竞争等级
Temu gap 类型
高潜概率
选择原因
商品链接
```

## 16. 人工复核与闭环

模型不是最终决策，只做筛选。

最终业务流程：

```text
模型筛出 A/B
  ↓
人工查看主图、标题、销量、评论、价格
  ↓
检查 Temu 相似竞品
  ↓
核算供货价、物流、利润
  ↓
判断是否有差异化空间
  ↓
小批量上架测试
  ↓
收集真实点击、收藏、加购、订单
  ↓
反哺下一轮标签和模型
```

## 17. 第一阶段落地顺序

建议按以下顺序执行：

```text
1. 完善 Temu 前端插件采集字段
2. 导出 Temu 搜索结果 CSV
3. 建立统一数据结构
4. 做图片下载和标准化处理器
5. 接入 SigLIP 生成图片/标题向量
6. 建 hnswlib Temu 向量库
7. 对 Temu 商品自身先做相似竞品检索
8. 生成 Temu 竞争字段
9. 用 Codex / GPT 按新逻辑重新标注
10. 训练 LightGBM
11. 生成 HTML 看板
12. 人工复核 Top 推荐
```

## 18. 相关文档

```text
OPPORTUNITY_JUDGMENT_LOGIC.md
高潜商品判断逻辑和标注标准。

VECTOR_COMPETITION_KB_DESIGN.md
Temu 向量竞争库设计。

README.md
当前项目运行说明。
```

## 19. 相似度阈值确认

第一阶段同款 / 强竞品判断使用严格阈值：

```text
same_product_score =
  0.45 * image_similarity
  + 0.35 * title_similarity
  + 0.20 * category_similarity
```

```text
same_product_score >= 0.90
  = 高度疑似同款 / 强竞品

0.85 - 0.90
  = 疑似同款，交给 Codex / 人工复核

0.75 - 0.85
  = 相似商品 / 同用途竞品

0.55 - 0.75
  = 同类需求，不直接算同款竞争

< 0.55
  = 弱相关或无关
```

用户已确认：高度疑似同款 / 强竞品阈值使用 `>= 0.90`。

## 20. Temu 采集约束

商品销售数据不要进入商品详情页查看。

第一阶段只允许使用：

```text
Temu 搜索结果页商品卡片
Temu 选品助手在商品卡片上的面板数据
搜索结果页 HTML / DOM
```

如果某个字段只能在详情页看到，则第一阶段标记为缺失，不通过点击详情页补采。
