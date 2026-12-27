# C 部分运行说明（LibCST 测试/断言识别）

> 适用：macOS / Linux / Windows。C 模块需要 `libcst`；分类、标注与采集代码的依赖不受影响。
> C 模块可在 Python 3.11/3.12 运行；但本仓库冻结的 `data/processed/fix_test_analysis.csv` 由 **Python 3.12.4 + libcst 1.5.1** 生成，**逐字节复现 C 需 Python 3.12**。Python 3.11 可复现全部计数与标志，但约 5 行 `added_assertion_details` 的 f-string 规范化文本不同（原因见 §6）。

## 1. 输入与输出

在项目根目录执行。输入：

- `data/processed/commits_classified.csv`（B 的分类结果，必须有 `project`、`hash`、`is_fix`、`num_parents`）
- `data/raw/file_changes.csv`（A 的文件改动明细）
- `repos/{pytest,requests,attrs}`（三个仓库的完整历史，检出到 `data/raw/projects_meta.csv` 的冻结 HEAD）

输出：`data/processed/fix_test_analysis.csv`。默认只分析 `is_fix=1` 的候选，保留 B 的顺序与标签元数据；加 `--scope all` 可分析分类表中的全部提交。

## 2. 准备环境与仓库

```bash
# 安装到本地 .deps/，不污染系统 Python
pip install --target .deps "libcst==1.5.1"

# 克隆三个仓库（体积较大，只需一次）
bash scripts/clone_repos.sh

# 检出冻结快照记录的 HEAD（若上游已有新提交）
python tools/checkout_snapshot.py
```

PowerShell 设置模块搜索路径：

```powershell
$env:PYTHONPATH = "src;.deps"
```

bash / zsh：

```bash
export PYTHONPATH="src:.deps"
```

> 若系统 Python 已安装 libcst，可直接运行，无需 `.deps`。LibCST 1.10 起在部分平台需要 Rust 编译；交付数据由 1.5.1 生成，本仓库锁定该版本以保证复现。

## 3. 生成测试分析表

```bash
python -m fixreg.test_analyzer
```

等价于：

```bash
python -m fixreg.test_analyzer \
  --classified data/processed/commits_classified.csv \
  --file-changes data/raw/file_changes.csv \
  --repos-root repos \
  --output data/processed/fix_test_analysis.csv \
  --scope fix
```

只跑某个项目（调试用）：

```bash
python -m fixreg.test_analyzer --projects attrs --output /tmp/attrs_test_analysis.csv
```

成功时终端输出类似：

```text
analyzer=c-libcst-1.0.0 scope=fix rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0
```

这些计数是测试变更特征，不是论文实证结论；论文中的伴随率由 D 的统计脚本计算。

## 4. 运行校验

```bash
python tools/verify_c_delivery.py
python -m unittest discover -s tests -p "test_*.py"
python -m pytest tests/test_test_analyzer.py -q
```

`verify_c_delivery.py` 不依赖 LibCST 和三个仓库，检查：

- 输出列、键顺序、`is_fix` / `fix_confidence` 与 B 一致；
- `n_test_files_changed` 与 A 的 `test_files_changed` 一致；
- 计数与 JSON 明细、七类断言合计、`has_regression_test` 定义自洽；
- `analysis_complete` 与错误明细、`n_test_files_analyzed` 的关系；
- 回退文件与错误文件列表可互相核对。

单元测试覆盖：测试路径规则、七类断言、import 别名、同步/异步/嵌套测试函数、多重集差分、修改期望值、纯格式调整、Python 2 正则回退、聚合与错误处理、mini 仓库端到端分析。

用 pytest 运行 C 测试时，不应再出现 `PytestCollectionWarning: cannot collect test class 'TestFileModification'`；`TestFileModification`（以及同名前缀的 `TestFunction`）已标记 `__test__ = False`，避免被 pytest 误当测试类收集。

## 5. 解析失败与不完整条目

- LibCST 解析失败（常见于历史 Python 2 语法）：`parse_fallback_files` 记录文件，逐行正则继续分析；该文件仍参与差分，`analysis_complete` 仍可能为 1。
- 文件内容缺失、父提交不存在、提交不在本地仓库：`parse_error_files` 与 `analysis_errors` 记录原因，`analysis_complete=0`。该文件的差分被跳过，避免把“读不到”误当成“没有测试变化”或“新增了断言”。
- 对 `analysis_complete=0` 的提交，D 应在汇总时单列候选数、可分析数与排除数，不能直接把 `has_regression_test=0` 计入分母。

## 6. 复现与验证范围

- 输入 `data/raw/` 保持只读，不在本模块中修改。
- 本仓库冻结版 `data/processed/fix_test_analysis.csv` 由 **Python 3.12.4 + libcst 1.5.1** 生成（998,743 字节，SHA-256 `8bb6d0de3c3c667ce586290939c4fc763737d3f8e8642c44ee5252b682b4918d`，CRLF 换行）。**逐字节复现 C 需 Python 3.12**：Python 3.11 把 f-string 当作单个 STRING token，3.12 起按 PEP 701 拆成多个 token，导致 `added_assertion_details` 中约 5 行 f-string 的 `code` 文本不同；行数及 1,114/818/95/0 等计数与标志不变。
- 同一输入、同一 Python 3.12、同一 libcst 1.5.1、同一代码版本应产生相同顺序的 CSV；建议固定 Python 与 libcst 版本以便完全复现。
- 本模块不判断缺陷修复、不修改 B 的标签，也不生成统计图表。
- 识别限制见 `docs/handoff_C_to_D.md` 与 `thesis/sections/04_工具设计与实现_C稿.md`。
