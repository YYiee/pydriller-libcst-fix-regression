"""E：统一命令行入口的单元测试与轻量集成测试。"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import logging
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


def _write_csv(path: Path, header: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


class ParserAndHelperTests(unittest.TestCase):
    def test_help_lists_all_commands(self) -> None:
        text = cli.build_parser().format_help()
        for command in (
            "collect",
            "classify",
            "test-analysis",
            "analyze",
            "figures",
            "pipeline",
            "labeling",
            "doctor",
        ):
            self.assertIn(command, text)

    def test_parse_projects_accepts_known_and_rejects_unknown(self) -> None:
        self.assertEqual(
            ["pytest", "requests", "attrs"], cli._parse_projects("pytest, requests,attrs")
        )
        self.assertEqual(["requests"], cli._parse_projects(["requests", "requests"]))
        with self.assertRaises(cli.CliError) as ctx:
            cli._parse_projects("pytest,unknown")
        self.assertEqual(cli.EXIT_USAGE, ctx.exception.exit_code)
        with self.assertRaises(cli.CliError):
            cli._parse_projects(" , ")

    def test_parse_stages_returns_canonical_order(self) -> None:
        self.assertEqual(
            ["collect", "test-analysis", "analyze"],
            cli._parse_stages("analyze, collect,test-analysis"),
        )
        for bad in ("", "build", "collect,build"):
            with self.assertRaises(cli.CliError):
                cli._parse_stages(bad)

    def test_paths_are_relative_to_root(self) -> None:
        root = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(root / "data" / "raw", cli._resolve_path(root, None, "data/raw"))
        absolute = Path(tempfile.gettempdir()).resolve() / "absolute-out"
        self.assertEqual(absolute, cli._resolve_path(root, str(absolute), "ignored"))

    def test_no_command_prints_help_and_returns_usage(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([])
        self.assertEqual(cli.EXIT_USAGE, code)
        self.assertIn("usage: run.py", out.getvalue())


class ClassifyCommandTests(unittest.TestCase):
    HEADER = ["project", "hash", "message_first_line", "files_changed"]
    ROWS = [
        {
            "project": "pytest",
            "hash": "a" * 40,
            "message_first_line": "Fix crash when parsing an empty file",
            "files_changed": 2,
        },
        {
            "project": "requests",
            "hash": "b" * 40,
            "message_first_line": "Add docs for new option",
            "files_changed": 1,
        },
    ]

    def tearDown(self) -> None:
        logging.getLogger().handlers.clear()

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_classify_rows_and_lf_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "data" / "raw" / "commits.csv"
            _write_csv(source, self.HEADER, self.ROWS)
            target = root / "out" / "classified.csv"
            summary = root / "out" / "classification_summary.csv"
            code, out, _ = self._run(
                [
                    "--root",
                    str(root),
                    "classify",
                    "--output",
                    str(target),
                    "--summary",
                    str(summary),
                ]
            )
            self.assertEqual(0, code)
            self.assertIn("rows=2", out)
            self.assertIn("is_fix=1", out)
            with target.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(["pytest", "requests"], [row["project"] for row in rows])
            self.assertEqual("1", rows[0]["is_fix"])
            self.assertEqual("0", rows[1]["is_fix"])
            self.assertNotIn(b"\r\n", target.read_bytes())
            self.assertNotIn(b"\r\n", summary.read_bytes())
            self.assertTrue(summary.is_file())

    def test_missing_input_returns_input_error_without_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "should-not-exist.csv"
            code, _, err = self._run(
                ["--root", str(root), "classify", "--output", str(target)]
            )
            self.assertEqual(cli.EXIT_INPUT, code)
            self.assertIn("commits.csv", err)
            self.assertFalse(target.exists())

    def test_invalid_projects_is_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            code, _, err = self._run(["--root", td, "collect", "--projects", "nope"])
            self.assertEqual(cli.EXIT_USAGE, code)
            self.assertIn("未知项目", err)


class RunScriptTests(unittest.TestCase):
    def test_run_py_help_without_heavy_dependencies(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "run.py"), "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertIn("fixreg", proc.stdout)


class DoctorTests(unittest.TestCase):
    def tearDown(self) -> None:
        logging.getLogger().handlers.clear()

    @unittest.skipUnless(
        (ROOT / "data" / "processed" / "fix_test_analysis.csv").is_file(),
        "需要冻结数据快照",
    )
    def test_doctor_json_on_frozen_snapshot(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--root", str(ROOT), "--quiet", "doctor", "--json"])
        self.assertEqual(0, code, err.getvalue())
        payload = json.loads(out.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(0, payload["failures"])
        names = {check["name"] for check in payload["checks"]}
        self.assertIn("dependencies", names)
        self.assertIn("C_consistency", names)
        self.assertIn("A_consistency", names)

    def test_doctor_fails_on_missing_data(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["--root", td, "--quiet", "doctor", "--json"])
            self.assertEqual(cli.EXIT_INPUT, code)
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["ok"])
            self.assertTrue(any(c["name"] == "input_files" for c in payload["checks"] if c["status"] == "fail"))


if __name__ == "__main__":
    unittest.main()
