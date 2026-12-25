"""统一命令行入口（成员 E）。

用法（在项目根目录）::

    python run.py --help
    python run.py collect
    python run.py classify
    python run.py test-analysis
    python run.py analyze
    python run.py pipeline

自动把 ``src/`` 与本地 ``.deps/``（离线依赖目录，若存在）加入 ``sys.path``。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for path in (ROOT / "src", ROOT / ".deps"):
    if path.exists() and str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fixreg.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
