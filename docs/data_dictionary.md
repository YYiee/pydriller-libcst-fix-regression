# 数据字典

> 本文件说明原始数据快照 `data/raw/` 中每张表的字段含义、取值口径和生成方式。
> 所有文本编码为 UTF-8，字段类型按 CSV 内容标注。
> 本文档覆盖采集阶段的原始表；缺陷修复提交判定、LibCST 测试/断言识别、统计指标等字段
> 由对应模块的方法文档说明。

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
