# Temu 竞争判断向量知识库设计

版本：v1.0  
用途：用于判断任意平台商品在 Temu 上是否已有足够多同类竞争链接。  
核心原则：竞争只按 Temu 市场判断。AMZ、1688、TikTok、独立站等平台的数据可以作为“商品来源”和“需求参考”，但最终竞争环境以 Temu 上的相似商品数量、销量、价格和评论为准。

全链路方案入口：

```text
FULL_PIPELINE_DESIGN.md
```

## 1. 为什么需要向量知识库

基础规则只能判断：

```text
同标题是否重复
同主图是否重复
同品类是否拥挤
```

但真实竞争往往不是完全同标题、完全同图，而是：

```text
图片不同，但卖的是同一种东西
标题写法不同，但功能/用途相同
不同平台标题语言不同，但商品本质相同
同一商品有多种角度图、组合图、套装图
```

所以需要用 embedding 向量做语义和视觉相似检索。

## 2. 核心定义

### 2.1 Temu 竞争库

Temu 竞争库是一个持续积累的商品向量数据库。

每条记录代表一个 Temu 前端商品链接：

```text
temu_product_id
platform = temu
search_keyword
title
main_image
product_url
category
price
original_price
sold
daily_sales
weekly_sales
monthly_sales
total_sales
rating
review_count
listed_at
shop_type
shop_opened_at
promo_tags
image_embedding
title_embedding
combined_embedding
captured_at
```

### 2.2 外部商品候选

外部商品可以来自：

```text
Amazon
1688
TikTok Shop
AliExpress
独立站
其他供应链平台
```

外部商品不直接代表 Temu 竞争，只代表：

```text
可能可以搬到 Temu 的商品机会
```

外部商品也要生成：

```text
image_embedding
title_embedding
combined_embedding
```

然后拿它去 Temu 竞争库里检索相似商品。

## 3. 向量构建方式

第一版推荐使用：

```text
open_clip ViT-B-32
```

后续可替换为：

```text
SigLIP
DINOv2
CLIP large
多模态 reranker
```

### 3.1 图片向量

```text
image_embedding = open_clip.encode_image(main_image)
```

用途：

```text
识别视觉相似商品
识别同款/近似款
识别不同标题但图片类似的商品
```

### 3.2 标题向量

```text
title_embedding = open_clip.encode_text(title)
```

用途：

```text
识别语义相似商品
识别同功能、同用途商品
处理标题写法不同的问题
```

### 3.3 综合向量

第一版可以使用简单加权：

```text
combined_embedding = normalize(
  0.55 * image_embedding
  +
  0.45 * title_embedding
)
```

原因：

```text
电商同款判断中，主图通常比标题更可靠
标题容易堆关键词，图片更接近商品实体
但纯图片可能误判相似场景，所以标题仍然需要参与
```

后续可以按类目调整：

```text
服饰 / 家居 / 玩具：图片权重更高
工具 / 电子 / 配件：标题和属性权重更高
```

## 4. Temu 竞争检索逻辑

对任意候选商品，先生成向量，然后在 Temu 向量库中检索 Top K：

```text
top_k = 100 或 200
```

检索返回：

```text
相似 Temu 商品列表
相似度分数
对应销量
价格
评论数
类目
店铺
上架时间
```

## 5. 相似商品分层

建议把相似度分成三层。

### 5.1 高相似：疑似同款

```text
same_product_score >= 0.90
或 image_similarity >= 0.93 且 title_similarity >= 0.75
```

含义：

```text
大概率是同款、近似同款、同供应链款
```

字段：

```text
temu_same_product_count
```

### 5.2 中相似：同类竞品

```text
same_product_score >= 0.75
且 same_product_score < 0.90
```

含义：

```text
不是完全同款，但解决同一需求
属于同类竞争商品
```

字段：

```text
temu_similar_product_count
```

### 5.3 低相似：弱相关

```text
combined_similarity >= 0.66
且 combined_similarity < 0.76
```

含义：

```text
可能同场景，但竞争关系弱
只做参考
```

字段：

```text
temu_related_product_count
```

阈值不是固定真理，需要根据人工抽样校准。

## 6. Temu 竞争强度指标

对候选商品检索到的 Temu 相似商品，计算：

```text
temu_same_product_count
temu_similar_product_count
temu_related_product_count
temu_top20_similar_sales
temu_top20_similar_review_median
temu_top20_similar_price_median
temu_low_price_competitor_count
temu_star_store_competitor_count
temu_old_listing_competitor_count
temu_top3_sales_share
temu_best_similarity
temu_avg_top10_similarity
```

这些字段用于判断：

```text
Temu 上是否已经有大量同类链接
Temu 上是否已有强竞品
Temu 上是否已被低价打穿
Temu 上是否仍有进入空间
```

## 7. 跨平台商品机会判断

### 7.1 外部平台商品在 Temu 上已有大量相似商品

如果：

```text
temu_same_product_count 很高
temu_similar_product_count 很高
Top20 相似商品销量高
评论数高
低价竞品多
```

结论：

```text
Temu 竞争已充分，不一定值得搬
```

除非：

```text
供应链价格明显更低
图片/套装/功能能做差异化
外部平台证明需求正在爆发，Temu 还没完全跟上
```

### 7.2 外部平台商品在 Temu 上有少量相似商品且已有销量

如果：

```text
Temu 相似商品数量不多
但已有部分相似商品起量
评论数不高
价格仍有空间
```

结论：

```text
优先级最高
```

这就是典型的：

```text
需求已验证 + Temu 竞争未饱和
```

### 7.3 外部平台商品在 Temu 上几乎没有相似商品

如果：

```text
temu_same_product_count = 0
temu_similar_product_count 很低
```

不能直接判定为高潜。

需要进一步判断：

```text
外部平台是否销量强
是否适合 Temu 用户
价格是否适合 Temu
是否有供货优势
是否可能因为合规/物流/尺寸/文化差异而不适合 Temu
```

结论可能是：

```text
Temu 空白机会
```

也可能是：

```text
Temu 没人卖，是因为不适合 Temu
```

所以这类商品建议标为：

```text
需要人工复核的空白候选
```

## 8. 竞争结论分层

建议输出一个 Temu 竞争等级：

```text
competition_level = low / medium / high / saturated / unknown
```

### low

```text
同款少
同类少
评论数不高
价格没有被打穿
Top3 不垄断
```

### medium

```text
已有一定相似竞品
但销量没有完全被头部吃掉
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
头部垄断明显
不建议普通上架
```

## 9. 新的高潜判断公式

加入向量竞争库后，高潜判断应变成：

```text
高潜 = 需求强度 + 趋势强度 + Temu竞争空隙 + 利润空间 - 风险
```

其中：

```text
需求强度：
来自 Temu / AMZ / 其他平台销量、销售额、评论、排名

趋势强度：
来自日销、周销、月销、上架时间、近期增长

Temu竞争空隙：
来自 Temu 向量库相似商品数量和竞品强度

利润空间：
来自售价、供货价、低价竞品数量

风险：
来自评分、评论、库存、合规、店铺和品类风险
```

## 10. 推荐输出字段

未来模型或大模型判断时，建议输出：

```json
{
  "product_id": "",
  "source_platform": "amazon",
  "source_url": "",
  "temu_best_similarity": 0.83,
  "temu_same_product_count": 2,
  "temu_similar_product_count": 11,
  "temu_related_product_count": 34,
  "temu_top20_similar_sales": 58000,
  "temu_top3_sales_share": 0.42,
  "temu_low_price_competitor_count": 3,
  "competition_level": "medium",
  "temu_gap_type": "validated_but_not_saturated",
  "opportunity_label": 1,
  "opportunity_score": 82,
  "tier": "A",
  "reason": "AMZ 需求强，Temu 有少量相似商品已起量但同款不多，评论壁垒不高，价格仍有空间。"
}
```

## 11. Temu Gap 类型

建议额外输出：

```text
temu_gap_type
```

取值：

```text
validated_but_not_saturated
Temu 已有需求验证，但竞争未饱和，优先级最高。

white_space
Temu 几乎没有同类商品，但需要确认是否适合 Temu。

saturated
Temu 已经充分竞争，不建议普通进入。

price_war
Temu 有需求，但低价竞争严重。

head_monopoly
Temu 有需求，但销量被头部链接垄断。

weak_demand
Temu 和外部平台需求都不强。
```

## 12. 技术实现建议

第一版可以使用：

```text
open_clip ViT-B-32
FAISS 或 hnswlib
本地 parquet/csv 商品元数据
```

目录建议：

```text
data/vector_kb/temu_products.parquet
data/vector_kb/temu_image_embeddings.npy
data/vector_kb/temu_title_embeddings.npy
data/vector_kb/temu_combined_embeddings.npy
data/vector_kb/faiss.index
```

主要脚本：

```text
build_vector_kb.py
把 Temu 前端 CSV 转成向量库

search_tem露_competition.py
输入任意平台商品表，检索 Temu 相似竞品

train_with_competition.py
把竞争字段加入训练
```

## 13. 最终原则

无论商品来自哪里：

```text
竞争都看 Temu
需求可以参考多平台
机会判断必须回到 Temu 是否还有进入空间
```

最理想的机会是：

```text
外部平台已经证明需求
+
Temu 上只有少量相似商品
+
Temu 上相似商品已经有初步销量
+
Temu 价格还没被打穿
+
评论和头部垄断还没形成壁垒
```

## 13. 相似度阈值确认

第一阶段相似度分层使用以下机器可读配置：

```text
temu_visual_potential_model/config.py
  SAME_PRODUCT_SCORE_WEIGHTS
  SIMILARITY_THRESHOLDS
```

核心规则：

```text
same_product_score >= 0.90
  = 高度疑似同款 / 强竞品

0.85 - 0.90
  = 疑似同款，需要 Codex / 人工复核

0.75 - 0.85
  = 相似商品 / 同用途竞品

0.55 - 0.75
  = 同类需求，但不直接算同款竞争
```

只有 `same_product_score >= 0.90` 的商品才进入 `temu_same_product_count`。
