"""数据采集入口（PyDriller + 批量 git）。

用法（在项目根目录）：
    python run_mine.py
    python run_mine.py --repos-root repos --out data/raw --projects pytest,requests,attrs

自动把 src/ 与本地 .deps/（离线依赖目录，若存在）加入 sys.path，
因此在没有 pip 安装依赖的机器上也能直接运行。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for p in (ROOT / "src", ROOT / ".deps"):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from fixreg.mining import mine_all  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="采集三个开源仓库的非合并提交与文件改动明细，生成 data/raw/ 冻结快照"
    )
    parser.add_argument("--repos-root", default=None, help="克隆仓库所在目录（默认 repos/）")
    parser.add_argument("--out", default=None, help="输出目录（默认 data/raw/）")
    parser.add_argument(
        "--projects", default=None,
        help="逗号分隔的项目名，默认全部（pytest,requests,attrs）",
    )
    args = parser.parse_args()

    repos = Path(args.repos_root) if args.repos_root else ROOT / "repos"
    out = Path(args.out) if args.out else ROOT / "data" / "raw"
    projects = args.projects.split(",") if args.projects else None
    mine_all(repos, out, projects, logger=print)


if __name__ == "__main__":
    main()
