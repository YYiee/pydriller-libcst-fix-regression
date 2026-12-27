# C 模块交付与复现记录

## 交付

`src/fixreg/test_analyzer.py` 基于 LibCST 识别测试文件、测试函数与七类断言；`data/processed/fix_test_analysis.csv` 按 B→C 交接单的候选集口径，对 1,963 条 `is_fix=1` 提交输出测试侧特征与证据位置。字段、证据格式与边界见 [C → D 交接单](../docs/handoff_C_to_D.md)。

本轮在冻结快照上运行 `c-libcst-1.0.0`，结果如下。这些是测试侧特征计数，不是最终实证结论；伴随率、置信区间与项目比较由 D 计算。

| 指标 | 数值 |
|---|---:|
| 候选提交 | 1,963 |
| 有测试文件改动 | 1,114 |
| `has_regression_test=1` | 818 |
| 新增测试函数合计 | 1,161 |
| 新增断言合计 | 2,187 |
| 删除断言合计 | 799 |
| 含解析回退文件的提交 | 95 |
| `analysis_complete=0` | 0 |

分项目：pytest 1,477 条候选中有测试改动 960 条、`has_regression_test=1` 699 条、含回退文件 91 条；requests 397 / 103 / 77 / 4；attrs 89 / 51 / 42 / 0。新增断言类型合计为 `assert` 1,939、`pytest.raises` 167、`unittest` 62、`pytest.warns` 14、`fail` 3、`mock` 2、`numpy.testing` 0。`fix_confidence` 为 high 286 条、medium 1,677 条。

## 校验

在项目根目录执行：

```powershell
$env:PYTHONPATH = "src;.deps"
python tools/verify_c_delivery.py
python -m unittest discover -s tests -p "test_*.py"
```

`verify_c_delivery.py` 只读核对列结构、键顺序、B 标签原样保留、测试文件数与 A 的 `test_files_changed` 一致、计数与 JSON 明细一致、`has_regression_test` 定义、`analysis_complete` 与错误/回退明细的一致性。C 模块新增 24 项单元测试，含 mini git 仓库端到端分析。

## 复现

```powershell
pip install --target .deps "libcst==1.5.1"
bash scripts/clone_repos.sh
python tools/checkout_snapshot.py
$env:PYTHONPATH = "src;.deps"
python -m fixreg.test_analyzer
```

默认输出候选集；需要与 `commits_classified.csv` 同行的全量表时加 `--scope all`（会重新解析大量历史测试文件，耗时显著）。C 不会把未分析提交填 0 来凑行数。

冻结版 `data/processed/fix_test_analysis.csv` 由 **Python 3.12.4 + libcst 1.5.1** 生成（SHA-256 `8bb6d0de3c3c667ce586290939c4fc763737d3f8e8642c44ee5252b682b4918d`）。**逐字节复现 C 需 Python 3.12**；Python 3.11 可复现全部计数与标志，但约 5 行 `added_assertion_details` 的 f-string `code` 文本不同。`TestFileModification`（及 `TestFunction`）已标记 `__test__ = False`，pytest 不再把它们误当测试类收集。

## 交给 A / D 的说明

- D 以 `(project, hash)` 连接 B 的分类表与本表，统计时在 `is_fix=1` 上计算 `has_regression_test`。
- 解析回退文件保留在 `parse_fallback_files` 中；无法读取/分析的文件保留在 `parse_error_files` 与 `analysis_errors` 中，对应 `analysis_complete=0`，汇总时应单列。
- A 的最终材料检查清单若按字面要求两张处理表行数一致，需使用 `--scope all` 生成全量表，或把检查项改为按键对齐；默认候选集口径来自 B→C 交接单。
