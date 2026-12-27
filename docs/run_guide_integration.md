# E 部分运行说明：统一命令行、测试与复现

> 负责：成员 E（工具集成、测试与复现）　｜　版本：`e-cli-1.0.0`
> 相关文件：`run.py`、`src/fixreg/cli.py`、`tests/test_cli.py`、`tests/test_integration.py`、
> `tools/verify_e_delivery.py`

## 1. 入口与设计

统一入口是项目根目录的 `run.py`，它只做两件事：

1. 把 `src/` 与本地 `.deps/`（若存在）加入 `sys.path`；
2. 调用 `fixreg.cli.main()`。

设计约定：

- **路径以项目根目录为基准**，不是当前工作目录。默认 `--root` 为 `run.py` 所在目录，
  也可用环境变量 `FIXREG_ROOT` 指定；`--root` 优先于环境变量。
- **按子命令延迟导入**：`collect` 才导入 `pydriller/pandas`，`test-analysis` 才导入 `libcst`，
  `analyze`/`figures` 才导入 `numpy/scipy/statsmodels/matplotlib`。`--help`、`classify`、
  `labeling` 和 `doctor` 不因缺少某个重依赖而崩溃。
- **统一日志**：进度日志写 stderr；最终结果行以 `OK <command>:` 开头写 stdout；
  `--log-file` 可同时写入带时间戳的 UTF-8 文件。
- **统一异常出口**：子命令内部不吞异常；顶层按类型映射退出码并停止。
- **输出边界规范化**：`collect` 与 `classify` 的输出统一为 LF，`collect` 后重新计算
  `data/raw/MANIFEST.json` 的 SHA-256 与字节数。C 的 `fix_test_analysis.csv` 保持原始 CRLF。

## 2. 前置安装

```powershell
# 在项目根目录
python -m pip install --target .deps -r requirements-lock.txt
# 或干净环境：
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python run.py --version
python run.py doctor
```

若使用 `.venv`，下面所有 `python` 都指 `.venv\Scripts\python.exe`；若用 `--target .deps`，
`run.py` 会自动把 `.deps/` 加入路径，直接运行即可。

> 最终复现/交付校验请用 `requirements-lock.txt`（D 的库版本组合：matplotlib 3.9.4、Pillow 11.3.0、
numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4 等）。`requirements.txt` 只约定运行依赖范围；用最新的
matplotlib 等版本时 15 张表/summary 仍可复跑，但图的渲染像素可能与冻结版不同。

## 3. 子命令一览

### 3.1 `collect`（A 的采集）

```powershell
python run.py collect
python run.py collect --repos-root repos --out data/raw --projects pytest,requests,attrs
```

- 输入：`repos/<project>/.git`（默认 `repos/pytest`、`repos/requests`、`repos/attrs`）；
- 输出：`data/raw/commits.csv`、`file_changes.csv`、`projects_meta.csv`、`MANIFEST.json`
  及三个项目的分表；
- 与 A 的 `python run_mine.py` 等价。E 在其输出边界额外做 LF 规范化并刷新 MANIFEST，
  因此 Windows 上重跑也不会因 pandas 写出 CRLF 而与仓库中的冻结字节漂移；
- 之后：

```text
INFO collect: repos=... out=...
OK collect: projects=3 commits=20114 file_changes=57374 out=...\data\raw
```

### 3.2 `classify`（B 的分类）

```powershell
python run.py classify
python run.py classify --input data/raw/commits.csv `
  --output data/processed/commits_classified.csv `
  --summary reports/tables/classification_summary.csv
```

- 输入：A 的 `data/raw/commits.csv`；输出：追加 `is_fix, fix_score, fix_confidence,
  fix_evidence, noise_evidence, classifier_version` 的全量表与分类汇总；
- 预期输出：

```text
OK classify: classifier=b-rules-1.0.0 rows=20114 is_fix=1=1963 (9.76%) output=...\commits_classified.csv
```

- E 已验证：在本机（Windows、Python 3.11.4、pandas 3.1.2）通过 `run.py classify` 得到的
  `commits_classified.csv` 与仓库冻结文件的 SHA-256 完全相同
  （`d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7`）；
- 不改 B 的规则、字段或评分，只是统一行尾为 LF。

### 3.3 `test-analysis`（C 的 LibCST 识别）

```powershell
python run.py test-analysis
python run.py test-analysis --scope all --projects attrs
```

- 输入：B 的分类结果、A 的 `data/raw/file_changes.csv`、`repos/<project>` 完整 git 历史；
- 输出：`data/processed/fix_test_analysis.csv`（默认 `scope=fix` 只分析 1,963 条候选）；
- 预期输出：

```text
OK test-analysis: analyzer=c-libcst-1.0.0 scope=fix rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0 output=...
```

- 空候选集（B 没有 `is_fix=1` 或 `--projects` 过滤后为空）不会崩溃：写出只含表头的 CSV，
  返回 0，并在 stderr 给出 `warning`；这是 E 的端到端测试覆盖的边界之一；
- 仓库缺失且确实有测试文件需要读取时，C 抛出 `FileNotFoundError`，CLI 返回 3；
- `--scope all` 会分析全部提交，输出行数与分类表一致；一般论文口径使用默认 `fix`。

### 3.4 `analyze`（D 的统计、摘要与图）

```powershell
python run.py analyze
python run.py analyze --out-dir reports --skip-figures
python run.py analyze --classified data/processed/commits_classified.csv `
  --analysis data/processed/fix_test_analysis.csv `
  --file-changes data/raw/file_changes.csv --commits data/raw/commits.csv `
  --reference-test3 data/processed/d_test3_reference.csv `
  --validation reports/tables/validation_test3_metrics.csv `
  --out-dir reports
```

- 输入默认：B 的 `commits_classified.csv`、C 的 `fix_test_analysis.csv`、A 的
  `file_changes.csv` 与 `commits.csv`、`d_test3_reference.csv`；`validation_test3_metrics.csv`
  可选（缺失时 D 跳过复核并给 warning，不影响主统计）；
- 输出在 `--out-dir` 下：`tables/d_*.csv`（15 张）、`figures/d*.png`（6 张，除非
  `--skip-figures`）、`summary.md`、`analysis_manifest.json`；
- 预期输出：

```text
OK analyze: analyzer=d-stats-1.0.0 rows=1963 regression=818/1963 (41.67%) tables=15 figures=6 summary=...\reports\summary.md
```

- D 的 `AnalysisInputError` 被顶层转为退出码 3；失败前不会用旧表冒充新结果，且错误信息
  会明确写出不满足的字段/键/公式；加 `--debug` 可看完整堆栈。
- E 在调用 D 之前把 root 内的输入转为相对 root 的 POSIX 路径并临时切到 root，使
  `analysis_manifest.json` 的 `inputs` 与冻结 manifest 一样记录 `data/raw/commits.csv`
  这类相对路径（而不是绝对路径），并保证 `--root` 从任意当前目录调用都能读到文件。
  manifest 的 `libraries` 记录当前运行环境；换环境重跑时它随实际库版本变化是预期行为。
- **无损验证提示**：`analyze` 默认写 `reports/`，会按 D 的约定覆盖同名表、summary、图与 manifest；
  若只想验证而不改冻结产物，请加 `--out-dir <临时目录>`，或运行 `python tools/verify_e_delivery.py`
  （它把 D 重跑写临时目录并与冻结文件比较）。

### 3.5 `figures`（只重画图）

```powershell
python run.py figures
python run.py figures --tables-dir reports/tables --out-dir reports/figures
```

- 只读 D 的 15 张统计表，重新生成 6 张 PNG；
- 不重新计算统计量；缺表会报输入错误（退出码 3）；
- 预期输出：`OK figures: n=6 out=...`。

### 3.6 `pipeline`（完整流水线）

```powershell
# 从本地三个仓库重跑全流程（默认四个阶段；需要 repos/*/.git）
python run.py pipeline

# 只跑其中某些阶段；始终按 collect → classify → test-analysis → analyze 的固定顺序执行
python run.py pipeline --stages classify,test-analysis,analyze
python run.py pipeline --stages analyze

# 只采集 pytest / 只分析 fix 范围 / 不要图
python run.py pipeline --projects pytest --scope fix --skip-figures
```

- `pipeline` 使用标准目录（`data/raw`、`data/processed`、`reports`、`repos`），
  不提供逐路径覆盖；需要自定义路径请分别调用各子命令；
- 每阶段开始/结束有日志与耗时；任一阶段失败立即停止并返回该阶段的退出码，后续阶段不执行；
- 从零重跑需要先准备三个仓库（见 README §3.1 与 `docs/run_guide_collection.md`）。

### 3.7 `labeling`（B 的标注工具）

B 的标注工具保留原样，通过统一入口转发：

```powershell
python run.py labeling status --labels-dir data/labels
python run.py labeling build --classified data/processed/commits_classified.csv --labels-dir data/labels_rebuild
python run.py labeling agreement --labels-dir data/labels --set pilot --out reports/tables/agreement.csv
python run.py labeling evaluate --labels data/labels/manual_labels.csv --key data/labels/test3_key.csv --out reports/tables/validation_test3_metrics.csv
```

- 参数含义与原 `python -m fixreg.labeling ...` 完全一致（见 `docs/run_guide_classification.md`）；
- `run.py labeling` 会在调用期间切到项目根目录，因此相对路径按仓库根解析；结束后恢复原 cwd。

### 3.8 `doctor`（环境与数据健康检查）

```powershell
python run.py doctor
python run.py doctor --json
```

检查项（共 11 项左右）：

1. Python 版本（<3.9 失败；<3.11 只警告推荐 3.11）；
2. Git；
3. 运行 + 测试依赖及版本；
4. 7 个主流程输入文件是否存在；
5. A 的 `commits.csv` 行数/键唯一；
6. `sum(files_changed) == len(file_changes)` 且文件改动键唯一；
7. B 分类表覆盖全部提交且键唯一；
8. C 表键唯一且都来自 B；
9. C 的 `has_regression_test == has_test_changes and (has_new_test_function or has_new_assertion)` 逐行成立；
10. `repos/`、`data/labels/` 是否存在（只警告，不阻塞冻结复现）；
11. `reports/summary.md` 是否存在（警告）。

- 退出码：存在失败项时，依赖类失败返回 4，其余数据失败返回 3；只有警告仍返回 0；
- `--json` 输出 `{"root","ok","failures","warnings","checks":[...]}`，便于 CI 使用；
- 最终验证目录（B 的 `data/labels/` 已合入，E 本机已克隆并检出冻结 HEAD 的 `repos/`）的实际输出：

```text
[OK] python: 3.11.4
[OK] git: git version 2.55.0.windows.2
[OK] dependencies: pandas=2.3.3, numpy=2.0.2, scipy=1.13.1, statsmodels=0.14.6, matplotlib=3.9.4, pydriller=2.12, libcst=1.5.1, pytest=9.2.0
[OK] input_files: 7 个主流程输入文件齐全
[OK] A_consistency: commits=20114，file_changes=57374，键唯一
[OK] B_coverage: classified=20114 与 commits 行数一致
[OK] C_consistency: analysis=1963，incomplete=0，合成定义一致，键均来自 B
[OK] B_C_scope: C 覆盖 B 的全部修复候选
[OK] repos: ...\repos 存在（collect/test-analysis 可重跑）
[OK] labels: ...\data\labels 存在
[OK] reports: ...\reports\summary.md 存在
doctor: checks=11 failures=0 warnings=0
```

> 新克隆的目录如果还没有 `repos/`，`doctor` 会多一条 `[WARN] repos`（`warnings=1`，仍返回 0）；
> 这只表示无法重跑 C 的仓库读取部分，不影响从冻结数据运行 `analyze`。`data/labels/` 自 PR #5 起已在 main 中。

## 4. 常见选项与参数

| 选项 | 适用命令 | 说明 |
|---|---|---|
| `--root DIR` | 全部（放在子命令前） | 项目根目录；默认 `run.py` 所在目录；也读 `FIXREG_ROOT` |
| `-v/--verbose`、`--debug` | 全部 | 输出 DEBUG 日志；`--debug` 还在异常时输出完整堆栈 |
| `-q/--quiet` | 全部 | 只显示 WARNING 及以上；stdout 的 `OK` 结果仍保留 |
| `--log-file FILE` | 全部 | 相对路径按 root 解析；同时写 stderr 与该文件 |
| `--projects LIST` | `collect`、`test-analysis`、`pipeline` | 仅允许 `pytest,requests,attrs` 的逗号分隔子集 |
| `--scope {fix,all}` | `test-analysis`、`pipeline` | C 的分析范围 |
| `--skip-figures` | `analyze`、`pipeline` | 只生成表与摘要，不生成图 |
| `--stages LIST` | `pipeline` | 默认 `collect,classify,test-analysis,analyze`；按固定依赖顺序执行 |
| `--json` | `doctor` | JSON 输出，便于脚本/CI 解析 |

## 5. 统一出错行为

| 退出码 | 含义 | 典型触发 |
|---:|---|---|
| 0 | 成功（可能带 warning） | 正常完成；`doctor` 只有警告；空候选仍写出表头 |
| 1 | 未预期错误 | 未归类的运行异常；带 `--debug` 可看 traceback |
| 2 | 用法/参数错误 | 无子命令；未知 `--projects`；未知 `--stages`；argparse 参数错误 |
| 3 | 输入/数据校验错误 | 缺文件/仓库；`AnalysisInputError`；CSV 缺列；C 的结构校验失败 |
| 4 | 依赖/运行环境缺失 | 缺 pandas/pydriller/libcst 等；Python <3.9；缺 git |
| 130 | 用户 Ctrl-C 中断 | `KeyboardInterrupt` |

示例：

```text
$ python run.py classify --input nope.csv
ERROR 找不到A 的提交主表：...\nope.csv；请先运行 python run.py collect
# 退出码 3；不创建输出文件

$ python run.py pipeline --stages collect,unknown
ERROR 未知阶段 unknown；可选值为 collect, classify, test-analysis, analyze
# 退出码 2
```

## 6. 复现步骤（推荐顺序）

### 6.1 只验证冻结结果（不需要克隆大仓库，约 10 秒）

```powershell
python run.py doctor
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"   # 仅 --target .deps 安装时需要
python -m pytest tests -q
python tools/verify_e_delivery.py
python tools/verify_d_delivery.py
python tools/verify_b_delivery.py
python tools/verify_c_delivery.py
```

> `verify_*` 都把重跑写入临时目录，不修改仓库冻结产物。若想手工观察生成结果，用
> `python run.py analyze --out-dir <临时目录>`，不要直接覆盖 `reports/`（`analyze` 会用当前环境的
> 库版本重写 manifest 与图，可能造成与冻结图的版本差异）。

### 6.2 从原始仓库重跑完整流程（需要先克隆并检出冻结 HEAD）

```powershell
bash scripts/clone_repos.sh
python tools/checkout_snapshot.py
python run.py doctor            # repos/ 存在时不再有 repos 警告
python run.py pipeline          # 采集 → 分类 → LibCST → 统计
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"
python -m pytest tests -q
python tools/verify_e_delivery.py
```

### 6.3 干净环境建议

- 使用新的虚拟环境与 `requirements-lock.txt` 锁定版本；
- 不把 `.deps/`、`.venv/`、`repos/` 提交到 Git（已在 `.gitignore`）；
- 若只给助教仓库链接，请确保 `data/`、`reports/` 均已提交，按 6.1 即可在无网络环境验证；
- 更详细的逐字节/像素级复现证据与已知环境差异见 `docs/reproducibility.md`。
