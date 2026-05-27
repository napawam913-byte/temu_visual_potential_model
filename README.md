# Temu Visual Potential Model

## 当前主路线

当前新增主路线文档：

```text
1688_TEMU_VALIDATION_ROADMAP.md
1688_PLUGIN_ANALYSIS.md
```

项目方向从单纯的 Temu 高潜商品模型，升级为“1688 货源驱动的 Temu 上架机会验证系统”：前期开源阶段用 Codex 建立高质量判断样本，后续节流阶段逐步用本地模型、RPA、图片/标题向量、LightGBM/XGBoost 替代高成本环节。

第一版 1688 商品池模板：

```text
templates/1688_supply_pool_template.csv
data/raw/1688_supply_pool/
```

把 1688 插件导出、手工整理或工作台导出的 CSV/XLSX/JSON/JSONL 放入 `data/raw/1688_supply_pool/` 后，可以运行：

```powershell
python scripts/normalize_1688_supply_pool.py --input "D:\learning\temu_visual_potential_model\data\raw\1688_supply_pool\your_1688_file.xlsx" --output-dir "D:\learning\temu_visual_potential_model\outputs"
```

输出：

```text
outputs/1688_supply_pool_normalized_<timestamp>.xlsx
outputs/1688_temu_validation_tasks_<timestamp>.xlsx
```

## 最新方案文档

当前项目已经从“周销量代理模型”升级为“Temu 产品进入机会判断模型”。后续以以下文档为准：

```text
FULL_PIPELINE_DESIGN.md
全链路方案：采集、统一数据结构、图片处理、SigLIP/open_clip 向量、hnswlib 向量库、Temu 竞争检索、Codex/GPT 标注、LightGBM 训练、HTML 看板。

OPPORTUNITY_JUDGMENT_LOGIC.md
高潜商品判断逻辑和 A/B/C/D 标注标准。

VECTOR_COMPETITION_KB_DESIGN.md
Temu 向量竞争库设计，用于判断任意平台商品在 Temu 上的同款/同类竞争情况。
```

核心原则：

```text
商品来源可以多平台，竞争判断永远看 Temu。
```

用于训练 Temu 商品「销量潜力 / 点击潜力代理模型」的第一版项目。

这一版不训练 CTR 模型，因为当前数据没有 impressions / clicks。训练目标是用商品主图、英文标题、类目、价格、店铺数据等信息，预测商品是否属于「高潜商品」。

默认标签规则：

- 优先使用 `周销量`
- `周销量` Top 20% 标记为 `high_potential = 1`
- 其他商品标记为 `high_potential = 0`
- 如果 `周销量` 不可用，会按顺序尝试 `月销量`、`日销量`、`GMV($)`、`总销量`

## 项目结构

```text
temu_visual_potential_model/
  train.py
  predict.py
  requirements.txt
  README.md
  temu_visual_potential_model/
    data_io.py
    embeddings.py
    features.py
    images.py
    labels.py
    modeling.py
    prediction_output.py
    schema.py
  cache/
    images/
    embeddings/
  models/
  outputs/
```

所有缓存、模型和输出文件默认都保存在项目文件夹内。

## 安装

建议使用 Python 3.11 或 3.12。CPU 可以运行，只是 open_clip 提取 embedding 会慢。

```powershell
cd D:\learning\temu_visual_potential_model
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果 `open_clip_torch` 或 `torch` 安装失败，先单独安装 PyTorch，再安装 open_clip：

```powershell
pip install torch torchvision
pip install open_clip_torch
```

如果 `lightgbm` 安装失败，通常可以先升级 pip：

```powershell
python -m pip install --upgrade pip setuptools wheel
pip install lightgbm
```

## 训练

```powershell
python train.py --input "C:\Users\AA\Downloads\2058788531332263938.csv"
```

说明：示例文件虽然扩展名是 `.csv`，但内容实际是 Excel/xlsx。本项目会按文件内容自动识别格式。

常用参数：

```powershell
python train.py `
  --input "C:\path\to\products.xlsx" `
  --device auto `
  --test-size 0.2 `
  --top-quantile 0.8
```

输出文件：

- `models/model.pkl`
- `models/feature_columns.json`
- `models/label_config.json`
- `outputs/metrics.json`
- `outputs/feature_importance.csv`
- `outputs/training_predictions.xlsx`
- `cache/images/`
- `cache/embeddings/`

## 预测

```powershell
python predict.py --input "C:\path\to\new_products.xlsx"
```

默认输出：

```text
outputs/predictions_<输入文件名>_<时间戳>.xlsx
```

也可以指定输出路径，但建议仍放在项目内：

```powershell
python predict.py `
  --input "C:\path\to\new_products.xlsx" `
  --output "D:\learning\temu_visual_potential_model\outputs\new_predictions.xlsx"
```

## 输出预测字段

预测 Excel 包含：

- 商品ID
- 商品标题（英文）
- 商品主图
- 周销量
- high_potential_label
- predicted_high_potential_probability
- prediction_rank
- recommendation

## 字段识别

脚本会自动识别中文字段名，包括：

- 商品ID
- 商品标题（英文）
- 商品主图
- 商品轮播图
- 商品视频
- 商品链接
- 前台分类（英文）
- 后台分类
- 美元价格($)
- GMV($)
- 总销量
- 日销量
- 周销量
- 月销量
- 评分
- 总评论数
- 上架时间
- 店铺ID
- 店铺名
- 托管模式
- 在售商品数
- 店铺总销量
- 店铺评分
- 粉丝数
- 收藏时间 / 收录时间

## Smoke Test

如果只是验证读取、特征拼接和训练流程能跑通，可以使用零 embedding 模式。这个模式不会生成真实视觉/文本特征，不能用于实际选品评分。

```powershell
python train.py --input "C:\Users\AA\Downloads\2058788531332263938.csv" --embedding-mode zero --limit 200
```

正式训练请使用默认的 `--embedding-mode open_clip`。
