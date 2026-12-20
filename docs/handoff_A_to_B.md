# 数据交接单：A → B（缺陷修复提交识别与标注）

> 对应数据交接顺序的第一棒交接：**A 采集原始提交数据 → B 标注哪些属于缺陷修复提交**。
> 交接方：成员 A（数据采集）；接收方：成员 B（缺陷修复提交识别与标注）。

## 1. 交接物

| 文件 | 说明 | 规模 |
|---|---|---|
| `data/raw/commits.csv` | 统一提交主表（三项目合并，每非合并提交 1 行） | 20,114 条 |
| `data/raw/file_changes.csv` | 文件改动明细（每提交 × 每改动文件 1 行） | 57,374 条 |
| `data/raw/projects_meta.csv` | 仓库快照元数据（HEAD、总提交/合并/非合并提交数） | 3 行 |
| `data/raw/MANIFEST.json` | 快照校验清单（SHA-256、字节数、生成时间） | — |
| `docs/data_dictionary.md` | 字段逐列说明 | — |
| `docs/collection_rules.md` | 采集规则（口径、排除规则、质量校验、已知限制） | — |
| `docs/run_guide_collection.md` | 采集运行与校验说明（可重跑） | — |

## 2. 主表字段速查（B 分类会用到的列已加粗）

| 字段 | 含义 |
|---|---|
| `project` | 项目名：pytest / requests / attrs |
| `hash` | 提交完整 40 位 SHA-1 |
| `author_name` / `author_email` | 作者名 / 邮箱 |
| `author_date` / `commit_date` | 作者时间 / 提交者时间（ISO 8601） |
| **`year`** | 作者年份（用于年度趋势） |
| **`message_first_line`** | 提交说明第一行（标题，去首尾空白） |
| **`message`** | 提交说明全文（可能多行） |
| `num_parents` | 父提交数（非合并提交为 0 或 1） |
| **`files_changed`** | 本提交改动文件数 |
| **`lines_added` / `lines_deleted`** | 本提交全部改动文件的增 / 删行数 |
| `py_files_changed` / `src_files_changed` / `test_files_changed` | `.py` / 非测试 `.py` / 测试文件改动数 |
| `test_lines_added` / `test_lines_deleted` | 测试文件增 / 删行数 |

完整字段（含 `file_changes.csv` 的 `path`、`old_path`、`change_type`、`is_python`、`is_test`、
`lines_added`、`lines_deleted`）见 `docs/data_dictionary.md`。

## 3. 质量校验结果（交接时已通过）

| 校验项 | 结果 |
|---|---|
| `mined_commits == total_commits − merge_commits`（分项目） | 通过（13,366 / 4,885 / 1,863） |
| `sum(commits.files_changed) == len(file_changes)` | 通过（57,374 = 57,374） |
| `hash` 唯一、`(hash, path, old_path)` 唯一 | 通过 |
| `num_parents <= 1` | 通过 |
| `MANIFEST.json` SHA-256 全部一致 | 通过 |
| 人工抽检 `git show --stat` 对照 5 条 | 通过 |

> 复核命令见 `docs/run_guide_collection.md` §6，输出应为 `ALL OK`。

## 4. 已知数据边界（B 设计规则时会碰到）

1. **仅默认分支、仅非合并提交**：merge commit 不在主表中，PR 级信息、Issue 号只在提交说明里能看到的才有；
2. **提交说明原样保留**：未做去噪、大小写统一或分词，`message_first_line` 与 `message` 都可用；
   常见格式如 `Fix #123: ...`、`[svn r49608] ...`、带 `(fixes #86)` 的括号说明，请 B 自行决定处理方式；
3. **测试文件口径**：`test_files_changed`、`is_test` 列由 `src/fixreg/paths.py::is_test_path`
   计算（`test_*.py`、`*_test.py`、`tests/` 等目录下 `.py`，排除 `conftest.py`），该规则与 LibCST
   测试变更识别所用的测试文件定义一致；它只是采集字段的落列依据，不是交给 B 的缺陷修复判定规则；
4. **不含 patch 文本**：如需看具体改动，请用 `git -C repos/<project> show <hash>`（需本地已克隆 `repos/`）；
5. **重命名**：`change_type=RENAME`，`path` 为新路径、`old_path` 为旧路径；
6. **二进制文件**：增删行数记 0。

## 5. A 不做的事（边界声明）

- A **不制定**缺陷修复提交的最终判定规则，也不替 B 预置分类标签；
- `commits.csv` 中没有任何 `is_fix` 之类字段，保持采集结果的“中性”；
- B 若需要新增字段（如关联 issue 编号抽取结果）或需要修改主表口径，请提交 Issue → 由 A 在采集模块修改并重新冻结快照，
  不要直接改 `data/raw/`（否则 SHA-256 校验会失败）。

## 6. B 的产出与回传接口约定

为让 C、D、E 能衔接，B 的产出按以下位置和字段回传（**具体规则内容由 B 自主设计**，这里只约定接口形状）：

| 产出 | 位置 | 关键字段 |
|---|---|---|
| 每个提交的分类结果 | `data/processed/commits_classified.csv` | 在 `commits.csv` 全部列基础上追加 `is_fix`（0/1）、`fix_score`、`fix_confidence`、`fix_evidence`、`noise_evidence` |
| 人工标注抽样 | `data/labels/{prefix}_blind.csv`、`{prefix}_key.csv` | 盲标表：`sample_id, project, hash, date, message`；对照表另含 `rule_label, rule_score, rule_confidence, rule_evidence` |
| 人工标注结果 | `data/labels/manual_labels*.csv` | `sample_id, manual_label`（1=缺陷修复，0=非缺陷修复）、`label_note` |
| 分类准确率 | `reports/tables/validation*_metrics.csv` | `n_labeled, tp, fp, fn, tn, precision, recall, f1, accuracy` |

> 说明：`src/fixreg/commit_classifier.py`、`labeling.py`、`docs/labeling_guide.md`、`docs/methodology.md`
> 等分类与标注实现由 **成员 B** 负责；上表只是 A 与 B 之间的接口约定。

## 7. 签收

| 项 | 内容 |
|---|---|
| 交接日期 | 2026-12-18 |
| 接收确认 | 请 B 在 GitHub Issue `[B] 缺陷修复提交识别与标注` 下回复「已核对，校验通过」 |
| 如需变更主表 | 新开 Issue 说明字段与理由，A 重新采集后再次交接 |
