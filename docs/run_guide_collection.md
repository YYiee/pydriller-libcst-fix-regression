# 数据采集运行说明

> 本说明覆盖采集环节（克隆仓库 → 生成 `data/raw/` 冻结快照 → 校验），
> 目标是把 `data/raw/` 冻结快照重新得到且可逐项校验。
> 缺陷修复提交识别 / LibCST 测试识别 / 统计分析 / 命令行集成的运行说明见各自模块文档。

## 1. 你需要什么

| 软件 | 版本 | 检查方法（在终端输入） | 期望输出 |
|---|---|---|---|
| Python | 3.11（3.8+ 均可，但 3.13 目前装不上 pydriller） | `python --version` | `Python 3.11.x` |
| Git | 任意较新版本 | `git --version` | `git version 2.x` |
| 磁盘 | 约 1 GB（三个仓库 + 依赖） | — | — |

> **第一次打开终端**：在项目文件夹（含 `run_mine.py` 的目录）空白处右键 →
> **`Open Git Bash here`** 或 **`在终端中打开`**；之后下面的命令都在这窗口里粘贴执行。

## 2. 安装依赖（只需一次）

本项目依赖装在**本地 `.deps/` 目录**，不污染系统 Python（`run_mine.py` 会自动把 `.deps/` 加进搜索路径）。

```bash
pip install --target .deps pydriller pandas
```

> 如果 `pip` 命令找不到，改用：`python -m pip install --target .deps pydriller pandas`。
> 如果提示 `Could not find a version that satisfies the requirement pydriller`，说明用的是
> Python 3.13，请换 Python 3.11（本机路径示例：
> `C:/Users/YYiee/AppData/Local/Programs/Python/Python311/python.exe`）。

**检查点**：执行
`python -c "import sys; sys.path.insert(0,'.deps'); import pydriller, pandas; print('ok')"`
输出 `ok`。

## 3. 克隆三个仓库

```bash
bash scripts/clone_repos.sh
```

（等价于手工执行三次 `git clone`：）
```bash
git clone https://github.com/pytest-dev/pytest.git repos/pytest
git clone https://github.com/psf/requests.git repos/requests
git clone https://github.com/python-attrs/attrs.git repos/attrs
```

**检查点**：`repos/` 下出现 `pytest`、`requests`、`attrs` 三个文件夹，每个里面有 `.git`。

## 4. 还原到冻结时的提交状态

冻结快照对应三个仓库的 HEAD 记录在 `data/raw/projects_meta.csv`：

| 项目 | `head_hash` |
|---|---|
| pytest | `8b0f186316f578f82ccc844a5202e94817b1a5ae` |
| requests | `76dfda3dbbe33933fa68700320ad889a3b97aa6a` |
| attrs | `89350d09c3756e115917cf5c472cdb1313a239fd` |

若仓库克隆后有新提交（HEAD 已前进），用下面命令检出到冻结状态，才能逐字节复现：

```bash
git -C repos/pytest  checkout 8b0f186316f578f82ccc844a5202e94817b1a5ae
git -C repos/requests checkout 76dfda3dbbe33933fa68700320ad889a3b97aa6a
git -C repos/attrs   checkout 89350d09c3756e115917cf5c472cdb1313a239fd
```

**检查点**：`git -C repos/pytest rev-parse HEAD` 输出与上表一致。

## 5. 运行采集

```bash
python run_mine.py
```

默认读取 `repos/`、写入 `data/raw/`；也可显式指定：

```bash
python run_mine.py --repos-root repos --out data/raw --projects pytest,requests,attrs
```

耗时约 2 分钟（本机 Windows 11 实测）。终端会逐行输出：

```text
[mine] pytest: 提交 13366 条，文件改动 44281 行
[mine] requests: 提交 4885 条，文件改动 8043 行
[mine] attrs: 提交 1863 条，文件改动 5050 行
[mine] 冻结快照已写入 .../data/raw
```

**检查点**：`data/raw/` 下有这些文件：

| 文件 | 内容 |
|---|---|
| `commits.csv` / `commits_{project}.csv` | 提交主表，共 20,114 条 |
| `file_changes.csv` / `file_changes_{project}.csv` | 文件改动明细，共 57,374 条 |
| `projects_meta.csv` | 仓库元数据（HEAD、总提交数、合并提交数等） |
| `MANIFEST.json` | 各 CSV 的 SHA-256 与字节数 |

## 6. 校验快照（别人拿到后先跑这一段）

把下面整段复制进终端执行，会输出 6 项校验结果与 `ALL OK`：

```bash
python - <<'EOF'
import json, hashlib, pathlib
import pandas as pd

raw = pathlib.Path("data/raw")
meta = pd.read_csv(raw / "projects_meta.csv")
commits = pd.read_csv(raw / "commits.csv")
changes = pd.read_csv(raw / "file_changes.csv")

# 1. 数量恒等式
ok1 = (meta.total_commits - meta.merge_commits == meta.mined_commits).all() and len(commits) == meta.mined_commits.sum()
# 2. 主表与明细一致
ok2 = int(commits.files_changed.sum()) == len(changes)
# 3. 唯一性
ok3 = commits.hash.is_unique and not changes.duplicated(subset=["hash", "path", "old_path"]).any()
# 4. 非合并
ok4 = (commits.num_parents <= 1).all()
# 5. SHA-256
man = json.load(open(raw / "MANIFEST.json", encoding="utf-8"))
ok5 = all(
    hashlib.sha256((raw / n).read_bytes()).hexdigest() == v["sha256"]
    for n, v in man["files"].items()
)
print("commits:", len(commits), "changes:", len(changes),
      "| 1 数量:", ok1, "| 2 一致:", ok2, "| 3 唯一:", ok3, "| 4 非合并:", ok4, "| 5 SHA256:", ok5)
print("ALL OK" if all([ok1, ok2, ok3, ok4, ok5]) else "FAILED")
EOF
```

**期望输出**：`commits: 20114 changes: 57374 | 1 数量: True | 2 一致: True | 3 唯一: True | 4 非合并: True | 5 SHA256: True` 与 `ALL OK`。

> 第 6 项人工抽检：任取一个 hash 执行 `git -C repos/pytest show --stat <hash>`，
> 文件数/增删行数应与 `file_changes.csv` 对应行一致。

## 7. 重新得到“同一批数据”的验证

在三个仓库 HEAD 与上表一致时重跑采集，`commits.csv`、`file_changes.csv` 与 `projects_meta.csv`
（除 `snapshot_utc` 列外）应**逐字节一致**；`MANIFEST.json` 中这两个文件的 SHA-256 也一致：

```bash
python run_mine.py
python - <<'EOF'
import json
a = json.load(open("data/raw/MANIFEST.json", encoding="utf-8"))
print("commits.csv sha256:", a["files"]["commits.csv"]["sha256"])
print("file_changes.csv sha256:", a["files"]["file_changes.csv"]["sha256"])
EOF
```

> 重跑会覆盖 `data/raw/` 中的文件并刷新 `MANIFEST.json` 的 `generated_at_utc` 与
> `projects_meta.csv` 的 `snapshot_utc`，其余内容不变。
>
> 换行说明：快照文件在仓库中按 LF 换行保存——根目录 `.gitattributes` 已对 `data/raw/*.csv`、`data/raw/*.json`
> 关闭 Git 换行转换，因此 `git clone` 后直接校验 `MANIFEST.json` 的 SHA-256 即可通过。若在 `core.autocrlf=true`
> 的机器上重跑采集，多行提交说明的换行可能由 LF 变为 CRLF，导致文件哈希变化（记录内容不变），属正常现象。

## 8. 常见故障对照表

| 现象 | 原因 | 怎么办 |
|---|---|---|
| `Could not find a version that satisfies the requirement pydriller` | 用的是 Python 3.13 | 换 Python 3.11 解释器执行（见 §2 提示） |
| `FileNotFoundError: 仓库不存在：.../repos/pytest` | 没克隆仓库 | 执行 `bash scripts/clone_repos.sh` |
| `python: command not found` / 弹出 Microsoft Store | PATH 里没有 Python | 用完整路径调用，如 `C:/Users/YYiee/AppData/Local/Programs/Python/Python311/python.exe run_mine.py` |
| 运行很久没有输出 | 没走批量采集（改坏了代码） | 确认 `mining.py` 调用 `collect_changes`，不要用 `Commit.modified_files` 逐条取 |
| `git: command not found` | Git 没装或不在 PATH | 安装 Git for Windows，重开终端 |
| 中文路径/文件名乱码 | 没设 `core.quotepath=false` | 代码已通过 `-c core.quotepath=false` 处理，不用手工改 |
| 校验输出 `False` | 快照被改动或 HEAD 不是冻结版本 | 先 §4 检出冻结 HEAD，再 §5 重跑采集；或 `git checkout -- data/raw/` 恢复 |
| 重跑后 SHA-256 与记录不同 | HEAD 已前进（采到了新提交） | 按 §4 检出冻结 HEAD 后重跑 |

## 9. 采集产物交接给谁

| 产物 | 下游 | 说明 |
|---|---|---|
| `data/raw/commits.csv`、`file_changes.csv` | 缺陷修复提交识别与标注 | 字段说明见 `docs/data_dictionary.md`；交接单见 `docs/handoff_A_to_B.md` |
| `data/raw/commits.csv` 等 | LibCST 测试变更识别 | 用 `gitutils.get_files_at` 批量读 `<rev>:<path>` |
| 快照 + `MANIFEST.json` | 统计分析、工具集成与统稿 | 所有统计、图表、论文数字均以冻结快照为唯一数据源 |
