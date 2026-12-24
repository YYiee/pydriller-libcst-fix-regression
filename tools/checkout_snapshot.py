"""把本地三个仓库检出到 data/raw/projects_meta.csv 记录的冻结 HEAD。

用法::

    python tools/checkout_snapshot.py
    python tools/checkout_snapshot.py --repos-root repos
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检出过冻结快照对应的仓库 HEAD")
    parser.add_argument("--repos-root", default=str(ROOT / "repos"))
    parser.add_argument("--meta", default=str(ROOT / "data" / "raw" / "projects_meta.csv"))
    args = parser.parse_args(argv)

    repos_root = Path(args.repos_root)
    with Path(args.meta).open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    failed = 0
    for row in rows:
        project = row["project"]
        head = row["head_hash"]
        repo = repos_root / project
        if not repo.is_dir():
            print(f"MISSING {project}: {repo}（先运行 scripts/clone_repos.sh）")
            failed += 1
            continue
        proc = subprocess.run(
            ["git", "-C", str(repo), "checkout", "--quiet", head],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            print(f"FAILED {project} @ {head}: {proc.stderr.strip()}")
            failed += 1
        else:
            print(f"OK {project} @ {head}")
    if failed:
        print(f"{failed} 个仓库未能检出冻结 HEAD", file=sys.stderr)
        return 1
    print("ALL REPOS AT FROZEN HEADS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
