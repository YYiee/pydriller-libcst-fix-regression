# D 模块交付与复现记录

> 版本 `d-stats-1.0.0`；主笔：成员 D。完整口径见 `docs/analysis_plan.md`，集成接口见 `docs/handoff_D_to_E.md`。

## 交付

- 代码：`src/fixreg/stats.py`（统计、模型、自动摘要与 manifest）、`src/fixreg/plots.py`（6 张图）；
- 测试：`tests/test_stats.py`、`tests/test_plots.py`（17 项）；校验：`tools/verify_d_delivery.py`；
- 文档：`docs/analysis_plan.md`、`docs/run_guide_analysis.md`、`docs/handoff_D_to_E.md`；
- 论文：`thesis/sections/06_实证结果与分析.md`；交叉审阅：`reports/d_cross_review_chapter4.md`；
- 自动产物：`reports/tables/d_*.csv`（15 个）、`reports/figures/d0[1-6]_*.png`、`reports/summary.md`、`reports/analysis_manifest.json`；
- 数据：`data/processed/d_test3_reference.csv`（从 B 的 test3 参考标签派生的最小 300 行表，详见 `docs/analysis_plan.md` §2.1）。

## 主结果（完整数值与 CI 见 reports/summary.md 和表）

- 主口径：在 B 的 1,963 条 is_fix=1 候选、C 分析完整的样本中，818 条有严格回归测试证据（has_regression_test=1），比例 **41.67%**，Wilson 95% CI **39.51–43.87%**。
- 粗口径“有测试文件改动”为 1,114/1,963 = 56.75%；其中有测试改动的 1,114 条里 818 条（73.43%）满足严格口径，296 条改了测试但没有新增测试函数/断言。
- 分项目严格伴随率：pytest 47.33%（699/1,477）、requests 19.40%（77/397）、attrs 47.19%（42/89）；χ²=101.59, df=2, p<0.001, V=0.227。仅限有测试改动的候选时三项目为 72.81%、74.76%、82.35%（χ²=2.36, p=0.307）。
- 年度（2007–2025，控制项目）：预测修复占比的年份 OR=0.936（0.926–0.946）；严格伴随率的年份 OR=1.028（1.007–1.049）。加入 log2(source_churn+1) 后年份 OR=1.019（0.996–1.042），p=0.102。2026 年不完整，只展示不计入检验。
- 规模：476/1,963 候选 source_churn=0；正值候选四分位 Q1–Q4 的严格伴随率从 32.99% 升至 64.99%。控年份、项目后，正值源码规模每翻倍 OR=1.329（1.240–1.425）；有源码改动相对零改动的 OR=5.206（3.969–6.828）。
- 断言：共新增 2,187 条断言，assert 1,939（88.66%）、pytest.raises 167（7.64%）、unittest 62（2.83%）；requests 的 unittest 型断言占其新增断言 43.06%（62/144），而 pytest/attrs 为 0。
- 敏感性：高规则置信度 59.09%（169/286）、排除解析回退 41.11%（768/1,868）、排除 2026 年 40.18%（749/1,864）、排除零源码改动 49.83%（741/1,487）。
- B 的 test3 参考标签复算：TP=19、FP=11、FN=21、TN=249；precision 63.33%、recall 47.50%、accuracy 89.33%、F1=0.5429，与其已提交验证表一致。test3 的 30 条规则阳性里，参考标签 TP 的严格伴随率为 78.95%（15/19），FP 为 36.36%（4/11），Fisher p=0.047——样本只有 30，只能作探索性提示，且 21 条 FN 无 C 特征，不能作“真实修复总体”的校正估计。

## 必须保留的口径限制

1. 所有比例是“B 规则识别出的修复候选”的结构性回归测试证据，不是测试运行结果，也不是“所有真实缺陷修复”的比例。
2. B 的 `fix_confidence` 是规则证据强度，不是准确率；不能用 high 子集替换主口径。
3. 有 476 条候选没有非测试 Python 源码改动、1 条为无文件行的分支收尾空提交，说明候选含标签噪声；D 不重标 B 的标签，只在第 5 章与第 6 章（E 主笔）中报告这一限制。
4. 以 2016 年作为年份中心化基准只为解释截距；模型相关为观测性，不作因果表述。

## 复现

```powershell
$env:PYTHONPATH = "src"
python -m fixreg.stats
python -m unittest tests.test_stats tests.test_plots -v
python tools/verify_d_delivery.py
```

验证脚本会检查 manifest 的输入/输出 sha256；重新在临时目录生成 15 表+6 图+summary；15 表与 summary 按字节比较，6 张图按 Pillow 解码后的尺寸与 RGBA 像素比较；全部一致时输出 `D DELIVERY OK`。本轮最后一次验证输出：`input_files=6 output_files=22 tables=15 figures=6`、`D DELIVERY OK`。

**2026-12-25 E §4.4 反馈修复**：E 当时报告 6 张图尺寸与 RGBA 像素完全一致、只是 PNG 的 IDAT 压缩字节不同（Pillow/zlib 编码器差异），原校验比较 PNG 原始 SHA-256 因而误报。现已改为像素级：manifest 的 figure 输出新增 `width`、`height`、`pixel_sha256`（RGBA8 字节哈希），`libraries.pillow` 记录 Pillow 11.3.0，`figure_rendering` 记录 DPI、字体族与字体文件哈希；`verify_d_delivery.py` 对图不再要求原始字节相等，改为要求成功解码、尺寸相同且 RGBA 像素逐点相同。已用“重新压缩使 6 张 PNG 的原始 SHA-256 全部改变、像素不变”的模拟验证仍输出 `D DELIVERY OK`；改动一个像素会被拒绝。

> **E 最终复核更正（2026-12-27）**：上段“E 当时报告像素完全一致”是 E 的 `getbbox()` 只检查 alpha 导致的误报（E-BUG-08）。E 开发期的 matplotlib 3.11.2 + Pillow 13.0.0 环境重画的 6 张图与冻结图**像素实际不同**；改用 matplotlib 3.9.4 + Pillow 11.3.0 的 `requirements-lock.txt` 环境后，D/E 的校验均通过（`D DELIVERY OK` / `E DELIVERY OK`）。D 的像素级校验逻辑本身正确；详见 `docs/reproducibility.md` §5 与 `docs/test_plan.md` E-BUG-08。

## 致统稿的特别提醒

仓库其它文稿（如 `thesis/论文分工与统稿说明.md`、摘要/Abstract、引言、`docs/project_management.md` 的检查清单）里仍有旧版占位数字（42.9%、50.0/19.8/60.6、Accuracy 85.2%、z 检验、7 表 9 图等），**不能继续引用**。请以本文件、`reports/summary.md` 和 `thesis/sections/06_实证结果与分析.md` 为准；详见 `docs/handoff_D_to_E.md` §5。
