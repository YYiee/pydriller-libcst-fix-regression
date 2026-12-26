# C → D 测试/断言变更识别交接单

交付文件为 `data/processed/fix_test_analysis.csv`（UTF-8 CSV）。以 `(project, hash)` 唯一定位提交，完整 40 位哈希与 B 的分类表一致。默认交付范围为 B 的 1,963 条 `is_fix=1` 候选；需要全量时用 `--scope all` 重新生成。

C 只提供测试代码的合成特征，不判断哪些提交属于缺陷修复，也不做实证统计。D 将本表与 B 的标签、A 的提交主表按 `(project, hash)` 连接后计算伴随率、年度趋势与项目差异。

## 1. 核心字段

| 字段 | 说明 |
|---|---|
| `project`、`hash`、`is_fix`、`fix_confidence`、`classifier_version` | 原样保留 B 的键与标签元数据，便于连接和按置信层做敏感性分析 |
| `has_test_changes` | 是否改动了测试文件（按 `src/fixreg/paths.py::is_test_path` 重新判定） |
| `n_test_files_changed` | 测试文件改动条目数；与 A 的 `test_files_changed` 一致 |
| `n_test_files_analyzed` | 成功比较的测试文件改动条目数 |
| `has_new_test_function`、`new_test_functions` | 是否新增测试函数、新增数量 |
| `new_test_function_details` | JSON 数组，元素为 `{name, file, line}` |
| `removed_test_functions`、`removed_test_function_details` | 删除的测试函数数量与位置 |
| `has_new_assertion`、`added_assertions` | 是否新增断言、新增断言条数（多重集差分） |
| `assertion_types_added` | JSON 对象，七类断言中新增的类型到条数 |
| `removed_assertions`、`removed_assertion_details` | 删除断言数量与位置 |
| `added_assertion_details` / `removed_assertion_details` | JSON 数组，元素为 `{type, code, file, line, function}` |
| `has_regression_test` | `has_test_changes and (has_new_test_function or has_new_assertion)` |
| `parse_fallback_files` | 使用逐行正则回退的文件路径数组（LibCST 解析失败但已处理） |
| `parse_fallback_details` | 回退明细 `{file, side, error}` |
| `parse_error_files` | 无法读取或无法得到任何分析结果的文件路径数组 |
| `analysis_errors` | 错误明细 `{file, side, error}` |
| `analysis_complete` | 1 表示没有读取/分析错误；0 表示该提交需在 D 汇总时单列 |
| `analyzer_version` | 当前为 `c-libcst-1.0.0` |

七类断言键为 `assert`、`pytest.raises`、`pytest.warns`、`unittest`、`mock`、`numpy.testing`、`fail`（`pytest.fail` 与 `self.fail` 合为一类）。`assert` 语句只取测试表达式，消息文本不参与比较。同一断言的修改期望值会同时计为 1 条新增与 1 条删除；纯空白、注释、格式调整不计为新增。

## 2. 解析失败与可分析数

- LibCST 无法解析历史 Python 2 语法时，退化为逐行正则统计；该文件进入 `parse_fallback_files`，结果仍参与比较，`analysis_complete` 仍为 1。正则回退对多行断言和复杂字符串的精度低于 LibCST。`from x import *` 不枚举具体别名，依赖星号导入的裸 `raises` 等断言调用可能漏计；文件本身仍由 LibCST 正常分析。
- 文件内容缺失、提交/父提交不存在等无法分析的情况进入 `parse_error_files`，对应提交 `analysis_complete=0`。该条目的差异不会被当成“没有测试变化”，也不会被当成“新增断言”；C 会跳过该文件的差分，其余文件仍按可分析部分聚合。D 应按交接单 §4 的口径单列不完整提交。
- 交接核对：候选数 = `is_fix=1` 的 1,963 条；可分析数 = `analysis_complete=1`；排除数 = `analysis_complete=0`。三者之和应等于候选数。

> 交付范围说明：本交付按 B→C 交接单允许的“候选集”口径，只有 1,963 行；A 的最终材料检查清单里“两张处理表行数一致”若按字面执行，需要改用 `--scope all` 生成与分类表同行的全量表（要重新解析约 6,474 个改测试提交、上万个历史文件版本，耗时显著），或由 A/D 把检查项改为按 `(project, hash)` 对齐。C 不会把未分析的提交填成 0 来凑行数。

## 3. 本轮运行结果

2026-12-24 用 `c-libcst-1.0.0` 在冻结快照上运行，范围为 B 的 1,963 条修复候选，仓库检出到 `projects_meta.csv` 的冻结 HEAD。运行环境为 **Python 3.12.4 + libcst 1.5.1**；冻结版 `fix_test_analysis.csv` 由 Python 3.12 生成，逐字节复现 C 需 Python 3.12。Python 3.11 可复现全部计数与标志，但约 5 行 f-string 断言的规范化文本不同（见 `docs/run_guide_test_analysis.md` §6）。

| 指标 | 数值 |
|---|---:|
| 候选提交数 | 1,963 |
| 有测试文件改动 `has_test_changes=1` | 1,114 |
| 伴随回归测试 `has_regression_test=1` | 818 |
| `new_test_functions` 合计 | 1,161 |
| `added_assertions` 合计 | 2,187 |
| `removed_assertions` 合计 | 799 |
| 含 LibCST 回退文件的提交 | 95 |
| `analysis_complete=0` 的提交 | 0 |
| B 置信层 high / medium | 286 / 1,677 |

分项目：

| 项目 | 候选数 | 有测试改动 | `has_regression_test=1` | 含回退文件 |
|---|---:|---:|---:|---:|
| pytest | 1,477 | 960 | 699 | 91 |
| requests | 397 | 103 | 77 | 4 |
| attrs | 89 | 51 | 42 | 0 |

新增断言类型合计：`assert` 1,939、`pytest.raises` 167、`unittest` 62、`pytest.warns` 14、`fail` 3、`mock` 2、`numpy.testing` 0。上述数字是 C 的测试侧特征计数，不是论文的最终伴随率；D 按 `is_fix=1` 分母计算比例、置信区间和项目比较。

## 4. 合并与统计建议

1. 以 `(project, hash)` 连接 `commits_classified.csv`、`fix_test_analysis.csv` 与 `commits.csv`，保持一对一，避免按路径或行重复计数。
2. 修复提交中伴随回归测试的分子为 `has_regression_test=1`，分母为 `is_fix=1`；报告时同时给出分母、可分析数和排除数。
3. 粗粒度对比“仅改动测试文件”的比例（`has_test_changes=1`）与严格口径（`has_regression_test=1`）时，注意二者定义不同，不能混写。
4. 敏感性分析可使用 `fix_confidence=high` 的子集；该分层是 B 的规则置信度，不是校准概率。
5. `new_test_functions` 与 `added_assertions` 是逐文件差分后汇总的计数；同一断言或测试函数跨文件移动会表现为“删除 + 新增”，跨文件合并口径需由 D 在分析说明中单列。

## 5. 复现

```powershell
# 1) 安装 C 的依赖（也可用环境已安装的 libcst）
pip install --target .deps "libcst==1.5.1"

# 2) 克隆三个研究对象仓库，并检出 data/raw/projects_meta.csv 中的冻结 HEAD
bash scripts/clone_repos.sh
python tools/checkout_snapshot.py

# 3) 生成测试分析表（默认只分析 is_fix=1）
$env:PYTHONPATH = "src;.deps"
python -m fixreg.test_analyzer

# 4) 核对交付物
python tools/verify_c_delivery.py
python -m unittest discover -s tests -p "test_*.py"
```

实现限制和字段口径见 `docs/data_dictionary.md` 与 `thesis/sections/04_工具设计与实现_C稿.md`；运行细节见 `docs/run_guide_test_analysis.md`。
