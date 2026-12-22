# B 部分运行说明（分类、抽样、人工验证）

> 适用：Windows PowerShell / 一般 Python 环境；B 模块只用标准库，无需安装 PyDriller、pandas、LibCST 即可运行分类与标注工具。建议 Python ≥ 3.10（A 的整体采集环境另按 A 的说明）。

## 1. 目录与输入

以下命令均在项目根目录执行（根目录应含 `src/`、`data/`、`docs/`）。若用 PowerShell：

```powershell
$env:PYTHONPATH = "$PWD\src"
$env:PYTHONUTF8 = "1"
```

输入是 A 的只读原始快照 `data/raw/commits.csv`（20,114 行，18 列）与 `file_changes.csv`（57,374 行）。不要手改原始快照；如需更新先用 A 的 `run_mine.py` 并核对 `MANIFEST.json`。

## 2. 运行规则分类器（可重复）

```powershell
python -m fixreg.commit_classifier `
  --input data/raw/commits.csv `
  --output data/processed/commits_classified.csv `
  --summary reports/tables/classification_summary.csv
```

输出：`data/processed/commits_classified.csv` 在原 18 列后追加 `is_fix, fix_score, fix_confidence, fix_evidence, noise_evidence, classifier_version`。`classifier_version` 是相对交接单建议字段的新增列，需 E/D 在读取时按列名而非固定列数读取。相同输入、相同代码版本应产生完全相同的文件字节。

当前预期自检：

```text
classifier=b-rules-1.0.0 rows=20114 is_fix=1=1963 (9.76%)
```

这只是**预测计数**，不是人工准确率或论文实证结论。`fix_score` 可小于 0；`fix_confidence` 为 `high/medium/low` 的规则把握分级。

## 3. 重新生成盲标材料和空白模板


如需复抽，在新目录执行，保留当前冻结样本。

```powershell
python -m fixreg.labeling build --classified data/processed/commits_classified.csv --labels-dir data/labels_rebuild
```

## 4. 从冻结表重建本轮结果

```powershell
python tools/import_reviewed_annotations.py
python tools/verify_b_delivery.py
python -m unittest discover -s tests -p 'test_*.py'
```

导入器校验冻结表哈希与分配，生成初标草稿，再按 sample_id 读取 adjudication_log.csv。重复裁决、初标冲突或裁决字段缺失会触发报错。日志作为复现输入保留在组内。

初标去重后有 518 条数值标签，7 条待议。按裁决工作表补入 4 条修复、3 条非修复后，525 条样本中有 111 条修复、414 条非修复，待议 0 条。test3 共 300 条，TP 19、FP 11、FN 21、TN 249。与裁决后标签对照的准确率为 89.33%，精确率为 63.33%，召回率为 47.50%，F1 为 0.5429。validation_status.csv 和 agreement_pilot.csv 仅描述裁决前状态。

## 5. 独立验证与交接

如需另行独立标注，应在新目录按 labeling_guide.md 组织，保留本轮冻结来源和结果。收齐独立初标后再运行 agreement，记录争议项裁决并运行 evaluate。C 的输入约定见 handoff_B_to_C.md。
