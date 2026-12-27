# E 模块交付与复现记录（最终版）

> 版本 `e-cli-1.0.0`；主笔：成员 E。完整交接见 `docs/handoff_E_to_all.md`，运行说明见
> `docs/run_guide_integration.md`，测试计划见 `docs/test_plan.md`，复现证据见 `docs/reproducibility.md`。
> 2026-12-27 最终状态：PR #4（E）、#5（B）、#6（D）、#7（C）全部合并，main `5c02829`。

## 交付

- 代码：`run.py`、`src/fixreg/cli.py`（统一命令行、日志、退出码、`doctor`、LF 输出边界、manifest 相对路径）；
- 测试：`tests/test_cli.py`（11 项）、`tests/test_integration.py`（4 项：mini git 仓库 A→B→C；空候选；
  冻结 D 复跑；E-PIX-01 RGBA 像素比较回归）；
- 校验：`tools/verify_e_delivery.py`（综合交付检查；2026-12-27 已修复像素比较 bug，见 E-BUG-08）；
- 依赖：`requirements.txt` 保留范围依赖；`requirements-lock.txt` 固定最终复现版本（D 的库版本组合：
  matplotlib 3.9.4、Pillow 11.3.0、numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4，以及 pydriller 2.12、
  libcst 1.5.1、pytest 9.2.0 等）；
- 文档：`README.md`、`docs/run_guide_integration.md`、`docs/test_plan.md`、`docs/reproducibility.md`、
  `docs/handoff_E_to_all.md`、本文件；
- 实测：`reports/e_full_pipeline_repro.md`（从三个冻结 HEAD 的本地仓库重跑 A→D，640.6 s）；
- 论文：`thesis/sections/07_效度威胁.md`、`thesis/sections/08_结论.md`、`04_工具设计与实现_C稿.md` 的 3.5–3.6；
- 交叉审阅：`reports/e_cross_review_chapter5.md`（E 审阅 D 第 5 章）。

## 最终验证结果（2026-12-27，main `5c02829`，`requirements-lock.txt` 环境，Windows 11 + Python 3.11.4）

```text
python -m pytest tests -q               → 80 passed, 26 subtests passed（0 warnings）
python run.py doctor                    → checks=11 failures=0 warnings=0
python tools/verify_e_delivery.py       → E DELIVERY OK
python tools/verify_d_delivery.py       → D DELIVERY OK
python tools/verify_b_delivery.py       → ALL B DELIVERY CHECKS OK
python tools/verify_c_delivery.py       → OK C delivery: rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0
python run.py classify                  → 与冻结 commits_classified.csv 逐字节一致（SHA-256 d6fc4617…c014d7）
python run.py analyze --out-dir <tmp>   → regression=818/1963 (41.67%)；15 张 d_*.csv 与 summary.md 逐字节一致
                                           manifest inputs 与冻结 analysis_manifest 完全相同（相对 POSIX 路径）
python run.py figures --out-dir <tmp>   → 6 张图；锁定环境下 RGBA 像素与冻结图逐点一致
```

完整三仓库重跑（2026-12-25 开发期环境，EXIT=0，640.6 s）：8 个 raw CSV 与冻结逐字节一致；`projects_meta.csv`
仅 `snapshot_utc` 不同；分类表逐字节一致；C 的 1,963 行与 1,114/818/95/0 全部计数/标志一致（仅 5 行
f-string 证据文本因 Python 3.11 vs 3.12 的 `tokenize` 差异）；D 的 15 张表与 summary 逐字节一致。
该次运行的图由较新 matplotlib 生成，像素与冻结不同；随后在最终锁定环境中 `verify_d_delivery.py` /
`verify_e_delivery.py` 已确认 6 图像素逐点一致。详见 `docs/reproducibility.md` §7。

## 已闭环的问题（全部已由对应负责人合入）

1. **B｜标注目录**：PR #5 合入正式 `data/labels/`（525 条样本、五名成员的 rater 表、裁决记录、
   `d_test3_reference.csv` 正式确认）；`verify_b_delivery.py` 通过。五名成员各自在 AI 辅助初判基础上核对
   本人份额（E 已向 B 确认）；论文按“AI 辅助初判 + 人工核对/裁决”如实描述，不能写成独立盲标金标准。
2. **D｜PNG 校验**：PR #6 将 `verify_d_delivery.py` 改为解码尺寸 + RGBA 像素级校验，manifest 增
   `width`/`height`/`pixel_sha256`、Pillow/字体元信息；在 `requirements-lock.txt` 环境中 `D DELIVERY OK`。
3. **C｜Python 版本差异 + pytest 警告**：PR #7 写明冻结 `fix_test_analysis.csv` 由 **Python 3.12.4 +
   libcst 1.5.1** 生成，逐字节复现需 Python 3.12（3.11 可复现全部计数/标志/统计，仅 5 行 f-string 证据文本
   不同）；并给 `TestFunction`/`TestFileModification` 加 `__test__ = False`，pytest 收集警告消失。
4. **E｜像素比较 bug（E-BUG-08）**：原 `tools/verify_e_delivery.py` 用 `ImageChops.difference(a,b).getbbox()`
   判断 RGBA 差异；Pillow 的 `getbbox()` 默认只检查 alpha，alpha 同为 255 时 RGB 不同也误判为一致。
   已改为比较 RGBA 原始字节的 SHA-256，新增回归测试 E-PIX-01，并把 `requirements-lock.txt` 固定到 D 记录的
   库版本组合（matplotlib 3.9.4、Pillow 11.3.0、numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4）。修复后
   最终验证 80 passed、0 warnings、`E DELIVERY OK`。
5. **E｜manifest 路径（E-BUG-07）**：`run.py analyze` 统一写相对 root 的 POSIX inputs 并临时切 root，与
   冻结 manifest 一致（此前绝对路径问题已在 E 集成 PR 中修复）。

## 仍需 A 完成的事项（E 边界外）

- 清理摘要、引言、论文分工与统稿说明、旧 docx、`docs/project_management.md` §8 中旧版数字
  （42.9% 等），以 `reports/summary.md` 为准（D 的 `docs/handoff_D_to_E.md` §5.1 有清单）；
- 把 E 的 07、08 与 3.5–3.6 并入统稿 docx 和 `thesis/sections/README.md`；统稿说明 §3 交叉审阅表填入
  “E 审阅 D 第 5 章”；安排 D/A 审阅 E 的 07/08；
- 摘要公共讨论、全文校对、答辩材料检查（五人共同）；发布前在锁定环境跑全部校验；
- 如 PR #4 的正式评审记录仍不足，在 PR 评论或项目文档补记。

## 本地命令

```powershell
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"   # 仅 --target .deps 安装时需要
python -m pytest tests -q
python tools/verify_e_delivery.py
python tools/verify_d_delivery.py
python run.py doctor
```

> E 的改动由成员 E（GitHub: `595yu`）提交：主集成 PR #4（feat/e-integration）与最终收尾 PR（fix/e-final-verification）。
> `.deps` 是本地 junction，`repos/` 是本地克隆，均被 `.gitignore` 忽略，不要提交。
