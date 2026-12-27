# D 部分运行与复现说明

> 适用版本：`d-stats-1.0.0`。D 只需冻结的仓库数据，不需要克隆 pytest/requests/attrs 源码仓库，也不需要 LibCST/PyDriller 重新解析；只读 `data/` 与 B 的验证表。

## 1. 环境

- Python 3.9+（本轮在 Windows、Python 3.9.1 下验证）；建议使用项目说明的 Python 3.11 环境。
- D 的直接依赖：`numpy`、`pandas`、`scipy`、`statsmodels`、`matplotlib`、`Pillow`（已写入根目录 `requirements.txt` 的 D 段；Pillow 用于 PNG 解码与像素级交付校验）。
- 中文字体：图形使用 Microsoft YaHei，未安装时按 `font_manager` 中已安装字体回退（SimHei / Noto Sans CJK SC / DejaVu Sans）。Linux 干净环境若没有 CJK 字体，应先安装任一中文字体，否则图题中的中文可能缺字。
- 本轮实测库版本（也写入 `reports/analysis_manifest.json`）：Python 3.9.1、numpy 2.0.2、pandas 2.3.3、scipy 1.13.1、statsmodels 0.14.6、matplotlib 3.9.4、Pillow 11.3.0。实际采用字体 Microsoft YaHei（`msyh.ttc`，`figure_rendering.font_sha256` 记录其文件 SHA-256）；manifest 的 `figure_rendering` 同时记录后端、DPI 与字体族。

## 2. 安装与运行（从仓库根目录）

PowerShell：

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m fixreg.stats
```

也可以只安装 D 的直接依赖：`python -m pip install pandas numpy scipy statsmodels matplotlib`。
预期标准输出：

```text
analysis=d-stats-1.0.0 rows=1963 regression=818/1963 (41.67%) tables=15 figures=6 summary=reports\summary.md
```

`python -m fixreg.stats` 会依次完成：读入并校验四张 A/B/C 表与 B 的 test3 参考标签 → 计算统计表和 logistic 模型 → 生成 `reports/summary.md` → 调用 `fixreg.plots` 生成 6 张 PNG → 写 `reports/analysis_manifest.json`。任一步不可行时抛 `AnalysisInputError` 或依赖异常，不会拿空结果/缺失值静默算比例。

只重画图（表已存在时）：

```powershell
$env:PYTHONPATH = "src"
python -m fixreg.plots --tables-dir reports/tables --out-dir reports/figures
```

只生成表、不画图：`python -m fixreg.stats --skip-figures`。

## 3. 测试与交付校验

```powershell
$env:PYTHONPATH = "src"
python -m unittest tests.test_stats tests.test_plots -v
python tools/verify_d_delivery.py
```

- `tests/test_stats.py`（13 项）：Wilson 区间、Holm 校正、输入键/公式不变量、冻结数据自洽、模型方向与数值、test3 参考标签混淆矩阵、完整写入流程。
- `tests/test_plots.py`（4 项）：六张 PNG 存在且尺寸可读、统计表可回读、二次生成字节相同，并验证重新压缩后字节不同但 RGBA 像素相同的 PNG 能通过像素校验、改一个像素会被拒绝。
- `tools/verify_d_delivery.py`：核对输入/输出文件 SHA-256、图的尺寸与 RGBA 像素指纹，并在临时目录重跑 D 流程；15 表与 summary 按字节比较，6 张图按 Pillow 解码后的 RGBA 像素比较。

测试只需冻结数据，不需要重新采集。若环境没有安装 D 的依赖，会先在 import 阶段报 `ModuleNotFoundError`，按 §1 安装即可。

## 4. 输出文件

统计表（`reports/tables/`，共 15 个 `d_*.csv`）：

- `d_sample_flow.csv`：样本流转与解析完整性；
- `d_overall_summary.csv`：总体指标及 Wilson 区间；
- `d_outcome_components.csv`：严格证据的互斥构成；
- `d_assertion_types.csv`：七类新增断言按全部/项目的数量与占比；
- `d_annual_stats.csv`：全部与分项目的 2007–2026 年度统计；
- `d_project_summary.csv`、`d_project_tests.csv`、`d_project_pairwise.csv`：项目描述、卡方与两两 Fisher + Holm；
- `d_logistic_models.csv`：8 个 logistic 模型的全部系数（40 行）；
- `d_size_groups.csv`、`d_size_quartiles.csv`：按证据组和源码规模分组的提交规模；
- `d_sensitivity.csv`：候选集内样本/口径敏感性；
- `d_test3_confusion.csv`：用 B 的 test3 参考标签复算的混淆矩阵和指标；
- `d_test3_outcome_sensitivity.csv`、`d_test3_outcome_test.csv`：test3 规则阳性 30 条中按参考标签分层的严格伴随率及 TP/FP 比较。

图（`reports/figures/`）：

| 文件 | 内容 |
|---|---|
| `d01_overall_rates.png` | 总体证据构成与 Wilson 95% CI |
| `d02_annual_trends.png` | 年度趋势：预测修复占比与严格伴随率，2026 用空心点和阴影标记为不完整 |
| `d03_project_differences.png` | 分项目差异（全部候选 / 只有测试改动的候选） |
| `d04_size_gradient.png` | 非测试 Python 源码改动量分组与伴随率 |
| `d05_assertion_types.png` | 新增断言类型构成（按项目） |
| `d06_sensitivity.png` | 主口径与各敏感性/替代口径的森林图 |

其它文件：

- `reports/summary.md`：脚本生成的数字摘要（论文正文的取数入口，避免手抄）；
- `reports/analysis_manifest.json`：输入/输出的 SHA-256、行数、库版本、参数，以及每张图的 `width`、`height`、`pixel_sha256` 与 `figure_rendering`（字体/DPI/Pillow）；
- `docs/analysis_plan.md`：口径与模型；
- `docs/handoff_D_to_E.md`：E 的集成接口、缺口与待办；
- `thesis/sections/06_实证结果与分析.md`：D 主笔的第 5 章稿。

## 5. 自定义路径

```powershell
$env:PYTHONPATH = "src"
python -m fixreg.stats `
  --classified data/processed/commits_classified.csv `
  --analysis data/processed/fix_test_analysis.csv `
  --file-changes data/raw/file_changes.csv `
  --commits data/raw/commits.csv `
  --reference-test3 data/processed/d_test3_reference.csv `
  --validation reports/tables/validation_test3_metrics.csv `
  --out-dir reports
```

`--out-dir` 下会写入 `tables/`、`figures/`、`summary.md` 与 `analysis_manifest.json`（会覆盖同名 D 输出表，但不会删其它文件）。B 的 `validation_test3_metrics.csv` 只读，用于核对参考标签复算结果；若该文件不存在，校验跳过并在 manifest 的 inputs 中不列该项。

## 6. 如何判断复跑一致

1. `reports/analysis_manifest.json` 的 `inputs[].sha256` 必须与输入文件一致；
2. `outputs[].sha256` 必须与当前表/图/摘要的已提交字节一致；图还须满足 `width`/`height` 与 `pixel_sha256`（Pillow 解码后的 RGBA 字节哈希）一致；
3. `python tools/verify_d_delivery.py` 会在临时目录重新运行 D 流程：15 表与 summary 按字节比较，6 张图按**解码后的尺寸与 RGBA 像素**比较；若一致输出 `D DELIVERY OK`（不同 Pillow/zlib 压出的 PNG 字节可以不同，只要像素一致即通过）；
4. 完整运行不依赖网络、GitHub API 或原始项目仓库，只依赖仓库中的冻结文件与 D 的 Python 依赖。

为保证跨平台 SHA-256 一致，`.gitattributes` 对 manifest 涉及的 D 生成表、`summary.md`、`d_test3_reference.csv`、`validation_test3_metrics.csv` 和 `commits_classified.csv` 锁定 LF（这些文件在仓库中的 blob 是 LF；Windows 的 `core.autocrlf=true` 会把未锁定的工作区副本转成 CRLF）。`data/processed/fix_test_analysis.csv` 的仓库 blob 本身是 CRLF，保持 C 的原始字节，不加 `eol=lf`。若自行改变这些文件的行尾，需重新生成 manifest，否则哈希校验会失败。

**PNG 的跨环境口径（回应 E §4.4；E 2026-12-27 最终复核修订）**：PNG 的 `IDAT` 压缩字节会随 Pillow/zlib 版本变化，所以 `outputs[].sha256` 对图是“该文件的原始字节指纹”，不是跨环境不变量；跨环境复现图内容用 `pixel_sha256`（Pillow 解码为 RGBA8 后对字节做 SHA-256）并同时检查宽高。`verify_d_delivery.py` 已改为该像素级比较。**注意：图的内容像素不只取决于 Pillow，也取决于 matplotlib 版本**——E 开发期用 matplotlib 3.11.2 + Pillow 13.0.0 重画时 6 张图与冻结图像素不同；改用 `requirements-lock.txt` 的 matplotlib 3.9.4 + Pillow 11.3.0 后，D/E 的校验均通过（`D DELIVERY OK` / `E DELIVERY OK`）。如需逐字节匹配 PNG，仍需同时锁定 Pillow/zlib 与字体。

## 7. 已知输出约定

- 表内比例/区间都是 0–1 小数（不是 0–100 的百分数）；正文中的 `%` 是显示时乘 100 并保留两位小数。
- 分母为 0 的组其率为空（CSV 为空单元格，pandas 读为 NaN）；年度表中 requests 的 2020、2025 等修复候选为 0 的行即如此。
- `d_annual_stats.csv` 的 `is_complete_year=0` 只对应 2026；趋势模型只用 1 的行。
- `d_logistic_models.csv` 同时有 `coefficient`（log-odds）和 `odds_ratio`；论文汇报 OR 与 95% CI。
