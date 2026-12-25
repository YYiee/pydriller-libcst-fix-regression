# D 部分分析方案与口径

> 版本：`d-stats-1.0.0`　｜　负责人：成员 D　｜　实现：`src/fixreg/stats.py`、`src/fixreg/plots.py`
> 本文件记录 D 的最终分析口径；具体结果和图表由脚本从冻结数据生成，见 `reports/summary.md`。

## 1. 分析问题与边界

D 在已冻结的 A 原始数据、B 修复候选与 C 测试特征上完成统计，不重跑 PyDriller/LibCST，不改 B 的 `is_fix`、`fix_confidence`，不改 C 的 `has_regression_test` 定义。对应论文已有研究问题：

- RQ1：B 识别出的修复候选中，有多大比例伴随严格口径的回归测试证据？
- RQ2：修复候选占全部非合并提交的比例，以及修复候选中的严格伴随率，随年份如何变化？
- RQ3：pytest、requests、attrs 三个项目的严格伴随率是否存在差异？
- RQ4：新增断言有哪些类型？提交规模与严格回归测试证据是否存在关联？

所有比例均以 B 的 `is_fix=1` 预测候选为总体，不能解释为“所有真实缺陷修复”或“经人工确认的缺陷修复”的总体比例。`has_regression_test` 是静态代码特征，不表示测试实际运行过、能复现原缺陷或一定能阻止回归。

## 2. 输入与连接

| 输入 | 用途 | 约束或校验 |
|---|---|---|
| `data/raw/commits.csv` | 提交主表、年份、文件改动统计 | `(project, hash)` 唯一；与 `commits_classified.csv` 键集合、行数相同 |
| `data/raw/file_changes.csv` | 派生源码改动规模 | 每个键可有多个文件行；聚合的文件数、增删行数须与 `commits.csv` 相同 |
| `data/processed/commits_classified.csv` | B 标签、`fix_confidence` | 全量 20,114 行；`is_fix` 0/1；候选 1,963 条 |
| `data/processed/fix_test_analysis.csv` | C 测试/断言特征与解析元数据 | 与 B 的 `is_fix=1` 键、行数相同；检查合成公式、计数明细、JSON 长度等 |
| `data/processed/d_test3_reference.csv` | B 的 test3 逐条参考标签（D 的最小型派生表） | 与 B 已提交的 `validation_test3_metrics.csv` 复算完全一致 |

主连接键为 `(project, hash)`，合并使用一对一左连接并校验，不按文件或路径连接。D 当前输入体检：C 表 1,963 行，`analysis_complete=1` 1,963 行、`analysis_complete=0` 0 行，因此主分母为 1,963；另有 95 条候选含解析回退文件（已纳入 C 的结果，另作敏感性）。

### 2.1 test3 参考标签的可追溯说明

仓库已提交 B 的 `reports/tables/validation_test3_metrics.csv`，但没有随主分支提交 `data/labels/` 逐条标注。为了做“人工参考标签层”的敏感性分析，D 从 B 的未入库工作区取得其 `manual_labels.csv` 与 `test3_key.csv`，只抽出 test3 的 `sample_id/project/hash/stratum/rule_label/reference_label` 六列，形成最小的 `data/processed/d_test3_reference.csv`（不改 B 的标签文件）。其中 B 工作区初稿的唯一空值是 T3-077，B 的第 4 章已经明确将其认定为参考修复，因此该条填 1；其余取值原样来自 B 的工作区。该文件复算得到 TP=19、FP=11、FN=21、TN=249、precision=63.33%、recall=47.50%、F1=0.5429、accuracy=89.33%，与 B 已提交验证表逐项一致（程序在运行时会校验，不一致则中止）。

来源文件的 SHA-256：`manual_labels.csv` 为 `2e50f7519158079b68bfac90a4b0ab8e9dd13859f851c1b02ad89e512fb5564b`，`test3_key.csv` 为 `5d8eb0d0492470e1cc284a320b624476a0c373057390e302128c554362784779`；派生的 `d_test3_reference.csv` 为 `7045e39442ad40d8b4ca5837d541b5d0e7734ab33345c7dd3e8eb4f879666831`。这份参考标签是 B 的标注/裁决结果，不是 D 的新标注；其验证性质仍受 B 第 4 章所述限制。

## 3. 变量定义

| 名称 | 定义 | 备注 |
|---|---|---|
| `y` / `has_regression_test` | C：`has_test_changes and (has_new_test_function or has_new_assertion)` | 主结果；沿用 C 原值，逐条验证公式 |
| 粗口径 | `has_test_changes=1` | 只代表有测试文件改动，不等同于新增了测试或断言 |
| 新增测试函数 / 新增断言 | C 的 `has_new_test_function` / `has_new_assertion` | 用于拆解主结果的组成 |
| `year` | A 的 `year`（`author_date` 的年份） | 不用 `commit_date` 重算；跨年提交沿用 A 口径 |
| `year_c` | `year - 2016` | 只改变截距，不改变年份斜率/OR |
| `has_source_change` | `src_churn > 0` | — |
| `src_churn` | `file_changes` 中 `is_python=1` 且 `is_test=0` 的 `lines_added + lines_deleted` 之和 | 避免把测试改动行数算进解释变量；文件行缺失的 1 条候选按 0 计并单列核对 |
| `total_churn` | 全部文件行的增删行数之和 | 仅作描述性对照，不进入规模关联主模型（包含测试改动，存在机械相关） |
| `log2_source_churn` | 正值源码改动候选的 `log2(src_churn)` | 正值连续规模模型用；每 +1 等于翻倍 |
| `log2_source_churn_plus_1` | 全体候选的 `log2(src_churn + 1)` | 全候选连续规模补充模型、年份调整模型用 |

## 4. 统计口径

1. **置信区间**：单个比例使用 Wilson 95% 区间（`alpha=0.05`）；空分母返回缺失值，不作 0 处理。
2. **总体与分组**：报告事件数、分母、比例、Wilson 区间；按项目与年份列出全部组合（含修复候选为 0 的年份，其比例为缺失）。
3. **年度**：最大年份按快照的最晚作者日期判断是否完整。本快照最晚作者日期（UTC）为 2026-12-17，故完整年份为 2007–2025，2026 只在图中展示并标为不完整，不参加趋势检验。同时报告预测修复候选占比 `is_fix / 全部非合并提交`（全量分类表）与严格伴随率（修复候选表）。
4. **项目差异**：三项目 2×3 列联表用 Pearson 卡方（`correction=False`），报告 Cramér's V。三组两两比较用双侧 Fisher 精确检验，并在三次比较内用 Holm 校正；描述 Odds Ratio、组间百分点差。另以 logistic 模型控制年份与规模后比较。
5. **规模与补测试**：由于 476/1,963 条候选的 `src_churn=0`，先分“零源码改动”与正值四分位。正值候选以 `pd.qcut` 分成 Q1–Q4，报告每组的 n、事件数和 Wilson CI；连续模型只用正值候选的 `log2(src_churn)`，另用全候选“有源码改动 vs 零改动”模型补充。`total_churn` 的差异只做描述。
6. **回归模型**：二分类结果用 `statsmodels.api.Logit` 最大似然估计（通常的模型型标准误，双侧 Wald p，未做聚类调整）；OR=(exp(β))，CI=exp(Wald 95% CI)。核心模型如下（`is_pytest`、`is_attrs` 以 requests 为参照；`year_c=year−2016`）：

| 模型 id | 因变量 | 样本 | 解释变量 |
|---|---|---|---|
| `fix_share_trend_project` | 预测 `is_fix=1` | 全部提交、2007–2025 | `year_c`、项目哑变量 |
| `regression_rate_trend_project` | `has_regression_test` | 修复候选、2007–2025 | `year_c`、项目哑变量 |
| `regression_rate_trend_project_size` | `has_regression_test` | 修复候选、2007–2025 | 上述 + `log2(src_churn+1)` |
| `regression_rate_project_adjusted` | `has_regression_test` | 全部修复候选 | `year_c`、项目哑变量、`log2(src_churn+1)` |
| `regression_rate_size_continuous_positive` | `has_regression_test` | `src_churn>0` 的 1,487 条 | `log2(src_churn)`、`year_c`、项目哑变量 |
| `regression_rate_size_quartiles_positive` | `has_regression_test` | 同上 | 四分位组（Q1 参照）、`year_c`、项目哑变量 |
| `regression_rate_source_change_any` | `has_regression_test` | 全部修复候选 | `has_source_change`、`year_c`、项目哑变量 |
| `regression_rate_size_continuous_all` | `has_regression_test` | 全部修复候选 | `log2(src_churn+1)`、`year_c`、项目哑变量 |

全量系数、OR、CI、p 与 pseudo-R² 见 `reports/tables/d_logistic_models.csv`。模型是观测性关联，不做因果表述；年度模型仅用完整年份，项目/规模模型沿用全部快照年度。

## 5. 敏感性分析

- **仅高规则置信度**：`fix_confidence=high` 的 286 条（`fix_confidence` 是 B 的规则证据强度，不是准确率，也不是经过校准的“真修复概率”，不能替换主口径）；
- **排除解析回退**：排除 `parse_fallback_files` 非空的 95 条候选（只用 LibCST 正常解析的 1,868 条）；
- **排除部分年份**：只保留 2007–2025 的 1,864 条；
- **排除零源码改动**：只保留 `src_churn>0` 的 1,487 条；
- **替代结果 / 分母**：粗口径 `has_test_changes`（1,114/1,963，56.75%）；以及分母限为有测试改动的 1,114 条时的 818/1,114=73.43%。二者是不同 estimand，不与主口径混同；
- **test3 参考标签层**：使用 B 的 test3 300 条参考标签，报告规则阳性的 30 条中 TP=19 与 FP=11 的严格伴随率差异、双侧 Fisher 精确检验；用参考标签复算 B 的准确率等指标并在运行时核对。test3 的 21 条参考阳性漏判（FN）没有 C 的特征，不能估计其结果，**不做“真实修复总体”的校正估计**，也不把 TP 的 78.95% 当总体比例。

## 6. 数据体检发现的边界（不修改 B/C 标签）

- **476/1,963（24.25%）候选无任何非测试 Python 源码改动**，其中 77 条仍有严格回归测试证据、399 条没有。说明 B 的标题规则候选不是纯产品代码修复全集；这属于 B 第 4 章所述的分类噪声/边界，D 保留原标签并单列敏感性，不重新判定。
- **1 条候选（pytest `35da487d462a958ee3106641f42caf98422b0680`，2015，`Close branch contributing-fix`）有 0 个文件改动行**，属于分支收尾类空提交，但仍被 B 判为 `is_fix=1`、C 的 `analysis_complete=1` 且所有测试特征为 0。D 将其源码规模按 0 计，不臆造文件行。
- **95 条候选含 LibCST 解析回退文件**，已按 C 的交接口径保留并使 `analysis_complete=1`；敏感性中单独排除。
- **2026 年只有部分年度**，年度表保留并标注 `is_complete_year=0`，不纳入推断。

## 7. 质量控制与复现

- D 不修改 `data/raw/`、`commits_classified.csv`、`fix_test_analysis.csv`，输出仅写入 `reports/`；
- 输入校验不通过（缺列、重复键、键集合不一致、C 合成公式或计数明细不符、与 B 已发布验证表不一致等）时抛出 `AnalysisInputError` 并以非零退出；
- 全部统计表与 Markdown 摘要由 `python -m fixreg.stats` 生成，图只读这些表；再次运行应为相同字节；
- 生成 `reports/analysis_manifest.json`，记录输入/输出的 SHA-256、行数、运行环境与参数；
- 测试：`tests/test_stats.py` 与 `tests/test_plots.py`；完整校验入口见 `tools/verify_d_delivery.py`；
- 运行方式、依赖与输出清单见 `docs/run_guide_analysis.md`，E 的接入说明见 `docs/handoff_D_to_E.md`。
