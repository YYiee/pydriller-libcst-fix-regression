# B → C 缺陷修复候选提交交接单

交付文件为 `data/processed/commits_classified.csv`，UTF-8 CSV。以 `(project, hash)` 唯一定位提交，保留完整 40 位哈希。文件级明细来自 `data/raw/file_changes.csv`，同一提交可以有多行，连接后按提交聚合再计数。

| 项目 | 提交总数 | is_fix=1 |
|---|---:|---:|
| pytest | 13,366 | 1,477 |
| requests | 4,885 | 397 |
| attrs | 1,863 | 89 |
| 合计 | 20,114 | 1,963 |

## 输入与输出约定

- 保留原始 18 个字段。B 追加的 is_fix 是 0/1 预测，fix_score 是整数规则分，fix_confidence 是 high、medium、low 三档。fix_evidence 和 noise_evidence 按 JSON 解析，classifier_version 为 b-rules-1.0.0。
- C 可以对全量提交生成测试特征，或按 is_fix=1 筛选候选提交。按项目名和哈希读取对应提交及父提交的差异。测试文件、函数、断言和位置证据由 C 的 LibCST 模块独立生成。
- 对候选集运行时，合并前核对 1,963 个唯一键。解析失败和缺失提交单列原因，保留在结果中，避免误记为没有测试变化。D 汇总时分别说明候选数、可分析数与排除数。
- 抽样记录仅用于分类误差诊断。若需要严格口径的敏感性分析，可对 286 条 high 正类单独统计。规则分级未经过概率校准。

从工程根目录运行 `python tools/verify_b_delivery.py` 核对交接输入。详细结果和限制见 `reports/b_handoff.md`。
