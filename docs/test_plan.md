# E 部分测试计划与质控报告

> 负责：成员 E（测试与质控）　｜　对应交付：`tests/test_cli.py`、`tests/test_integration.py`、
> `src/fixreg/cli.py` 中的 `doctor`、`tools/verify_e_delivery.py`
> 执行环境：Windows 11、Python 3.11.4、Git 2.55.0.windows.2、依赖版本见 `requirements-lock.txt`
> 最近一次全量执行：2026-12-27（PR #5/#6/#7 合并后，main `5c02829`），
> `python -m pytest tests -q` → **80 passed, 26 subtests passed**（0 warnings）
> 同一环境的 `verify_b/c/d/e_delivery.py` 全部通过。

## 1. 测试目标

对应任务分配中成员 E 的三项职责：

| 职责 | 本测试计划要回答的问题 |
|---|---|
| 工具集成 | 统一入口是否真的把 A/B/C/D 串起来了？参数/默认路径/根目录解析是否一致？ |
| 测试与质控 | 空结果、异常提交、缺输入、口径不变量、跨模块衔接是否正确？失败是否非零退出且不产生假结果？ |
| 复现保障 | 在干净环境能否从冻结数据/原始仓库重跑，结果是否可校验？依赖与版本是否说清楚？ |

## 2. 测试分层

```text
第 4 层  交付校验    tools/verify_e_delivery.py：测试 + doctor + 冻结重跑 + 哈希/像素比对
第 3 层  端到端      test_integration.py：mini git 仓库 A→B→C；冻结快照 D analyze/figures；像素比较回归
第 2 层  命令行集成  test_cli.py：子命令/参数/路径/日志/退出码/临时数据分类
第 1 层  模块单元    B/C/D 原有 65 项 + E 的解析器/辅助函数单测
```

### 2.1 原有单元测试（保留，不归 E 重写）

| 文件 | 负责人 | 数量 | 覆盖要点 |
|---|---|---:|---|
| `tests/test_commit_classifier.py` | B | 15 | 规则正反例、括号内 fixes、Revert、置信分级、CSV 输出 |
| `tests/test_labeling.py` | B | 9 | 抽样配额、盲标、一致性、指标、导入/裁决 |
| `tests/test_test_analyzer.py` | C | 24 | 七类断言、别名、多重集差分、回退、聚合、mini 仓库端到端 |
| `tests/test_stats.py` | D | 13 | Wilson/Holm、输入校验、数据自洽、模型方向、混淆矩阵、写出流程 |
| `tests/test_plots.py` | D | 4 | 六图存在/尺寸、表回读、二次生成字节一致、PNG 像素/重编码校验 |
| **小计** | | **65** | E 集成后全部通过 |

### 2.2 E 新增测试（15 项）

#### `tests/test_cli.py`（11 项）

| 编号 | 用例 | 断言/边界 |
|---|---|---|
| E-CLI-01 | `test_help_lists_all_commands` | `--help` 列出 collect/classify/test-analysis/analyze/figures/pipeline/labeling/doctor |
| E-CLI-02 | `test_parse_projects_accepts_known_and_rejects_unknown` | 去空格、去重；未知项目/空串抛 `CliError(EXIT_USAGE)` |
| E-CLI-03 | `test_parse_stages_returns_canonical_order` | 用户乱序给阶段，按固定依赖顺序执行；空/未知阶段报错 |
| E-CLI-04 | `test_paths_are_relative_to_root` | 默认相对路径拼接 root；绝对路径不重复拼接 |
| E-CLI-05 | `test_no_command_prints_help_and_returns_usage` | 无子命令打印帮助并返回 2 |
| E-CLI-06 | `test_classify_rows_and_lf_output` | 2 行临时数据分类；正确 `is_fix`；输出无 CRLF；汇总文件生成 |
| E-CLI-07 | `test_missing_input_returns_input_error_without_output` | 缺 `commits.csv` 返回 3，stderr 给出文件名，不创建输出 |
| E-CLI-08 | `test_invalid_projects_is_usage_error` | `collect --projects nope` 返回 2，中文错误 |
| E-CLI-09 | `test_run_py_help_without_heavy_dependencies` | `python run.py --version` 子进程退出 0，输出含 fixreg |
| E-CLI-10 | `test_doctor_json_on_frozen_snapshot` | 冻结仓库 `doctor --json` 退出 0，`ok=true`，含 dependencies/C_consistency/A_consistency |
| E-CLI-11 | `test_doctor_fails_on_missing_data` | 空临时 root 的 doctor 返回 3，JSON 报 `input_files` 失败 |

#### `tests/test_integration.py`（4 项）

| 编号 | 用例 | 构造与断言 |
|---|---|---|
| E-INT-01 | `test_collect_classify_test_analysis_on_tiny_git_repo` | 用 git 真正构造 2 次提交的 mini pytest 仓库：第 1 次有缺陷的 `calc.py`；第 2 次 "Fix crash when adding numbers" 修复 `add` 并新增 `tests/test_calc.py::test_add`。执行 `pipeline --stages collect,classify,test-analysis`，断言：2 条提交中 1 条 `is_fix=1`；C 只输出 1 行候选；`has_test_changes=1`、`has_new_test_function=1`、`has_new_assertion=1`、`added_assertions=1`、`has_regression_test=1`、`analysis_complete=1`；raw/classified 全为 LF；MANIFEST 每个文件 SHA-256 与磁盘一致；二次 classify 字节不变 |
| E-INT-02 | `test_test_analysis_empty_candidates_writes_header_only` | 分类表只有 `is_fix=0`、file_changes 只有表头：C 返回 0，输出只含表头且含 `has_regression_test` 列，stderr 有 warning；不崩溃、不伪造数据 |
| E-INT-03 | `test_analyze_and_figures_reproduce_frozen_results` | 冻结快照上 `run.py analyze --skip-figures`：输出 `regression=818/1963`、15 张表、summary；与提交版 `reports/summary.md` 及 15 张 `d_*.csv` 逐字节相同；临时 manifest 的 `inputs`（相对 POSIX 路径与 SHA）与冻结 `analysis_manifest.json` 完全一致；再 `run.py figures` 生成 6 张 PNG 且与提交版同名存在 |
| E-PIX-01 | `test_compare_pixels_detects_rgb_difference_with_same_alpha` | **回归测试**：构造 alpha 均为 255、仅一个 RGB 像素不同的两张 RGBA PNG；`compare_pixels` 必须报错（旧版误用 `ImageChops.difference(...).getbbox()` 只检查 alpha，会误判为一致，见 E-BUG-08） |

> E-INT-01 的 mini 仓库不依赖网络，也不会改写仓库自己的 `data/`；它验证的是 A→B→C 的真实函数调用链，
> 而不是 mock。E-INT-03 验证 D 的完整统计入口；图的存在/非空由本用例检查，像素级比较由
> `tools/verify_d_delivery.py` 与 `tools/verify_e_delivery.py` 在 `requirements-lock.txt` 固定环境中完成。

## 3. 边界与异常清单

| 场景 | 期望行为 | 覆盖 |
|---|---|---|
| 分类输入缺失 | 退出码 3，stderr 指明缺失文件与修复命令，不写输出 | E-CLI-07 |
| `--projects` 未知/为空 | 退出码 2，列出合法值 | E-CLI-02/08 |
| 阶段名未知/为空 | 退出码 2，不执行任何阶段 | E-CLI-03 |
| 没有 `is_fix=1` 候选 | C 写出只有表头的合法 CSV，退出 0，stderr 警告 | E-INT-02 |
| 仓库缺失但候选有测试文件改动 | C 内部 `FileNotFoundError` → CLI 退出 3 | C 单测 + 顶层映射 |
| 分类/分析输入缺列/键重复/公式不一致 | `AnalysisInputError`/`ValueError` → CLI 退出 3，不把旧表当新结果 | D 单测 + CLI 异常映射 |
| 缺少 pandas/libcst/pydriller | `ImportError` → 退出码 4，并提示 `pip install -r requirements.txt` | `cli.main` 的 `ImportError` 分支 + doctor |
| Python <3.9 / 缺 git | doctor 失败，退出码 4 | `_doctor_checks` |
| 只跑 D 且无三个仓库（非当前仓库） | `analyze` 正常；doctor 仅 WARN `repos` | `doctor` 实测、E-INT-03 |
| 无 `data/labels/`（非当前仓库） | doctor 仅 WARN；当前合并后的 main 已有 labels，实测 `warnings=0` | `doctor` 实测 |
| Windows 换行 CRLF | `collect`/`classify` 统一 LF，MANIFEST 哈希同步刷新 | E-INT-01、classify 哈希实测 |
| 重复运行同一阶段 | classify 字节一致；D 表/summary 一致；锁定环境中 6 图 RGBA 像素一致 | E-INT-01、E-INT-03、E 校验脚本 |
| RGBA 的 alpha 相同、RGB 不同 | 像素比较必须判为不同（不能只看 alpha） | E-PIX-01 |
| 用户 Ctrl-C | 退出 130，不做一半冒充完成 | `KeyboardInterrupt` 分支（手工代码审查） |

> 注：`ImportError` 在 `main` 中的返回码为 `EXIT_DEPENDENCY = 4`；doctor 依赖检查失败也返回 4。

## 4. 口径与跨模块衔接检查

E 不重定 B/C/D 的口径，只检查“衔接是否对得上”：

1. **A→B**：`commits_classified.csv` 行数 = 20,114 = `commits.csv` 行数；`(project,hash)` 唯一；
2. **A→C**：`sum(files_changed) = 57,374 = file_changes.csv 行数`；文件改动键唯一；
3. **B→C**：C 的 1,963 行键全部来自 B 的分类表且唯一；`is_fix`/`fix_confidence` 原样保留（C 的单元测试覆盖）；
4. **C 的合成定义**：`has_regression_test` 与 `has_test_changes and (has_new_test_function or has_new_assertion)`
   在 1,963 行中逐行一致（D 的单元校验 + E 的 doctor 再次核对）；
5. **D 的输出自洽**：`reports/analysis_manifest.json` 记录输入/输出 SHA-256，图另有 `width`/`height`/`pixel_sha256`；
   E-INT-03 与 `verify_d/e_delivery.py` 重新生成后对比；
6. **主结果一致性**：`reports/summary.md` 含 `818/1963 = 41.67%`；`06_实证结果与分析.md` 关键数字
   与 D 的校验脚本一致（D 的 verify 检查 20+ 个数值/表述）。

## 5. 本机实际执行记录（2026-12-27，最终锁定环境）

```text
$ python -m pytest tests -q
................................................................................
80 passed, 26 subtests passed in 18.28s

# 0 warnings：C 的 PR #7 给 TestFunction / TestFileModification 加了 __test__ = False，
# 原来的 PytestCollectionWarning 已消失。
```

```text
$ python run.py doctor
[OK] python: 3.11.4
[OK] git: git version 2.55.0.windows.2
[OK] dependencies: pandas=2.3.3, numpy=2.0.2, scipy=1.13.1, statsmodels=0.14.6, matplotlib=3.9.4, pydriller=2.12, libcst=1.5.1, pytest=9.2.0
[OK] input_files: 7 个主流程输入文件齐全
[OK] A_consistency: commits=20114，file_changes=57374，键唯一
[OK] B_coverage: classified=20114 与 commits 行数一致
[OK] C_consistency: analysis=1963，incomplete=0，合成定义一致，键均来自 B
[OK] B_C_scope: C 覆盖 B 的全部修复候选
[OK] repos / labels / reports
doctor: checks=11 failures=0 warnings=0
```

```text
$ python tools/verify_e_delivery.py
[1/6] ... checks=11 failures=0 warnings=0
[2/6] outputs=22（表 15 + 图 6 + summary 1）哈希一致
[3/6] classified sha256=d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7
[4/6] tables=15 summary=byte-identical
[5/6] figures=6 pixel-identical
[6/6] 80 passed, 26 subtests passed
E DELIVERY OK

$ python tools/verify_d_delivery.py
input_files=6 output_files=22 tables=15 figures=6
chapter=06_实证结果与分析.md claims=OK tables=9 figures=6
primary=818/1963=41.67% summary_sha256=2c2c8fd4ec14506d24b5e4b6619c343693bc64f828bab7296910b41771545a0f
D DELIVERY OK

$ python tools/verify_b_delivery.py
ALL B DELIVERY CHECKS OK

$ python tools/verify_c_delivery.py
OK C delivery: rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0
```

```text
$ python run.py classify --output <tmp>/classified.csv --summary <tmp>/summary.csv
OK classify: classifier=b-rules-1.0.0 rows=20114 is_fix=1=1963 (9.76%) output=...
SHA-256(classified) = d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7
SHA-256(frozen)     = d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7

$ python run.py analyze --out-dir <tmp> --skip-figures
OK analyze: analyzer=d-stats-1.0.0 rows=1963 regression=818/1963 (41.67%) tables=15 figures=0 summary=...
# 15 张 d_*.csv、summary 与冻结版本逐字节一致；manifest inputs 与冻结 analysis_manifest 一致。
```

> 说明：以上为最终锁定环境（`requirements-lock.txt`）的输出。开发期间 E 曾用较新的
> matplotlib 3.11.2 环境；该环境同样能复跑 15 张表与 summary，但重画的 6 张图与冻结图像素不同，
> `verify_d_delivery.py` 会如实失败。这不是 D 的校验错误，而是渲染版本差异；详见 §6 E-BUG-08 与
> `docs/reproducibility.md` §5。

## 6. 测试发现的缺陷与处理

| 编号 | 现象 | 根因 | 处理 | 状态 |
|---|---|---|---|---|
| E-BUG-01 | Windows 上 `classify_csv` 输出 CRLF，与冻结 `commits_classified.csv`（LF）哈希不同 | Python `csv.writer` 在 Windows 默认行尾 `\r\n`；仓库冻结文件按 LF 保存 | 在 `run.py classify` 的输出边界统一 LF；实测与冻结 SHA-256 一致 | 已修复（E） |
| E-BUG-02 | 若只规范化 collect 输出，`MANIFEST.json` 中旧哈希会失效 | `mine_all` 在写 MANIFEST 时按 CRLF 字节计算 SHA | `cmd_collect` 规范化后 `_refresh_manifest_hashes` 重算 SHA/字节；mini 仓库测试覆盖 | 已修复（E） |
| E-BUG-03 | `verify_b_delivery.py` 报找不到 `data/labels/pilot_blind.csv` | main 当时没有 B 的人工标注工作区 | B 的 PR #5 已合入正式 `data/labels/`（525 条样本、五份 rater 表、裁决记录）；E 核实后 `ALL B DELIVERY CHECKS OK`。五名成员各自在 AI 辅助初判基础上核对了本人份额（E 已向 B 确认）；具体方法限制见 `docs/methodology.md` | 已解决（B PR #5，2026-12-27 合并） |
| E-BUG-04 | `verify_d_delivery.py` 报 6 张 figure SHA-256 不一致 | PNG 压缩字节依赖 Pillow/zlib；D 的 manifest 当时未记录 Pillow/字体版本 | D 的 PR #6 已合入：改为解码尺寸 + RGBA 像素校验，manifest 增加 `width`/`height`/`pixel_sha256`、`libraries.pillow`、`figure_rendering`；在 `requirements-lock.txt` 环境中 `D DELIVERY OK` | 已解决（D PR #6） |
| E-BUG-05 | pytest 收集 `TestFileModification` 的 1 条 `PytestCollectionWarning` | C 的 dataclass 名以 `Test` 开头且带 `__init__`，pytest 误当测试类 | C 的 PR #7 给 `TestFunction` 与 `TestFileModification` 加 `__test__ = False`；最终 80 passed，0 warnings | 已解决（C PR #7） |
| E-BUG-06 | E 用 Python 3.11.4 全量重跑 C 后，`fix_test_analysis.csv` 有 5 行与冻结不同（998,659 vs 998,743 字节） | C 的断言规范化调用标准库 `tokenize`；Python 3.12 起 PEP 701 把 f-string 拆成多个 token，3.11 视作一个 STRING token。仅 `added_assertion_details[].code` 的 5 行文本不同；1,963 行与 1,114/818/95/0 全部计数/标志一致 | C 的 PR #7 已明确写入运行说明：冻结文件由 **Python 3.12.4 + libcst 1.5.1** 生成，逐字节复现 C 需 Python 3.12；3.11 可复现全部计数/标志/统计，仅 5 行证据文本不同。E 不改 C 口径 | 已确认并写入文档（C PR #7；主统计不受影响） |
| E-BUG-07 | `run.py analyze` 重跑时 manifest inputs 写成绝对路径，与冻结 manifest 的相对路径不一致 | E 的 `_resolve_path` 返回绝对路径，D 的 `run_analysis` 原样记录传入的字符串 | E 在 `cmd_analyze` 把 root 内输入转为相对 POSIX 路径并临时切到 root 再调用 D；manifest inputs 与冻结完全一致；测试与 `verify_e_delivery.py` 均已断言 | 已修复（E） |
| E-BUG-08 | E 原 `verify_e_delivery.py` 的像素比较误报“figure 一致”；实际 E 开发环境（matplotlib 3.11.2 / numpy 2.4.6 等）重画的 6 张图与冻结图 RGBA 像素不同 | `ImageChops.difference(a,b).getbbox()` 对 RGBA 默认只检查 alpha 通道（`alpha_only=True`）；两图 alpha 均为 255，RGB 不同也返回 None。且图的内容像素受 matplotlib/Pillow 版本影响 | E 已改为比较 RGBA 原始字节的 SHA-256（alpha 参与比较），新增回归测试 E-PIX-01；将 `requirements-lock.txt` 固定到 D 记录的版本组合（matplotlib 3.9.4、Pillow 11.3.0、numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4 等）。修复后锁定环境 80 passed、0 warnings、`E DELIVERY OK` | 已修复（E，最终收尾 PR） |

## 7. 测试有效性威胁（本测试计划的限制）

- **图的内容与字节**：D 修复后，校验按“解码后尺寸 + RGBA 像素”比较；`requirements-lock.txt` 的版本组合下
  6 张图与冻结版像素一致。但 PNG 压缩字节仍会随 Pillow/zlib 变化；逐字节 PNG 哈希不是跨环境不变量。
  E 的 RGBA 比较只证明像素内容一致，不证明 PNG 文件字节可在任意 Pillow/zlib 下相同。
- **渲染版本依赖**：E 开发期用较新的 matplotlib 3.11.2 等版本重画时，15 表与 summary 仍逐字节一致，但
  6 张图的内容像素与冻结版不同（E-BUG-08）。因此“能否复现图”必须写明 `requirements-lock.txt` 的固定版本；
  仅按 `requirements.txt` 的最新版本安装可能得到不同的图。
- **完整原始仓库重跑已实际完成**：E 通过代理克隆三个上游仓库的完整历史（pytest 51.8 MB、requests 17.7 MB、
  attrs 8.6 MB），检出 `projects_meta.csv` 的冻结 HEAD，并把工作树复制到隔离目录后执行
  `run.py pipeline`（EXIT=0，总耗时 640.6 s：collect 41.59 s、classify 5.81 s、test-analysis 588.29 s、
  analyze 4.26 s）。结果：8 个 A 原始 CSV 逐字节一致；`projects_meta.csv` 仅 `snapshot_utc` 不同；
  B 的分类表逐字节一致；C 的行数与所有计数/标志一致（1,963 / 1,114 / 818 / 95 / 0），仅 5 行
  `added_assertion_details` 的 f-string 规范化文本因 Python 3.11 vs 3.12 的标准库 `tokenize` 差异而不同
  （E-BUG-06）；D 的 15 张表与 summary 逐字节一致。该次运行的图是在较新 matplotlib 环境中生成，像素与
  冻结版不同；随后在 `requirements-lock.txt` 环境中 `verify_d_delivery.py` / `verify_e_delivery.py`
  重跑已确认 6 图 RGBA 像素逐点一致（D DELIVERY OK / E DELIVERY OK）。详见 `docs/reproducibility.md` §7。
  其局限是 C 的 5 行文本需要 Python 3.12 才能逐字节一致、PNG 压缩字节依赖 Pillow/zlib、
  三个仓库的 `.git` 历史未入库（需本地克隆）。
- **标注链路**：B 的 PR #5 已把标注目录、五份 rater 表与裁决记录合入（525 条样本、test3=300）；
  `verify_b_delivery.py` 通过。按 B 的冻结说明与 E 的确认，五名成员各自在 AI 辅助初判基础上
  核对了本人份额；但这不是独立双人盲标金标准，规则与标签都依赖提交说明，相关限制已写入论文第 6 章。
- **测试运行时间**：最终锁定环境全量约 18–20 秒（`verify_e_delivery.py` 另含临时重跑与子进程，约 40–50 秒）；
  没有使用随机数据（mini git 仓库日期/内容固定；D 冻结快照固定），结果可重复。时间为本机观测，随 CPU 波动。

## 8. 回归测试入口

```powershell
# 当前仓库若用 --target .deps 安装（未激活 venv），先设置搜索路径
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"

# 最小回归（快）
python -m pytest tests/test_cli.py tests/test_integration.py -q

# 全量回归（最终：80 passed, 0 warnings, 26 subtests）
python -m pytest tests -q

# 综合交付校验（会再跑一次全量测试与冻结重跑）
python tools/verify_e_delivery.py
```

> 若单独运行 `python -m pytest tests -q` 报 `No module named pytest`，说明依赖安装在 `.deps/` 但没有加入
> Python 搜索路径：执行上面的 `$env:PYTHONPATH = "$PWD\src;$PWD\.deps"`，或改用已激活的 `.venv`。
> 这不是测试失败。
