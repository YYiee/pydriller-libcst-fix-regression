from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg.test_analyzer import (  # noqa: E402
    ASSERTION_TYPES,
    OUTPUT_COLUMNS,
    ANALYZER_VERSION,
    FileReadError,
    TestFileModification,
    aggregate_modifications,
    analyze_commits,
    analyze_source,
    compare_sources,
    is_test_path,
)


def diff(before: str, after: str):
    return compare_sources(analyze_source(before), analyze_source(after))


class PathRuleTests(unittest.TestCase):
    def test_test_file_paths(self) -> None:
        for path in (
            "tests/test_a.py",
            "src/pkg/test_b.py",
            "pkg/tests/helpers.py",
            "testing/test_c.py",
            "sub/test_d.py",
            "pkg/tests/unit/test_e.py",
            "foo_test.py",
            "tests\\test_windows.py",
        ):
            with self.subTest(path=path):
                self.assertTrue(is_test_path(path))

    def test_non_test_paths_and_conftest(self) -> None:
        for path in (
            "src/pkg/module.py",
            "tests/conftest.py",
            "conftest.py",
            "docs/test_guide.md",
            "test_helpers.txt",
            "tests/data.json",
        ):
            with self.subTest(path=path):
                self.assertFalse(is_test_path(path))


class AnalyzeSourceTests(unittest.TestCase):
    def test_seven_assertion_types(self) -> None:
        source = '''
import pytest
import numpy.testing as npt
from unittest import mock

def test_all():
    assert left == right
    with pytest.raises(ValueError):
        run()
    with pytest.warns(UserWarning):
        run()
    self.assertEqual(left, right)
    mock.assert_called_once_with(1)
    npt.assert_allclose(left, right)
    self.fail("boom")
'''
        analysis = analyze_source(source)
        self.assertFalse(analysis.parse_fallback)
        self.assertIsNone(analysis.error)
        counts = Counter(item.kind for item in analysis.assertions)
        self.assertEqual(set(counts), set(ASSERTION_TYPES))
        self.assertEqual(7, sum(counts.values()))

    def test_import_aliases_are_resolved(self) -> None:
        source = '''
import pytest as pt
from pytest import raises, warns
from unittest import mock
from numpy.testing import assert_equal

def test_aliases():
    with pt.raises(KeyError):
        pass
    with raises(ValueError):
        pass
    with warns(UserWarning):
        pass
    mock.assert_not_called()
    assert_equal(a, b)
'''
        analysis = analyze_source(source)
        kinds = [item.kind for item in analysis.assertions]
        self.assertEqual(["pytest.raises", "pytest.raises", "pytest.warns", "mock", "numpy.testing"], kinds)

    def test_sync_async_and_nested_test_functions(self) -> None:
        source = '''
def helper():
    pass

class TestGroup:
    def test_sync(self):
        pass

    async def test_async(self):
        pass

    def test_outer(self):
        def test_inner():
            pass
        test_inner()
'''
        names = [item.name for item in analyze_source(source).test_functions]
        self.assertEqual(["test_sync", "test_async", "test_outer", "test_inner"], names)

    def test_assertion_function_context(self) -> None:
        source = '''
assert module_level == 1

def helper():
    self.fail("helper assertion")

def test_one():
    assert value
'''
        analysis = analyze_source(source)
        contexts = [(item.kind, item.function) for item in analysis.assertions]
        self.assertIn(("assert", None), contexts)
        self.assertIn(("fail", "helper"), contexts)
        self.assertIn(("assert", "test_one"), contexts)

    def test_comment_and_whitespace_are_normalized(self) -> None:
        left = analyze_source("def test_a():\n    assert x == 1  # old comment\n")
        right = analyze_source("def test_a():\n    assert   x  ==  1\n")
        self.assertEqual(left.assertions[0].code, right.assertions[0].code)
        result = compare_sources(left, right)
        self.assertEqual((), result.added_assertions)
        self.assertEqual((), result.removed_assertions)

    def test_formatting_only_change_is_not_new_assertion(self) -> None:
        result = diff(
            "def test_a():\n    assert x==1\n",
            "def test_a():\n    assert x == 1\n",
        )
        self.assertEqual((), result.added_assertions)
        self.assertEqual((), result.removed_assertions)

    def test_multiset_diff_for_duplicate_assertions(self) -> None:
        result = diff(
            "def test_a():\n    assert x == 1\n",
            "def test_a():\n    assert x == 1\n    assert x == 1\n",
        )
        self.assertEqual(1, len(result.added_assertions))
        self.assertEqual(0, len(result.removed_assertions))

    def test_assert_message_change_is_not_new_assertion(self) -> None:
        result = diff(
            'def test_a():\n    assert x == 1, "old message"\n',
            'def test_a():\n    assert x == 1, "new message"\n',
        )
        self.assertEqual((), result.added_assertions)
        self.assertEqual((), result.removed_assertions)

    def test_changed_expected_value_counts_as_add_and_remove(self) -> None:
        result = diff(
            "def test_a():\n    assert x == 1\n",
            "def test_a():\n    assert x == 2\n",
        )
        self.assertEqual(1, len(result.added_assertions))
        self.assertEqual(1, len(result.removed_assertions))
        self.assertEqual("x == 2", result.added_assertions[0].code)
        self.assertEqual("x == 1", result.removed_assertions[0].code)

    def test_new_and_removed_test_functions(self) -> None:
        result = diff(
            "def test_old():\n    assert old\n",
            "def test_new():\n    assert new\n",
        )
        self.assertEqual(["test_new"], [item.name for item in result.new_test_functions])
        self.assertEqual(["test_old"], [item.name for item in result.removed_test_functions])

    def test_star_import_does_not_trigger_fallback(self) -> None:
        analysis = analyze_source(
            "from pytest import *\n\ndef test_a():\n    assert x\n"
        )
        self.assertFalse(analysis.parse_fallback)
        self.assertEqual(["test_a"], [item.name for item in analysis.test_functions])
        self.assertEqual(1, len(analysis.assertions))

    def test_python2_syntax_uses_regex_fallback(self) -> None:
        source = '''
from pytest import raises

def test_legacy():
    print "legacy output"
    assert value == 1
    with raises(ValueError):
        pass
    self.assertEquals(a, b)
'''
        analysis = analyze_source(source)
        self.assertTrue(analysis.parse_fallback)
        self.assertIn("ParserSyntaxError", analysis.fallback_reason or "")
        self.assertIsNone(analysis.error)
        self.assertEqual(["test_legacy"], [item.name for item in analysis.test_functions])
        kinds = {item.kind for item in analysis.assertions}
        self.assertTrue({"assert", "pytest.raises", "unittest"} <= kinds)
        self.assertTrue(all(item.line > 0 for item in analysis.assertions))

    def test_empty_source(self) -> None:
        analysis = analyze_source("")
        self.assertEqual((), analysis.test_functions)
        self.assertEqual((), analysis.assertions)
        self.assertFalse(analysis.parse_fallback)

    def test_module_defines_all_output_columns(self) -> None:
        self.assertIn("has_regression_test", OUTPUT_COLUMNS)
        self.assertIn("parse_fallback_files", OUTPUT_COLUMNS)
        self.assertTrue(ANALYZER_VERSION)


class AggregateTests(unittest.TestCase):
    def test_no_test_changes(self) -> None:
        result = aggregate_modifications([])
        self.assertFalse(result.has_test_changes)
        self.assertFalse(result.has_regression_test)
        self.assertTrue(result.analysis_complete)

    def test_test_change_without_new_assertion(self) -> None:
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_a.py",
                    change_type="MODIFY",
                    before=analyze_source("def test_a():\n    pass\n"),
                    after=analyze_source("def test_a():\n    # comment only\n    pass\n"),
                )
            ]
        )
        self.assertTrue(result.has_test_changes)
        self.assertEqual(0, result.added_assertions)
        self.assertFalse(result.has_regression_test)

    def test_new_assertion_marks_regression(self) -> None:
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_a.py",
                    change_type="MODIFY",
                    before=analyze_source("def test_a():\n    pass\n"),
                    after=analyze_source("def test_a():\n    assert x\n"),
                )
            ]
        )
        self.assertTrue(result.has_new_assertion)
        self.assertTrue(result.has_regression_test)
        detail = result.added_assertion_details[0]
        self.assertEqual("tests/test_a.py", detail["file"])
        self.assertEqual("test_a", detail["function"])
        self.assertGreater(detail["line"], 0)

    def test_new_test_function_marks_regression(self) -> None:
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_a.py",
                    change_type="MODIFY",
                    before=analyze_source("def test_a():\n    assert a\n"),
                    after=analyze_source("def test_a():\n    assert a\ndef test_b():\n    pass\n"),
                )
            ]
        )
        self.assertEqual(1, result.new_test_functions)
        self.assertTrue(result.has_regression_test)

    def test_fallback_and_missing_file_are_recorded(self) -> None:
        fallback = analyze_source("def test_old():\n    print 'x'\n    assert value\n")
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_old.py",
                    change_type="MODIFY",
                    before=fallback,
                    after=fallback,
                ),
                TestFileModification(
                    path="tests/test_missing.py",
                    change_type="MODIFY",
                    old_path="tests/test_old_name.py",
                    errors=(
                        FileReadError(
                            side="before",
                            path="tests/test_old_name.py",
                            message="missing parent blob",
                        ),
                    ),
                ),
            ]
        )
        self.assertEqual(("tests/test_old.py",), result.parse_fallback_files)
        self.assertEqual(("tests/test_old_name.py",), result.parse_error_files)
        self.assertEqual(1, result.n_test_files_analyzed)
        self.assertFalse(result.analysis_complete)

    def test_incomplete_modification_does_not_create_false_added_assertions(self) -> None:
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_a.py",
                    change_type="MODIFY",
                    before=None,
                    after=analyze_source("def test_a():\n    assert x\n"),
                    errors=(
                        FileReadError(
                            side="before",
                            path="tests/test_a.py",
                            message="missing parent blob",
                        ),
                    ),
                )
            ]
        )
        self.assertEqual(0, result.added_assertions)
        self.assertFalse(result.has_regression_test)
        self.assertFalse(result.analysis_complete)

    def test_rename_evidence_uses_old_and_new_paths(self) -> None:
        result = aggregate_modifications(
            [
                TestFileModification(
                    path="tests/test_new.py",
                    old_path="tests/test_old.py",
                    change_type="RENAME",
                    before=analyze_source("def test_a():\n    assert old\n"),
                    after=analyze_source("def test_a():\n    assert new\n"),
                )
            ]
        )
        self.assertEqual("tests/test_new.py", result.added_assertion_details[0]["file"])
        self.assertEqual("tests/test_old.py", result.removed_assertion_details[0]["file"])


class CommitAnalysisEndToEndTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "需要 git 才能运行端到端测试")
    def test_analyze_commits_from_mini_repository(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repos" / "mini"
            repo.mkdir(parents=True)
            self._git(repo, "init", "-q")
            self._git(repo, "config", "user.name", "Test")
            self._git(repo, "config", "user.email", "test@example.com")
            test_file = repo / "tests" / "test_a.py"
            test_file.parent.mkdir()
            test_file.write_text("def test_a():\n    assert x == 1\n", encoding="utf-8")
            self._git(repo, "add", "tests/test_a.py")
            self._git(repo, "commit", "-qm", "first")
            first = self._git(repo, "rev-parse", "HEAD")

            test_file.write_text(
                "def test_a():\n    assert x == 1\n\n"
                "def test_b():\n    assert y == 2\n",
                encoding="utf-8",
            )
            self._git(repo, "add", "tests/test_a.py")
            self._git(repo, "commit", "-qm", "second")
            second = self._git(repo, "rev-parse", "HEAD")

            classified = root / "commits_classified.csv"
            with classified.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(
                    [
                        "project",
                        "hash",
                        "is_fix",
                        "fix_confidence",
                        "classifier_version",
                        "num_parents",
                    ]
                )
                writer.writerow(["mini", first, "0", "high", "b-test", "0"])
                writer.writerow(["mini", second, "1", "medium", "b-test", "1"])

            changes = root / "file_changes.csv"
            with changes.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(
                    ["project", "hash", "path", "old_path", "change_type", "is_test"]
                )
                writer.writerow(["mini", first, "tests/test_a.py", "", "ADD", "1"])
                writer.writerow(["mini", second, "tests/test_a.py", "", "MODIFY", "1"])

            output = root / "out.csv"
            rows = analyze_commits(
                classified_path=classified,
                file_changes_path=changes,
                repos_root=root / "repos",
                output_path=output,
                scope="fix",
            )
            self.assertEqual(1, len(rows))
            row = rows[0]
            self.assertEqual(second, row["hash"])
            self.assertEqual("1", row["has_test_changes"])
            self.assertEqual("1", row["new_test_functions"])
            self.assertEqual("1", row["has_new_assertion"])
            self.assertEqual("1", row["has_regression_test"])
            self.assertEqual("1", row["analysis_complete"])
            self.assertEqual(1, len(json.loads(row["added_assertion_details"])))

            all_rows = analyze_commits(
                classified_path=classified,
                file_changes_path=changes,
                repos_root=root / "repos",
                output_path=root / "all.csv",
                scope="all",
            )
            self.assertEqual(2, len(all_rows))
            self.assertEqual(["0", "1"], [item["is_fix"] for item in all_rows])

    def _git(self, repo: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        )
        return proc.stdout.strip()


if __name__ == "__main__":
    unittest.main()
