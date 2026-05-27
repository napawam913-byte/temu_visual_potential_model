# Temu 高潜商品判断逻辑文档

版本：v1.0  
用途：用于 Temu 商品机会判断、Codex/GPT 逐条标记、后续模型训练和预测解释。  
核心目标：判断一个商品方向现在是否值得进入，而不是简单判断哪个商品销量最高。

全链路方案入口：

```text
FULL_PIPELINE_DESIGN.md
```

## 1. 核心判断原则

我们要找的不是“已经很火、所有人都在卖”的商品，而是：

```text
需求已经被验证，或正在明显上升
+
竞争还没有明显过热
+
前端竞品不多，但这个商品方向的总GMV足够高
+
价格和供货成本仍有利润空间
+
质量、库存、店铺风险可控
+
现在上链接仍然有进入窗口
```

一句话定义：

```text
不是找爆品，而是找“还有进入窗口的爆品前 / 爆品中机会”。
```

最终问题：

```text
这个商品现在上，还有没有机会赚钱？
```

## 2. 不采用的错误逻辑

以下逻辑不应该作为高潜商品判断标准：

```text
周销量越高越好
总销量越高越好
GMV 越高越好
评论数越多越好
价格越低越好
只看单条 listing 的表现
只看云启或单一数据源
```

原因：

```text
高销量商品可能已经被大量卖家竞争
老链接可能只是历史销量高，近期趋势已经弱
低价商品可能没有利润空间
单条 listing 不能代表整个产品赛道
```

## 3. 高潜商品的正向信号

### 3.1 需求已经被验证

正向信号：

```text
前端 Sold 数较高
日销量、周销量、月销量都有真实成交
GMV / 销售额稳定
同类商品中不止一个商品有销量
不是完全没人买的冷门品
```

更强的正向信号：

```text
新上架不久，但已经有明显销量
评论数不高，但销量已经跑起来
多个相似商品都有销量，说明品类需求真实存在
```

### 3.2 销量趋势正在上升

重点看近期动能，而不是只看历史销量。

强趋势信号：

```text
日销量明显高于周均销量
周销量明显高于月均销量
月销量仍在放大
上架时间不久但增长快
评论数还不多但销量增长明显
```

风险趋势：

```text
总销量很高，但日销量弱
总销量很高，但周销量弱
老链接靠历史销量撑着
当前销售动能不足
```

## 4. 竞争判断逻辑

竞争判断是最重要的部分。

补充原则：

```text
无论商品来自 Temu、Amazon、1688、TikTok Shop 还是其他平台，竞争环境都以 Temu 为准。
外部平台可以证明需求，但不能证明 Temu 上的竞争强度。
判断一个外部商品能不能搬到 Temu，需要把它和 Temu 商品向量库做相似检索。
```

真正的高潜不是：

```text
销量高
```

而是：

```text
销量已经起来，但竞争链接还不多
或销量正在起来，但市场还没有被大量铺货
```

### 4.1 低竞争 / 可进入信号

```text
同图商品数量少
相似标题商品数量少
同关键词搜索结果中真正有销量的竞品不多
同品类下高销量商品数量有限
Top 3 没有严重垄断全部销量
评论数整体没有堆得很高
前排不是全部强店、老店、大店
价格没有被打穿
低价竞品数量少
```

### 4.2 低竞品高GMV信号

这是一个需要新增为强正向的选品信号：

```text
前端能看到的同款 / 相似竞品数量越少
但这个关键词、同类商品或相似商品池子的总GMV越高
说明需求池已经存在，但供给侧还没有被大量铺满
这种商品属于“低供给高需求池”机会
```

判断方式不是单看某一条商品销量，而是看：

```text
页面总GMV / 相似竞品数量
Top20 GMV / 相似竞品数量
同类商品GMV / 同图、同标题、相似标题、同品类竞品数量
```

推荐加入一个机会密度指标：

```text
low_competition_high_gmv_score = log(Temu同类总GMV + 1) / log(前端竞品数量 + 2)
```

这个分数越高，说明“这类品已经有钱在流动，但同质化链接还不多”。  
这类商品即使单条链接目前销量不高，也值得进入候选池做复核。

### 4.3 竞争过热信号

```text
同图商品很多
相似标题商品很多
同品类商品很多
搜索结果前排全是高销量老链接
Top 3 占据大部分销量
评论数普遍很高
低价竞品很多
前排全是强店或 Star store
价格已经卷到接近供货价
```

这类商品即使销量高，也不应该轻易标为高潜。

### 4.4 全托管竞品压价风险

Temu 前端验证时不只看 Local Warehouse，也要保留全量自然搜索结果，尤其要识别 `店铺类型 = 全托管` 的相似竞品。

核心判断：

```text
如果一个 1688 候选商品在 Temu 上已经有很多相似商品是全托管，
则普通搬运型上架基本没有价格优势，
即使该品类有销量，也应直接砍掉或进入“不建议直接上”。
```

强风险信号：

```text
相关竞品中全托管数量 >= 4
或强竞品中全托管数量 >= 2
或相关竞品里全托管占比 >= 50% 且数量 >= 2
```

原因：

```text
全托管通常更容易获得平台履约、价格、流量或供应链侧优势。
如果同款 / 高相似款已经被全托管覆盖，1688 普通供货再上链接很难打出价差。
这种商品不属于“有进入窗口的机会”，而是价格优势被封死的竞争场。
```

## 5. 利润空间判断

不能只看销量，还要看是否有利润。

需要关注：

```text
当前售价
划线价
折扣率
供货价
供货价区间
同类价格中位数
低价竞品数量
促销依赖程度
```

正向信号：

```text
售价和供货价之间仍有空间
同类商品价格没有完全被打穿
不是只能靠极低价出单
促销后仍可能有利润
```

负向信号：

```text
售价接近供货价
低价竞品很多
只能靠 Mega Sale 冲量
价格空间过窄
同类商品已严重价格战
```

## 6. 商品质量和风险判断

高潜商品必须风险可控。

正向信号：

```text
评分较高
评论数适中
库存充足
店铺数据稳定
商品图片清晰
商品功能明确
不是严重同质化图片
```

风险信号：

```text
评分低
评论差
退货风险高
库存不足
店铺异常
商品描述夸张
图片过于同质化
强依赖夸张促销标签
```

## 7. 标签分层标准

### A：强高潜，优先验证

满足多数条件：

```text
需求强
近期趋势明显上升
竞争未明显过热
评论数没有严重堆高
价格仍有利润空间
评分和库存风险低
同款 / 相似款数量较少
```

适合动作：

```text
优先查同款
优先核算利润
优先做上架测试
```

### B：有机会，需要复核后进入

满足：

```text
需求真实存在
趋势较好
竞争中等
有一定利润空间
风险可控
```

但可能存在：

```text
类目稍拥挤
评论数略高
价格竞争开始出现
需要进一步查同款
```

适合动作：

```text
进入候选池
人工复核同款和利润
确认后再上链接
```

### C：观察，不急着上

常见情况：

```text
有销量，但趋势不够强
竞争偏高
评论数较多
利润空间不确定
需求存在但进入窗口不清晰
```

适合动作：

```text
暂时观察
等待更多前端数据
不作为优先上架对象
```

### D：不建议

满足任一明显负面条件：

```text
销量弱
趋势弱
同款很多
价格严重内卷
评论数和老链接壁垒很高
Top 3 严重垄断
评分或库存风险明显
利润空间不足
```

适合动作：

```text
不建议上链接
除非有明显差异化供应链优势
```

## 8. 二分类训练标签

用于模型训练时，可以把 A/B/C/D 转成二分类：

```text
A = high_potential 1
B = high_potential 1
C = high_potential 0
D = high_potential 0
```

如果 B 的风险较高，可以按以下方式处理：

```text
强 B = 1
弱 B = 0
```

推荐保留一个连续分数：

```text
opportunity_score: 0-100
```

分数建议：

```text
A: 80-100
B: 60-79
C: 40-59
D: 0-39
```

## 9. 大模型逐条标记时的输出格式

每条商品记录输出以下字段：

```json
{
  "product_id": "",
  "opportunity_label": 1,
  "opportunity_score": 82,
  "tier": "A",
  "demand_signal": "strong",
  "trend_signal": "rising",
  "competition_signal": "low",
  "profit_signal": "healthy",
  "saturation_risk": "low",
  "quality_risk": "low",
  "recommendation": "优先复核并测试上架",
  "reason": "销量已起量，日销高于周均，评论数不高，同款数量少，供货价与售价之间仍有空间。"
}
```

字段解释：

```text
opportunity_label:
1 = 值得优先复核 / 上架测试
0 = 暂不建议

opportunity_score:
0-100 的机会分

tier:
A / B / C / D

demand_signal:
strong / medium / weak

trend_signal:
rising / stable / declining / unclear

competition_signal:
low / medium / high / unknown

profit_signal:
healthy / thin / bad / unknown

saturation_risk:
low / medium / high

quality_risk:
low / medium / high
```

## 10. 前端采集字段要求

为了让模型真正判断“产品机会”，需要从 Temu 前端采集以下字段。

如果商品来自 Amazon、1688 或其他平台，也需要保留来源平台字段：

```text
source_platform
source_product_id
source_url
source_title
source_image
source_price
source_sales_signal
```

但最终竞争判断仍然必须回到：

```text
这个商品在 Temu 上有多少相似竞品？
这些 Temu 竞品销量如何？
这些 Temu 竞品价格是否已经打穿？
Temu 上是否还有进入窗口？
```

### 10.1 商品自身字段

```text
searchKeyword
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
hasMegaSale
hasLastDay
hasStarStore
```

### 10.2 选品助手字段

```text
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

### 10.3 竞争环境字段

```text
resultCountCaptured
soldListingCount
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

这些字段的目的：

```text
判断同款是否多
判断相似竞品是否多
判断前端竞品少但同类总GMV是否高
判断是否被头部链接垄断
判断价格是否被打穿
判断这个产品方向是否还有进入窗口
```

## 11. 最终推荐动作

模型或大模型标记后，不直接等于上架。

正确流程：

```text
1. 模型筛出 A/B 候选
2. 人工查看主图、标题、销量、评论、价格
3. 检查同款 / 相似款数量
4. 核算供货价、售价、物流和利润
5. 判断是否有差异化空间
6. 小批量测试上架
7. 根据真实点击、收藏、加购、订单反馈继续迭代
```

## 12. 总结

本逻辑的核心是：

```text
需求真实
趋势向上
竞争未满
利润可做
风险可控
现在进入仍有机会
```

最终要训练的不是“销量预测模型”，而是：

```text
Temu 产品进入机会判断模型
```

向量竞争库设计详见：

```text
VECTOR_COMPETITION_KB_DESIGN.md
```

## 20. 同款 / 强竞品相似度阈值

相似度判断第一阶段使用严格阈值：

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

其中 `>= 0.90` 的商品才进入 `temu_same_product_count`。

## 21. Temu 销售数据采集约束

不要为了销售数据进入 Temu 商品详情页。

判断潜力时，销售、GMV、评论、店铺等字段优先来自：

```text
搜索结果页商品卡片
Temu 选品助手卡片面板
搜索结果页 HTML / DOM
```

缺失字段宁可留空，也不要通过批量打开详情页补数据。
