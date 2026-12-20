"""采集用的文件路径规则：判断改动路径是否为 Python 文件 / 测试文件。

采集模块在 ``mining.py`` 中为每条文件改动计算 ``is_python`` 与 ``is_test`` 两个字段，
本文件给出这两个字段的路径判定实现（采集模块内置，不依赖外部模块）。
字段口径见 ``docs/data_dictionary.md`` §2。
"""
from __future__ import annotations

import re

_TEST_DIR_RE = re.compile(r"(?:^|/)(?:tests?|testing)/", re.IGNORECASE)


def normalize_path(path: str) -> str:
    """把 Windows 反斜杠统一为正斜杠。"""
    return (path or "").replace("\\", "/")


def is_python_path(path: str) -> bool:
    """是否为 Python 源文件（以 ``.py`` 结尾）。"""
    return normalize_path(path).endswith(".py")


def is_test_path(path: str) -> bool:
    """是否为测试文件。

    规则：``.py`` 文件且满足下列之一（``conftest.py`` 除外）：
      1. 文件名匹配 ``test_*.py`` 或 ``*_test.py``；
      2. 位于 ``test/``、``tests/`` 或 ``testing/`` 目录下。
    """
    p = normalize_path(path)
    if not p.endswith(".py"):
        return False
    name = p.rsplit("/", 1)[-1]
    if name == "conftest.py":
        return False
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    if _TEST_DIR_RE.search(p):
        return True
    return False
