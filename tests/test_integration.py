"""E：跨模块端到端集成测试。

覆盖两条真实链路：

1. 临时 git 仓库 -> 采集 A -> 分类 B -> LibCST 测试识别 C（验证空结果、LF 输出与
   MANIFEST 刷新、Fix 提交的回归测试证据能从前到后正确衔接）。
2. 冻结快照 -> D 的 ``analyze`` 与 ``figures`` 子命令，确认统一 CLI 能复现主结果。

不依赖网络，也不需要真正克隆 pytest/requests/attrs 三个大仓库。
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg import cli  # noqa: E402

HAS_FROZEN = (ROOT / "data" / "processed" / "fix_test_analysis.csv").is_file()
HAS_LIBCST = (ROOT / "src" / "fixreg" / "test_analyzer.py").is_file()


def _write_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def _make_mini_repository(root: Path) -> Path:
    """构造只有两次提交的 pytest 仓库：第二次是修复并新增一个测试。"""

    repo = root / "repos" / "pytest"
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(repo)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    _git(repo, "config", "user.name", "E Test")
    _git(repo, "config", "user.email", "e@example.com")
    _git(repo, "config", "core.autocrlf", "false")

    first_env = os.environ.copy()
    first_env.update(
        {
            "GIT_AUTHOR_DATE": "2025-01-01T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2025-01-01T00:00:00+00:00",
        }
    )
    _write_lf(
        repo / "calc.py",
        "def add(a, b):\n"
        "    return a - b\n",
    )
    _git(repo, "add", "calc.py")
    _git(repo, "commit", "-q", "-m", "Initial commit", env=first_env)

    second_env = os.environ.copy()
    second_env.update(
        {
            "GIT_AUTHOR_DATE": "2025-01-02T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2025-01-02T00:00:00+00:00",
        }
    )
    _write_lf(
        repo / "calc.py",
        "def add(a, b):\n"
        "    return a + b\n",
    )
    _write_lf(
        repo / "tests" / "test_calc.py",
        "from calc import add\n"
        "\n"
        "\n"
        "def test_add():\n"
        "    assert add(1, 2) == 3\n",
    )
    _git(repo, "add", "calc.py", "tests/test_calc.py")
    _git(repo, "commit", "-q", "-m", "Fix crash when adding numbers", env=second_env)
    return repo


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class MiniRepositoryEndToEndTests(unittest.TestCase):
    def tearDown(self) -> None:
        logging.getLogger().handlers.clear()

    @unittest.skipUnless(HAS_LIBCST, "需要 C 的 LibCST 分析模块")
    def test_collect_classify_test_analysis_on_tiny_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _make_mini_repository(root)

            code, out, err = _run_cli(
                [
                    "--root",
                    str(root),
                    "--quiet",
                    "pipeline",
                    "--stages",
                    "collect,classify,test-analysis",
                    "--projects",
                    "pytest",
                ]
            )
            self.assertEqual(0, code, err)
            self.assertIn("OK pipeline: stages=collect,classify,test-analysis", out)

            raw_dir = root / "data" / "raw"
            self.assertTrue((raw_dir / "commits.csv").is_file())
            self.assertTrue((raw_dir / "file_changes.csv").is_file())
            self.assertTrue((raw_dir / "MANIFEST.json").is_file())
            # E 的输出边界统一为 LF，且 MANIFEST 的哈希在规范化之后重新计算。
            for path in raw_dir.glob("*.csv"):
                self.assertNotIn(b"\r\n", path.read_bytes(), path.name)
            manifest = json.loads((raw_dir / "MANIFEST.json").read_text(encoding="utf-8"))
            self.assertIn("commits.csv", manifest["files"])
            for name, info in manifest["files"].items():
                self.assertEqual(
                    hashlib.sha256((raw_dir / name).read_bytes()).hexdigest(), info["sha256"]
                )

            classified = root / "data" / "processed" / "commits_classified.csv"
            self.assertNotIn(b"\r\n", classified.read_bytes())
            with classified.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(2, len(rows))
            self.assertEqual(1, sum(1 for row in rows if row["is_fix"] == "1"))

            analysis_path = root / "data" / "processed" / "fix_test_analysis.csv"
            with analysis_path.open("r", encoding="utf-8-sig", newline="") as fh:
                analyses = list(csv.DictReader(fh))
            self.assertEqual(1, len(analyses), "默认 scope=fix 应只分析修复候选")
            fix_row = analyses[0]
            self.assertEqual("1", fix_row["is_fix"])
            self.assertEqual("1", fix_row["has_test_changes"])
            self.assertEqual("1", fix_row["has_new_test_function"])
            self.assertEqual("1", fix_row["has_new_assertion"])
            self.assertEqual("1", fix_row["has_regression_test"])
            self.assertEqual("1", fix_row["analysis_complete"])
            self.assertEqual("1", fix_row["added_assertions"])

            # 再跑一次分类，结果字节一致（E 的 LF 规范化保证跨平台一致）。
            before = classified.read_bytes()
            code2, _, err2 = _run_cli(["--root", str(root), "--quiet", "classify"])
            self.assertEqual(0, code2, err2)
            self.assertEqual(before, classified.read_bytes())

    def test_test_analysis_empty_candidates_writes_header_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            processed = root / "data" / "processed"
            raw = root / "data" / "raw"
            processed.mkdir(parents=True)
            raw.mkdir(parents=True)
            _write_lf(
                processed / "commits_classified.csv",
                "project,hash,is_fix,fix_confidence,classifier_version,num_parents\n"
                "pytest," + "c" * 40 + ",0,high,b-rules-1.0.0,1\n",
            )
            _write_lf(
                raw / "file_changes.csv",
                "project,hash,path,old_path,change_type,is_python,is_test,lines_added,lines_deleted\n",
            )
            code, out, err = _run_cli(["--root", str(root), "--quiet", "test-analysis"])
            self.assertEqual(0, code, err)
            self.assertIn("rows=0", out)
            target = processed / "fix_test_analysis.csv"
            self.assertTrue(target.is_file())
            with target.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual([], rows)
            self.assertIn("has_regression_test", target.read_text(encoding="utf-8").splitlines()[0])


@unittest.skipUnless(HAS_FROZEN, "需要冻结数据快照")
class FrozenSnapshotEndToEndTests(unittest.TestCase):
    def tearDown(self) -> None:
        logging.getLogger().handlers.clear()

    def test_analyze_and_figures_reproduce_frozen_results(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "reports"
            code, out, err = _run_cli(
                [
                    "--root",
                    str(ROOT),
                    "--quiet",
                    "analyze",
                    "--out-dir",
                    str(out_dir),
                    "--skip-figures",
                ]
            )
            self.assertEqual(0, code, err)
            self.assertIn("regression=818/1963", out)
            self.assertIn("tables=15", out)
            self.assertIn("figures=0", out)

            summary = (out_dir / "summary.md").read_bytes()
            self.assertEqual((ROOT / "reports" / "summary.md").read_bytes(), summary)
            committed_manifest = json.loads(
                (ROOT / "reports" / "analysis_manifest.json").read_text(encoding="utf-8")
            )
            temp_manifest = json.loads(
                (out_dir / "analysis_manifest.json").read_text(encoding="utf-8")
            )
            # E 修复：run.py analyze 的 manifest inputs 应保持相对 root 的 POSIX 路径，
            # 与冻结 analysis_manifest.json 完全一致（不能写成绝对路径）。
            self.assertEqual(committed_manifest["inputs"], temp_manifest["inputs"])
            tables = sorted((out_dir / "tables").glob("d_*.csv"))
            self.assertEqual(15, len(tables))
            for table in tables:
                committed = ROOT / "reports" / "tables" / table.name
                self.assertTrue(committed.is_file(), table.name)
                self.assertEqual(committed.read_bytes(), table.read_bytes(), table.name)

            # figures 子命令只读统计表、重画 6 张图
            code, out, err = _run_cli(
                [
                    "--root",
                    str(ROOT),
                    "--quiet",
                    "figures",
                    "--tables-dir",
                    str(out_dir / "tables"),
                    "--out-dir",
                    str(out_dir / "figures"),
                ]
            )
            self.assertEqual(0, code, err)
            self.assertIn("n=6", out)
            figures = sorted((out_dir / "figures").glob("d*.png"))
            self.assertEqual(6, len(figures))
            for figure in figures:
                self.assertGreater(figure.stat().st_size, 1000)
                self.assertTrue((ROOT / "reports" / "figures" / figure.name).is_file())


class PixelComparisonRegressionTests(unittest.TestCase):
    """回归：RGBA 两图 alpha 相同、RGB 不同时也必须判定为不同（E-BUG-08）。"""

    def test_compare_pixels_detects_rgb_difference_with_same_alpha(self) -> None:
        from PIL import Image

        tools_dir = str(ROOT / "tools")
        sys.path.insert(0, tools_dir)
        try:
            import verify_e_delivery
        finally:
            sys.path.remove(tools_dir)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            same_a = base / "a.png"
            same_b = base / "b.png"
            rgb_changed = base / "changed.png"
            Image.new("RGBA", (8, 8), (10, 20, 30, 255)).save(same_a)
            Image.new("RGBA", (8, 8), (10, 20, 30, 255)).save(same_b)
            changed = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
            changed.putpixel((0, 0), (11, 20, 30, 255))
            changed.save(rgb_changed)

            # 相同图通过；alpha 同为 255、仅一个 RGB 像素变化时必须失败。
            verify_e_delivery.compare_pixels(same_a, same_b)
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    verify_e_delivery.compare_pixels(same_a, rgb_changed)
            self.assertEqual(1, raised.exception.code)


if __name__ == "__main__":
    unittest.main()
