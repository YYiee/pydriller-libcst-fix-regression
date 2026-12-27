# D → E 交接单：统计分析与图表

> 交付版本：`d-stats-1.0.0`　｜　交付人：成员 D　｜　下游：E（统一 CLI / 干净环境复现）与 A（论文统稿）

## 1. 一句话状态

D 的统计、敏感性、表图和第 5 章初稿已完成并可在冻结数据上复跑。D 未改 A/B/C 的冻结输入和任何标签；`data/processed/d_test3_reference.csv` 是 D 为敏感性分析从 B worktree 抽取并逐项复算一致的最小派生表，需要 B/A 确认后再随 D 的 PR 正式合并。

## 2. 入口与接口

```powershell
$env:PYTHONPATH = "src"
python -m fixreg.stats                 # 写 15 张表 + summary + 6 图 + manifest
python -m fixreg.stats --skip-figures  # 只写表与摘要
python -m fixreg.plots                 # 只从表重画图
python tools/verify_d_delivery.py
```

E 在自己的 `run.py` 中接入时，优先调用稳定函数而不是复制计算：

```python
from fixreg.stats import run_analysis
result = run_analysis(out_dir="reports", make_figures=True)
# result["tables"]: Dict[str, pandas.DataFrame]
# result["summary_path"], result["figure_paths"], result["manifest_path"]
```

可选覆盖的参数：

`run_analysis(classified_path=..., analysis_path=..., file_changes_path=..., commits_path=..., reference_path=..., validation_path=..., out_dir=..., make_figures=True)`。

CLI 对应：`--classified`、`--analysis`、`--file-changes`、`--commits`、`--reference-test3`、`--validation`、`--out-dir`、`--skip-figures`。建议 `run.py analyze` 保留这些参数；`--validation` 不可读时 D 当前会将其视为不存在而跳过 B 指标复核，但参考标签读不到会报错。

- 输入不可用/不满足不变量会抛 `fixreg.stats.AnalysisInputError`（包括缺列、重复键、候选集不一致、C 合成公式或明细不一致、test3 参考标签与 B 指标不一致）。E 在 CLI 层统一捕获、打印消息并返回非零即可，**不要吞异常继续出数**。
- 输出目录默认 `reports`：D 只会写 `reports/tables/d_*.csv`、`reports/figures/d*.png`、`reports/summary.md`、`reports/analysis_manifest.json`，不会改 B/C 现有表。

## 3. D 的交付文件

- 代码：`src/fixreg/stats.py`、`src/fixreg/plots.py`；测试：`tests/test_stats.py`、`tests/test_plots.py`；验证：`tools/verify_d_delivery.py`；
- 口径/运行：`docs/analysis_plan.md`、`docs/run_guide_analysis.md`、本交接单；
- 自动产物：`reports/tables/d_*.csv`（15 个）、`reports/figures/d01…d06*.png`、`reports/summary.md`、`reports/analysis_manifest.json`；
- 论文：`thesis/sections/06_实证结果与分析.md`（第 5 章初稿，9 张表、6 张图；数字取自 `summary.md`）；交叉审阅：`reports/d_cross_review_chapter4.md`；
- 依赖：根 `requirements.txt` 已加入 D 的直接依赖（numpy、scipy、statsmodels、matplotlib、Pillow，并保留验证版本注释）。
- 数据：`data/processed/d_test3_reference.csv`（300 行，B test3 参考标签的最小派生，非新标注）。

## 4. E 需要接入/验证的事项

1. 在 `run.py` 增加 `analyze`（或同等）子命令，调用 `fixreg.stats.run_analysis`；`python -m fixreg.stats` 作为直接入口保留；
2. README 增补 D 运行入口、依赖与输出说明（README 主维护仍是 E）；
3. 在干净环境执行 `pip install -r requirements.txt`、D 测试与验证脚本，确认依赖安装不会破坏 pydriller/PyDriller/LibCST 的环境（本轮在 Python 3.9.1 + conda 已验证 D；项目采集环境仍建议 Python 3.11）；
4. 统一捕获 `AnalysisInputError`、文件不存在等异常；统计失败要非零退出，不能使用旧表冒充新结果；
5. 在最终测试清单中加入 D 的 17 项测试及 `tools/verify_d_delivery.py`；E 自己的端到端测试可检查 `run.py analyze` 后关键表 hash/关键值；
6. 固定平台中文字体，或在干净环境安装 Microsoft YaHei/SimHei/Noto Sans CJK。D 的图已内置字体回退；
7. 合并 PR 时同步刷新 `reports/analysis_manifest.json`（重新运行生成即可）。
8. **E §4.4 PNG 校验反馈（D 已修，2026-12-25）**：`verify_d_delivery.py` 现在比较 Pillow 解码后的尺寸与 RGBA 像素，不再把随 Pillow/zlib 版本变化的 PNG 压缩字节当作失败。manifest 的 figure 输出新增 `width`、`height`、`pixel_sha256`，新增 `libraries.pillow` 与 `figure_rendering`（DPI、字体族、字体文件哈希）；`requirements.txt` 明确列出 `Pillow>=9.2`。

## 5. 需 A/B 统一处理的事项（D 未越权修改）

### 5.1 旧稿数字与旧口径必须替换

当前 `thesis/论文分工与统稿说明.md`、`thesis/sections/00_摘要.md`、`00_Abstract.md`、`01_引言.md`、`thesis/大连理工大学本科毕业论文_缺陷修复提交是否伴随回归测试.docx` 仍保留上一轮理想化数值与旧设计：如 42.9%、pytest 50.0% / requests 19.8% / attrs 60.6%、Accuracy 85.2%、Precision 76.2%、Recall 98.4%、F1 0.859、“v1–v4 四轮/540 条”及“z 检验”。这些与当前冻结的 B 验证表（test3 Accuracy 89.33%、Precision 63.33%、Recall 47.50%、F1 0.5429；525 条、111 修复 / 414 非修复）不一致，**不得再作为最终结果引用**。以 `reports/summary.md` / D 表为准。`docs/project_management.md` §8 的“7 主表 + 9 图”、42.9% 与旧 test3 指标同样是旧检查项，请 A 在统稿时更新。

### 5.2 B 的逐条标注材料

主分支没有 `data/labels/`（项目检查清单却要求四套齐全）。D 只补了 test3 的最小参考列 `data/processed/d_test3_reference.csv`，便于复跑 D 的敏感性：

- 来源为 B 不在仓库中的工作区 `manual_labels.csv` 与 `test3_key.csv`，原文件 sha256 见 `docs/analysis_plan.md` §2.1；
- 唯一空值 T3-077 根据 B 第 4 章明确结论填为参考修复；其余原值复制；
- 证据：复算 TP=19/FP=11/FN=21/TN=249、precision 63.33%、recall 47.50%、F1 0.5429、accuracy 89.33%，与 B 的已提交验证表一致；程序 `run_analysis` 会逐项核对，不一致会中止。

请 B 确认该派生表或由 B 提供正式版本；如 B 给出逐条正式表与不同值，替换 `d_test3_reference.csv` 后使用同一 D 入口重跑即可。若不认可该派生表，则 D 的 `test3` 敏感性部分需删除/标注为未验证，主表结果依然可独立复跑。

### 5.3 数据质量边界（只提示，不改标签）

- B 的 `is_fix=1` 中有 476/1,963（24.25%）条无非测试 Python 源码改动（77 条仍有严格测试证据）；1 条是 0 文件改动的分支收尾空提交（pytest `35da487d462a958ee3106641f42caf98422b0680`）。这说明标题规则候选含可观噪声，主文必须限定为“修复候选”，并在第 6 章有效性威胁中讨论；不能把它当“真实缺陷修复总体”。
- 95 条候选含 LibCST 解析回退文件；主结果保留，敏感性中已单列排除。
- 2026 年只到快照最晚作者日期（UTC 2026-12-17），为不完整年份；正式趋势只用 2007–2025。

### 5.4 论文主笔与交叉审阅

D 已写第 5 章稿，并已提交对 B 第 4 章的交叉审阅记录：`reports/d_cross_review_chapter4.md`（核对 525 条、111/414、7 条裁决及 test3 的 19/11/21/249；建议 A 将本条填入统稿交叉审阅表）。E 的第 6/8 章尚未在 `thesis/sections/` 中落稿，E 稿出来后如需要可再互审；摘要公共核对和全文校对时，请 D 参与并检查所有 D 数字与 `summary.md`。

## 6. 验收清单（E）

- [ ] `python -m unittest tests.test_stats tests.test_plots -v` → 17 项全部通过；
- [ ] `python tools/verify_d_delivery.py` → `D DELIVERY OK`；
- [ ] `python -m fixreg.stats` 输出 `tables=15 figures=6`，summary 含 `818/1963 = 41.67%`；
- [ ] `reports/analysis_manifest.json` 的 input/output sha256 与文件一致，figure 的 width/height/pixel_sha256 与解码结果一致；
- [ ] `run.py analyze` 能调用 D，失败时非零退出；
- [ ] 第 5 章表/图编号、数字与 `reports/summary.md`、CSV 一致，摘要/旧稿旧数字已删除；
- [ ] D 的 PR 只改 D 所有文件（加 `requirements.txt`、`data/processed/d_test3_reference.csv`、D 文档/论文），没有覆盖 `data/raw/`、B/C 的 CSV 或原 C 源码。
