# B 模块交付与复现记录

## 分类和交接

A 的 20,114 条提交经 b-rules-1.0.0 分类，1,963 条标为修复候选，占 9.76%。文件、连接键及项目分布见 [B → C 交接单](../docs/handoff_B_to_C.md)。GitHub 快照的五份原始 CSV 使用 LF 换行，恢复 CRLF 后与 A 的清单一致。核验不改写快照。

## 标签来源与统计

五份冻结表位于 data/labels/independent_clean，来源哈希见 reports/tables/annotation_import_audit.csv。初标去重后有 518 条数值标签，7 条待议。按裁决工作表补入 4 条修复、3 条非修复后，525 条样本中有 111 条修复、414 条非修复，待议 0 条。[裁决日志](../data/labels/adjudication_log.csv) 记录每条裁决的原标签、结论、理由和日期。

test3 共 300 条，TP 19、FP 11、FN 21、TN 249。与裁决后标签对照的准确率为 89.33%，精确率为 63.33%，召回率为 47.50%，F1 为 0.5429。标注来源与方法限制见 docs/methodology.md 第 4.4 节。

## B → D / E 冻结确认

正式版本 B-1.0 见 [冻结清单](../data/labels/freeze_manifest.json)。清单记录冻结时间和 SHA-256，覆盖 26 份标注材料及 D 的参考表。五份来源表使用 AI 辅助生成的共享初判，分配编号仅用于记录任务份额。

B 确认 [d_test3_reference.csv](../data/processed/d_test3_reference.csv) 为本轮正式参考表。按 sample_id 对齐后，项目、提交哈希、抽样层、规则预测和裁决后标签全部匹配。共 300 个唯一提交，40 条修复、260 条非修复。T3-077 经裁决为 1。D 原表内容未变，可继续使用既有统计结果。

## 复现

在项目根目录执行以下命令。仅核验时可直接运行 verify_b_delivery.py。两个脚本均在临时目录按冻结分类结果和原抽样方案重建 key，无需发布私有 key。分类与重新抽样的独立步骤见 [运行说明](../docs/run_guide_classification.md)。

```powershell
python tools/import_reviewed_annotations.py
python tools/verify_b_delivery.py
python -m unittest discover -s tests -p 'test_*.py'
```

## 交给 A 的统稿说明

采用 thesis/sections 下的 03_研究设计_缺陷修复判定_B稿.md 和 05_标注验证.md 替换 Word 原稿的 2.4–2.6 节和第 4 章。摘要、结论、附录与有效性威胁中涉及单人标注、多轮分类器迭代和旧阈值的内容也需同步。当前仅有一个冻结版本，抽样包含五个集合，验证来源见第 2.6 节。
