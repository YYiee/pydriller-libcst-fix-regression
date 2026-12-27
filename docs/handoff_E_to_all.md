# E → 全组交接单：工具集成、测试与复现

> 交付人：成员 E　｜　版本：`e-cli-1.0.0`　｜　日期：2026-12-25
> 下游：A（统稿/发布）、B（标注与分类）、C（LibCST）、D（统计）
> 对应 Issue：`[E] 工具集成与复现`

## 1. 一句话状态

E 的统一命令行入口、E 自己的 14 项测试、综合交付校验脚本、README/复现文档与论文 3.5–3.6/第 6 章/结论初稿已完成。
在冻结快照上 `tools/verify_e_delivery.py` 输出 `E DELIVERY OK`，全量测试 `79 passed`。
E 还克隆了三个上游仓库的完整历史，并在隔离副本实际执行 `run.py pipeline`：EXIT=0、总耗时 640.6 秒，
A/B 与 D 的 15 表/summary 字节一致、6 张图像素一致。
还有 3 项需其他负责人处理（B 的 `data/labels/` 不在 main、D 的 PNG 哈希校验过严、C 的冻结输出使用
Python 3.12 的 f-string 分词）以及 A 的统稿旧稿清理。

> **D 后续修复（2026-12-25）**：§4.4 的“D 的 PNG 哈希校验过严”已由 D 按方案 (a) 处理：
> `verify_d_delivery.py` 按解码尺寸与 RGBA 像素比较图；manifest 的 figure 输出增加
> `width`/`height`/`pixel_sha256`，并记录 `libraries.pillow` 与 `figure_rendering`（DPI、字体族、
> 字体文件 SHA-256）。E 在本机或新版本环境复核后可确认关闭。

## 2. E 的交付物

### 2.1 代码与测试

| 文件 | 说明 |
|---|---|
| `run.py` | 统一入口；自动加 `src/` 与 `.deps/`，调用 `fixreg.cli.main()` |
| `src/fixreg/cli.py` | 子命令：`collect`、`classify`、`test-analysis`、`analyze`、`figures`、`pipeline`、`labeling`、`doctor`；统一路径、日志、退出码、异常；collect/classify 的 LF 规范化与 MANIFEST 刷新；analyze 的 manifest 相对路径规范化 |
| `tests/test_cli.py` | 11 项 CLI 单测（参数/路径/退出码/LF/doctor/子进程） |
| `tests/test_integration.py` | 3 项端到端：mini git 仓库 A→B→C；空候选；冻结快照 D 的 analyze/figures |
| `tools/verify_e_delivery.py` | E 的综合校验：doctor → manifest → classify 逐字节 → D 表/summary 逐字节 → 6 图 RGBA 像素 → 全量 pytest |
| `requirements.txt` | 仅新增 E 的测试运行器 `pytest>=7`；其余未改 |
| `requirements-lock.txt` | E 实际验证的精确版本（2026-12-25，Windows 11 + Python 3.11.4） |

### 2.2 文档

| 文件 | 说明 |
|---|---|
| `README.md` | E 维护；已从 A 的旧版重写为当前完整仓库说明：核心结果、安装、统一命令、目录、数据口径、测试、已知差异、文档导航 |
| `docs/run_guide_integration.md` | 统一 CLI、参数、退出码、日志、示例输出、从冻结/原始仓库复跑 |
| `docs/test_plan.md` | 测试策略、14 项 E 测试清单、边界矩阵、缺陷记录、有效性威胁 |
| `docs/reproducibility.md` | L1–L4 复现层级、环境/哈希证据、PNG 像素级证据、完整三仓库重跑记录（§7）、Python 小版本差异、已知失败清单 |
| `reports/e_handoff.md` | 本文件的报告版摘要（放 reports/ 与 B/C/D 交接记录对齐） |
| `reports/e_full_pipeline_repro.md` | E 在隔离副本从三个冻结 HEAD 仓库完整重跑 A→D 的实测记录与逐项比对 |

### 2.3 论文（E 主笔）

| 文件 | 内容 |
|---|---|
| `thesis/sections/04_工具设计与实现_C稿.md` 末尾新增 3.5、3.6 | 3.5 统一命令行与系统集成；3.6 系统测试、质控与复现保障 |
| `thesis/sections/07_效度威胁.md` | 第 6 章 效度威胁：构念/内部/外部/统计/可复现性/标注威胁与应对 |
| `thesis/sections/08_结论.md` | 结论：研究问题回答、贡献、限制、未来工作、可复现性结论 |
| `reports/e_cross_review_chapter5.md` | E 对 D 第 5 章的交叉审阅记录（完成“至少审阅一位成员章节”） |

> 论文统稿版 `thesis/大连理工大学本科毕业论文_...docx` 仍由 A 重建/合并；E 的 07/08 与 3.5–3.6 已可并入。
> A 还需要用 `reports/summary.md` 修正摘要、引言、统稿说明中的旧版数字（见 D 的 `reports/d_handoff.md` 与
> `docs/handoff_D_to_E.md` §5.1）。

## 3. 实际验证结果（可复跑）

```text
$ python -m pytest tests -q
79 passed, 1 warning, 26 subtests passed in 16.44s
# 其中 E 新增 14 项（test_cli.py 11 + test_integration.py 3）；原有 B/C/D 65 项通过。

$ python run.py doctor
[OK] ... 9 项；[WARN] labels（本机已克隆并检出三个冻结 HEAD，repos 检查为 OK；B 标注工作区不在 main）
doctor: checks=11 failures=0 warnings=1

$ python tools/verify_e_delivery.py
[1/6] ... doctor ...
[2/6] outputs=22（表 15 + 图 6 + summary 1）哈希一致
[3/6] classified sha256=d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7（与冻结逐字节一致）
[4/6] tables=15 summary=byte-identical
      manifest inputs 与冻结 analysis_manifest 一致（相对 POSIX 路径）
[5/6] figures=6 pixel-identical
[6/6] 79 passed, 1 warning, 26 subtests passed
E DELIVERY OK: classify byte-identical; tables=15 summary=byte-identical; figures=6 pixel-identical; tests passed
```

另有：

- `python tools/verify_c_delivery.py` → `OK C delivery: rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0`（实测通过）；
- `python run.py analyze --out-dir <临时> --skip-figures` → `regression=818/1963 (41.67%)`、`tables=15 figures=0`，15 表 + summary 与冻结逐字节一致；
- `python run.py classify` → 输出与冻结 `commits_classified.csv` 字节一致（SHA-256 `d6fc46…`）；
- mini git 仓库端到端：修复提交 `has_regression_test=1`、`added_assertions=1`、`analysis_complete=1`；空候选只写表头；MANIFEST 在 LF 规范化后重新哈希并与磁盘一致。
- **完整三仓库重跑**：`python run.py --root <隔离副本> pipeline --repos-root <本地冻结仓库>` → EXIT=0，总耗时 640.6 s；
  collect 41.59 s（20,114 提交 / 57,374 文件改动，8 个 raw CSV 与冻结逐字节一致）、classify 5.81 s
  （分类表逐字节一致）、test-analysis 588.29 s（1,963 行 / 1,114 有测试改动 / 818 严格 / 95 回退 / 0 不完整；
  仅 5 行 f-string `code` 证据因 Python 3.11 vs 3.12 的 `tokenize` 不同）、analyze 4.26 s
  （15 表 + summary 逐字节一致、6 图像素一致）。详见 `reports/e_full_pipeline_repro.md` 与 `docs/reproducibility.md` §7。

## 4. 需其他负责人处理 / 确认的事项

### 4.1 给 A（组长、统稿、发布）

- [ ] **旧数字清理**：`thesis/论文分工与统稿说明.md`、`00_摘要.md`、`00_Abstract.md`、`01_引言.md`、
      统稿版 docx、`docs/project_management.md` §8 仍含旧版 42.9%、50.0/19.8/60.6、Accuracy 85.2%、
      “7 主表 + 9 图”等。以 `reports/summary.md`、`reports/d_handoff.md`、`thesis/sections/06_实证结果与分析.md` 为准。
      （D 的 `docs/handoff_D_to_E.md` §5.1 已列清单。）
- [ ] **合并 E 的章节**：将 07/08 与 3.5–3.6 并入统稿 docx，更新 `thesis/sections/README.md` 的负责人表；
      在统稿说明 §3 交叉审阅表填入：E 审阅 D《第 5 章 实证结果与分析》，记录见 `reports/e_cross_review_chapter5.md`。
- [ ] **摘要公共讨论**：摘要数字需按当前 `reports/summary.md` 更新并由五人确认（公共任务）。
- [ ] **发布前检查**：`python -m pytest tests -q`（79 passed）、`python tools/verify_e_delivery.py`（E DELIVERY OK）、
      `python tools/verify_c_delivery.py`；`verify_d_delivery.py` 的图问题见 §4.4；`verify_b_delivery.py` 见 §4.2。
- [ ] README 已由 E 更新；A 发布时无需再同步旧 README 内容，但若统稿改了数字请以脚本产物为准。
- [ ] `.gitignore` 已忽略 `repos/`、`.deps/`、`.venv/`、日志；提交时不要加 `requirements-lock.txt` 之外的本地环境目录。

### 4.2 给 B（标注与验证）

- [ ] **提供 `data/labels/`**：main 分支没有 `data/labels/pilot_blind.csv`、`*_key.csv`、`manual_labels*.csv` 等，
      `python tools/verify_b_delivery.py` 在 `data/labels/pilot_blind.csv` 处报 FileNotFoundError。
      D 的交接单 §5.2 也记录了该缺口。请 B 提供正式冻结标注目录（或确认由 A 补入），以便完整复核
      五名成员等量标注、一致性与 test3 指标。
- [ ] **确认 E 的人工标注份额**：任务分配要求五人等量人工标注。E 需向 B 确认 E 已完成的标注是否已计入
      `data/labels/independent_clean`；若还没有，请 B 把分配给 E 的盲标样本与模板给 E 补齐后，再统一生成/确认指标。
- [ ] 确认 `data/processed/d_test3_reference.csv`：D 从 B 工作区抽取的最小 test3 参考表（含 T3-077 空值按 B 第 4 章结论填参考修复），
      请 B 确认或给正式版本；若替换，重跑 `python run.py analyze` 即可。
- [ ] B 的 `data/labels/*_key.csv` 在 `.gitignore` 中被忽略（防提前泄露），但最终验证材料需要可复核的冻结副本；
      请在交接/发布时与 A 协调是否将最终版 key/标注纳入提交或作为附件。

### 4.3 给 C（LibCST）

- [ ] `tests/test_test_analyzer.py` 中 pytest 收集到 `TestFileModification`（dataclass 名以 Test 开头且带 `__init__`）
      产生 1 条 `PytestCollectionWarning`。不影响 79 passed；可选修复：重命名为 `FileModificationAnalysis` 或给类加
      `__test__ = False`，或把该模块 import 改别名。由 C 决定，E 未改 C 源码。
- [ ] C 的 `fix_test_analysis.csv` 冻结文件为 CRLF，`run.py test-analysis` 保持 C 的写出字节不再转换；
      README/复现文档已注明按 CRLF 读取。若 C 后续改变输出行尾，请同步通知 E 更新校验与说明。
- [ ] 目前 `test-analysis` 的 `--scope all` 输出 20,114 行、默认 fix 输出 1,963 行；论文主口径为默认 fix。D 的
      `docs/handoff_C_to_D.md` 已说明“行数一致”检查应改用 `(project,hash)` 对齐，A 的旧清单 §8 需按此更新。
- [ ] **C 的冻结输出使用 Python 3.12 的 f-string 分词（E-BUG-06）**：E 用 Python 3.11.4 全量重跑 C，
      1,963 行与全部计数/标志一致，但 `fix_test_analysis.csv` 有 5 行（行索引 1、128、165、203、255）的
      `added_assertion_details[].code` 不同。例：冻结版把 `f"base.{i}"` 规范化为 `f" base. { i } "`
      （Python 3.12/3.13 的 PEP 701 token 拆分），3.11 得到 `f"base.{i}"`。文件字节数 998,743 vs 998,659；
      D 的 15 表与 summary 不受影响。请 C 确认冻结文件由 Python 3.12 生成，并在 `docs/run_guide_test_analysis.md`
      明确“逐字节复现 C 需 Python 3.12”；若希望跨 3.11/3.12 逐字节一致，可在 C 的规范化里做版本无关处理。
      这是“同输入/同 libcst 版本字节一致”说明之外的新增环境限制，E 不改 C 的算法/口径。

### 4.4 给 D（统计与图）

- [x] **PNG 哈希校验过严（D 已修）**：`python tools/verify_d_delivery.py` 在 E 的机器上仅因 6 张图的 SHA-256 不一致而失败；
      表/summary/已提交 manifest 的全部哈希均通过。E 用两套库版本重画，6 张图解码后的 RGBA 像素、尺寸、
      PNG 文本块均与冻结版本完全相同，仅 PNG `IDAT` 压缩字节不同（Pillow/zlib 编码器差异）。建议：
      (a) 将图的校验改为“成功解码 + 尺寸相同 + RGBA 像素逐点相同”；或 (b) 在 manifest 增加 Pillow/字体版本并把
      `Pillow==…` 写入锁定依赖。E 的 `tools/verify_e_delivery.py` 采用 (a)，目前输出 E DELIVERY OK。
- [x] D 的 `docs/run_guide_analysis.md` 记录 D 的环境为 Python 3.9.1、pandas 2.3.3 等；E 的 `requirements-lock.txt`
      是 Python 3.11.4 + 当前较新版本的验证环境。两者在表/summary 上结果一致；若 D 要保证他人复现图，请在
      `docs/run_guide_analysis.md`/manifest 中补 Pillow 版本与字体信息（D 已补：Pillow 11.3.0、Microsoft YaHei / msyh.ttc SHA-256、DPI；
      `verify_d_delivery.py` 也改用像素级校验）。
- [ ] D 的 `reports/summary.md`、15 张 `d_*.csv`、6 张图未改一字；E 仅读取/重跑校验，写入临时目录。
- [ ] E 发现并修复了集成层的 manifest 路径问题（E-BUG-07）：`run.py analyze` 曾把绝对输入路径传给 D，
      D 的 `run_analysis` 原样记录后会使 `analysis_manifest.json` 的 inputs 与冻结的相对路径不同；
      E 在 CLI 改为传相对 root 的 POSIX 路径并临时切 root。D 的 `run_analysis` 接口/行为无需改动；
      E 的测试与 `verify_e_delivery.py` 已断言 manifest inputs 与冻结一致。
- [ ] D 的 `handoff_D_to_E` 验收清单里“`python -m unittest tests.test_stats tests.test_plots -v` → 17 项”
      已由 E 在全量 pytest 中覆盖通过；`python -m fixreg.stats` 直接入口仍保留，不依赖 `run.py`。

### 4.5 给全组

- [ ] **E 的主笔章节交叉审阅**：请至少一位成员（建议 D 或 A）审阅 E 的 07、08 与 3.5–3.6，把意见填进
      `thesis/论文分工与统稿说明.md` §3；E 已审阅 D 的第 5 章并记录在 `reports/e_cross_review_chapter5.md`。
- [ ] **公共任务**：摘要讨论、全文校对、答辩材料检查按分工表五人共同参与；E 已写测试/复现/结论稿，需 A 汇总进 docx。
- [ ] **GitHub 提交**：E 的改动应以 `feat/integration-cli`（或 `feat/e-integration`）分支提交 PR，标题如
      `feat(E): 统一命令行入口、测试与复现保障`；PR 描述写清改动文件、验证命令与结果、影响下游的接口（`run.py` 新增，不修改 B/C/D 的接口与口径）。
      至少 1 名非作者评审后 Squash merge；提交信息建议：
      `feat(cli): 统一命令行入口与健康检查`、
      `test(integration): 新增 mini 仓库端到端与冻结复现测试`、
      `docs(repro): 补充运行指南、测试计划与复现证据`、
      `docs(thesis): 完成 E 主笔的效度威胁、结论与 3.5–3.6 节`。

## 5. E 的提交边界（核对清单）

- [x] 仅改/新增 E 负责的文件：`run.py`、`src/fixreg/cli.py`、`tests/test_cli.py`、`tests/test_integration.py`、
      `tools/verify_e_delivery.py`、`README.md`、`requirements.txt`（仅加 pytest）、`requirements-lock.txt`、
      `docs/run_guide_integration.md`、`docs/test_plan.md`、`docs/reproducibility.md`、`docs/handoff_E_to_all.md`、
      `reports/e_handoff.md`、`reports/e_full_pipeline_repro.md`、`reports/e_cross_review_chapter5.md`、`thesis/sections/07_效度威胁.md`、
      `thesis/sections/08_结论.md`、`thesis/sections/04_工具设计与实现_C稿.md` 末尾追加 3.5–3.6；
- [x] 未改 A 的 `data/raw/`、B 的 `commits_classified.csv`/标签、C 的 `fix_test_analysis.csv`/`test_analyzer.py`、
      D 的 `stats.py`/`plots.py`/`reports/summary.md`/`d_*.csv`/`d*.png`/`analysis_manifest.json`；
- [x] 未把 `.deps/`、`.venv/`、`repos/`、临时日志提交（`.gitignore` 已覆盖；本地 ZIP 解压目录中的 `.deps` 是本地 junction，不提交）；
- [x] 没有伪造标签或修改任何统计口径；发现的 B/D 问题已记录在 §4，按“交回对应负责人修正”处理。

## 6. 仍需集体决策的开放问题

1. **B 的标注目录与 E 的标注份额**：必须在最终提交前补齐，否则 B 的验证链不能在助教机器上复现，且“五人均等量标注”无法从仓库证明；
2. **D 的 PNG 校验**：D 已按像素级一致性修复（2026-12-25），待 E 用新版本环境复核；逐字节 PNG 仍需锁定 Pillow/zlib 与字体；
3. **论文正文旧数字**：摘要/引言/统稿说明/docx 与最新 D 结果不一致，需 A 在统稿时统一替换（D 已给旧数字清单）；
4. **完整三仓库重跑已完成**：E 克隆了三个上游仓库的完整历史（pytest 51.8 MB、requests 17.7 MB、attrs 8.6 MB），
   检出冻结 HEAD 并在隔离副本执行 `python run.py pipeline`：20,114 / 1,963 / 1,114 / 818 与 D 快照一致，
   15 表/summary 逐字节一致、6 图像素一致。`repos/` 仍按 `.gitignore` 不入库；助教若要从原始仓库重跑，
   需自行克隆并 `python tools/checkout_snapshot.py`（上游 HEAD 已前进，务必检出冻结 hash），
   并用 Python 3.12 运行 C 以复现其证据文本字节。
