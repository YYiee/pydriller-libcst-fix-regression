"""git 底层命令封装：批量获取文件改动明细与历史文件内容。

为什么需要这一层
----------------
PyDriller 的 ``Commit.modified_files`` 会为每个提交生成完整 patch（create_patch=True）
并在 Python 层解析，在 Windows 上实测约 0.3 s/提交，pytest（1.8 万提交）需要数小时。
本模块用两条 ``git log`` 批量命令（秒级完成全部历史）取得文件级 numstat 与状态，
用 ``git cat-file --batch`` 批量读取历史文件内容，把整个采集流程压缩到分钟级。
提交遍历与元数据仍由 PyDriller 完成（见 mining.py）。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

_TEXT_ENV_ARGS = ["-c", "core.quotepath=false"]


def _run_git(repo_path: Path, args: list[str], input_bytes: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_path), *args],
        input=input_bytes, capture_output=True, check=False,
    )


def _numstat_target(field: str) -> str:
    """把 numstat 里的重命名路径写法还原为“新路径”。

    支持::

        old.py => new.py
        dir/{old => new}/file.py
        dir/{old => sub/new}/file.py
        old.py => dir/new.py
    """
    if " => " not in field:
        return field
    if "{" in field and "}" in field:
        pre, rest = field.split("{", 1)
        mid, suf = rest.split("}", 1)
        _old, new = mid.split(" => ", 1)
        return pre + new + suf
    return field.split(" => ", 1)[1].strip()


def collect_changes(repo_path: Path) -> dict[str, list[dict]]:
    """批量读取仓库所有非合并提交的文件改动（状态 + 增删行数）。

    返回 ``{commit_hash: [ {change_type, path, old_path, lines_added, lines_deleted}, ... ]}``
    其中 change_type ∈ {ADD, MODIFY, DELETE, RENAME}；路径统一为 ``/`` 分隔。
    """
    status_proc = _run_git(repo_path, [
        *_TEXT_ENV_ARGS, "log", "--no-merges", "--find-renames",
        "--name-status", "--format=@@%H",
    ])
    num_proc = _run_git(repo_path, [
        *_TEXT_ENV_ARGS, "log", "--no-merges", "--find-renames",
        "--numstat", "--format=@@%H",
    ])
    if status_proc.returncode != 0:
        raise RuntimeError(f"git log --name-status 失败: {status_proc.stderr.decode('utf-8', 'replace')[:300]}")
    if num_proc.returncode != 0:
        raise RuntimeError(f"git log --numstat 失败: {num_proc.stderr.decode('utf-8', 'replace')[:300]}")

    status_out = status_proc.stdout.decode("utf-8", errors="replace")
    num_out = num_proc.stdout.decode("utf-8", errors="replace")

    changes: dict[str, list[dict]] = {}

    # ---- 1. 提交 -> 文件列表（含状态） -------------------------------------
    cur: str | None = None
    for line in status_out.splitlines():
        if line.startswith("@@"):
            cur = line[2:].strip()
            changes.setdefault(cur, [])
            continue
        if cur is None or not line.strip():
            continue
        parts = line.split("\t")
        code = parts[0][0]
        if code in ("R", "C"):
            if len(parts) < 3:
                continue
            old_path, new_path = parts[1], parts[2]
            ct = "RENAME" if code == "R" else "ADD"
        else:
            p = parts[1] if len(parts) > 1 else ""
            old_path = p if code == "D" else ""
            new_path = p
            ct = {"A": "ADD", "D": "DELETE"}.get(code, "MODIFY")
        changes[cur].append({
            "change_type": ct,
            "path": new_path.replace("\\", "/"),
            "old_path": old_path.replace("\\", "/"),
            "lines_added": 0,
            "lines_deleted": 0,
        })

    # ---- 2. 提交 -> 路径 -> 增删行数 ---------------------------------------
    stats: dict[str, dict[str, dict]] = {}
    cur = None
    for line in num_out.splitlines():
        if line.startswith("@@"):
            cur = line[2:].strip()
            stats.setdefault(cur, {})
            continue
        if cur is None or not line.strip():
            continue
        parts = line.split("\t", 2)
        if len(parts) < 3:
            continue
        added, deleted, pathfield = parts[0], parts[1], parts[2]
        target = _numstat_target(pathfield).replace("\\", "/")
        try:
            stats[cur][target] = {
                "lines_added": 0 if added == "-" else int(added),
                "lines_deleted": 0 if deleted == "-" else int(deleted),
            }
        except ValueError:
            continue

    for key, clist in changes.items():
        st = stats.get(key, {})
        for ch in clist:
            s = st.get(ch["path"])
            if s is not None:
                ch["lines_added"] = s["lines_added"]
                ch["lines_deleted"] = s["lines_deleted"]

    return changes


def get_files_at(repo_path: Path, requests: list[tuple[str, str]], chunk_size: int = 300) -> dict[tuple[str, str], str | None]:
    """批量读取历史版本文件内容。

    Parameters
    ----------
    requests : list of (rev, path)，例如 ("abc123", "tests/test_a.py")，rev 可为 "abc123^"

    Returns
    -------
    dict[(rev, path)] -> 文本内容（UTF-8, errors=replace）或 None（该版本不存在）
    """
    result: dict[tuple[str, str], str | None] = {}
    uniq = list(dict.fromkeys(requests))
    for start in range(0, len(uniq), chunk_size):
        chunk = uniq[start:start + chunk_size]
        payload = "".join(f"{rev}:{path}\n" for rev, path in chunk).encode("utf-8")
        proc = _run_git(repo_path, ["cat-file", "--batch"], input_bytes=payload)
        out = proc.stdout
        i = 0
        for key in chunk:
            nl = out.find(b"\n", i)
            if nl == -1:
                result[key] = None
                continue
            header = out[i:nl]
            i = nl + 1
            parts = header.split()
            if len(parts) == 3 and parts[1] in (b"blob", b"tree", b"commit", b"tag"):
                size = int(parts[2])
                content = out[i:i + size]
                i += size + 1  # 对象内容后跟一个换行
                result[key] = content.decode("utf-8", errors="replace") if parts[1] == b"blob" else None
            else:
                result[key] = None  # "xxx:path missing"
    return result


def get_file_at(repo_path: Path, rev: str, path: str) -> str | None:
    """读取单个历史版本文件内容（内部走批量接口）。"""
    return get_files_at(repo_path, [(rev, path)]).get((rev, path))
