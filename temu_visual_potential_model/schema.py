from __future__ import annotations

import re
import unicodedata


def normalize_name(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip().lower()
    if text in {"nan", "none", "null"}:
        return ""
    text = text.replace("（", "(").replace("）", ")")
    text = re.sub(r"[\s_\-/#:：,，。.;；'\"`~!！?？\[\]【】{}<>《》|\\]+", "", text)
    text = text.replace("(", "").replace(")", "")
    text = text.replace("$", "").replace("￥", "").replace("¥", "")
    return text


FIELD_ALIASES: dict[str, list[str]] = {
    "product_id": [
        "商品ID",
        "商品id",
        "产品ID",
        "产品id",
        "product_id",
        "product id",
        "item_id",
        "goods_id",
    ],
    "title_en": [
        "商品标题（英文）",
        "商品标题(英文)",
        "商品英文标题",
        "英文标题",
        "商品标题",
        "title",
        "product_title",
        "product title",
    ],
    "main_image": [
        "商品主图",
        "主图",
        "主图链接",
        "商品主图链接",
        "image",
        "image_url",
        "main_image",
        "main image",
    ],
    "carousel_images": [
        "商品轮播图",
        "轮播图",
        "轮播图链接",
        "carousel_images",
        "gallery_images",
    ],
    "video_url": ["商品视频", "视频", "视频链接", "video", "video_url"],
    "product_url": ["商品链接", "链接", "product_url", "product link", "url"],
    "front_category_en": [
        "前台分类（英文）",
        "前台分类(英文)",
        "前台英文分类",
        "前台分类",
        "front_category",
        "front category",
        "category_en",
    ],
    "backend_category": ["后台分类", "后端分类", "backend_category", "backend category"],
    "price_usd": [
        "美元价格($)",
        "美元价格",
        "价格($)",
        "价格",
        "price",
        "price_usd",
        "usd price",
    ],
    "gmv_usd": ["GMV($)", "GMV", "gmv_usd", "gmv"],
    "total_sales": ["总销量", "销量", "total_sales", "total sales"],
    "daily_sales": ["日销量", "daily_sales", "daily sales"],
    "weekly_sales": ["周销量", "weekly_sales", "weekly sales"],
    "monthly_sales": ["月销量", "monthly_sales", "monthly sales"],
    "rating": ["评分", "商品评分", "rating", "product rating"],
    "review_count": ["总评论数", "评论数", "review_count", "reviews", "review count"],
    "listed_time": ["上架时间", "上架日期", "listed_time", "listed date"],
    "shop_id": ["店铺ID", "店铺id", "shop_id", "shop id"],
    "shop_name": ["店铺名", "店铺名称", "shop_name", "shop name"],
    "shop_type": ["托管模式", "店铺模式", "shop_type", "shop type", "managed type"],
    "shop_product_count": [
        "在售商品数",
        "店铺在售商品数",
        "shop_product_count",
        "shop product count",
    ],
    "shop_total_sales": ["店铺总销量", "shop_total_sales", "shop total sales"],
    "shop_rating": ["店铺评分", "shop_rating", "shop rating"],
    "follower_count": ["粉丝数", "关注数", "follower_count", "followers"],
    "collected_time": [
        "收藏时间",
        "收录时间",
        "采集时间",
        "collected_time",
        "collection time",
    ],
}

ALIAS_TO_CANONICAL: dict[str, str] = {}
for canonical_name, aliases in FIELD_ALIASES.items():
    for alias in aliases + [canonical_name]:
        ALIAS_TO_CANONICAL[normalize_name(alias)] = canonical_name

NUMERIC_FEATURES = [
    "price_usd",
    "gmv_usd",
    "total_sales",
    "daily_sales",
    "weekly_sales",
    "monthly_sales",
    "rating",
    "review_count",
    "listed_days",
    "shop_rating",
    "shop_total_sales",
    "shop_product_count",
    "follower_count",
]

CATEGORICAL_FEATURES = ["category", "shop_type"]

LABEL_CANDIDATES = [
    "weekly_sales",
    "monthly_sales",
    "daily_sales",
    "gmv_usd",
    "total_sales",
]
