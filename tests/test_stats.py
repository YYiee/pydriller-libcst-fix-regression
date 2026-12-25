"""D 统计模块的单元与集成测试。"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg.stats import (  # noqa: E402
    ANALYSIS_VERSION,
    PROJECT_ORDER,
    TABLE_FILENAMES,
    AnalysisInputError,
    _require_unique_key,
    _validate_c_table,
    _wilson,
    build_tables,
    holm_adjust,
    load_data,
    load_test3_reference,
    render_summary,
    run_analysis,
)

_CACHE = None


def fixture():
    global _CACHE
    if _CACHE is None:
        data = load_data()
        reference = load_test3_reference(ROOT / "data/processed/d_test3_reference.csv", data.classified)
        tables = build_tables(data, reference)
        _CACHE = (data, reference, tables)
    return _CACHE


class WilsonHolmTests(unittest.TestCase):
    def test_wilson_primary_interval(self):
        low, high = _wilson(818, 1963)
        self.assertAlmostEqual(low, 0.3950829297, places=7)
        self.assertAlmostEqual(high, 0.4386606603, places=7)

    def test_wilson_boundaries_and_empty(self):
        low, high = _wilson(0, 10)
        self.assertEqual(low, 0.0)
        self.assertGreater(high, 0.0)
        low, high = _wilson(10, 10)
        self.assertEqual(high, 1.0)
        self.assertLess(low, 1.0)
        low, high = _wilson(0, 0)
        self.assertTrue(math.isnan(low) and math.isnan(high))

    def test_holm_adjust(self):
        adjusted = holm_adjust([0.01, 0.04, 0.03])
        self.assertEqual([round(float(x), 6) for x in adjusted], [0.03, 0.06, 0.06])
        adjusted = holm_adjust([0.5, 0.9])
        self.assertEqual([round(float(x), 6) for x in adjusted], [1.0, 1.0])

    def test_reject_duplicate_key(self):
        data, _, _ = fixture()
        bad = data.classified.iloc[:2].copy()
        bad.loc[bad.index[1], "hash"] = bad.loc[bad.index[0], "hash"]
        with self.assertRaises(AnalysisInputError):
            _require_unique_key(bad, "bad")

    def test_reject_inconsistent_c_formula(self):
        data, _, _ = fixture()
        bad = data.analysis.iloc[[0]].copy()
        bad["has_regression_test"] = 1 - bad["has_regression_test"]
        with self.assertRaises(AnalysisInputError):
            _validate_c_table(bad)


class FrozenInputTests(unittest.TestCase):
    def test_sample_and_overall(self):
        data, _, tables = fixture()
        self.assertEqual(ANALYSIS_VERSION, "d-stats-1.0.0")
        self.assertEqual(len(data.raw_commits), 20114)
        self.assertEqual(len(data.analysis), 1963)
        self.assertEqual(len(data.frame), 1963)
        self.assertEqual(int(data.frame["y"].sum()), 818)
        self.assertEqual(int((data.frame["src_churn"] == 0).sum()), 476)
        self.assertEqual(int((data.frame["n_file_change_rows"] == 0).sum()), 1)
        self.assertEqual(int(data.frame["has_test_changes"].sum()), 1114)
        self.assertEqual(int(data.frame["new_test_functions"].sum()), 1161)
        self.assertEqual(int(data.frame["added_assertions"].sum()), 2187)
        self.assertEqual(data.coverage["complete_year_end"], 2025)

        overall = tables["overall"].set_index("metric")
        self.assertEqual(int(overall.loc["has_regression_test", "numerator"]), 818)
        self.assertEqual(int(overall.loc["has_regression_test", "denominator"]), 1963)
        self.assertAlmostEqual(float(overall.loc["has_regression_test", "rate"]), 818 / 1963)
        self.assertEqual(int(overall.loc["has_test_changes", "numerator"]), 1114)

    def test_components_and_assertions_are_consistent(self):
        _, _, tables = fixture()
        components = tables["components"]
        self.assertEqual(int(components["n"].sum()), 1963)
        self.assertEqual(int(components.loc[components["is_regression_test"] == 1, "n"].sum()), 818)
        at = tables["assertion_types"]
        self.assertEqual(len(at), 28)
        self.assertEqual(set(at["scope"]), {"all", "pytest", "requests", "attrs"})
        self.assertEqual(set(at["assertion_type"]), {
            "assert", "pytest.raises", "pytest.warns", "unittest", "mock", "numpy.testing", "fail"
        })
        for scope in at["scope"].unique():
            part = at.loc[at["scope"] == scope]
            self.assertAlmostEqual(float(part["share_of_added_assertions"].sum()), 1.0, places=10)
            self.assertEqual(int(part["added_assertions"].sum()),
                             int(part["total_added_assertions"].iloc[0]))
        all_types = at.loc[at["scope"] == "all"].set_index("assertion_type")
        self.assertEqual(int(all_types.loc["assert", "added_assertions"]), 1939)
        self.assertEqual(int(all_types.loc["pytest.raises", "added_assertions"]), 167)
        self.assertEqual(int(all_types.loc["unittest", "added_assertions"]), 62)

    def test_annual_and_project_counts(self):
        data, _, tables = fixture()
        annual = tables["annual"]
        self.assertEqual(len(annual), 80)
        self.assertEqual(int(annual.loc[annual["scope"] == "all", "total_commits"].sum()), 20114)
        self.assertEqual(int(annual.loc[annual["scope"] == "all", "fix_candidates"].sum()), 1963)
        self.assertEqual(int(annual.loc[annual["scope"] == "all", "regression_tests"].sum()), 818)
        self.assertEqual(int(annual.loc[annual["year"] == 2026, "is_complete_year"].sum()), 0)
        self.assertEqual(int(annual.loc[annual["year"] < 2026, "is_complete_year"].sum()), 76)
        for scope in PROJECT_ORDER:
            self.assertEqual(int(annual.loc[annual["scope"] == scope, "total_commits"].sum()),
                             int((data.classified["project"] == scope).sum()))
        ps = tables["project_summary"].set_index("scope")
        self.assertEqual(int(ps.loc["all", "fix_candidates"]), 1963)
        self.assertEqual(int(ps.loc["requests", "regression_tests"]), 77)
        self.assertAlmostEqual(float(ps.loc["requests", "regression_rate"]), 77 / 397)
        self.assertAlmostEqual(float(ps.loc["all", "regression_given_test_changes"]), 818 / 1114)

    def test_project_tests_and_size(self):
        _, _, tables = fixture()
        tests = tables["project_tests"].set_index("analysis_population")
        self.assertAlmostEqual(float(tests.loc["all_fix_candidates", "statistic"]), 101.5912597759129, places=8)
        self.assertLess(float(tests.loc["all_fix_candidates", "p_value"]), 1e-20)
        self.assertGreater(float(tests.loc["test_changing_subset", "p_value"]), 0.05)
        q = tables["size_quartiles"].set_index("size_group")
        self.assertEqual(list(q.index), ["no_source_change", "Q1", "Q2", "Q3", "Q4"])
        self.assertEqual(int(q["n"].sum()), 1963)
        self.assertEqual(int(q["regression_tests"].sum()), 818)
        self.assertTrue(float(q.loc["Q1", "regression_rate"]) < float(q.loc["Q4", "regression_rate"]))
        self.assertEqual(int(q.loc["Q4", "src_churn_min"]), 19)
        self.assertEqual(int(q.loc["Q4", "src_churn_max"]), 613)


class ModelAndSensitivityTests(unittest.TestCase):
    def test_logistic_models(self):
        _, _, tables = fixture()
        m = tables["logistic_models"].set_index(["model_id", "term"])
        self.assertEqual(len(tables["logistic_models"]), 40)
        self.assertLess(float(m.loc[("fix_share_trend_project", "year_c"), "odds_ratio"]), 1.0)
        self.assertGreater(float(m.loc[("regression_rate_trend_project", "year_c"), "odds_ratio"]), 1.0)
        self.assertAlmostEqual(float(m.loc[("regression_rate_trend_project", "year_c"), "odds_ratio"]),
                               1.0277711621, places=7)
        self.assertAlmostEqual(float(m.loc[("regression_rate_trend_project_size", "year_c"), "p_value"]),
                               0.1020346326, places=6)
        self.assertGreater(float(m.loc[("regression_rate_project_adjusted", "is_pytest"), "odds_ratio"]), 1.0)
        self.assertGreater(float(m.loc[("regression_rate_project_adjusted", "is_attrs"), "odds_ratio"]), 1.0)
        self.assertAlmostEqual(float(m.loc[("regression_rate_size_continuous_positive", "log2_source_churn"), "odds_ratio"]),
                               1.32941, places=4)
        rows = tables["logistic_models"]
        for _, row in rows.iterrows():
            self.assertAlmostEqual(float(row["odds_ratio"]), math.exp(float(row["coefficient"])), places=10)
            self.assertLess(float(row["ci_low"]), float(row["odds_ratio"]))
            self.assertGreater(float(row["ci_high"]), float(row["odds_ratio"]))

    def test_sensitivity_relationships(self):
        _, _, tables = fixture()
        s = tables["sensitivity"].set_index("analysis_id")
        self.assertEqual(int(s.loc["primary_all_candidates", "n"]), 1963)
        self.assertEqual(int(s.loc["primary_all_candidates", "events"]), 818)
        self.assertEqual(int(s.loc["high_confidence_only", "n"]), 286)
        self.assertEqual(int(s.loc["exclude_parse_fallback", "n"]), 1868)
        self.assertEqual(int(s.loc["exclude_2026_partial_year", "n"]), 1864)
        self.assertEqual(int(s.loc["exclude_zero_source_churn", "n"]), 1487)
        self.assertAlmostEqual(float(s.loc["exclude_zero_source_churn", "rate"]), 741 / 1487)
        self.assertAlmostEqual(float(s.loc["has_test_changes_broad", "rate"]), 1114 / 1963)
        self.assertAlmostEqual(float(s.loc["regression_given_test_changes", "rate"]), 818 / 1114)
        self.assertTrue(float(s.loc["high_confidence_only", "rate"]) > float(s.loc["primary_all_candidates", "rate"]))

    def test_test3_reference_and_outcome_slice(self):
        _, _, tables = fixture()
        c = tables["test3_confusion"].iloc[0]
        self.assertEqual((int(c["n"]), int(c["tp"]), int(c["fp"]), int(c["fn"]), int(c["tn"])),
                         (300, 19, 11, 21, 249))
        self.assertAlmostEqual(float(c["precision"]), 19 / 30)
        self.assertAlmostEqual(float(c["recall"]), 19 / 40)
        self.assertAlmostEqual(float(c["f1"]), 38 / 70)
        t3 = tables["test3_outcome"].set_index("analysis_id")
        self.assertEqual(int(t3.loc["test3_predicted_positive_all", "n"]), 30)
        self.assertEqual(int(t3.loc["test3_predicted_positive_all", "regression_tests"]), 19)
        self.assertEqual(int(t3.loc["test3_reference_positive_tp", "n"]), 19)
        self.assertEqual(int(t3.loc["test3_reference_positive_tp", "regression_tests"]), 15)
        self.assertEqual(int(t3.loc["test3_reference_negative_fp", "n"]), 11)
        self.assertEqual(int(t3.loc["test3_reference_negative_fp", "regression_tests"]), 4)
        comparison = tables["test3_outcome_test"].iloc[0]
        self.assertAlmostEqual(float(comparison["odds_ratio_fisher"]), 6.5625)
        self.assertAlmostEqual(float(comparison["p_value"]), 0.0465027559, places=9)
        self.assertAlmostEqual(float(comparison["difference_pp"]), (15 / 19 - 4 / 11) * 100)


class PipelineTests(unittest.TestCase):
    def test_run_analysis_writes_expected_outputs(self):
        _, _, expected = fixture()
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "reports"
            result = run_analysis(out_dir=out, make_figures=False)
            for filename in TABLE_FILENAMES.values():
                path = out / "tables" / filename
                self.assertTrue(path.is_file(), path)
            self.assertTrue((out / "summary.md").is_file())
            manifest = json.loads((out / "analysis_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["analysis_version"], ANALYSIS_VERSION)
            self.assertEqual(len([x for x in manifest["outputs"] if x["kind"] == "table"]), 15)
            self.assertIn("analysis_complete=1", manifest["parameters"]["primary_denominator"])
            summary = (out / "summary.md").read_text(encoding="utf-8")
            self.assertIn("818/1963 = 41.67%", summary)
            self.assertIn("高规则置信度", summary)
            self.assertNotIn("p0.", summary)
            self.assertEqual(summary, render_summary(expected, fixture()[0]))


if __name__ == "__main__":
    unittest.main()
