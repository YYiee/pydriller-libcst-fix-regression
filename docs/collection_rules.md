# 数据采集规则（Data Collection Rules）

> 规定**采什么、不采什么、字段怎么算、怎么保证别人重跑得到同一批数据**。
> 字段逐列说明见 `docs/data_dictionary.md`；模块运行步骤见 `docs/run_guide_collection.md`。
> 本文件只定义数据采集口径，不涉及缺陷修复提交判定与统计分析口径。

## 1. 研究对象的选择规则

选择标准（满足全部）：

1. 公开托管在 GitHub 的 Python 开源项目，许可证允许学术研究；
2. 提交历史足够长（> 1,000 条提交），能支撑年度趋势分析；
3. 项目类型有互补性：测试框架 / 客户端库 / 属性库；
4. 本地可完整 `git clone`，不依赖 GitHub API 配额。

按此选定：

| 项目 | 仓库地址 | 定位 | 选择理由 |
|---|---|---|---|
| pytest | `pytest-dev/pytest` | 单元测试框架 | 测试文化最浓厚，修复提交与测试补充最典型 |
| requests | `psf/requests` | HTTP 客户端库 | 应用型库，老牌项目，提交历史跨度长 |
| attrs | `python-attrs/attrs` | 类属性定义库 | 小体量工具库，作为规模对照 |

## 2. 采集范围与冻结点

| 规则 | 取值 | 理由 |
|---|---|---|
| 分支 | 默认分支（`main` / `master`） | 只研究主线历史 |
| 提交类型 | **排除合并提交**（merge commit） | 合并提交不直接承载代码修改，diff 语义特殊 |
| 时间范围 | 全部历史（自首次提交至采集时 HEAD） | 支撑年度趋势分析 |
| 冻结点 | 克隆时的 HEAD 哈希写入 `projects_meta.csv` 的 `head_hash` / `head_date` | 让别人能检出同一状态 |
| 采集日期 | 2026-12（`projects_meta.csv` 的 `snapshot_utc`） | 快照可追溯 |

快照规模（冻结后不变）：

| 项目 | 总提交 `total_commits` | 合并 `merge_commits` | 非合并 `non_merge_commits` | 实际采到 `mined_commits` | 文件改动行数 `py_change_rows` |
|---|---:|---:|---:|---:|---:|
| pytest | 18,027 | 4,661 | 13,366 | 13,366 | 44,281 |
| requests | 6,497 | 1,612 | 4,885 | 4,885 | 8,043 |
| attrs | 1,878 | 15 | 1,863 | 1,863 | 5,050 |
| **合计** | **26,402** | **6,288** | **20,114** | **20,114** | **57,374** |

> 上表数字以 `data/raw/projects_meta.csv` 为准；`commits.csv` 为 20,114 条记录
> （因 `message` 字段含换行，用 `wc -l` 会看到 66,927 物理行，核对请用
> `pandas.read_csv(...).shape[0]` 或 `python -c` 脚本，不要用 `wc -l` 数提交条数）。

## 3. 采集字段规则

### 3.1 提交主表 `data/raw/commits.csv`（每提交 1 行，共 20,114 行）

| 字段 | 来源与算法 |
|---|---|
| `project` | 项目名（pytest / requests / attrs） |
| `hash` | 提交完整 40 位 SHA-1 |
| `author_name` / `author_email` | 作者名 / 邮箱（缺失记空串） |
| `author_date` / `commit_date` | 作者时间 / 提交者时间，ISO 8601 含时区 |
| `year` | `author_date` 的年份，整数 |
| `message_first_line` | 提交说明全文按行切分后第一个非空行，去首尾空白 |
| `message` | 提交说明全文，去首尾空白 |
| `num_parents` | 父提交数（非合并提交为 0 或 1） |
| `files_changed` | 本提交改动的文件数（= 该 hash 在 `file_changes.csv` 中的行数） |
| `lines_added` / `lines_deleted` | 本提交全部改动文件的增 / 删行数之和 |
| `py_files_changed` | 改动文件里 `.py` 文件数 |
| `src_files_changed` | 非测试 `.py` 文件数 |
| `test_files_changed` | 测试文件数（判定见 §3.3） |
| `test_lines_added` / `test_lines_deleted` | 测试文件的增 / 删行数之和 |

### 3.2 文件改动明细 `data/raw/file_changes.csv`（每提交 × 每改动文件 1 行，共 57,374 行）

| 字段 | 来源与算法 |
|---|---|
| `project` / `hash` | 所属项目与提交哈希（可关联主表） |
| `path` | 改动后路径；删除文件取删除前路径；统一 `/` 分隔 |
| `old_path` | 重命名 / 删除时的原路径，否则为空 |
| `change_type` | `ADD` / `MODIFY` / `DELETE` / `RENAME`（重命名识别用 `git log --find-renames`） |
| `is_python` | 是否 `.py` 文件（0/1） |
| `is_test` | 是否测试文件（0/1，见 §3.3）；重命名时若原路径为测试文件也记为 1 |
| `lines_added` / `lines_deleted` | 该文件的增 / 删行数（二进制文件记 0） |

### 3.3 测试文件、源码文件的判定

- 测试文件：`test_*.py`、`*_test.py`，或位于 `test/`、`tests/`、`testing/` 目录下的 `.py`；
  排除 `conftest.py`。实现见 `src/fixreg/paths.py::is_test_path`（与测试变更识别使用的测试文件定义一致；
  是否“伴随回归测试”由 LibCST 测试识别模块判定）。
- Python 文件：后缀 `.py`（`is_python_path`）。
- 源码文件 = Python 文件且非测试文件。

### 3.4 快照元数据 `projects_meta.csv` 与 `MANIFEST.json`

- `projects_meta.csv`：每项目 1 行，记录仓库地址、简介、HEAD 哈希与时间、总提交数、合并提交数、非合并提交数、实际采集数、文件改动行数。
- `MANIFEST.json`：记录生成时间（UTC）、工具链、三项目元数据，以及每个 CSV 文件的 **SHA-256 与字节数**，用于校验快照未被改动。

## 4. 采集实现规则（对应 `src/fixreg/mining.py`、`gitutils.py`）

| 环节 | 工具与命令 | 说明 |
|---|---|---|
| 提交遍历 + 元数据 | PyDriller `Repository(path, only_no_merge=True).traverse_commits()` | 输出 hash、作者/日期、提交说明、父提交数 |
| 仓库级计数 | `git rev-list --count HEAD` / `--count --merges HEAD`、`git log -1 --format=%H/%cI` | 写 `projects_meta.csv` |
| 文件改动状态 | `git log --no-merges --find-renames --name-status --format=@@%H` | 得 ADD/MODIFY/DELETE/RENAME 与路径 |
| 文件增删行数 | `git log --no-merges --find-renames --numstat --format=@@%H` | 与 `--name-status` 按路径对齐 |
| 编码与路径 | `git -c core.quotepath=false ...` | 避免中文/非 ASCII 路径被转义 |
| 历史文件内容（供 C 使用） | `git cat-file --batch` 批量读取 `<rev>:<path>` | 由 `gitutils.get_files_at` 提供 |

**为什么用混合采集**：PyDriller 的 `Commit.modified_files` 会为每个提交生成完整 patch，
Windows 上约 0.3 秒/提交，pytest 全历史需要数小时；改为批量 `git log` 后全流程约 2 分钟，
且字段口径与 PyDriller 一致（已用同一组用例做过对照校验）。

## 5. 质量校验规则

每次采集 / 更新快照后必须通过以下校验：

1. **数量恒等式**：`mined_commits == total_commits − merge_commits`（项目内）；
2. **主表与明细一致**：`sum(commits.files_changed) == len(file_changes)`；按 hash 分组核对；
3. **无重复**：`commits.hash` 唯一；`(hash, path, old_path)` 在 `file_changes` 中唯一；
4. **非合并约束**：`commits.num_parents <= 1`；
5. **SHA-256 校验**：`MANIFEST.json` 中每个文件的 hash 与磁盘文件一致；
6. **人工抽检**：随机抽 5 个提交，用 `git show --stat <hash>` 与 `file_changes.csv` 对照，文件数与增删行数一致。

第 5 项的校验命令见 `docs/run_guide_collection.md` §6；当前快照已通过全部 6 项。

## 6. 快照冻结与「得到同一批数据」的保证

1. 三仓库克隆时的 HEAD 哈希、采集日期已记入 `projects_meta.csv`；
2. 采集脚本只读仓库历史，不依赖网络、GitHub API 或当前时间（唯一使用当前时间的位置是
   `snapshot_utc` / `MANIFEST.generated_at_utc`，不进入数据内容）；
3. 在相同 HEAD 下重跑 `python run_mine.py`，`commits.csv`、`file_changes.csv`、
   `projects_meta.csv`（除 `snapshot_utc` 列外）逐字节一致；
4. 论文、统计与标注全部基于 `data/raw/` 冻结快照，不重新联网采集。

## 7. 已知限制（供论文效度威胁引用）

1. 只采集默认分支，不覆盖发布分支、长期维护分支的修复提交；
2. 不采集 GitHub PR / Issue 元数据（超出本地 git clone 范围，也是题目「不依赖 GitHub API 配额」的边界）；
3. 只采集文件级增删行数，不存储 patch 文本（文件内容由 C 在需要时用 `git cat-file` 按需读取）；
4. 合并提交被排除，因此“通过 PR 合入、冲突解决时带入的修改”不单独成条；
5. 重命名识别依赖 git 相似度阈值（默认 50%），大改同时重命名的文件可能被记为 DELETE + ADD；
6. 测试文件判定依赖路径命名习惯，自定义测试目录或不以 test 开头的测试文件可能漏判；
7. 二进制文件（图片等）行数记 0。
