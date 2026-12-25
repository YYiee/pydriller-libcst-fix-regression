# E 部分复现说明与证据

> 负责：成员 E（复现保障）　｜　验证日期：2026-12-25　｜　相关工具：`run.py`、
> `tools/verify_e_delivery.py`、`requirements-lock.txt`

本文记录“哪些结果可以怎样复现、已经实际验证到什么程度、哪些环境差异仍存在”。
所有数字均来自脚本输出或 `reports/` 冻结产物，不手工抄统计结论。

> **D 后续修复记录（2026-12-25）**：E 在 §5 定位的 D 的 PNG 校验过严问题，已由 D 按建议 (a) 修复：
> `tools/verify_d_delivery.py` 现在按解码后的尺寸与 RGBA 像素比较图，manifest 的图输出记录
> `width`/`height`/`pixel_sha256`，并新增 `libraries.pillow` 与 `figure_rendering`（DPI、字体族、
> 字体文件 SHA-256）；`requirements.txt` 增加 `Pillow>=9.2`。本文 §4.2、§5、§8 中关于
> “D 的 verify 失败 / manifest 未记录 Pillow 与字体”的详细文字是修复前 E 的定位记录，
> 最新口径见 `docs/run_guide_analysis.md` §6 与 `reports/analysis_manifest.json`。

## 1. 复现的四个层次

| 层次 | 含义 | 本项目状态 |
|---|---|---|
| L1 产物完整性 | 已提交的输入/输出与 `MANIFEST`/`analysis_manifest` 哈希一致 | 已验证（§3） |
| L2 功能复跑 | 同环境重跑得到相同的表与摘要字节 | 已验证（`run.py analyze`、`run.py classify`；§4） |
| L3 编码级复跑 | 连 PNG 压缩字节都完全相同 | 不能跨 Pillow/zlib 保证；E 已验证解码像素完全一致（§5） |
| L4 从原始仓库重跑 | 从三个上游 git 仓库重得 A→D 最终结果 | **已完成**：E 从三个冻结 HEAD 的本地完整仓库在隔离副本重跑 `run.py pipeline`，得到相同的计数、15 张表、summary 与图像内容（§7） |

## 2. 环境

### 2.1 E 实际验证环境（Windows 11）

| 组件 | 版本 |
|---|---|
| Python | 3.11.4 |
| Git | 2.55.0.windows.2 |
| pydriller | 2.12 |
| pandas | 3.1.2 |
| numpy | 2.4.6 |
| scipy | 1.17.1 |
| statsmodels | 0.15.0 |
| matplotlib | 3.11.2 |
| Pillow | 13.0.0 |
| libcst | 1.5.1 |
| olefile | 0.47 |
| pytest | 9.2.0 |

完整清单见 `requirements-lock.txt`。安装：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
# 或与团队现有习惯一致：
python -m pip install --target .deps -r requirements-lock.txt
```

### 2.2 D 生成 `analysis_manifest.json` 时的环境

`reports/analysis_manifest.json` 的 `libraries` 字段记录：Python 3.9.1、numpy 2.0.2、pandas 2.3.3、
scipy 1.13.1、statsmodels 0.14.6、matplotlib 3.9.4、Pillow 11.3.0；`figure_rendering` 另记录 DPI、
字体族 Microsoft YaHei、`msyh.ttc` 的 SHA-256。D 的检查脚本用这些版本在 D 的机器上生成并校验
15 表 + 6 图 + summary。E 定位时 D 尚未记录 Pillow 与字体版本，这是 PNG 字节不能跨环境逐字节复现的直接原因；
D 的后续修复已补记这些元信息，并把 `verify_d_delivery.py` 的图校验改为像素级。

### 2.3 C 的冻结输出与 Python 小版本

C 的 `docs/run_guide_test_analysis.md` 记录其验证环境为 **Python 3.12 + libcst 1.5.1**；
C 的 `assertion code` 规范化用标准库 `tokenize.generate_tokens` 后把 token 用空格连接。
Python 3.12 起对 f-string 采用 PEP 701 分词（f-string 被拆成 FSTRING_START / 中间文本 / `{` / 表达式 / `}` 等 token），
而 Python 3.11 把整个 f-string 当作一个 STRING token。因此同一段
`f"base.{i}"` 在 3.11 规范化为 `f"base.{i}"`，在 3.12/3.13 规范化为 `f" base. { i } "`。
E 的 Python 3.11.4 全量重跑与 C 冻结结果只在 **5 行** 的 `added_assertion_details` 的 `code` 文本上不同，
所有计数、标志（含 `has_new_assertion`、`has_regression_test`）和 D 的统计结果一致（详见 §7.3）。
**结论：若要逐字节复现 C 的冻结 `fix_test_analysis.csv`，需用 Python 3.12（与 C 的验证环境一致）；
Python 3.11 可复现所有统计结论，但 C 证据 JSON 中的 f-string 规范化文本不同。** 该问题已记入
`docs/handoff_E_to_all.md` 的 C 待办（E-BUG-06）。

### 2.4 依赖策略

- `requirements.txt`：保留团队原有下界范围，新增 E 的测试运行器 `pytest>=7`；
- `requirements-lock.txt`：E 本次实际安装并验证的精确版本，便于“和我一样的环境”复跑；
- 两套均面向 Python 3.11；`libcst==1.5.1` 仍按 C 的要求锁定；`pydriller` 在 3.13 上安装有已知问题
  （见 `docs/run_guide_collection.md`）；
- 无需联网运行 `run.py analyze`：它只读仓库内冻结文件。

## 3. L1：已提交产物的哈希完整性

`tools/verify_e_delivery.py` 的前两步实际输出（2026-12-25）：

```text
[1/6] 检查主流程输入与数据衔接（run.py doctor）
      checks=11 failures=0 warnings=1
[2/6] 检查已提交 D 产物与 analysis_manifest 的 SHA-256
      outputs=22（表 15 + 图 6 + summary 1）哈希一致
```

- `reports/analysis_manifest.json` 的 6 个输入、22 个输出 SHA-256 与当前已提交文件的字节一致；
- 关键文件 SHA-256（本仓库当前工作区）：

| 文件 | SHA-256 |
|---|---|
| `data/raw/commits.csv` | `4c80562837afe8fd5f10541c560436f67c44abfa0d8851004bd916958c16a6bf` |
| `data/raw/file_changes.csv` | `fcb8b1cd356e20ecbe50765df903db110dc7804f330fabb2b03afbf27cd8927d` |
| `data/processed/commits_classified.csv` | `d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7` |
| `data/processed/fix_test_analysis.csv` | `8bb6d0de3c3c667ce586290939c4fc763737d3f8e8642c44ee5252b682b4918d` |
| `reports/summary.md` | `2c2c8fd4ec14506d24b5e4b6619c343693bc64f828bab7296910b41771545a0f` |
| `reports/analysis_manifest.json` | `cb112f9d4e3afab9b6427e80b970e922b772e757b2ae1f0ac4c04b6507770aea` |

> 这些哈希基于当前工作区字节（由 ZIP 归档解出，LF 与 C 的 CRLF 等与仓库 blob 相同）。
> 若 `git clone` 后文件被 Git 改变了行尾，`.gitattributes` 已对 `data/raw/*`（`-text`）、B/D 的 LF 表、
> `reports/summary.md` 与 manifest 做保护；`fix_test_analysis.csv` 的 CRLF 是仓库 blob 的原始形态，未加转换。

## 4. L2：同环境重跑结果

### 4.1 B 分类：逐字节一致

```text
[3/6] 用 run.py classify 重跑 B，核对与冻结 classified 表逐字节一致
      classified sha256=d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7
```

- 输入：`data/raw/commits.csv`；输出到临时目录；与冻结 `data/processed/commits_classified.csv` 字节相同；
- 汇总表 `reports/tables/classification_summary.csv` 也与冻结文件字节一致；
- **修复的坑**：Python 的 `csv.writer` 在 Windows 上默认写 CRLF，而仓库冻结的
  `commits_classified.csv` 是 LF。E 在 `run.py classify` 输出后规范化为 LF，才得到上面的
  `d6fc...`；直接调用 `python -m fixreg.commit_classifier` 在 Windows 上仍可能得到 CRLF 版本
  （**内容相同但字节哈希不同**）。因此复现哈希请使用 `python run.py classify`；
- `collect` 同理：`run.py collect` 会规范化 LF 并重新计算 `MANIFEST.json` 的哈希/字节数。

### 4.2 D 的 15 张表 + summary：逐字节一致

```text
[4/6] 用 run.py analyze 在临时目录重跑 D，核对 15 表与 summary 逐字节一致
      tables=15 summary=byte-identical
```

- 重跑命令：`python run.py analyze --out-dir <临时目录> --skip-figures`；
- 输出 15 张 `d_*.csv` 与 `reports/summary.md` 与已提交版本逐字节一致；
- E 的 `run.py analyze` 还保证临时 manifest 的 `inputs`（路径与 SHA-256）与已提交
  `reports/analysis_manifest.json` 完全一致：输入路径是相对仓库根的 POSIX 路径
  （`data/raw/commits.csv` 等），而不是绝对路径。D 的 `run_analysis` 会原样记录传入的路径字符串，
  E 在 `cmd_analyze` 中先转成相对路径并临时切到 root 再调用，修复了 `--root` 下传入绝对路径
  会让 manifest 不可移植的问题（E-BUG-07，测试 `tests/test_integration.py` 与
  `tools/verify_e_delivery.py` 均已断言）；
- 在 D 记录的库版本（numpy 2.0.2 / pandas 2.3.3 / scipy 1.13.1 / statsmodels 0.14.6 / matplotlib 3.9.4，
  Python 3.11.4）下，`verify_d_delivery.py` 的**表、summary 也逐字节一致**；唯一失败项是 6 张 PNG 的哈希（§5）；
- 统计口径的冻结值（`reports/summary.md`）：候选 1,963，严格证据 818，比例 41.67%
  （Wilson 95% CI 39.51%–43.87%）；重跑输出行 `regression=818/1963`。

### 4.3 测试

```text
79 passed, 1 warning, 26 subtests passed
```

- E 新增 14 项（`tests/test_cli.py` 11 + `tests/test_integration.py` 3），B/C/D 原有 65 项全部通过；
- 唯一 warning 是 C 的 dataclass `TestFileModification` 被 pytest 误当测试类，不影响通过（见 `docs/test_plan.md` §6 E-BUG-05）；
- 固定数据：mini git 仓库的提交内容/日期固定；冻结快照固定；无随机数；两次运行结果一致；
- 测试本身在 E 修改 manifest 路径修复后重新运行通过。

## 5. L3：图为什么哈希不同、但内容一致

E 用两套环境分别重画 6 张图：

1. 当前 `requirements-lock.txt` 环境（matplotlib 3.11.2 / Pillow 13.0.0）；
2. 安装 D 记录的库版本（numpy 2.0.2 / pandas 2.3.3 / scipy 1.13.1 / statsmodels 0.14.6 / matplotlib 3.9.4，
   Pillow 13.0.0，Python 3.11.4）。

用 Pillow 把已提交图与重画图都解码为 RGBA 后比较：

| 图层 | 尺寸（已提交 = 重画） | 不同像素数 | 最大像素差 |
|---|---|---|---|
| d01_overall_rates.png | 2400×1089 | 0 | 0 |
| d02_annual_trends.png | 2860×2032 | 0 | 0 |
| d03_project_differences.png | 2768×1204 | 0 | 0 |
| d04_size_gradient.png | 2423×1204 | 0 | 0 |
| d05_assertion_types.png | 2469×1206 | 0 | 0 |
| d06_sensitivity.png | 2814×1429 | 0 | 0 |

- 像素完全相同、尺寸相同、PNG 文本块（Software=fixed）与 pHYs 相同；
- 但文件字节数略不同（例：d01 已提交 144,824 字节 vs 重画 144,730 字节），`IDAT` 压缩流不同：
  PNG 的 zlib 压缩字节取决于 Pillow/zlib 的构建版本与实现（甚至压缩级别/CPU 特性），D 的 manifest 没有记录
  Pillow 版本，因此 `verify_d_delivery.py` 的 SHA-256 比较会在图上报错；
- E 的 `tools/verify_e_delivery.py` 按“解码后 RGBA 像素一致”检查图，打印 `figures=6 pixel-identical`，
  更适合跨机器复现；`verify_d_delivery.py` 是 D 的交付脚本，E 没有越权修改，已把问题提交到
  `docs/handoff_E_to_all.md`，建议 D 二选一：
  (a) 校验脚本改成像素级比较；(b) 把 Pillow/字体版本加入 manifest 并锁定到 requirements；
- **结论**：图表的统计内容、形状、标注、数据与已提交版本一致；可以认为图已复现；
  但如果评分要求“PNG 文件字节哈希一致”，需要相同 Pillow/zlib/字体的机器，当前仓库未锁定这些传递依赖。

## 6. 换行、时间戳与其它非确定性的处理

| 来源 | 是否确定 | 处理 |
|---|---|---|
| A 的采集输出 | CSV 内容确定，但 `projects_meta.csv` 的 `snapshot_utc`、`MANIFEST.json` 的 `generated_at_utc` 随运行时间变化 | 冻结快照已提交；E 的全量重跑实测 `commits*.csv` 与 `file_changes*.csv` 8 个文件逐字节一致，`projects_meta.csv` 只有 `snapshot_utc` 列不同 |
| A 采集的 CSV 行尾 | Windows pandas 默认 CRLF | E 的 `run.py collect` 规范化为 LF 后重算并回写 MANIFEST；全量重跑得到与冻结相同的字节 |
| B 分类输出 | 规则确定；Windows csv 默认 CRLF | E 的 `run.py classify` 规范化为 LF；全量重跑也与冻结哈希一致 |
| C 的输出 | 依赖 libcst==1.5.1 且依赖 Python `tokenize` 的小版本；冻结文件为 CRLF，由 C 在 Python 3.12 下生成 | 保留原始字节，不全局转换；Python 3.11 重跑仅 5 行 `added_assertion_details` 的 f-string `code` 文本不同（§2.3、§7.3）；精确逐字节复现需 Python 3.12 |
| D 的表/summary | 同版本 pandas/numpy/scipy/statsmodels 下逐字节一致；E 在新版下也一致；全量重跑也一致 | 见 §4.2、§7.2 |
| D 的 PNG | 仅像素确定，压缩字节不定 | 见 §5；E 校验按像素 |
| 排序/哈希种子 | Python 字典保持插入顺序；D 的表有固定排序；E 未发现集合遍历导致输出顺序变化 | 测试中重复运行字节一致 |
| 字体 | 图中的中文依赖系统字体 | README/`docs/run_guide_analysis.md` 已说明；干净 Linux 需装 CJK 字体；像素一致是在本机 Windows 字体下验证的 |
| manifest 输入路径 | D 的 `run_analysis` 原样记录传入路径 | E 的 `run.py analyze` 统一传相对 root 的 POSIX 路径并临时切 root；manifest inputs 与冻结版本一致 |

## 7. L4：从三个原始仓库重跑（E 已实际执行）

### 7.1 操作

```powershell
# 1) 克隆三个上游仓库（E 本机通过代理 + OpenSSL 后端执行；代理仅用于下载，不写入流程）
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/pytest-dev/pytest.git repos/pytest
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/psf/requests.git repos/requests
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/python-attrs/attrs.git repos/attrs

# 2) 检出冻结 HEAD（与 data/raw/projects_meta.csv 一致）
python tools/checkout_snapshot.py
#   OK pytest @ 8b0f186316f578f82ccc844a5202e94817b1a5ae
#   OK requests @ 76dfda3dbbe33933fa68700320ad889a3b97aa6a
#   OK attrs @ 89350d09c3756e115917cf5c472cdb1313a239fd

# 3) 为不覆盖冻结产物，把仓库工作树复制到隔离目录 _repro_e（不含 repos/.deps），再执行完整流水线
python run.py --root <隔离目录> --log-file logs/pipeline.log pipeline --repos-root <原工作树>/repos
```

克隆后的本地仓库体积：pytest 51.8 MB、requests 17.7 MB、attrs 8.6 MB（含 `.git` 历史）。
三个上游的当前 HEAD 已比冻结时刻前进（pytest/attrs），因此**必须先 checkout 冻结 hash**；
E 已确认 `git rev-parse HEAD` 与 `projects_meta.csv` 的三个 `head_hash` 一一相等。

### 7.2 执行结果（`EXIT=0`，总耗时 640.6 秒）

| 阶段 | 耗时 | 命令输出摘要 |
|---|---:|---|
| collect | 41.59 s | `projects=3 commits=20114 file_changes=57374` |
| classify | 5.81 s | `rows=20114 is_fix=1=1963 (9.76%)` |
| test-analysis | 588.29 s | `rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0` |
| analyze | 4.26 s | `rows=1963 regression=818/1963 (41.67%) tables=15 figures=6` |

比对冻结工作树（Python 脚本逐文件字节/字段/像素比较）：

| 产物 | 结果 |
|---|---|
| `commits.csv`、`commits_{pytest,requests,attrs}.csv`、`file_changes.csv`、`file_changes_{...}.csv`（8 个） | **全部逐字节一致**（SHA-256 与冻结相同） |
| `projects_meta.csv` | 仅 `snapshot_utc` 三行时间戳不同（本次 2026-12-25T08:xxZ vs 冻结 2026-12-18T12:44Z）；`head_hash`、提交计数、改动行数等全部一致；属预期的运行时间戳差异 |
| `data/raw/MANIFEST.json` | E 的 CLI 在 LF 规范化后刷新哈希：其 `files` 中每个 SHA-256/字节数与重跑后的磁盘文件一致（自洽） |
| `commits_classified.csv`、`classification_summary.csv` | **逐字节一致**（SHA-256 `d6fc4617…`、`05d52de8…`） |
| `fix_test_analysis.csv` | 行数 1,963、所有计数与标志一致（1,114 有测试改动、818 严格、95 回退、0 不完整）；**字节哈希不同**：仅 5 行的 `added_assertion_details` 中 f-string 断言 `code` 规范化文本不同（Python 3.11 vs 3.12 `tokenize` 的 PEP 701 分词差异，见 §2.3），其余 1,958 行及所有数值特征一致；冻结 SHA `8bb6d0de…`，重跑 SHA `1f8d5749…` |
| D 的 15 张 `d_*.csv` 与 `summary.md` | **全部逐字节一致**（与冻结文件相同） |
| D 的 6 张 `d*.png` | **解码后 RGBA 像素完全一致**；PNG 压缩字节不同（Pillow/zlib，见 §5） |
| `reports/analysis_manifest.json` | 重跑自洽；libraries 记录本次环境（Python 3.11.4、pandas 3.1.2 等）；`inputs` 中仅 `fix_test_analysis.csv` 的 SHA 因上行的 f-string 文本差异而不同。该次全量运行早于 E-BUG-07 修复，其 manifest 记录了绝对路径；修复后对冻结快照单独重跑 `run.py analyze` 已确认 `inputs` 写为与冻结版本相同的相对 POSIX 路径（§4.2） |

> 结论：**统一入口 `run.py pipeline` 能从原始仓库的真实 git 历史重跑出与冻结快照相同的样本量、
> 全部核心统计量、15 张统计表与 summary 字节相同、6 张图内容相同。** 不能逐字节复现的两处是：
> (1) C 的 5 行断言证据文本依赖 Python 3.12 的 f-string 分词（需 Python 3.12 才能逐字节一致）；
> (2) D 的 PNG 压缩字节依赖 Pillow/zlib（像素一致）。这两点均已交给对应负责人/写进限制，不影响主统计结论。

### 7.3 C 的 5 行差异（E-BUG-06）

- 行索引 1、128、165、203、255（0-based CSV 数据行；项目均为 pytest），仅 `added_assertion_details` 字段不同；
- 例：冻结 `f"base.{i}"` 的规范化是 `f" base. { i } "`，Python 3.11 重跑是 `f"base.{i}"`；
  这是 Python 3.12 的 PEP 701 f-string token 拆分导致，E 用 Python 3.13 标准库 `tokenize` 验证也得到
  3.12 的拆分形式（3.13 输出 `f" base. { i } "`），Python 3.11 得到整串 token；
- 该字段是给人工复核的证据文本；`added_assertions`、`assertion_types_added`、
  `has_new_assertion`、`has_regression_test` 等计数/标志均相同，因此 D 的全部表/summary 不受影响；
- C 的 run guide 注明其验证环境为 Python 3.12；C 若希望跨小版本逐字节一致，可在规范化时对
  f-string 做版本无关处理（例如在 3.11 上把 f-string 整串 token 展开为一致形式），或明确要求
  复现 C 时用 Python 3.12；E 不修改 C 的口径/算法。

## 8. 已知失败/差异清单（复现前先看）

| 命令 | 结果 | 原因与处理 |
|---|---|---|
| `python -m pytest tests -q` | **79 passed, 1 warning** | 正常；warning 见 §4.3 |
| `python tools/verify_e_delivery.py` | **E DELIVERY OK** | E 的综合校验；图按像素比较；并校验 manifest inputs 与冻结一致 |
| `python tools/verify_c_delivery.py` | OK C delivery: rows=1963 ... | 本机实测通过 |
| `python tools/verify_b_delivery.py` | FileNotFoundError: `data/labels/pilot_blind.csv` | main 缺 B 的人工标注工作区（D 交接单 §5.2 已记录）；需 B 提供 `data/labels/` 后再跑；E 不伪造标签 |
| `python tools/verify_d_delivery.py` | D 修复后：D DELIVERY OK（D 本机复跑及重压模拟通过；E 的新版本环境待复跑） | E 的原始记录是 figures 6 张 SHA-256 不一致、像素完全一致（PNG 压缩编码器差异，§5）；D 已把图校验改为尺寸与 RGBA 像素比较并增加 manifest 像素/字体元信息 |
| Python 3.11 全量重跑 C | `fix_test_analysis.csv` 仅 5 行 f-string 证据文本不同 | Python 3.12+ 的 `tokenize` f-string 行为差异（§2.3、§7.3）；主统计不变；逐字节复现 C 请用 Python 3.12 |
| 完整三仓库 `run.py pipeline` | **成功**：EXIT=0，640.6s；A/B、D 表/summary 字节一致；图内容一致 | 上游 HEAD 会前进，先 checkout 冻结 hash；`repos/` 不入库，需本地克隆 |

`python run.py doctor` 在缺少 `repos/` 时给 `[WARN] repos`、缺少 `data/labels/` 时给 `[WARN] labels`，
仍返回 0；E 本机克隆并检出后 `repos` 检查为 OK，仅剩 `labels` WARN。

## 9. 一键复核

```powershell
python tools/verify_e_delivery.py
```

期望末行：

```text
E DELIVERY OK: classify byte-identical; tables=15 summary=byte-identical; figures=6 pixel-identical; tests passed
```
