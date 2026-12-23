from __future__ import annotations

import csv
import json
import sys
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fixreg.commit_classifier import (  # noqa: E402
    CLASSIFIER_VERSION,
    OUTPUT_COLUMNS,
    classify_csv,
    classify_message,
    classify_row,
)


class ClassifierRuleTests(unittest.TestCase):
    def test_clear_runtime_crash_is_fix(self) -> None:
        result = classify_message("Fix crash when parsing an empty file")
        self.assertEqual(1, result.is_fix)
        self.assertIn("FIX_VERB", {e.rule_id for e in result.fix_evidence})
        self.assertIn("HARD_DEFECT_TERM", {e.rule_id for e in result.fix_evidence})
        self.assertIn(result.fix_confidence, {"medium", "high"})

    def test_issue_reference_alone_is_not_enough(self) -> None:
        # Feature Request 也会被 close；issue 编号只加分，不单独判正类。
        result = classify_message("Closes #67")
        self.assertEqual(0, result.is_fix)
        self.assertEqual("low", result.fix_confidence)
        self.assertIn("ISSUE_RESOLUTION", {e.rule_id for e in result.fix_evidence})

    def test_fix_issue_is_positive_with_supporting_evidence(self) -> None:
        result = classify_message("Fix issue #42 in config loader")
        self.assertEqual(1, result.is_fix)
        ids = {e.rule_id for e in result.fix_evidence}
        self.assertIn("FIX_VERB", ids)
        self.assertIn("ISSUE_RESOLUTION", ids)

    def test_docs_typo_and_link_are_not_fix(self) -> None:
        for title in (
            "Fix typo in documentation",
            "Fix broken link in README",
            "docs: fix wrong example",
            "Style fix",
        ):
            with self.subTest(title=title):
                result = classify_message(title)
                self.assertEqual(0, result.is_fix)
                self.assertTrue(result.noise_evidence)
                self.assertEqual("high", result.fix_confidence)

    def test_test_only_and_lint_are_not_fix(self) -> None:
        for title in (
            "Fix flaky tests",
            "Fix test_no_warnings for new pytest",
            "Fix flake8 errors",
            "Fix unused imports",
            "Fix build on Windows",
        ):
            with self.subTest(title=title):
                self.assertEqual(0, classify_message(title).is_fix)

    def test_revert_is_veto_even_if_quoted_title_looks_like_fix(self) -> None:
        result = classify_message('Revert "Fix crash in parser" (#123)')
        self.assertEqual(0, result.is_fix)
        self.assertIn("VETO_REVERT", {e.rule_id for e in result.noise_evidence})
        # 被回退的原标题仍作为透明证据保留，但否决规则不能被分数覆盖。
        self.assertTrue(result.fix_evidence)

    def test_multiword_false_positive_guards(self) -> None:
        for title in (
            "Improve fixture prefix handling",
            "Update the postfix expression parser",
            "Add a suffix option",
        ):
            with self.subTest(title=title):
                result = classify_message(title)
                self.assertEqual(0, result.is_fix)
                self.assertNotIn("FIX_VERB", {e.rule_id for e in result.fix_evidence})

    def test_parenthesized_fix_does_not_drive_prediction(self) -> None:
        result = classify_message("Support a new option (fixes #12)")
        self.assertEqual(0, result.is_fix)
        self.assertNotIn("FIX_VERB", {e.rule_id for e in result.fix_evidence})

    def test_correct_as_adjective_inside_sentence_is_not_verb(self) -> None:
        result = classify_message("Require py>=1.8.2 so we can rely on correct hash() on Windows")
        self.assertEqual(0, result.is_fix)
        self.assertNotIn("CORRECTIVE_VERB", {e.rule_id for e in result.fix_evidence})

    def test_imperative_correct_can_be_fix(self) -> None:
        result = classify_message("Correctly handle zero length command-line arguments")
        self.assertEqual(1, result.is_fix)
        self.assertIn("CORRECTIVE_VERB", {e.rule_id for e in result.fix_evidence})

    def test_fix_verb_without_defect_word_is_medium_not_high(self) -> None:
        result = classify_message("Fix cfg handling")
        self.assertEqual(1, result.is_fix)
        self.assertEqual("medium", result.fix_confidence)

    def test_empty_message_is_not_fix(self) -> None:
        result = classify_message(" \n\t")
        self.assertEqual((0, 0, "low"), (result.is_fix, result.fix_score, result.fix_confidence))
        self.assertFalse(result.fix_evidence)

    def test_row_appends_fields_and_keeps_original(self) -> None:
        original = {"project": "pytest", "hash": "a" * 40, "message_first_line": "Fix crash on startup"}
        row = classify_row(original)
        self.assertEqual("pytest", row["project"])
        self.assertEqual("a" * 40, row["hash"])
        for name in OUTPUT_COLUMNS:
            self.assertIn(name, row)
        self.assertEqual(CLASSIFIER_VERSION, row["classifier_version"])
        evidence = json.loads(row["fix_evidence"])
        self.assertEqual("message_first_line", evidence[0]["field"])
        self.assertTrue(evidence[0]["span"])


class ClassifierIOTests(unittest.TestCase):
    def test_csv_roundtrip_is_deterministic_and_preserves_input(self) -> None:
        with TemporaryDirectory(dir=ROOT / "tests") as tmp:
            root = Path(tmp)
            src = root / "commits.csv"
            out = root / "classified.csv"
            summary = root / "summary.csv"
            with src.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=["project", "hash", "message_first_line"])
                writer.writeheader()
                writer.writerows([
                    {"project": "pytest", "hash": "1" * 40, "message_first_line": "Fix crash when parsing"},
                    {"project": "attrs", "hash": "2" * 40, "message_first_line": "Fix typo in docs"},
                    {"project": "requests", "hash": "3" * 40, "message_first_line": "Add timeout support"},
                ])
            original_bytes = src.read_bytes()
            counts = classify_csv(src, out, summary)
            first = out.read_bytes()
            classify_csv(src, out, summary)
            self.assertEqual(first, out.read_bytes())
            self.assertEqual(original_bytes, src.read_bytes())
            self.assertEqual(3, sum(counts.values()))
            with out.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(["1", "0", "0"], [r["is_fix"] for r in rows])
            with summary.open("r", encoding="utf-8", newline="") as fh:
                summary_rows = list(csv.DictReader(fh))
            self.assertEqual(3, sum(int(r["n"]) for r in summary_rows))

    def test_refuses_already_classified_input(self) -> None:
        with TemporaryDirectory(dir=ROOT / "tests") as tmp:
            src = Path(tmp) / "already.csv"
            with src.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=["message_first_line", "is_fix"])
                writer.writeheader()
                writer.writerow({"message_first_line": "Fix crash", "is_fix": "1"})
            with self.assertRaises(ValueError):
                classify_csv(src, Path(tmp) / "out.csv")


if __name__ == "__main__":
    unittest.main()
