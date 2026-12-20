"""数据采集模块：提交元数据（PyDriller）+ 文件改动明细（git 批量 numstat）。

产出（写入 data/raw/）：
    commits_{project}.csv       提交主表（每个非合并提交一行）
    file_changes_{project}.csv  文件改动明细（提交 x 改动文件）
    commits.csv / file_changes.csv   三个项目合并后的总表
    projects_meta.csv           仓库快照元数据（HEAD、提交总数、合并提交数等）
    MANIFEST.json               冻结快照清单（文件 SHA-256、行数、生成时间）

说明
----
1. 合并提交（merge commit）不直接承载代码修改，统一排除；仓库总提交数与合并提交数
   通过 ``git rev-list`` 记录在 projects_meta.csv 中，便于说明样本口径。
2. 提交遍历与元数据（哈希、作者、日期、提交说明、父提交数）由 PyDriller 完成；
   文件级改动明细（状态、增删行数）由 ``git log --name-status/--numstat`` 批量取得。
   原因：PyDriller 的 ``Commit.modified_files`` 对每个提交生成完整 patch，在 Windows 上
   约 0.3 s/提交，1.8 万条历史需要数小时；批量 git 命令可在数秒内完成，且不改变口径。
   模块级的一致性校验见 ``tests/``。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from pydriller import Repository

from .gitutils import collect_changes
from .paths import is_python_path, is_test_path

PROJECTS: dict[str, dict[str, str]] = {
    "pytest": {
        "url": "https://github.com/pytest-dev/pytest.git",
        "description": "Python 事实标准的单元测试框架",
    },
    "requests": {
        "url": "https://github.com/psf/requests.git",
        "description": "Python 最常用的 HTTP 客户端库",
    },
    "attrs": {
        "url": "https://github.com/python-attrs/attrs.git",
        "description": "基于类装饰器的属性定义库",
    },
}

COMMIT_COLUMNS = [
    "project", "hash", "author_name", "author_email", "author_date", "commit_date",
    "year", "message_first_line", "message", "num_parents",
    "files_changed", "lines_added", "lines_deleted",
    "py_files_changed", "src_files_changed", "test_files_changed",
    "test_lines_added", "test_lines_deleted",
]

CHANGE_COLUMNS = [
    "project", "hash", "path", "old_path", "change_type",
    "is_python", "is_test", "lines_added", "lines_deleted",
]


def _git(repo_path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    return proc.stdout.strip()


def repo_git_info(repo_path: Path) -> dict:
    """通过 git 命令获取仓库级元数据（总提交数、合并提交数、HEAD）。"""
    head = _git(repo_path, "log", "-1", "--format=%H")
    head_date = _git(repo_path, "log", "-1", "--format=%cI")
    total = _git(repo_path, "rev-list", "--count", "HEAD")
    merges = _git(repo_path, "rev-list", "--count", "--merges", "HEAD")
    return {
        "head_hash": head,
        "head_date": head_date,
        "total_commits": int(total) if total.isdigit() else 0,
        "merge_commits": int(merges) if merges.isdigit() else 0,
    }


def mine_repository(project: str, repo_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """遍历单个仓库，返回（提交主表, 文件改动明细）。"""
    changes_map = collect_changes(repo_path)
    commit_rows: list[dict] = []
    change_rows: list[dict] = []

    repo = Repository(str(repo_path), only_no_merge=True, order="reverse")
    for c in repo.traverse_commits():
        chs = changes_map.get(c.hash, [])

        py_files = 0
        src_files = 0
        test_files = 0
        test_added = 0
        test_deleted = 0

        for ch in chs:
            path = ch["path"]
            old_path = ch["old_path"]
            change_type = ch["change_type"]
            is_py = is_python_path(path)
            is_test = is_test_path(path) or (change_type == "RENAME" and is_test_path(old_path))

            if is_py:
                py_files += 1
                if is_test:
                    test_files += 1
                    test_added += ch["lines_added"]
                    test_deleted += ch["lines_deleted"]
                else:
                    src_files += 1

            change_rows.append({
                "project": project,
                "hash": c.hash,
                "path": path,
                "old_path": old_path,
                "change_type": change_type,
                "is_python": int(is_py),
                "is_test": int(is_test),
                "lines_added": ch["lines_added"],
                "lines_deleted": ch["lines_deleted"],
            })

        msg = (c.msg or "").strip()
        first_line = ""
        for line in msg.splitlines():
            if line.strip():
                first_line = line.strip()
                break

        commit_rows.append({
            "project": project,
            "hash": c.hash,
            "author_name": c.author.name or "",
            "author_email": c.author.email or "",
            "author_date": c.author_date.isoformat() if c.author_date else "",
            "commit_date": c.committer_date.isoformat() if c.committer_date else "",
            "year": c.author_date.year if c.author_date else 0,
            "message_first_line": first_line,
            "message": msg,
            "num_parents": len(c.parents),
            "files_changed": len(chs),
            "lines_added": sum(x["lines_added"] for x in chs),
            "lines_deleted": sum(x["lines_deleted"] for x in chs),
            "py_files_changed": py_files,
            "src_files_changed": src_files,
            "test_files_changed": test_files,
            "test_lines_added": test_added,
            "test_lines_deleted": test_deleted,
        })

    df_commits = pd.DataFrame(commit_rows, columns=COMMIT_COLUMNS)
    df_changes = pd.DataFrame(change_rows, columns=CHANGE_COLUMNS)
    return df_commits, df_changes


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mine_all(
    repos_root: Path,
    out_dir: Path,
    projects: list[str] | None = None,
    logger=print,
) -> dict:
    """采集全部项目并写入冻结快照，返回 manifest 字典。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    projects = projects or list(PROJECTS.keys())
    meta_rows: list[dict] = []
    commit_frames: list[pd.DataFrame] = []
    change_frames: list[pd.DataFrame] = []

    for project in projects:
        repo_path = repos_root / project
        if not (repo_path / ".git").exists():
            raise FileNotFoundError(f"仓库不存在：{repo_path}，请先 git clone {PROJECTS[project]['url']}")
        logger(f"[mine] {project}: 开始遍历 {repo_path}")
        df_commits, df_changes = mine_repository(project, repo_path)

        p_commits = out_dir / f"commits_{project}.csv"
        p_changes = out_dir / f"file_changes_{project}.csv"
        df_commits.to_csv(p_commits, index=False, encoding="utf-8")
        df_changes.to_csv(p_changes, index=False, encoding="utf-8")

        info = repo_git_info(repo_path)
        meta_rows.append({
            "project": project,
            "repo_url": PROJECTS[project]["url"],
            "description": PROJECTS[project]["description"],
            "head_hash": info["head_hash"],
            "head_date": info["head_date"],
            "total_commits": info["total_commits"],
            "merge_commits": info["merge_commits"],
            "non_merge_commits": info["total_commits"] - info["merge_commits"],
            "mined_commits": len(df_commits),
            "py_change_rows": len(df_changes),
            "snapshot_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        logger(f"[mine] {project}: 提交 {len(df_commits)} 条，文件改动 {len(df_changes)} 行")

        commit_frames.append(df_commits)
        change_frames.append(df_changes)

    df_all_commits = pd.concat(commit_frames, ignore_index=True)
    df_all_changes = pd.concat(change_frames, ignore_index=True)
    df_all_commits.to_csv(out_dir / "commits.csv", index=False, encoding="utf-8")
    df_all_changes.to_csv(out_dir / "file_changes.csv", index=False, encoding="utf-8")
    pd.DataFrame(meta_rows).to_csv(out_dir / "projects_meta.csv", index=False, encoding="utf-8")

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": "fixreg.mining (PyDriller + git batch numstat)",
        "projects": meta_rows,
        "files": {},
    }
    for name in ["commits.csv", "file_changes.csv", "projects_meta.csv"] + [
        f"commits_{p}.csv" for p in projects
    ] + [f"file_changes_{p}.csv" for p in projects]:
        fp = out_dir / name
        if fp.exists():
            manifest["files"][name] = {
                "sha256": _sha256(fp),
                "bytes": fp.stat().st_size,
            }
    with open(out_dir / "MANIFEST.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    logger(f"[mine] 冻结快照已写入 {out_dir}")
    return manifest
