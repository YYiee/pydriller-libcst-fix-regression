# 缺陷修复提交都带回归测试吗？——基于 PyDriller 与 LibCST 的开源 Python 项目实证研究

> 研究对象：pytest、requests、attrs 三个开源 Python 项目完整历史中除合并提交外的提交（20,114 条非合并提交、57,374 条文件改动明细）。
> 本仓库包含数据采集模块、冻结数据快照 `data/raw/`、采集规则与数据字典、项目管理文档以及论文文稿。
> 全组分工、数据交接顺序与协作规则见 `docs/team_workflow.md`。

## 1. 仓库内容

| 内容 | 文件 |
|---|---|
| 数据采集模块（PyDriller + Git） | `src/fixreg/mining.py`、`src/fixreg/gitutils.py`、`src/fixreg/paths.py`；采集入口 `run_mine.py` |
| 统一数据主表与文件改动明细 | `data/raw/`：`commits.csv`（20,114 条）、`file_changes.csv`（57,374 行）、三个项目分表、`projects_meta.csv`、`MANIFEST.json` |
| 数据说明 | `docs/data_dictionary.md`（数据字典）、`docs/collection_rules.md`（采集规则）、`docs/run_guide_collection.md`（运行说明）、`docs/handoff_A_to_B.md`（数据交接单） |
| 项目管理 | `docs/project_management.md`（建库/邀请/分支保护/Issue/发布/材料检查）、`docs/team_workflow.md`（分工与协作规则） |
| 论文文稿 | `thesis/sections/`（分章 md）、统稿版 `thesis/大连理工大学本科毕业论文_缺陷修复提交是否伴随回归测试.docx`、`thesis/论文分工与统稿说明.md` |
| 辅助 | `scripts/clone_repos.sh`（克隆三个仓库）、`tools/extract_doc.py`（解析学校 `.doc` 模板） |

## 2. 快速开始（从原始仓库重得同一批数据）

环境：Python 3.11（3.13 暂装不上 pydriller）、Git，约 1 GB 磁盘。

```bash
# 1) 安装依赖到本地 .deps/（不污染系统 Python 环境）
pip install --target .deps pydriller pandas

# 2) 克隆三个研究对象仓库到 repos/
bash scripts/clone_repos.sh
# 若上游已有新提交，先按 docs/run_guide_collection.md §4 检出冻结 HEAD

# 3) 运行采集（约 2 分钟），重新生成 data/raw/
python run_mine.py
# 自定义参数：python run_mine.py --repos-root repos --out data/raw --projects pytest,requests,attrs
```

**校验快照**：把 `docs/run_guide_collection.md` §6 的校验脚本整段复制到终端执行，期望输出 `ALL OK`。

> 全流程的统一命令行入口为 `run.py`（工具集成阶段提供）；仅重跑数据采集时使用 `run_mine.py` 即可。

## 3. 目录结构

```text
.
├── run_mine.py                  # 数据采集入口（PyDriller + 批量 git）
├── requirements.txt             # 运行依赖：pydriller、pandas；olefile 仅 tools/extract_doc.py 用
├── src/fixreg/
│   ├── __init__.py
│   ├── mining.py                # PyDriller 提交元数据 + 批量 git 文件改动 → data/raw/
│   ├── gitutils.py              # git log --name-status/--numstat、cat-file --batch
│   └── paths.py                 # 改动路径规则：is_python / is_test
├── data/raw/                    # 冻结快照（commits / file_changes / projects_meta / MANIFEST）
├── docs/
│   ├── collection_rules.md      # 采集规则
│   ├── data_dictionary.md       # 原始数据表字段与口径
│   ├── run_guide_collection.md  # 运行说明与校验脚本
│   ├── handoff_A_to_B.md        # 数据交接单（A → B）
│   ├── project_management.md    # GitHub 建库/邀请/分支保护/Issue/发布/检查清单
│   └── team_workflow.md         # 分工、交接顺序与协作规则
├── thesis/                      # 统稿版 docx + 分章 md + 分工与统稿说明
├── scripts/clone_repos.sh       # 克隆三个仓库
└── tools/extract_doc.py         # 解析学校 .doc 论文模板（提取文本）
```

## 4. 文档导航

| 你想…… | 看哪个 |
|---|---|
| 复现采集、校验快照 | `docs/run_guide_collection.md` |
| 查每个字段什么意思 | `docs/data_dictionary.md` |
| 了解数据怎么采、有什么边界 | `docs/collection_rules.md` |
| 数据交接与下游接口约定 | `docs/handoff_A_to_B.md` |
| 项目管理：建库、邀请、分支保护、发布 | `docs/project_management.md` |
| 分工、交接顺序与协作规则 | `docs/team_workflow.md` |
| 论文分工与统稿情况 | `thesis/论文分工与统稿说明.md` |
