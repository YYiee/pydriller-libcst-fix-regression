# E 完整三仓库重跑实测记录（L4 复现）

> 执行人：成员 E　｜　执行日期：2026-12-25　｜　最终复核：2026-12-27　｜　环境：Windows 11、Python 3.11.4、Git 2.55.0.windows.2
> 统一入口版本：`e-cli-1.0.0`　｜　完整说明见 `docs/reproducibility.md` §7

## 1. 目的

验证 E 的统一入口能从**三个上游仓库的真实 git 历史**（不是冻结 CSV）跑完
`collect → classify → test-analysis → analyze`，并把结果与仓库中的冻结产物逐项比对。
全程不覆盖冻结产物：把工作树复制到隔离副本 `_repro_e` 后运行，`repos/` 留在原工作树中并以
`--repos-root` 指向。

## 2. 仓库准备

```powershell
# 通过本机代理 + Git OpenSSL 后端克隆（代理只用于下载，不参与算法）
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl clone --single-branch --no-tags https://github.com/pytest-dev/pytest.git repos/pytest
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl clone --single-branch --no-tags https://github.com/psf/requests.git repos/requests
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl clone --single-branch --no-tags https://github.com/python-attrs/attrs.git repos/attrs

python tools/checkout_snapshot.py
# OK pytest @ 8b0f186316f578f82ccc844a5202e94817b1a5ae
# OK requests @ 76dfda3dbbe33933fa68700320ad889a3b97aa6a
# OK attrs @ 89350d09c3756e115917cf5c472cdb1313a239fd
# ALL REPOS AT FROZEN HEADS
```

| 仓库 | 本次克隆后体积（含 .git） | 冻结 HEAD | 克隆时上游最新 HEAD |
|---|---:|---|---|
| pytest | 51.8 MB | `8b0f186316f578f82ccc844a5202e94817b1a5ae` | `083dabb1e5bd283e70a1fa1ed46cb44aecb95e61`（已前进） |
| requests | 17.7 MB | `76dfda3dbbe33933fa68700320ad889a3b97aa6a` | 与冻结相同 |
| attrs | 8.6 MB | `89350d09c3756e115917cf5c472cdb1313a239fd` | `bc28ba9b990378ae74de9243aba5adcad562f9f7`（已前进） |

> pytest/attrs 的上游 HEAD 已比快照前进；若不复位到冻结 hash，采到的样本会多出新提交。
> `repos/` 被 `.gitignore` 忽略，不进入 GitHub 仓库；本次只在本机作为复现输入。

## 3. 运行

```powershell
# 隔离副本：复制冻结工作树，排除 repos/、.deps/；repos 通过 --repos-root 指向原克隆
python run.py --root C:\Users\24688\Desktop\开源软件\_repro_e `
  --log-file logs\pipeline.log pipeline `
  --repos-root C:\Users\24688\Desktop\开源软件\pydriller-libcst-fix-regression-main\repos
```

**退出码 0；总耗时 640.6 秒**（`[System.Diagnostics.Stopwatch]` 实测）。

| 阶段 | 耗时 | 输出摘要 |
|---|---:|---|
| collect | 41.59 s | `OK collect: projects=3 commits=20114 file_changes=57374` |
| classify | 5.81 s | `OK classify: classifier=b-rules-1.0.0 rows=20114 is_fix=1=1963 (9.76%)` |
| test-analysis | 588.29 s | `OK test-analysis: analyzer=c-libcst-1.0.0 scope=fix rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0` |
| analyze | 4.26 s | `OK analyze: analyzer=d-stats-1.0.0 rows=1963 regression=818/1963 (41.67%) tables=15 figures=6` |

pipeline 末行：`OK pipeline: stages=collect,classify,test-analysis,analyze`。

## 4. 与冻结产物比对（脚本逐字节 / 字段 / 像素）

| 产物 | 比对结果 |
|---|---|
| `data/raw/commits.csv`、`file_changes.csv` 及三个项目分表（共 8 个 CSV） | **逐字节一致**（SHA 与冻结相同，例：commits `4c805628…`，file_changes `fcb8b1cd…`） |
| `data/raw/projects_meta.csv` | 仅 3 行 `snapshot_utc` 为本次时间（2026-12-25T08:1xZ）与冻结（2026-12-18T12:44Z）不同；`head_hash`、总/合并/非合并提交数、mined_commits、py_change_rows 均一致 |
| `data/raw/MANIFEST.json` | `collect` 规范化 LF 后重新计算并回写；其 `files` 中所有文件的 SHA-256/字节数与重跑磁盘文件一致（自洽）；时间戳必然与冻结 manifest 不同 |
| `data/processed/commits_classified.csv`、`reports/tables/classification_summary.csv` | **逐字节一致**（`d6fc4617…`、`05d52de8…`） |
| `data/processed/fix_test_analysis.csv` | 1,963 行、1,114 有测试改动、818 严格证据、95 回退、0 不完整；**仅 5 行的 `added_assertion_details[].code` 不同**（见 §5），因此文件 SHA 不同：冻结 `8bb6d0de…`（998,743 字节）vs 重跑 `1f8d5749…`（998,659 字节） |
| `reports/tables/d_*.csv` 15 张 | **逐字节一致** |
| `reports/summary.md` | **逐字节一致**（`2c2c8fd4…`） |
| `reports/figures/d*.png` 6 张 | **该次运行用的开发期新版 matplotlib 环境与冻结图像素不同**（见 §7 修正）；PNG 压缩字节也不同。改用 `requirements-lock.txt` 固定版本后，D/E 的校验已确认 6 图 RGBA 像素逐点一致（`D DELIVERY OK` / `E DELIVERY OK`） |
| `reports/analysis_manifest.json` | 重跑自洽；libraries 为本次环境（Python 3.11.4、pandas 3.1.2、numpy 2.4.6、scipy 1.17.1、statsmodels 0.15.0、matplotlib 3.11.2）；inputs 中仅 C 表的 SHA 因 §5 文本差异不同；15 表/summary 的 SHA 与冻结一致。注：本次全量运行发生在 E-BUG-07 修复之前，该 manifest 的 inputs 记录了绝对路径；修复后对冻结快照单独重跑 `run.py analyze --out-dir <tmp>` 已验证 inputs 为与冻结 manifest 相同的相对 POSIX 路径且哈希逐项一致（见 `docs/reproducibility.md` §4.2） |

## 5. C 的 5 行差异（E-BUG-06，C 的 PR #7 已写明 Python 3.12.4 要求）

| 行索引（0-based 数据行） | 项目 | 不同字段 | 差异示例 |
|---:|---|---|---|
| 1 | pytest | `added_assertion_details` | 冻结 `f" base. { i } "` 风格 vs 3.11 `f"base.{i}"` |
| 128 | pytest | 同上 | `numdir . basename == f" base. { i } "` vs `... f"base.{i}"` |
| 165 | pytest | 同上 | `pytest . fail ( f" tempfile.mkdtemp() failed ...:  { short_path } " )` vs 3.11 紧凑形式 |
| 203 | pytest | 同上 | `f" _src.tests.mymod_ { request . node . name } "` vs `f"_src.tests.mymod_{request.node.name}"` |
| 255 | pytest | 同上 | `pytest . raises ( ..., match = f" { expected }  not available ... " )` vs 3.11 紧凑形式 |

- 原因：C 的 `normalize_code` 用标准库 `tokenize.generate_tokens` 后以空格连接 token。Python 3.12 起按 PEP 701
  把 f-string 拆成多个 token，3.11 的 f-string 是单个 STRING token。E 用系统自带 Python 3.13 的
  `tokenize` 做对照：3.13 也输出 `f" base. { i } "`，证明差异来自 Python 小版本而非 libcst 或 E 的代码。
- 影响范围：仅 `added_assertion_details` 的 `code` 文本。`added_assertions`、`assertion_types_added`、
  `has_new_assertion`、`has_new_test_function`、`has_regression_test` 等计数/标志全部一致；
  D 的 15 表与 summary 逐字节一致，主结论未受影响。
- 复现要求：**要逐字节复现 C 的冻结 `fix_test_analysis.csv`，请使用 Python 3.12.4**（C 的
  `docs/run_guide_test_analysis.md` 已写明）；Python 3.11 可复现全部计数、标志与 D 的统计结果。
  E 未改 C 的源码/口径；该问题已写入 `docs/test_plan.md` §6（E-BUG-06）与 `docs/reproducibility.md` §2.3。

## 6. 结论

- **可复现**：A 的提交/文件改动（8 CSV 逐字节）、B 的分类（逐字节）、D 的 15 张统计表与 summary（逐字节）；
  从真实 git 历史重跑得到与冻结快照相同的 20,114 / 1,963 / 1,114 / 818 / 41.67%。6 张图的 RGBA 像素在
  `requirements-lock.txt` 的 matplotlib 3.9.4 / Pillow 11.3.0 环境中由 D/E 的校验确认逐点一致；
- **环境相关**：C 的证据 JSON 中 5 行 f-string 文本依赖 Python 3.12.4；图的内容像素依赖 matplotlib 版本；
  PNG 压缩字节依赖 Pillow/zlib。上述差异已定位并写入文档，不影响主统计结论。
- **未入库**：`repos/`（约 78 MB+）与隔离副本不进入 GitHub；复跑者需按 README §3.1 克隆并检出冻结 HEAD。

## 7. 2026-12-27 最终复核修正（E-BUG-08）

本文件 2026-12-25 版曾根据 `tools/verify_e_delivery.py` 当时的输出写“6 张图像素完全一致”。该结论**有误**：

- 原 `verify_e_delivery.py::compare_pixels` 用 `ImageChops.difference(a,b).getbbox()`；Pillow 对 RGBA 图的
  `getbbox()` 默认只检查 alpha（`alpha_only=True`），两图 alpha 均为 255 时 RGB 不同也返回 `None`；
- 用 RGBA 原始字节哈希复核（与 D 的 `pixel_sha256` 同口径）后发现：该次全量重跑用的开发期环境
  （matplotlib 3.11.2 / numpy 2.4.6 / pandas 3.1.2 / Pillow 13.0.0）重画的 6 张图与冻结图**像素不同**
  （d01 159,554、d02 626,930、d03 163,329、d04 206,298、d05 112,500、d06 198,593 个像素不同，最大差 255）；
- 15 张表与 summary 的逐字节一致结论不受影响。E 已修复 `compare_pixels`（改为 RGBA 字节 SHA-256），
  新增回归测试 E-PIX-01；并把 `requirements-lock.txt` 更新为 D 记录版本的锁定环境（matplotlib 3.9.4、
  Pillow 11.3.0、numpy 2.0.2、pandas 2.3.3、pyparsing 3.1.4 等）。在最终锁定环境中
  `python tools/verify_d_delivery.py` → `D DELIVERY OK`，`python tools/verify_e_delivery.py` → `E DELIVERY OK`。

因此准确的表述是：**该次全量重跑证明了核心统计与表/summary 的复现；图内容的复现要在
`requirements-lock.txt` 的环境下验证，并已通过。**
