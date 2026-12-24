# 数据字典

> 本文件说明原始数据快照 `data/raw/` 中每张表的字段含义、取值口径和生成方式。
> 所有文本编码为 UTF-8，字段类型按 CSV 内容标注。
> 本文档覆盖采集阶段的原始表与 B/C 的处理结果表（§3）；统计指标字段由 D 的统计说明给出。

## 1. 原始数据快照 `data/raw/`

由 `python run_mine.py` 生成（PyDriller 2.12 + git）。三个仓库均为完整历史、默认分支、
**排除合并提交**（merge commit）后的非合并提交。合并提交数量记录在 `projects_meta.csv`。

### 1.1 `commits_{project}.csv` / `commits.csv` — 提交主表

| 字段 | 类型 | 说明 |
|---|---|---|
| project | string | 项目名：pytest / requests / attrs |
| hash | string | 提交完整 SHA-1（40 位） |
| author_name | string | 作者名 |
| author_email | string | 作者邮箱 |
| author_date | datetime | 作者时间（ISO 8601，UTC） |
| commit_date | datetime | 提交者时间（ISO 8601，UTC） |
| year | int | 提交年份（取 author_date 的年份） |
| message_first_line | string | 提交说明第一行（标题） |
| message | string | 提交说明全文（可能含换行，CSV 中已加引号转义） |
| num_parents | int | 父提交数（非合并提交为 0 或 1） |
| files_changed | int | 本次提交改动的全部文件数 |
| lines_added | int | 新增行数（全部文件） |
| lines_deleted | int | 删除行数（全部文件） |
| py_files_changed | int | 改动的 `.py` 文件数 |
| src_files_changed | int | 改动的非测试 `.py` 文件数 |
| test_files_changed | int | 改动的测试文件数（路径规则见 §2.2） |
| test_lines_added | int | 测试文件新增行数 |
| test_lines_deleted | int | 测试文件删除行数 |

### 1.2 `file_changes_{project}.csv` / `file_changes.csv` — 文件改动明细

每个提交 × 每个改动文件一行（仅记录文件级信息，不含文件内容）。

| 字段 | 类型 | 说明 |
|---|---|---|
| project | string | 项目名 |
| hash | string | 提交哈希，可关联 `commits.csv.hash` |
| path | string | 改动后的文件路径（删除文件取删除前路径），统一使用 `/` 分隔 |
| old_path | string | 改动前路径（重命名/删除时有值） |
| change_type | string | ADD / MODIFY / DELETE / RENAME |
| is_python | int | 0/1，是否 `.py` 文件（规则见 §2.1） |
| is_test | int | 0/1，是否为测试文件（规则见 §2.2） |
| lines_added | int | 该文件新增行数 |
| lines_deleted | int | 该文件删除行数 |

### 1.3 `projects_meta.csv` — 仓库快照元数据

| 字段 | 说明 |
|---|---|
| project | 项目名 |
| repo_url | 上游仓库地址 |
| description | 项目简介 |
| head_hash / head_date | 克隆时的 HEAD 提交哈希与提交时间 |
| total_commits | `git rev-list --count HEAD` 的总提交数（含合并提交） |
| merge_commits | 合并提交数（`git rev-list --count --merges HEAD`） |
| non_merge_commits | 非合并提交数 = total_commits − merge_commits |
| mined_commits | 实际采集到的非合并提交数（应等于 non_merge_commits） |
| py_change_rows | 该项目的文件改动明细行数 |
| snapshot_utc | 快照生成时间（UTC） |

### 1.4 `MANIFEST.json` — 冻结快照清单

记录生成时间、工具版本、各 CSV 文件的 SHA-256 与字节数，用于校验数据快照未被修改。

## 2. 采集字段的路径口径（实现见 `src/fixreg/paths.py`）

### 2.1 `is_python`

路径统一把 `\` 换成 `/` 后，以 `.py` 结尾即为 1。

### 2.2 `is_test`（测试文件）

路径满足以下任一条件且为 `.py` 文件：

1. 文件名匹配 `test_*.py` 或 `*_test.py`；
2. 位于 `test/`、`tests/` 或 `testing/` 目录下。

排除 `conftest.py`（测试配置/fixture，不是测试用例）。

重命名（`change_type=RENAME`）时，只要新路径或旧路径任一满足上述规则，该行 `is_test` 记为 1。

### 2.3 源码文件

`src_files_changed` = `is_python` 且 `is_test = 0` 的改动文件数。

---

> 下游衔接：缺陷修复提交识别与标注使用 `commits.csv` / `file_changes.csv`（见 `docs/handoff_A_to_B.md`）；
> LibCST 测试变更识别用 `gitutils.get_files_at` 批量读取历史版本文件内容；统计口径与图表另见统计说明文档。

---

## 3. 处理结果表（B、C）

### 3.1 `data/processed/commits_classified.csv`（B）

原始 18 列后追加：

| 字段 | 类型 | 说明 |
|---|---|---|
| `is_fix` | int | 0/1，规则分类器预测的缺陷修复候选 |
| `fix_score` | int | 规则分，可小于 0，不是校准概率 |
| `fix_confidence` | string | high / medium / low，规则证据强度 |
| `fix_evidence` | JSON 数组 | 正向规则证据 `{rule_id, field, span}` |
| `noise_evidence` | JSON 数组 | 否决/噪声证据，字段同上 |
| `classifier_version` | string | 当前为 `b-rules-1.0.0` |

完整规则与抽样见 `docs/methodology.md`、`docs/run_guide_classification.md`。

### 3.2 `data/processed/fix_test_analysis.csv`（C）

默认只含 B 的 `is_fix=1` 候选；加 `--scope all` 可对分类表中的全部提交生成。表按 B 的输入顺序输出，字段如下：

| 字段 | 类型 | 说明 |
|---|---|---|
| `project` | string | 项目名 |
| `hash` | string | 完整 40 位提交哈希 |
| `is_fix` | int | 原样保留 B 的 0/1 预测标签 |
| `fix_confidence` | string | 原样保留 B 的规则置信层，用于敏感性分析 |
| `classifier_version` | string | B 的分类器版本 |
| `has_test_changes` | int | 是否改动了测试文件，等价于 `n_test_files_changed > 0` |
| `n_test_files_changed` | int | 测试文件改动条目数，应与 A 的 `test_files_changed` 一致 |
| `n_test_files_analyzed` | int | 成功比较的测试文件改动条目数；不完整时小于上一列 |
| `has_new_test_function` | int | 是否新增测试函数 |
| `new_test_functions` | int | 新增测试函数数 |
| `new_test_function_details` | JSON 数组 | `[{name, file, line}]`，新增测试函数证据 |
| `removed_test_functions` | int | 删除的测试函数数 |
| `removed_test_function_details` | JSON 数组 | 同上，删除测试函数证据 |
| `has_new_assertion` | int | 是否新增断言 |
| `added_assertions` | int | 新增断言条数（多重集差分） |
| `assertion_types_added` | JSON 对象 | 七类断言到新增条数；只列非零类型 |
| `removed_assertions` | int | 删除断言条数 |
| `added_assertion_details` | JSON 数组 | `[{type, code, file, line, function}]`，新增断言证据 |
| `removed_assertion_details` | JSON 数组 | 同上，删除断言证据 |
| `has_regression_test` | int | `has_test_changes and (has_new_test_function or has_new_assertion)` |
| `parse_fallback_files` | JSON 数组 | LibCST 解析失败、改用逐行正则的文件路径 |
| `parse_fallback_details` | JSON 数组 | `[{file, side, error}]`，回退原因；`side` 为 before/after |
| `parse_error_files` | JSON 数组 | 无法读取或无法得到分析结果的文件路径 |
| `analysis_errors` | JSON 数组 | `[{file, side, error}]`，读取/分析错误明细 |
| `analysis_complete` | int | 1 表示无读取/分析错误；0 表示该提交应按排除处理 |
| `analyzer_version` | string | 当前为 `c-libcst-1.0.0` |

断言的七类键为 `assert`、`pytest.raises`、`pytest.warns`、`unittest`（`assertXxx`）、`mock`（`assert_called*` / `assert_awaited*`）、`numpy.testing`（`assert_*`）、`fail`（`pytest.fail` 与 `self.fail` 合为一类）。`code` 是去掉注释和空白后的 token 序列；`assert` 语句只取测试表达式，消息文本不参与比较。修改断言期望值会同时产生 1 条新增与 1 条删除。测试函数按函数名集合比较，包含 `async def`。

`has_regression_test` 是 C 的合成特征，不是“提交是否属于缺陷修复”的判定；D 必须在 `is_fix=1` 的行上使用它。解析回退文件仍需参与差分，但不完整条目的 `has_regression_test` 只能作为部分结果，不能直接当作 0。字段、限制与交接说明见 `docs/handoff_C_to_D.md`。
