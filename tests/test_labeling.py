from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fixreg.labeling import (  # noqa: E402
    BLIND_COLUMNS,
    DEFAULT_SEED,
    RATER_IDS,
    SET_ORDER,
    _apportion,
    agreement_from_rater_files,
    build_labeling_materials,
    draft_consensus,
    draw_samples,
    evaluate_files,
    fleiss_kappa,
    labeling_status,
    metrics_from_labels,
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _synthetic_classified() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    # 各项目配额需支持 pilot + dev/test1/test2 及最终抽样。
    specs = {"attrs": 260, "pytest": 900, "requests": 480}
    for project, n in specs.items():
        for i in range(n):
            if i < 10:
                label, confidence = "1", "high"
            elif i < 35:
                label, confidence = "1", "medium"
            elif i < 55:
                label, confidence = "0", "low"
            else:
                label, confidence = "0", "medium"
            digest = hashlib.sha1(f"{project}-{i}".encode()).hexdigest()
            rows.append({
                "project": project,
                "hash": digest,
                "author_date": f"20{10 + i % 15:02d}-01-02T03:04:05+00:00",
                "message": f"Synthetic commit {project} {i}",
                "message_first_line": f"Synthetic commit {project} {i}",
                "is_fix": label,
                "fix_score": "4" if label == "1" else "0",
                "fix_confidence": confidence,
                "fix_evidence": "[]",
                "noise_evidence": "[]",
                "classifier_version": "test-1.0",
            })
    return rows


class SamplingTests(unittest.TestCase):
    def test_largest_remainder(self) -> None:
        allocation = _apportion({"a": 3, "b": 2}, 5)
        self.assertEqual({"a": 3, "b": 2}, allocation)
        allocation = _apportion({"a": 13366, "b": 4885, "c": 1863}, 300)
        self.assertEqual(300, sum(allocation.values()))
        self.assertEqual({"a": 199, "b": 73, "c": 28}, allocation)

    def test_draw_is_deterministic_disjoint_and_balanced(self) -> None:
        rows = _synthetic_classified()
        first = draw_samples(rows, seed=DEFAULT_SEED)
        second = draw_samples(rows, seed=DEFAULT_SEED)
        self.assertEqual({k: [r["hash"] for r in v] for k, v in first.items()},
                         {k: [r["hash"] for r in v] for k, v in second.items()})
        self.assertEqual({"pilot": 45, "dev": 60, "test1": 60, "test2": 60, "test3": 300},
                         {k: len(v) for k, v in first.items()})
        all_hashes = [r["hash"] for values in first.values() for r in values]
        self.assertEqual(len(all_hashes), len(set(all_hashes)))
        for name in ("pilot", "dev", "test1", "test2"):
            self.assertEqual({"attrs": 15 if name == "pilot" else 20,
                              "pytest": 15 if name == "pilot" else 20,
                              "requests": 15 if name == "pilot" else 20},
                             dict(Counter(r["project"] for r in first[name])))
        # 最终集不按预测结果富集，300 条中正类大致为总体比例。
        positives = sum(r["is_fix"] == "1" for r in first["test3"])
        self.assertGreater(positives, 0)
        self.assertLess(positives, 120)

    def test_insufficient_quota_is_not_silently_ignored(self) -> None:
        rows = _synthetic_classified()
        attrs = [r for r in rows if r["project"] == "attrs"]
        with self.assertRaises(ValueError):
            draw_samples(attrs)


class MaterialTests(unittest.TestCase):
    def test_build_sheets_no_leakage_equal_workload(self) -> None:
        with TemporaryDirectory(dir=ROOT / "tests") as tmp:
            root = Path(tmp)
            classified = root / "classified.csv"
            rows = _synthetic_classified()
            _write_csv(classified, list(rows[0]), rows)
            labels = root / "labels"
            manifest = build_labeling_materials(classified, labels, seed=DEFAULT_SEED)
            self.assertEqual(525, manifest["total_unique"])
            self.assertEqual({"rater_1": 141, "rater_2": 141, "rater_3": 141, "rater_4": 141, "rater_5": 141},
                             manifest["judgments_per_rater"])
            for set_name in SET_ORDER:
                with (labels / f"{set_name}_blind.csv").open(encoding="utf-8", newline="") as fh:
                    reader = csv.DictReader(fh)
                    blind = list(reader)
                    self.assertEqual(BLIND_COLUMNS, reader.fieldnames)
                with (labels / f"{set_name}_key.csv").open(encoding="utf-8", newline="") as fh:
                    key = list(csv.DictReader(fh))
                self.assertEqual(len(blind), len(key))
                self.assertEqual([r["sample_id"] for r in blind], [r["sample_id"] for r in key])
                for row in blind:
                    self.assertNotIn("is_fix", row)
                    self.assertNotIn("rule_label", row)
            for rater in RATER_IDS:
                with (labels / f"manual_labels_{rater}.csv").open(encoding="utf-8", newline="") as fh:
                    assigned = list(csv.DictReader(fh))
                self.assertEqual(141, len(assigned))
                self.assertEqual({"pilot": 45, "dev": 12, "test1": 12, "test2": 12, "test3": 60},
                                 dict(Counter(r["set"] for r in assigned)))
                self.assertTrue(all(r["manual_label"] == "" for r in assigned))
            status = labeling_status(labels)
            self.assertEqual(25, len(status))
            self.assertEqual(141 * 5, sum(int(r["assigned"]) for r in status))
            self.assertEqual(141 * 5, sum(int(r["blank"]) for r in status))


class MetricTests(unittest.TestCase):
    def test_binary_metrics(self) -> None:
        pred = {f"s{i}": value for i, value in enumerate([1, 1, 1, 0, 0, 0, 0, 0, 0, 0])}
        gold = {f"s{i}": value for i, value in enumerate([1, 1, 0, 1, 0, 0, 0, 0, 0, 0])}
        result = metrics_from_labels(pred, gold)
        self.assertEqual((2, 1, 1, 6), (result["tp"], result["fp"], result["fn"], result["tn"]))
        self.assertAlmostEqual(2 / 3, result["precision"])
        self.assertAlmostEqual(2 / 3, result["recall"])
        self.assertAlmostEqual(2 / 3, result["f1"])
        self.assertAlmostEqual(0.8, result["accuracy"])

    def test_missing_gold_is_an_error_when_called_directly(self) -> None:
        with self.assertRaises(ValueError):
            metrics_from_labels({"a": 1, "b": 0}, {"a": 1})

    def test_fleiss_perfect_and_imperfect(self) -> None:
        perfect = [[0, 0, 0], [1, 1, 1], [1, 1, 1], [0, 0, 0]]
        result = fleiss_kappa(perfect)
        self.assertAlmostEqual(1.0, result["fleiss_kappa"])
        self.assertAlmostEqual(1.0, result["percent_agreement"])
        imperfect = [[0, 0, 1], [0, 1, 1], [1, 1, 1], [0, 0, 0]]
        result = fleiss_kappa(imperfect)
        self.assertGreater(float(result["fleiss_kappa"]), -1.0)
        self.assertLess(float(result["fleiss_kappa"]), 1.0)

    def test_agreement_excludes_uncertain_and_reports_it(self) -> None:
        with TemporaryDirectory(dir=ROOT / "tests") as tmp:
            root = Path(tmp)
            for rater in RATER_IDS:
                _write_csv(root / f"manual_labels_{rater}.csv",
                           ["sample_id", "set", "annotator_id", "manual_label", "label_note", "needs_discussion"],
                           [
                               {"sample_id": "P-001", "set": "pilot", "annotator_id": rater, "manual_label": "1", "label_note": "", "needs_discussion": ""},
                               {"sample_id": "P-002", "set": "pilot", "annotator_id": rater, "manual_label": "0", "label_note": "", "needs_discussion": ""},
                               {"sample_id": "P-003", "set": "pilot", "annotator_id": rater, "manual_label": "uncertain" if rater == "rater_1" else "1", "label_note": "", "needs_discussion": ""},
                           ])
            result = agreement_from_rater_files(root)
            self.assertEqual(2, result["n_items"])
            self.assertEqual(1, result["n_with_uncertain"])
            self.assertAlmostEqual(1.0, result["fleiss_kappa"])
            summary = draft_consensus(root)
            self.assertEqual({"total": 3, "accepted": 2, "queued_for_adjudication": 1}, summary)
            with (root / "manual_labels_draft.csv").open(encoding="utf-8", newline="") as fh:
                draft = {r["sample_id"]: r for r in csv.DictReader(fh)}
            self.assertEqual("1", draft["P-001"]["manual_label"])
            self.assertEqual("", draft["P-003"]["manual_label"])
            with (root / "adjudication_queue.csv").open(encoding="utf-8", newline="") as fh:
                queue = list(csv.DictReader(fh))
            self.assertEqual(["P-003"], [r["sample_id"] for r in queue])
            self.assertEqual("uncertain_or_blank", queue[0]["queue_reason"])

    def test_evaluate_files_partial_labels_and_orientation(self) -> None:
        with TemporaryDirectory(dir=ROOT / "tests") as tmp:
            root = Path(tmp)
            key = root / "test3_key.csv"
            labels = root / "manual_labels.csv"
            out = root / "validation_test3_metrics.csv"
            _write_csv(key, ["sample_id", "set", "rule_label", "classifier_version"], [
                {"sample_id": "T3-001", "set": "test3", "rule_label": "1", "classifier_version": "v"},
                {"sample_id": "T3-002", "set": "test3", "rule_label": "1", "classifier_version": "v"},
                {"sample_id": "T3-003", "set": "test3", "rule_label": "0", "classifier_version": "v"},
                {"sample_id": "T3-004", "set": "test3", "rule_label": "0", "classifier_version": "v"},
            ])
            _write_csv(labels, ["sample_id", "set", "manual_label", "label_note"], [
                {"sample_id": "T3-001", "set": "test3", "manual_label": "1", "label_note": ""},
                {"sample_id": "T3-002", "set": "test3", "manual_label": "0", "label_note": ""},
                {"sample_id": "T3-003", "set": "test3", "manual_label": "1", "label_note": ""},
                {"sample_id": "T3-004", "set": "test3", "manual_label": "0", "label_note": ""},
            ])
            result = evaluate_files(labels, key, out)
            self.assertEqual((1, 1, 1, 1), (result["tp"], result["fp"], result["fn"], result["tn"]))
            self.assertAlmostEqual(0.5, result["accuracy"])
            self.assertTrue(out.exists())
            # 清空一条后应只评估剩余已填样本并报告缺失。
            with labels.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            rows[-1]["manual_label"] = ""
            _write_csv(labels, ["sample_id", "set", "manual_label", "label_note"], rows)
            result = evaluate_files(labels, key, out)
            self.assertEqual(3, result["n_labeled"])
            self.assertEqual(1, result["n_missing_or_nonbinary"])


if __name__ == "__main__":
    unittest.main()
