# E 部分复现说明与证据（最终版）

> 负责：成员 E（复现保障）　｜　最终验证日期：2026-12-27　｜　对应 main：`5c02829`
> 相关工具：`run.py`、`tools/verify_e_delivery.py`、`requirements-lock.txt`
> 合并状态：PR #4（E）、#5（B）、#6（D）、#7（C）均已合并

本文记录“哪些结果能怎样复现、实际验证到什么程度、还有哪些环境差异”。
所有数字均来自脚本输出或 `reports/` 冻结产物，不手工抄统计结论。

## 1. 复现的四个层次

| 层次 | 含义 | 最终状态（2026-12-27） |
|---|---|---|
| L1 产物完整性 | 已提交输入/输出与 `MANIFEST`、`analysis_manifest` 哈希一致 | 已验证（§3） |
| L2 功能复跑 | 锁定环境重跑得到相同的表与摘要字节 | 已验证：`run.py classify`、`run.py analyze`（§4） |
| L3 图内容复跑 | 图解码后的尺寸与 RGBA 像素一致 | **在 `requirements-lock.txt` 环境验证通过**（D 的像素级校验与 E 的校验均通过，§5） |
| L4 从原始仓库重跑 | 从三个上游 git 仓库重得 A→D 结果 | 已完成：640.6 s；核心统计一致，见 §7（图内容需用锁定环境复核） |

## 2. 环境

### 2.1 E 最终验证环境（Windows 11 + Python 3.11.4）

| 组件 | 版本 |
|---|---|
| Python | 3.11.4 |
| Git | 2.55.0.windows.2 |
| pydriller | 2.12 |
| pandas | 2.3.3 |
| numpy | 2.0.2 |
| scipy | 1.13.1 |
| statsmodels | 0.14.6 |
| matplotlib | 3.9.4 |
| Pillow | 11.3.0 |
| pyparsing | 3.1.4 |
| libcst | 1.5.1 |
| olefile | 0.47 |
| pytest | 9.2.0 |

完整清单见 `requirements-lock.txt`。安装（二选一）：

```powershell
# 本地 .deps/（run.py 会自动加入 sys.path）
python -m pip install --target .deps -r requirements-lock.txt
# 或虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

> 若只用 `requirements.txt` 的范围依赖装到最新版（例如 matplotlib 3.11.2、numpy 2.4.6），15 张表与 summary
> 仍逐字节一致，但 6 张图重画的**内容像素会不同**（§5，E-BUG-08）。做图内容复现请使用
> `requirements-lock.txt` 的精确版本。

### 2.2 D 生成 `analysis_manifest.json` 时的环境

`reports/analysis_manifest.json` 的 `libraries` 记录：Python 3.9.1、numpy 2.0.2、pandas 2.3.3、
scipy 1.13.1、statsmodels 0.14.6、matplotlib 3.9.4、Pillow 11.3.0。`figure_rendering` 另记录
DPI=230、字体族 Microsoft YaHei（`msyh.ttc` 的 SHA-256）与后端 Agg。D 的 PR #6 之后，figure 输出还包含
`width`/`height`/`pixel_sha256`（Pillow 解码为 RGBA 后的字节哈希）。

E 的最终环境（§2.1）沿用 D 的库版本组合，只是 Python 用 3.11.4（D 生成时为 3.9.1）。在该环境中，
`verify_d_delivery.py` 与 `verify_e_delivery.py` 均确认 6 张图 RGBA 像素逐点一致。

### 2.3 C 的冻结输出与 Python 小版本

C 的冻结 `fix_test_analysis.csv` 由 **Python 3.12.4 + libcst 1.5.1** 生成
（`docs/run_guide_test_analysis.md`、`reports/c_handoff.md` 已写明）。C 的断言规范化用标准库
`tokenize.generate_tokens` 后把 token 用空格连接：

- Python 3.12 起按 PEP 701 把 f-string 拆成多个 token；Python 3.11 把整个 f-string 当作一个 STRING token；
- 同一段 `f"base.{i}"`：3.12/3.13 规范化为 `f" base. { i } "`，3.11 为 `f"base.{i}"`；
- E 用 Python 3.11.4 从原始仓库全量重跑 C，只有 **5 行** `added_assertion_details[].code` 文本不同
  （行索引 1、128、165、203、255，均为 pytest）；1,963 行与 1,114/818/95/0 全部计数、标志不变，
  D 的 15 张表与 summary 仍逐字节一致；
- **要逐字节复现 C 的冻结文件，必须用 Python 3.12（C 验证环境为 3.12.4）**；Python 3.11 可复现全部
  统计结论。E 不修改 C 的算法/口径。

### 2.4 依赖策略

- `requirements.txt`：团队运行依赖的范围（E 加了 `pytest>=7`；D 加了 `Pillow>=9.2` 等）；
- `requirements-lock.txt`：**最终复现用精确版本**（2026-12-27 在合并后的 main 上验证），含 D 记录的
  `matplotlib 3.9.4 / Pillow 11.3.0` 组合，并固定 `pyparsing==3.1.4` 避免 matplotlib 3.9.4 的弃用告警；
- 两套文件都面向 Python 3.11；`libcst==1.5.1` 仍按 C 的要求锁定；
- 无需联网运行 `run.py analyze`：只读仓库内冻结文件。

## 3. L1：已提交产物的哈希完整性

`tools/verify_e_delivery.py` 最终运行前两步实际输出（2026-12-27，锁定环境）：

```text
[1/6] 检查主流程输入与数据衔接（run.py doctor）
      checks=11 failures=0 warnings=0
[2/6] 检查已提交 D 产物与 analysis_manifest 的 SHA-256
      outputs=22（表 15 + 图 6 + summary 1）哈希一致
```

- `reports/analysis_manifest.json` 的 6 个输入、22 个输出 SHA-256 与已提交文件字节一致；
- 关键文件 SHA-256（合并后的 main）：

| 文件 | SHA-256 |
|---|---|
| `data/raw/commits.csv` | `4c80562837afe8fd5f10541c560436f67c44abfa0d8851004bd916958c16a6bf` |
| `data/raw/file_changes.csv` | `fcb8b1cd356e20ecbe50765df903db110dc7804f330fabb2b03afbf27cd8927d` |
| `data/processed/commits_classified.csv` | `d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7` |
| `data/processed/fix_test_analysis.csv` | `8bb6d0de3c3c667ce586290939c4fc763737d3f8e8642c44ee5252b682b4918d` |
| `reports/summary.md` | `2c2c8fd4ec14506d24b5e4b6619c343693bc64f828bab7296910b41771545a0f` |
| `reports/analysis_manifest.json` | `bf20fb9088508ad6119117200c45824c3d485655654e476464db4615cb469fa1` |

> `.gitattributes` 保护了 `data/raw/*`、B/D 的 LF 表、`reports/summary.md` 与 manifest；C 的
> `fix_test_analysis.csv` 冻结 blob 是 CRLF，保持原样。

## 4. L2：同环境功能复跑

### 4.1 B 分类：逐字节一致

```text
[3/6] 用 run.py classify 重跑 B，核对与冻结 classified 表逐字节一致
      classified sha256=d6fc461761635d858626ed4c3a0c9a19b6e71a985c26c84758779e00c3d014d7
```

- 输出与冻结 `data/processed/commits_classified.csv` 字节相同，`classification_summary.csv` 也一致；
- **Windows 行尾坑**：`csv.writer` 默认 CRLF，而冻结文件是 LF。E 的 `run.py classify` 输出后统一 LF，
  才有上面的 `d6fc…` 哈希；直接调用 `python -m fixreg.commit_classifier` 在 Windows 上可能得到 CRLF 版本
  （内容相同但字节哈希不同）；
- `run.py collect` 同样规范化 LF 并重算、回写 `MANIFEST.json` 的哈希/字节数（全量重跑 8 个 raw CSV
  与冻结版逐字节一致）。

### 4.2 D 的 15 张表 + summary：逐字节一致

```text
[4/6] 用 run.py analyze 在临时目录重跑 D，核对 15 表与 summary 逐字节一致
      tables=15 summary=byte-identical
```

- 重跑命令：`python run.py analyze --out-dir <临时目录> --skip-figures`；
- 15 张 `d_*.csv` 与 `reports/summary.md` 与已提交版本逐字节一致（在 E 开发期较新环境与最终锁定环境均一致）；
- E 的 `run.py analyze` 把 manifest `inputs` 写成相对 root 的 POSIX 路径并临时切 root 调用 D；临时 manifest
  的 inputs 与已提交 `analysis_manifest.json` **逐项相同**（E-BUG-07 修复，测试与 `verify_e_delivery.py` 断言）；
- D 的冻结统计：候选 1,963、严格证据 818、比例 41.67%（Wilson 95% CI 39.51%–43.87%）；
  重跑输出行 `regression=818/1963`。

### 4.3 测试

```text
80 passed, 26 subtests passed        # 锁定环境，0 warnings
```

- E 新增 **15 项**（`tests/test_cli.py` 11 + `tests/test_integration.py` 4），B/C/D 原有 65 项；
- C 的 PR #7 给 `TestFunction`/`TestFileModification` 加 `__test__ = False` 后，pytest 收集警告消失；
- 新增 E-PIX-01 回归测试：alpha 同为 255、仅 RGB 不同的 RGBA 图，`compare_pixels` 必须判为不同；
- 测试数据固定：mini git 仓库的提交内容/日期固定；冻结快照固定；无随机数。

## 5. L3：图的像素复现——版本差异与 E 的像素比较 bug

### 5.1 最终锁定环境：像素一致

在 `requirements-lock.txt` 环境中重画 6 张图，`tools/verify_d_delivery.py`（D 的像素级校验）与
`tools/verify_e_delivery.py` 都通过，输出 `D DELIVERY OK` / `figures=6 pixel-identical`。

| 图层 | 已提交尺寸 | 在锁定环境中与已提交图的像素差 |
|---|---|---:|
| d01_overall_rates.png | 2400×1089 | 0 |
| d02_annual_trends.png | 2860×2032 | 0 |
| d03_project_differences.png | 2768×1204 | 0 |
| d04_size_gradient.png | 2423×1204 | 0 |
| d05_assertion_types.png | 2469×1206 | 0 |
| d06_sensitivity.png | 2814×1429 | 0 |

> PNG 的压缩字节仍可能随 Pillow/zlib 构建不同；D 的 `verify_d_delivery.py` 与 E 的校验按
> “解码后尺寸 + RGBA 像素”比较，不把 PNG 文件字节当作跨环境不变量。manifest 仍保留原始 PNG 的
> `sha256` 用于核对已提交文件。

### 5.2 E 开发期环境（较新 matplotlib）实际不同

E 开发期曾用 `matplotlib 3.11.2 / numpy 2.4.6 / pandas 3.1.2 / Pillow 13.0.0` 重画。15 表与 summary
仍逐字节一致，但与冻结图逐像素比较后，6 张图都有大量像素不同（最大差 255）：

| 图层 | 不同像素数 |
|---|---:|
| d01_overall_rates.png | 159,554 |
| d02_annual_trends.png | 626,930 |
| d03_project_differences.png | 163,329 |
| d04_size_gradient.png | 206,298 |
| d05_assertion_types.png | 112,500 |
| d06_sensitivity.png | 198,593 |

**这不是 D 的统计/口径问题，也不是 D 校验脚本错误；是 matplotlib 版本的渲染差异。** 复现图内容请用
`requirements-lock.txt`。

### 5.3 E 的错误结论与修复（E-BUG-08）

E 在 2026-12-25/27 曾报告“较新环境也像素一致”，这是**错误的**：

- 原 `tools/verify_e_delivery.py::compare_pixels` 使用
  `ImageChops.difference(a, b).getbbox()`；对 RGBA 图 Pillow 的 `getbbox()` 默认 `alpha_only=True`，
  两张不透明图 alpha 都为 255、差为 0，即使 RGB 完全不同也返回 `None`，导致误报一致；
- 2026-12-27 已改为比较 `Image.open(...).convert("RGBA").tobytes()` 的 SHA-256（alpha 参与比较），
  并新增回归测试 `tests/test_integration.py::PixelComparisonRegressionTests`（E-PIX-01）；
- 修复后，在开发期较新环境运行 `verify_e_delivery.py` 会如实报 `图像 RGBA 像素不同`；
  在 `requirements-lock.txt` 的 D 版本环境中则通过；E 把 `requirements-lock.txt` 更新为 D 的库版本组合
  并实测 `E DELIVERY OK`；
- D 的 PR #6 已在 `verify_d_delivery.py` 中独立实现正确的 RGBA 像素指纹校验，并新增
  `width`/`height`/`pixel_sha256`、`libraries.pillow`、`figure_rendering`；E 的收尾没有改 D 的统计口径。

## 6. 换行、时间戳与其它非确定性的处理

| 来源 | 是否确定 | 处理 |
|---|---|---|
| A 采集输出 | CSV 内容确定；`projects_meta.csv` 的 `snapshot_utc`、`MANIFEST.json` 的 `generated_at_utc` 随运行时间变 | 冻结快照已提交；全量重跑 8 个 raw CSV 逐字节一致，`projects_meta.csv` 只有 `snapshot_utc` 不同 |
| A CSV 行尾 | Windows pandas 默认 CRLF | `run.py collect` 规范化 LF 后重算并回写 MANIFEST；全量重跑与冻结字节一致 |
| B 分类输出 | 规则确定；Windows csv 默认 CRLF | `run.py classify` 规范化 LF；与冻结哈希一致 |
| C 输出 | 依赖 libcst==1.5.1 与 Python `tokenize` 小版本；冻结文件 CRLF，由 Python 3.12.4 生成 | 保持原始字节；3.11 重跑仅 5 行 f-string `code` 文本不同（§2.3）；逐字节复现需 Python 3.12 |
| D 表/summary | 同版本 pandas/numpy/scipy/statsmodels 下逐字节一致；E 在较新环境下也一致；全量重跑一致 | 见 §4.2、§7.2 |
| D 的图（RGBA 像素） | 依赖 matplotlib 版本；锁定版本下与冻结一致；开发期新版不同 | 用 `requirements-lock.txt`；见 §5 |
| PNG 压缩字节 | 依赖 Pillow/zlib 版本 | 不作为跨环境不变量；按 RGBA 像素校验 |
| manifest 输入路径 | D 的 `run_analysis` 原样记录传入字符串 | E 的 `run.py analyze` 统一转相对 root 的 POSIX 路径并临时切 root；inputs 与冻结一致 |
| 排序/哈希种子 | 输出有固定排序；未发现集合遍历导致顺序变化 | 测试中重复运行字节一致 |
| 字体 | 图中中文依赖系统字体 | `figure_rendering` 记录 Microsoft YaHei + `msyh.ttc` SHA-256；Linux 需装 CJK 字体 |

## 7. L4：从三个原始仓库重跑（E 已实际执行）

### 7.1 操作

```powershell
# E 本机通过代理 + Git OpenSSL 后端克隆（代理仅用于下载）
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/pytest-dev/pytest.git repos/pytest
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/psf/requests.git repos/requests
git -c http.proxy=... -c http.sslBackend=openssl clone https://github.com/python-attrs/attrs.git repos/attrs

# 检出冻结 HEAD（与 data/raw/projects_meta.csv 一致）
python tools/checkout_snapshot.py
# OK pytest @ 8b0f186316f578f82ccc844a5202e94817b1a5ae
# OK requests @ 76dfda3dbbe33933fa68700320ad889a3b97aa6a
# OK attrs @ 89350d09c3756e115917cf5c472cdb1313a239fd

# 复制工作树到隔离目录 _repro_e（不覆盖冻结产物），再跑完整流水线
python run.py --root <隔离目录> --log-file logs/pipeline.log pipeline --repos-root <原工作树>/repos
```

克隆体积：pytest 51.8 MB、requests 17.7 MB、attrs 8.6 MB（含 `.git` 历史）。冻结时 pytest/attrs 的
上游 HEAD 已前进，重跑者必须先 `python tools/checkout_snapshot.py`；E 已确认三个仓库的 `rev-parse HEAD` 与
`projects_meta.csv` 的三个 `head_hash` 一致。

### 7.2 执行结果（EXIT=0，总耗时 640.6 秒；2026-12-25 开发期环境）

| 阶段 | 耗时 | 输出摘要 |
|---|---:|---|
| collect | 41.59 s | `projects=3 commits=20114 file_changes=57374` |
| classify | 5.81 s | `rows=20114 is_fix=1=1963 (9.76%)` |
| test-analysis | 588.29 s | `rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0` |
| analyze | 4.26 s | `rows=1963 regression=818/1963 (41.67%) tables=15 figures=6` |

比对冻结工作树：

| 产物 | 结果 |
|---|---|
| raw 8 个 CSV（commits/file_changes 合计及分表） | **逐字节一致** |
| `projects_meta.csv` | 仅 `snapshot_utc` 三行时间戳不同（2026-12-25T08:1xZ vs 2026-12-18T12:44Z）；其余计数、hash 一致 |
| `data/raw/MANIFEST.json` | E 的 CLI 规范化 LF 后刷新；`files` 每个 SHA-256/字节数与磁盘一致 |
| `commits_classified.csv`、`classification_summary.csv` | **逐字节一致**（`d6fc4617…`、`05d52de8…`） |
| `fix_test_analysis.csv` | 1,963 行与 1,114/818/95/0 一致；仅 5 行 f-string `added_assertion_details[].code` 不同（§2.3）；冻结 `8bb6d0de…` vs 重跑 `1f8d5749…` |
| D 的 15 张 `d_*.csv` 与 `summary.md` | **逐字节一致** |
| D 的 6 张 `d*.png` | 该次全量运行的图由开发期较新 matplotlib 生成，与冻结图**像素不同**（§5.2）；随后用锁定环境复跑 D 校验，`D DELIVERY OK` 且 6 图像素一致 |
| `reports/analysis_manifest.json` | 重跑记录的 libraries 是当时的开发环境；该次运行早于 E-BUG-07 修复，inputs 记为绝对路径。修复后对冻结输入重跑 `run.py analyze` 已确认相对 POSIX 路径与冻结 manifest 一致（§4.2） |

> **结论**：统一入口能从原始仓库真实 git 历史重跑出相同样本（20,114 / 1,963 / 1,114 / 818）和全部核心
> 统计；A/B 输出、D 的 15 表与 summary 逐字节一致。C 的 5 行证据文本需 Python 3.12.4；图内容需用
> `requirements-lock.txt` 的 matplotlib/Pillow 版本来复现（该锁定环境已由 D/E 的校验确认 6 图像素一致）。
> 没有“任意新版本环境都能像素复现”的说法。

### 7.3 C 的 5 行差异（E-BUG-06）

- 行索引 1、128、165、203、255（0-based CSV 数据行，均为 pytest），仅 `added_assertion_details` 不同；
- 例：冻结 `f"base.{i}"` 的规范化为 `f" base. { i } "`，Python 3.11 重跑是 `f"base.{i}"`；
- 原因：Python 3.12 的 PEP 701 f-string token 拆分；E 用 Python 3.13 标准库 `tokenize` 对照也得到
  3.12 的拆分形式（3.13：`f" base. { i } "`），3.11 得到整串 token；
- 影响：仅给人工复核的 `code` 文本；`added_assertions`、`assertion_types_added`、`has_new_assertion`、
  `has_regression_test` 等计数/标志全部相同，D 的 15 表与 summary 逐字节一致；
- C 的 PR #7 已在 `docs/run_guide_test_analysis.md`、`reports/c_handoff.md` 写明 Python 3.12.4 要求；
  C 未改统计口径。E 不修改 C 的算法。

## 8. 最终命令结果（锁定环境，2026-12-27，main 5c02829）

| 命令 | 结果 |
|---|---|
| `python -m pytest tests -q` | **80 passed, 26 subtests passed**（0 warnings；需先设 `PYTHONPATH="$PWD\src;$PWD\.deps"` 或激活 venv） |
| `python run.py doctor` | `checks=11 failures=0 warnings=0` |
| `python tools/verify_e_delivery.py` | **E DELIVERY OK**（classify 逐字节；15 表+summary 逐字节；6 图 RGBA 像素一致；80 tests passed） |
| `python tools/verify_b_delivery.py` | **ALL B DELIVERY CHECKS OK**（`data/labels/` 已由 PR #5 合入：525 样本、5 份 rater 表） |
| `python tools/verify_c_delivery.py` | `OK C delivery: rows=1963 with_test_changes=1114 has_regression_test=818 fallback_commits=95 incomplete=0` |
| `python tools/verify_d_delivery.py` | **D DELIVERY OK**（15 表/summary 字节 + 6 图 RGBA 像素；锁定环境） |

**若在较新环境运行而不换锁文件**：`verify_d_delivery.py` 与（修复后的）`verify_e_delivery.py` 会在图阶段报
`PNG RGBA 像素不一致`。这是正确的失败信号，请按 §2.1 用 `requirements-lock.txt` 新建环境，而不是绕过校验。
若 `python -m pytest` 报 `No module named pytest`，是 `.deps/` 没有加到 Python 搜索路径；设置
`$env:PYTHONPATH="$PWD\src;$PWD\.deps"` 或激活 venv 即可（不是测试失败）。

## 9. 一键复核

```powershell
$env:PYTHONPATH = "$PWD\src;$PWD\.deps"     # 用 --target .deps 安装时
python -m pytest tests -q
python tools/verify_e_delivery.py
python tools/verify_d_delivery.py
python tools/verify_b_delivery.py
python tools/verify_c_delivery.py
```

期望：`80 passed`、`E DELIVERY OK`、`D DELIVERY OK`、`ALL B DELIVERY CHECKS OK`、`OK C delivery: ...`。
