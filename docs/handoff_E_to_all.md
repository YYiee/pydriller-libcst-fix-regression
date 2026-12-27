# E → 全组交接单：工具集成、测试与复现（最终版）

> 交付人：成员 E　｜　集成版本：`e-cli-1.0.0`　｜　最终验证日期：2026-12-27
> 合并状态：PR #4（E）、#5（B）、#6（D）、#7（C）均已合并；main `5c02829`
> 相关文档：`README.md`、`docs/run_guide_integration.md`、`docs/test_plan.md`、`docs/reproducibility.md`

## 1. 最终状态

E 的统一命令行入口、测试、交付校验脚本、复现文档与论文 3.5–3.6/第 6 章/结论均已完成并合入 main。
2026-12-27 在合并后的 main 上、按 `requirements-lock.txt` 的固定环境验证：

- `python -m pytest tests -q` → **80 passed, 26 subtests passed**（0 warnings）；
- `python tools/verify_e_delivery.py` → **E DELIVERY OK**；
- `python tools/verify_d_delivery.py` → **D DELIVERY OK**；
- `python tools/verify_b_delivery.py` → **ALL B DELIVERY CHECKS OK**；
- `python tools/verify_c_delivery.py` → `OK C delivery: rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0`；
- `python run.py doctor` → `checks=11 failures=0 warnings=0`。

E 的完整三仓库重跑记录见 `reports/e_full_pipeline_repro.md` 与 `docs/reproducibility.md` §7：20,114 条提交 /
57,374 条文件改动 / 1,963 条候选 / 1,114 条有测试改动 / 818 条严格证据，D 的 15 张表与 summary 逐字节一致。

## 2. E 的交付物

| 文件 | 说明 |
|---|---|
| `run.py` | 统一入口；自动加 `src/` 与 `.deps/`，调用 `fixreg.cli.main()` |
| `src/fixreg/cli.py` | `collect`、`classify`、`test-analysis`、`analyze`、`figures`、`pipeline`、`labeling`、`doctor`；统一路径/日志/退出码/异常；输出边界与 manifest 相对路径 |
| `tests/test_cli.py` | 11 项 CLI 单测（参数/路径/退出码/LF/doctor/子进程） |
| `tests/test_integration.py` | 4 项：mini git 仓库 A→B→C；空候选；冻结快照 D；RGBA 像素比较回归（E-PIX-01） |
| `tools/verify_e_delivery.py` | 综合校验：doctor → manifest → classify 逐字节 → D 表/summary 逐字节 → 6 图 RGBA 像素 → 全量 pytest |
| `requirements.txt` | 团队运行依赖范围（E 加 `pytest>=7`，D 加 `Pillow>=9.2`） |
| `requirements-lock.txt` | **最终复现**精确版本：D 的库版本组合（matplotlib 3.9.4、Pillow 11.3.0 等）+ pyparsing 3.1.4 + pydriller/libcst/pytest |
| `docs/test_plan.md` | 测试策略、15 项 E 测试、边界矩阵、E-BUG-01～08 处理记录 |
| `docs/reproducibility.md` | L1–L4 证据、最终环境、图版本差异与 E-BUG-08 修正、已知限制 |
| `docs/run_guide_integration.md` | 统一 CLI、参数、退出码、日志与复跑步骤 |
| `reports/e_handoff.md`、`reports/e_full_pipeline_repro.md` | E 的交接摘要与三仓库重跑记录 |
| `thesis/sections/07_效度威胁.md`、`08_结论.md`、`04_工具设计与实现_C稿.md` 的 3.5–3.6 | E 主笔章节 |
| `reports/e_cross_review_chapter5.md` | E 对 D 第 5 章的交叉审阅记录 |

## 3. 已闭环的问题（供 A 统稿核对）

| 编号 | 问题 | 最终处理 |
|---|---|---|
| E-BUG-03 | 缺 `data/labels/` | B 的 PR #5 已合入 525 条样本、五份 rater 表、裁决记录与 test3 正式参考表；`verify_b_delivery` 通过。五名成员各自在 AI 辅助初判基础上核对本人份额（E 已向 B 确认；论文须如实写 AI 辅助 + 人工核对，不能写成独立盲标金标准） |
| E-BUG-04 | D 的 PNG 校验按文件哈希过严 | D 的 PR #6 改为解码尺寸 + RGBA 像素校验，manifest 增 `width`/`height`/`pixel_sha256`、Pillow 与字体元信息；锁定环境 `D DELIVERY OK` |
| E-BUG-05 | pytest 收集 `TestFileModification` 警告 | C 的 PR #7 加 `__test__ = False`；最终 0 warnings |
| E-BUG-06 | C 的 5 行 f-string 证据文本跨 Python 版本不同 | C 的 PR #7 写明冻结文件由 **Python 3.12.4 + libcst 1.5.1** 生成，逐字节复现需 Python 3.12；3.11 可复现全部计数/标志/统计 |
| E-BUG-07 | `run.py analyze` 的 manifest inputs 写成绝对路径 | E 的 CLI 统一为相对 root 的 POSIX 路径并临时切 root；`verify_e_delivery` 与测试断言 inputs 与冻结一致 |
| E-BUG-08 | E 原 `verify_e_delivery.py` 用 `getbbox()` 判断 RGBA 差异，只检查 alpha 导致误报“像素一致” | E 已改为比较 RGBA 原始字节 SHA-256，新增回归测试 E-PIX-01；`requirements-lock.txt` 固定到 D 记录的库版本组合（matplotlib 3.9.4、Pillow 11.3.0、numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4），修复后 `E DELIVERY OK` |

**环境注意**：E 开发期曾用 matplotlib 3.11.2 等较新组合；该环境 15 表与 summary 仍逐字节一致，但重画的 6 张图与冻结图**像素不同**。
最终复现 / 运行 `verify_d_delivery.py`、`verify_e_delivery.py` 必须使用 `requirements-lock.txt` 的环境（D 的库版本组合）。
C 的 `fix_test_analysis.csv` 逐字节复现则需 Python 3.12.4；E 的 Python 3.11.4 锁定环境复现的是全部计数与统计结论。

## 4. 仍需 A 完成的事项（E 边界外，截至本交接单未改）

- [ ] **旧数字清理**：`thesis/论文分工与统稿说明.md`、`00_摘要.md`、`00_Abstract.md`、`01_引言.md`、统稿版 docx、
      `docs/project_management.md` §8 仍有旧版 42.9%、50.0/19.8/60.6、Accuracy 85.2%、“7 主表 + 9 图”等；以
      `reports/summary.md`、`reports/d_handoff.md`、`thesis/sections/06_实证结果与分析.md` 为准（D 的
      `docs/handoff_D_to_E.md` §5.1 有清单）。
- [ ] **并入 E 章节**：把 `thesis/sections/07_效度威胁.md`、`08_结论.md` 及 `04_工具设计与实现_C稿.md` 末尾的
      3.5–3.6 并入统稿 docx；更新 `thesis/sections/README.md` 分工表；在统稿说明 §3 交叉审阅表填入
      “E 审阅 D 第 5 章”（`reports/e_cross_review_chapter5.md`）。
- [ ] **安排 E 章节的交叉审阅**：请 D 或 A 审阅 E 的 07、08 与 3.5–3.6，并填写统稿说明 §3。
- [ ] **摘要公共讨论与最终发布检查**：按当前 `reports/summary.md` 更新摘要/Abstract 并由五人确认；
      发布前在锁定环境跑 `pytest`、`verify_b/c/d/e_delivery`。
- [ ] **评审流程记录**：PR #4 的评审记录如仍不足，请在 PR 评论或项目文档补记；PR #5/#6/#7 已合并且 E 已核验。
- [ ] 论文中关于 B 标注的描述应统一为“AI 辅助初判 + 五名成员各自核对本人份额 + 复核/裁决”，不要写成
      “完全独立人工盲标”。

## 5. E 的提交边界（已核对）

- E 仅改/新增自己负责的集成、测试、文档、论文 E 章节与依赖锁；未改 A 的 `data/raw/`、B 的分类/标注数据、
  C 的 `test_analyzer.py`/`fix_test_analysis.csv`、D 的 `stats.py`/`plots.py`/`summary.md`/`d_*.csv`/`d*.png`；
- D 在 PR #6 中同步更新了 E 的 README/docs 以反映其 PNG 修复；E 在最终收尾 PR 中已统一为准；
- `.deps/`、`.venv/`、`repos/`、临时日志均被 `.gitignore` 忽略，不入库。

## 6. 最终验证命令

```powershell
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"   # 仅 --target .deps 安装时需要
python -m pytest tests -q
python tools/verify_e_delivery.py
python tools/verify_d_delivery.py
python tools/verify_b_delivery.py
python tools/verify_c_delivery.py
```

完整证据与命令输出见 `docs/reproducibility.md` 与 `reports/e_full_pipeline_repro.md`。
