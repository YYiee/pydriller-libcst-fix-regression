# E 模块交付与复现记录

> 版本 `e-cli-1.0.0`；主笔：成员 E。完整交接见 `docs/handoff_E_to_all.md`，运行说明见
> `docs/run_guide_integration.md`，测试计划见 `docs/test_plan.md`，复现证据见 `docs/reproducibility.md`。

## 交付

- 代码：`run.py`、`src/fixreg/cli.py`（统一命令行、日志、退出码、`doctor`、LF 输出边界）；
- 测试：`tests/test_cli.py`（11 项）、`tests/test_integration.py`（3 项，含 mini git 仓库 A→B→C 端到端与冻结 D 复跑）；
- 校验：`tools/verify_e_delivery.py`（E 的综合交付检查）；
- 依赖：`requirements.txt` 增加 `pytest>=7`；`requirements-lock.txt` 记录 E 实测精确版本；
- 文档：`README.md`（E 重写为当前完整说明）、`docs/run_guide_integration.md`、`docs/test_plan.md`、
  `docs/reproducibility.md`、`docs/handoff_E_to_all.md`、本文件；
- 实测：`reports/e_full_pipeline_repro.md`（从三个冻结 HEAD 仓库在隔离副本完整重跑 A→D）；
- 论文：`thesis/sections/07_效度威胁.md`、`thesis/sections/08_结论.md`、`04_工具设计与实现_C稿.md` 末尾追加 3.5–3.6；
- 交叉审阅：`reports/e_cross_review_chapter5.md`（E 审阅 D 的第 5 章）。

## 验证结果（2026-12-25，Windows 11 + Python 3.11.4）

```text
python -m pytest tests -q                  → 79 passed, 1 warning, 26 subtests passed
python run.py doctor                       → checks=11 failures=0 warnings=1（本机已克隆并检出 repos；labels/ 为 WARN）
python run.py classify                     → 输出与冻结 commits_classified.csv 逐字节一致
                                              SHA-256 d6fc4617...c014d7
python run.py analyze --out-dir <tmp>       → regression=818/1963 (41.67%)，15 张 d_*.csv 与 summary.md 逐字节一致
                                              manifest inputs 与冻结版本完全相同（相对 POSIX 路径）
python run.py figures --out-dir <tmp>       → 6 张图；解码后 RGBA 像素与冻结图完全一致（PNG 压缩字节不同）
python run.py pipeline（隔离副本，从三个冻结仓库）→ EXIT=0，640.6 s；20,114 / 1,963 / 1,114 / 818 一致；
                                              8 个 raw CSV、classified、15 表、summary 逐字节一致；6 图像素一致；
                                              C 仅 5 行 f-string 证据文本因 Python 3.11 vs 3.12 tokenize 不同
python tools/verify_e_delivery.py           → E DELIVERY OK
python tools/verify_c_delivery.py           → OK C delivery: rows=1963 ... has_regression_test=818 ...
```

## E 不越权修改、已交回的问题

1. **B**：main 缺 `data/labels/`，`verify_b_delivery.py` 在 `data/labels/pilot_blind.csv` 报 FileNotFoundError。
   请 B 提供正式冻结标注目录，并确认 E 的等量人工标注是否已计入。E 不补造标签。
2. **D**：`verify_d_delivery.py` 因 6 张 PNG 的 SHA-256 不一致失败（表/summary/已提交 manifest 哈希均通过）。
   E 实测 6 张图尺寸与 RGBA 像素与冻结版本完全一致；差异来自 PNG 压缩编码（Pillow/zlib），
   D 的 manifest 未记录 Pillow 版本。建议 D 改为像素级校验或锁定 Pillow。
3. **C**：pytest 收集 `TestFileModification` 警告（1 条，不影响通过）；可选重命名或 `__test__ = False`。
   E-BUG-06：C 冻结 `fix_test_analysis.csv` 的 5 行 `added_assertion_details[].code` 使用 Python 3.12 的
   f-string token 拆分（如 `f" base. { i } "`），E 用 Python 3.11 重跑得到 `f"base.{i}"`；行数、计数、
   `has_regression_test` 与 D 的 15 表/summary 均不受影响。逐字节复现 C 需 Python 3.12，或由 C 做
   版本无关的 f-string 规范化。
4. **A**：摘要/引言/统稿说明/docx 中仍有旧版数字；需按 `reports/summary.md`、D 交接单 §5.1 清理。
   A 还需把 E 的 07/08/3.5–3.6 并入统稿 docx，并更新 `project_management.md` §8 的旧检查项。

## 本地命令

```powershell
python -m pytest tests -q
python tools/verify_e_delivery.py
python run.py doctor
```

> E 的改动已由成员 E（GitHub: `595yu`）提交到 `feat/e-integration` 分支，并按 `docs/handoff_E_to_all.md`
> 的分支/PR 流程推送、评审。
> 本目录中的 `.deps` 是本地 junction、`repos/` 是本地克隆，均已被 `.gitignore` 忽略，不要提交。
