# 缺陷修复提交都带回归测试吗？——基于 PyDriller 与 LibCST 的开源 Python 项目实证研究

> 研究对象：pytest、requests、attrs 三个开源 Python 项目完整历史中除合并提交外的提交
> （20,114 条非合并提交、57,374 条文件改动明细）。
> 数据来自本地 git 历史，不依赖 GitHub API 配额。

本仓库包含 **A 数据采集 → B 缺陷修复提交识别与标注 → C 基于 LibCST 的测试/断言变更识别 →
D 统计分析与图表 → E 工具集成、测试与复现** 的完整产物：冻结数据快照、可重跑代码、
测试、报告、图表与论文分章稿。

## 1. 核心结果（取数口径见 `reports/summary.md`）

- A 冻结快照包含 20,114 条非合并提交与 57,374 条文件改动明细；
- B 的规则分类器识别出 **1,963 条修复候选**（9.76%）；
- C 对修复候选全部可分析（`analysis_complete=1` 为 1,963 条）；
- 主结果：**818 / 1,963 = 41.67%** 的修复候选有严格回归测试证据
  （95% Wilson CI 39.51%–43.87%）。严格证据指：改动了测试文件，并且新增测试函数或新增断言；
- 分项目严格伴随率：pytest 47.33%（699/1,477）、requests 19.40%（77/397）、attrs 47.19%（42/89）；
- 粗口径“有测试文件改动”为 1,114/1,963 = 56.75%；改测试不等于补了回归测试；
- B 的 test3 参考标签复算：Accuracy 89.33%、Precision 63.33%、Recall 47.50%、F1 0.5429。

> **口径提醒**：以上比例的分母是 B 规则识别出的“修复候选”，不是经人工确认的全部真实缺陷修复；
> `has_regression_test` 是静态代码证据（新增测试函数或断言），不是动态运行通过的测试。
> 476 条候选（24.25%）没有非测试 Python 源码改动、1 条为无文件改动的空提交，
> 说明候选规则含标签噪声；详见 `thesis/sections/07_效度威胁.md`。

## 2. 环境与安装

推荐 **Python 3.11**（本项目在 Windows 11 + Python 3.11.4 上完成 E 的最终验证）；需要 Git、约 1 GB 磁盘。

**做最终复现 / 运行交付校验时，请用 `requirements-lock.txt` 的锁定环境**（与 D 在 `analysis_manifest.json`
里记录的库版本对齐：matplotlib 3.9.4、pandas 2.3.3、numpy 2.0.2、scipy 1.13.1、statsmodels 0.14.6、
Pillow 11.3.0 等）：

```powershell
# 方式一：把锁定依赖装到本地 .deps/，run.py 会自动加入 sys.path
python -m pip install --target .deps -r requirements-lock.txt

# 方式二：虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

- `requirements.txt` 保留团队运行依赖的范围；`requirements-lock.txt` 是 E 在合并后的 main 上实际验证通过的精确版本；
- 若只按 `requirements.txt` 装到最新版本，CLI、测试、15 张表与 summary 仍可复跑，但 matplotlib 3.11 等新版
  会改变图的渲染像素，`verify_d_delivery.py` / `verify_e_delivery.py` 的像素校验会**如实失败**；
- 直接运行依赖：`pydriller`、`pandas`、`numpy`、`scipy`、`statsmodels`、`matplotlib`、`Pillow`、`libcst==1.5.1`、`pytest`；
- `olefile` 仅 `tools/extract_doc.py` 使用；
- 图形使用 Microsoft YaHei / SimHei / Noto Sans CJK / DejaVu Sans 字体回退，Linux 干净环境请安装任一 CJK 字体；
- 逐字节复现 C 的 `fix_test_analysis.csv` 需 **Python 3.12.4**（见 §6 与 `docs/run_guide_test_analysis.md`）。

## 3. 快速开始

所有命令既可以通过统一入口 `run.py` 执行，也可以直接调用各成员原有模块；`run.py` 的路径以
**项目根目录**为基准，不依赖当前工作目录（可用 `--root DIR` 或环境变量 `FIXREG_ROOT` 覆盖）。

```powershell
# 0) 环境/依赖/冻结数据健康检查
python run.py doctor

# 1) 只从冻结数据复跑 D（不必克隆三个大仓库，约 10 秒）
python run.py analyze
python run.py figures            # 可选：只从 reports/tables 重画 6 张图

# 2) 从原始仓库完整重跑（需要 repos/ 下三个 git 仓库与 .git 历史）
python run.py pipeline           # collect -> classify -> test-analysis -> analyze

# 3) 只跑其中某些阶段（按固定依赖顺序执行）
python run.py classify
python run.py test-analysis
python run.py pipeline --stages classify,test-analysis,analyze

# 4) 全部测试
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"   # 仅依赖装在 .deps/ 时需要
python -m pytest tests -q        # 80 passed
# 或 python -m unittest discover -s tests -p "test_*.py"
```

`python run.py analyze` 的预期末行：

```text
OK analyze: analyzer=d-stats-1.0.0 rows=1963 regression=818/1963 (41.67%) tables=15 figures=6 summary=.../reports/summary.md
```

> `analyze`/`figures` 按 D 的约定重写 `reports/` 下的产物；图 PNG 的压缩字节与 manifest 的 libraries
> 会随当前 Pillow/zlib 环境变化。**只想无损验证而不改冻结产物**时，请用
> `python tools/verify_e_delivery.py`、`python tools/verify_d_delivery.py`（均写临时目录，后者按 RGBA 像素比较图），或
> `python run.py analyze --out-dir <临时目录> --skip-figures`。

### 3.1 从原始仓库重跑的前置步骤

```bash
# 克隆三个仓库（Linux/macOS/Git Bash；约 1 GB）
bash scripts/clone_repos.sh

# 按冻结 HEAD 检出，避免上游新提交进入样本
python tools/checkout_snapshot.py

# 然后
python run.py pipeline
```

冻结 HEAD 与校验方式见 `docs/run_guide_collection.md`；C 的仓库读取细节见
`docs/run_guide_test_analysis.md`。

### 3.2 统一命令行

| 命令 | 对应模块 | 作用 | 主要输出 |
|---|---|---|---|
| `python run.py collect` | A `mining.py` | 从 `repos/` 采集非合并提交与文件改动 | `data/raw/` 快照与 `MANIFEST.json` |
| `python run.py classify` | B `commit_classifier.py` | 按提交标题规则标注修复候选 | `data/processed/commits_classified.csv`、分类汇总 |
| `python run.py test-analysis` | C `test_analyzer.py` | LibCST 识别测试函数/七类断言变化 | `data/processed/fix_test_analysis.csv` |
| `python run.py analyze` | D `stats.py` | 统计表、logistic 模型、摘要与 6 张图 | `reports/tables/d_*.csv`、`reports/figures/d*.png`、`reports/summary.md`、`reports/analysis_manifest.json` |
| `python run.py figures` | D `plots.py` | 只从统计表重画 6 张图 | `reports/figures/d*.png` |
| `python run.py pipeline` | A→B→C→D | 按顺序执行多个阶段 | 上述全部 |
| `python run.py labeling ...` | B `labeling.py` | 盲标/一致性/指标子命令原样转发 | 见 `docs/run_guide_classification.md` |
| `python run.py doctor` | E `cli.py` | 检查 Python/Git/依赖/文件/关键数据衔接 | 退出码 0 或非零 |

通用选项：`--root DIR`、`-v/--verbose`、`-q/--quiet`、`--log-file FILE`、`--debug`、`--version`。
路径类选项（如 `--classified`、`--out-dir`）都可用绝对路径覆盖默认值，详见 `python run.py <command> --help`。

**退出码约定**（E）：`0` 成功；`1` 未预期错误；`2` 参数/用法错误；`3` 输入文件或数据校验不满足；
`4` 缺少依赖/解释器或 Git。任何阶段失败都会返回非零并停止后续阶段，不会用旧输出冒充新结果。

**依赖隔离**：`run.py --help` 与 `classify` 只导入标准库；`analyze` 才导入 pandas/scipy/statsmodels/matplotlib；
`collect` 才导入 PyDriller；`test-analysis` 才导入 LibCST。各阶段 import 失败会给出明确安装提示。

**输出边界**：E 在 `collect`/`classify` 的输出处把行尾统一为 LF（仓库冻结文件与 `.gitattributes` 的约定），
并刷新采集快照 `MANIFEST.json` 中的 SHA-256 与字节数。C 的冻结输出 `fix_test_analysis.csv` 本身为 CRLF，
保持 C 的原始字节不再转换。这样 `python run.py classify` 在 Windows 上也能得到与冻结文件
`commits_classified.csv` **逐字节一致**的结果（已实测 SHA-256 一致）。

## 4. 仓库结构

```text
.
├── run.py                         # E：统一命令行入口
├── run_mine.py                    # A：仅采集入口
├── requirements.txt / requirements-lock.txt
├── src/fixreg/
│   ├── mining.py / gitutils.py / paths.py          # A：PyDriller + 批量 git 采集
│   ├── commit_classifier.py / labeling.py          # B：规则分类、盲标与验证
│   ├── test_analyzer.py                            # C：LibCST 测试/断言识别
│   ├── stats.py / plots.py                         # D：统计、模型、图
│   └── cli.py                                      # E：子命令、日志、异常、doctor
├── tests/                         # E 的 CLI/端到端测试 + B/C/D 原有单元测试（共 80 项）
│   ├── test_cli.py                # E：CLI、路径、LF 输出、doctor、错误退出码（11 项）
│   ├── test_integration.py        # E：mini git 仓库 A→B→C；冻结快照 D/figures；像素比较回归（4 项）
│   ├── test_commit_classifier.py / test_labeling.py     # B（24 项）
│   ├── test_test_analyzer.py                            # C（24 项）
│   └── test_stats.py / test_plots.py                    # D（17 项）
├── data/
│   ├── raw/                       # A：冻结原始快照（LF；MANIFEST 哈希锁定）
│   └── processed/                 # B/C/D：分类结果、测试分析、test3 参考表
├── reports/
│   ├── tables/                    # D 的 15 张 d_*.csv + B 的验证/分类表
│   ├── figures/                   # D 的 6 张图
│   ├── summary.md                 # 自动生成的数字摘要（论文取数入口）
│   ├── analysis_manifest.json     # 输入/输出 SHA-256、行数、库版本、参数
│   └── b_handoff.md / c_handoff.md / d_handoff.md / e_handoff.md
├── docs/
│   ├── run_guide_integration.md   # E：统一 CLI、退出码、日志与复现步骤
│   ├── test_plan.md               # E：测试策略、用例、边界与质控结论
│   ├── reproducibility.md         # E：环境锁定、逐字节/像素级复现证据、已知限制
│   ├── handoff_E_to_all.md        # E → 全组：交付物、待确认问题、PR 清单
│   ├── run_guide_collection.md / run_guide_classification.md /
│   │   run_guide_test_analysis.md / run_guide_analysis.md
│   └── data_dictionary.md / collection_rules.md / analysis_plan.md /
│       methodology.md / labeling_guide.md / project_management.md / team_workflow.md
├── thesis/                        # 统稿 docx + sections/*.md 分章稿
├── tools/                         # B/C/D 交付校验、标注导入、模板提取、E 交付校验
└── scripts/clone_repos.sh         # 克隆三个研究对象仓库
```

## 5. 数据与口径（阅读论文前必看）

| 字段/口径 | 含义 | 负责人 |
|---|---|---|
| `project`, `hash` | 项目与完整 40 位提交 SHA-1；所有表以 `(project, hash)` 连接 | A |
| `is_fix`, `fix_confidence`, `fix_evidence` | B 规则给出的修复候选标签、规则把握分级、证据；`fix_confidence` 不是校准概率 | B |
| `has_test_changes` | 是否改动测试文件（路径规则；`conftest.py` 不算） | C |
| `has_regression_test` | `has_test_changes and (has_new_test_function or has_new_assertion)` | C（定义）/ D（汇总） |
| `added_assertions` / `assertion_types_added` | 七类断言的净新增数（规范化文本多重集差分） | C |
| `analysis_complete` | 1 表示没有读取/解析错误；0 的提交在 D 中单列，不直接当作 0 证据 | C |

数据字典：`docs/data_dictionary.md`；采集规则：`docs/collection_rules.md`；
B 的分类/标注方法与 test3 指标：`docs/methodology.md`、`docs/labeling_guide.md`；
C 的识别口径与限制：`docs/run_guide_test_analysis.md`、`docs/handoff_C_to_D.md`；
D 的统计口径与模型：`docs/analysis_plan.md`、`docs/run_guide_analysis.md`。

## 6. 测试与验证

```powershell
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"   # 仅依赖装在 .deps/ 时需要
python -m pytest tests -q                      # 80 passed, 0 warnings, 26 subtests passed（2026-12-27）
python -m unittest discover -s tests -p "test_*.py"
python tools/verify_e_delivery.py              # E 的综合交付校验：E DELIVERY OK
python tools/verify_b_delivery.py              # B：ALL B DELIVERY CHECKS OK
python tools/verify_c_delivery.py              # C：OK C delivery: rows=1963 ...
python tools/verify_d_delivery.py              # D：表/summary 字节 + 6 图 RGBA 像素校验
```

> 若当前环境不是 `requirements-lock.txt` 的版本（例如 matplotlib 3.11.2），`verify_d_delivery.py` 与
> `verify_e_delivery.py` 会如实报告 6 张图的 RGBA 像素不同；这不是脚本错误，而是新版 matplotlib 的渲染差异。
> 请新建一个按 `requirements-lock.txt` 安装的环境再跑。**E 已在锁定环境下验证：`verify_b`、`verify_c`、
> `verify_d`、`verify_e` 全部通过，`pytest` 80 passed、0 warnings、26 subtests passed。**

E 的测试覆盖：

- `tests/test_cli.py`（11 项）：命令/帮助、项目与阶段解析、路径以 root 为基准、缺失输入返回 3 且不写输出、
  非法 `--projects` 返回 2、classify 的真实分类与 LF 输出、`doctor --json`、无命令返回用法错误；
- `tests/test_integration.py`（4 项）：临时 git 仓库的 **采集 → 分类 → LibCST 测试识别** 全链路
  （修复提交应得到 `has_regression_test=1`、`added_assertions=1`、`analysis_complete=1`），
  空候选时只写表头，冻结快照上 `analyze` 的 15 张表/摘要与 `figures` 的 6 张图，以及
  `compare_pixels` 的回归测试（RGBA 的 alpha 相同、仅 RGB 变化也必须判为不同）；
- 原有 B/C/D 单元测试 65 项全部保留并通过（B 24 + C 24 + D 17；其中 B 的 9 项标注测试用 stdlib）。

**E 的完整重跑验证**：E 克隆了三个上游仓库的完整历史（pytest 51.8 MB、requests 17.7 MB、attrs 8.6 MB），
检出 `data/raw/projects_meta.csv` 的冻结 HEAD 后，在隔离副本执行 `python run.py pipeline`：
EXIT=0，总耗时 640.6 秒（collect 41.59 s、classify 5.81 s、test-analysis 588.29 s、analyze 4.26 s）。
结果：8 个 A 原始 CSV 与 B 的分类表逐字节一致；`projects_meta.csv` 仅 `snapshot_utc` 不同；
C 的 1,963 行与 1,114/818/95/0 全部计数/标志一致（5 行 f-string 证据文本由 Python 3.12 生成）；
D 的 15 张表与 summary 逐字节一致。6 张图在开发期的新版 matplotlib 环境里像素不同；改用
`requirements-lock.txt` 的固定版本后，`verify_d_delivery.py` 与 `verify_e_delivery.py` 已确认 6 图的
RGBA 像素逐点一致。细节与教训见 `docs/reproducibility.md` §5、§7。

**已闭环的问题（2026-12-27，PR #5/#6/#7 合并后）**：

1. **B 的标注目录**：`data/labels/` 已由 PR #5 合入，含 525 条样本的冻结标注、五份 rater 表与裁决记录；
   `tools/verify_b_delivery.py` 输出 `ALL B DELIVERY CHECKS OK`。五名成员各自在 AI 辅助初判基础上
   核对了本人份额（E 已向 B 确认）；`reports/b_handoff.md` 有冻结说明；
2. **D 的 PNG 校验**：PR #6 已合入。`verify_d_delivery.py` 改为“成功解码 + 尺寸相同 + RGBA 像素逐点相同”，
   manifest 记录 `width`/`height`/`pixel_sha256`、`libraries.pillow` 与 `figure_rendering`；在
   `requirements-lock.txt` 环境下输出 `D DELIVERY OK`；
3. **C 的 Python 版本差异**：PR #7 已合入。`docs/run_guide_test_analysis.md` 明确：冻结版
   `fix_test_analysis.csv` 由 **Python 3.12.4 + libcst 1.5.1** 生成，逐字节复现需 Python 3.12；
   Python 3.11 可复现全部计数与标志（1,114/818/95/0），仅 5 行 f-string 证据文本不同。C 同时给
   `TestFunction` / `TestFileModification` 加了 `__test__ = False`，pytest 的 1 条收集警告已消失；
4. **E 自己的像素比较 bug（E-BUG-08）**：E 原 `tools/verify_e_delivery.py` 用
   `ImageChops.difference(a,b).getbbox()` 判断 RGBA 图差异；Pillow 的 `getbbox()` 默认只看 alpha
   通道，alpha 相同而 RGB 不同时误判为“像素一致”。2026-12-27 已改为比较 **RGBA 原始字节的 SHA-256**
   并新增回归测试；同时把 `requirements-lock.txt` 调整为 D 记录的库版本组合（含 Pillow 11.3.0、
   pyparsing 3.1.4），最终验证 80 项测试通过（0 warnings）。

## 7. 文档导航

| 你想…… | 看哪个 |
|---|---|
| 用统一命令行跑全流程 | `docs/run_guide_integration.md` |
| 看 E 的测试策略与 80 项测试 | `docs/test_plan.md` |
| 复现环境、哈希与已知差异 | `docs/reproducibility.md` |
| 看 E 交给 A/B/C/D 的待办 | `docs/handoff_E_to_all.md` |
| 复跑 A 采集 | `docs/run_guide_collection.md` |
| 复跑 B 分类/标注 | `docs/run_guide_classification.md` |
| 复跑 C LibCST 识别 | `docs/run_guide_test_analysis.md` |
| 复跑 D 统计与图 | `docs/run_guide_analysis.md` |
| 查字段与口径 | `docs/data_dictionary.md`、`docs/collection_rules.md`、`docs/analysis_plan.md` |
| 项目管理与分工 | `docs/project_management.md`、`docs/team_workflow.md` |
| 论文分章稿与分工 | `thesis/sections/`、`thesis/论文分工与统稿说明.md` |

## 8. 论文与团队

- 论文分章稿在 `thesis/sections/`：B 负责第 2、4 章与 2.4–2.6 节，C 负责 3.4 节并统稿第 3 章，
  D 负责第 5 章与 5.1–5.9；**E 负责 3.5–3.6 节（统一命令行与系统测试/复现）、第 6 章效度威胁、
  结论与可复现性部分**（`07_效度威胁.md`、`08_结论.md` 及 `04_工具设计与实现_C稿.md` 末尾的 3.5–3.6）；
- 论文统稿版 docx 与分章 md 的同步由 A 负责（`thesis/论文分工与统稿说明.md`）；
- 分工、数据交接和 Git 协作规则见 `docs/team_workflow.md`；提交 PR 前请先读
  `docs/handoff_E_to_all.md` 的合并注意事项。

## 9. 版本与引用

- E 集成版本：`e-cli-1.0.0`（`src/fixreg/cli.py`）；
- 各模块版本常量：B `b-rules-1.0.0`、C `c-libcst-1.0.0`、D `d-stats-1.0.0`；
- 冻结数据与报告的数字引用一律以 `reports/summary.md`、`reports/tables/*.csv` 和 `reports/analysis_manifest.json` 为准；
  README 摘要若与脚本产物不一致，以脚本产物为准并提 Issue 修正。
