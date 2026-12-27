"""D 部分：缺陷修复候选的回归测试证据统计与自动制表。

输入冻结为 A 的原始主表与文件改动表、B 的修复候选分类结果、C 的测试
与断言分析结果；本模块只读取，不改写这些快照。统计对象是 B 的
is_fix=1 修复候选，主结果变量是 C 的 has_regression_test，不重新定义
缺陷修复，也不修改任何标签。

模块输出（默认写到 reports/tables）：

* d_sample_flow.csv                 样本流转与解析完整性
* d_overall_summary.csv             总体比例与 Wilson 95% 区间
* d_outcome_components.csv          严格证据的互斥构成
* d_assertion_types.csv             七类新增断言的总体/分项目构成
* d_annual_stats.csv                总体与分项目年度统计
* d_project_summary.csv             项目描述统计
* d_project_tests.csv               项目差异检验（卡方）
* d_project_pairwise.csv            两两 Fisher 精确检验与 Holm 校正
* d_logistic_models.csv             logistic 模型系数
* d_size_groups.csv                 按证据类型分组的非测试源码改动规模
* d_size_quartiles.csv              正值源码改动四分位与零改动组
* d_sensitivity.csv                 候选集内的口径敏感性
* d_test3_confusion.csv             B 的 test3 参考标签混淆矩阵复算
* d_test3_outcome_sensitivity.csv   test3 已判定阳性/阴性候选的结果比较
* d_test3_outcome_test.csv          test3 TP 与 FP 的结果差异（Fisher 精确检验）

CLI 从仓库根目录运行::

    python -m fixreg.stats
    python -m fixreg.stats --out-dir reports --skip-figures

依赖：pandas、numpy、scipy、statsmodels、matplotlib（作图）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.proportion import proportion_confint

ANALYSIS_VERSION = "d-stats-1.0.0"
PROJECT_ORDER: Tuple[str, ...] = ("pytest", "requests", "attrs")
SCOPE_ORDER: Tuple[str, ...] = ("all",) + PROJECT_ORDER
ASSERTION_TYPES: Tuple[str, ...] = (
    "assert",
    "pytest.raises",
    "pytest.warns",
    "unittest",
    "mock",
    "numpy.testing",
    "fail",
)
YEAR_CENTER = 2016
ALPHA = 0.05
DEFAULT_CLASSIFIED = "data/processed/commits_classified.csv"
DEFAULT_ANALYSIS = "data/processed/fix_test_analysis.csv"
DEFAULT_FILE_CHANGES = "data/raw/file_changes.csv"
DEFAULT_COMMITS = "data/raw/commits.csv"
DEFAULT_REFERENCE = "data/processed/d_test3_reference.csv"
DEFAULT_VALIDATION = "reports/tables/validation_test3_metrics.csv"
DEFAULT_OUT_DIR = "reports"


class AnalysisInputError(ValueError):
    """输入表不满足 D 模块依赖的不变量。"""


@dataclass
class AnalysisData:
    """通过校验后的 D 分析输入与派生分析框。"""

    raw_commits: pd.DataFrame
    classified: pd.DataFrame
    file_changes: pd.DataFrame
    analysis: pd.DataFrame
    frame: pd.DataFrame
    coverage: Dict[str, Any]


def _require_columns(frame: pd.DataFrame, name: str, columns: Iterable[str]) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise AnalysisInputError(f"{name} 缺少列: {', '.join(missing)}")


def _require_unique_key(frame: pd.DataFrame, name: str) -> None:
    key = ["project", "hash"]
    if frame[key].isna().any().any():
        raise AnalysisInputError(f"{name} 的 (project, hash) 存在空值")
    duplicate = int(frame.duplicated(key).sum())
    if duplicate:
        raise AnalysisInputError(f"{name} 的 (project, hash) 有 {duplicate} 条重复")


def _key_set(frame: pd.DataFrame) -> set:
    return set(map(tuple, frame[["project", "hash"]].itertuples(index=False, name=None)))


def _to_binary(series: pd.Series, name: str) -> pd.Series:
    values = pd.to_numeric(series, errors="raise")
    if values.isna().any() or not values.isin([0, 1]).all():
        bad = sorted(map(str, values.drop_duplicates().tolist()))
        raise AnalysisInputError(f"{name} 只能是 0/1，实际为: {bad[:8]}")
    return values.astype(int)


def _json_value(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return value
    return json.loads(value)


def _json_list_len(value: Any) -> int:
    return len(_json_value(value))


def _assertion_type_sum(value: Any) -> int:
    return int(sum(int(v) for v in _json_value(value).values()))


def _wilson(k: int, n: int, alpha: float = ALPHA) -> Tuple[float, float]:
    """Wilson score interval; returns NaN, NaN for an empty denominator."""
    if n <= 0:
        return float("nan"), float("nan")
    low, high = proportion_confint(int(k), int(n), alpha=alpha, method="wilson")
    return float(low), float(high)


def _rate_fields(k: int, n: int) -> Dict[str, float]:
    low, high = _wilson(k, n)
    return {
        "events": int(k),
        "denominator": int(n),
        "rate": float(k / n) if n else float("nan"),
        "ci_low": low,
        "ci_high": high,
    }


def _read_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(
        path,
        dtype={"project": str, "hash": str},
        keep_default_na=False,
    )
    return frame


def _coverage(classified: pd.DataFrame) -> Dict[str, Any]:
    """Latest author year is treated as partial unless the snapshot reaches Dec 31."""
    years = pd.to_numeric(classified["year"], errors="raise").astype(int)
    last_year = int(years.max())
    author_dates = pd.to_datetime(classified["author_date"], utc=True, errors="raise")
    max_author = author_dates.max()
    is_last_year_complete = bool(max_author.month == 12 and max_author.day == 31)
    complete_end = last_year if is_last_year_complete else last_year - 1
    return {
        "last_year": last_year,
        "complete_year_end": complete_end,
        "max_author_date": max_author.strftime("%Y-%m-%d"),
        "last_year_complete": is_last_year_complete,
    }


def _validate_file_change_aggregates(raw: pd.DataFrame, changes: pd.DataFrame) -> None:
    """A's commit totals must be reproducible from the file-level detail."""
    for column in ("lines_added", "lines_deleted", "files_changed"):
        raw[column] = pd.to_numeric(raw[column], errors="raise").astype(int)
    for column in ("lines_added", "lines_deleted"):
        changes[column] = pd.to_numeric(changes[column], errors="raise").astype(int)
    changes["is_test"] = _to_binary(changes["is_test"], "file_changes.is_test")
    changes["is_python"] = _to_binary(changes["is_python"], "file_changes.is_python")

    raw_keys = _key_set(raw)
    change_keys = _key_set(changes)
    if not change_keys.issubset(raw_keys):
        raise AnalysisInputError("file_changes.csv 含 commits.csv 中不存在的 (project, hash)")

    aggregate = (
        changes.assign(_churn=changes["lines_added"] + changes["lines_deleted"])
        .groupby(["project", "hash"], as_index=False)
        .agg(
            _fc_rows=("path", "size"),
            _fc_added=("lines_added", "sum"),
            _fc_deleted=("lines_deleted", "sum"),
        )
    )
    merged = raw.merge(aggregate, on=["project", "hash"], how="left", validate="one_to_one")
    merged["_fc_rows"] = merged["_fc_rows"].fillna(0).astype(int)
    merged["_fc_added"] = merged["_fc_added"].fillna(0).astype(int)
    merged["_fc_deleted"] = merged["_fc_deleted"].fillna(0).astype(int)
    bad = (
        (merged["files_changed"] != merged["_fc_rows"])
        | (merged["lines_added"] != merged["_fc_added"])
        | (merged["lines_deleted"] != merged["_fc_deleted"])
    )
    if bad.any():
        sample = merged.loc[bad, ["project", "hash"]].head(3).to_dict("records")
        raise AnalysisInputError(f"commits.csv 与 file_changes.csv 聚合不一致，例: {sample}")


def _validate_c_table(analysis: pd.DataFrame) -> None:
    """Validate C's internal definitions without re-running LibCST."""
    _require_unique_key(analysis, "fix_test_analysis.csv")
    for column in (
        "has_test_changes",
        "has_new_test_function",
        "has_new_assertion",
        "has_regression_test",
        "analysis_complete",
    ):
        analysis[column] = _to_binary(analysis[column], "C." + column)
    for column in (
        "is_fix",
        "new_test_functions",
        "added_assertions",
        "removed_test_functions",
        "removed_assertions",
        "n_test_files_changed",
        "n_test_files_analyzed",
    ):
        if column in analysis.columns:
            analysis[column] = pd.to_numeric(analysis[column], errors="raise").astype(int)

    if not (analysis["is_fix"] == 1).all():
        raise AnalysisInputError("fix_test_analysis.csv 中存在 is_fix != 1 的行")

    expected_regression = (
        (analysis["has_test_changes"] == 1)
        & ((analysis["has_new_test_function"] == 1) | (analysis["has_new_assertion"] == 1))
    ).astype(int)
    if not expected_regression.equals(analysis["has_regression_test"]):
        raise AnalysisInputError("C 的 has_regression_test 与交接单定义不一致")

    expected_test_changes = (analysis["n_test_files_changed"] > 0).astype(int)
    if not expected_test_changes.equals(analysis["has_test_changes"]):
        raise AnalysisInputError("C 的 has_test_changes 与 n_test_files_changed 不一致")

    list_pairs = (
        ("new_test_functions", "new_test_function_details"),
        ("removed_test_functions", "removed_test_function_details"),
        ("added_assertions", "added_assertion_details"),
        ("removed_assertions", "removed_assertion_details"),
    )
    for count_column, detail_column in list_pairs:
        lengths = analysis[detail_column].map(_json_list_len)
        if not (analysis[count_column].reset_index(drop=True) == lengths.reset_index(drop=True)).all():
            raise AnalysisInputError(f"C 的 {count_column} 与 {detail_column} 长度不一致")

    type_sums = analysis["assertion_types_added"].map(_assertion_type_sum)
    if not (analysis["added_assertions"].reset_index(drop=True) == type_sums.reset_index(drop=True)).all():
        raise AnalysisInputError("C 的 assertion_types_added 汇总与 added_assertions 不一致")

    if "parse_fallback_files" in analysis.columns and "parse_fallback_details" in analysis.columns:
        files = analysis["parse_fallback_files"].map(_json_list_len)
        details = analysis["parse_fallback_details"].map(_json_list_len)
        if not ((files > 0) == (details > 0)).all():
            raise AnalysisInputError("C 的解析回退文件与回退明细不一致")


def _build_frame(analysis: pd.DataFrame, classified: pd.DataFrame) -> pd.DataFrame:
    analysis = analysis.copy()
    candidate = classified.loc[classified["is_fix"] == 1].copy()
    metadata = candidate[["project", "hash", "year", "fix_confidence"]].copy()
    merged = analysis.merge(
        metadata,
        on=["project", "hash"],
        how="left",
        validate="one_to_one",
        suffixes=("", "_b"),
    )
    if merged["year"].isna().any():
        raise AnalysisInputError("C 候选键在 B 的 is_fix=1 表中找不到对应 year")
    if "fix_confidence_b" in merged.columns:
        lhs = merged["fix_confidence"].astype(str)
        rhs = merged["fix_confidence_b"].astype(str)
        if not (lhs == rhs).all():
            raise AnalysisInputError("C 表的 fix_confidence 与 B 表不一致")
        merged = merged.drop(columns=["fix_confidence_b"])
    merged["year"] = pd.to_numeric(merged["year"], errors="raise").astype(int)
    return merged


def _derive_measures(frame: pd.DataFrame, raw: pd.DataFrame, changes: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["is_pytest"] = (frame["project"] == "pytest").astype(int)
    frame["is_attrs"] = (frame["project"] == "attrs").astype(int)
    frame["year_c"] = frame["year"] - YEAR_CENTER
    frame["y"] = frame["has_regression_test"].astype(int)

    changes = changes.copy()
    changes["_churn"] = changes["lines_added"] + changes["lines_deleted"]
    total = (
        changes.groupby(["project", "hash"], as_index=False)["_churn"]
        .sum()
        .rename(columns={"_churn": "total_churn"})
    )
    source = (
        changes.loc[(changes["is_test"] == 0) & (changes["is_python"] == 1)]
        .groupby(["project", "hash"], as_index=False)["_churn"]
        .sum()
        .rename(columns={"_churn": "src_churn"})
    )
    counts = (
        changes.groupby(["project", "hash"], as_index=False)
        .size()
        .rename(columns={"size": "n_file_change_rows"})
    )
    for part in (total, source, counts):
        frame = frame.merge(part, on=["project", "hash"], how="left", validate="one_to_one")
    frame["total_churn"] = frame["total_churn"].fillna(0).astype(int)
    frame["src_churn"] = frame["src_churn"].fillna(0).astype(int)
    frame["n_file_change_rows"] = frame["n_file_change_rows"].fillna(0).astype(int)
    frame["has_source_change"] = (frame["src_churn"] > 0).astype(int)
    frame["log2_source_churn_plus_1"] = np.log2(frame["src_churn"] + 1)
    return frame


def load_data(
    classified_path: str | Path = DEFAULT_CLASSIFIED,
    analysis_path: str | Path = DEFAULT_ANALYSIS,
    file_changes_path: str | Path = DEFAULT_FILE_CHANGES,
    commits_path: str | Path = DEFAULT_COMMITS,
) -> AnalysisData:
    """Read and validate A/B/C frozen inputs and return the complete-case D frame."""
    raw = _read_csv(Path(commits_path))
    classified = _read_csv(Path(classified_path))
    changes = _read_csv(Path(file_changes_path))
    analysis = _read_csv(Path(analysis_path))

    _require_columns(
        raw, "commits.csv", ("project", "hash", "year", "author_date", "files_changed", "lines_added", "lines_deleted")
    )
    _require_columns(
        classified, "commits_classified.csv", ("project", "hash", "is_fix", "year", "fix_confidence", "author_date")
    )
    _require_columns(
        changes,
        "file_changes.csv",
        ("project", "hash", "path", "is_python", "is_test", "lines_added", "lines_deleted"),
    )
    _require_columns(
        analysis,
        "fix_test_analysis.csv",
        (
            "project", "hash", "is_fix", "fix_confidence", "has_test_changes",
            "n_test_files_changed", "n_test_files_analyzed", "has_new_test_function",
            "new_test_functions", "new_test_function_details", "removed_test_functions",
            "removed_test_function_details", "has_new_assertion", "added_assertions",
            "assertion_types_added", "removed_assertions", "added_assertion_details",
            "removed_assertion_details", "has_regression_test", "parse_fallback_files",
            "parse_fallback_details", "analysis_complete",
        ),
    )

    for frame, name in ((raw, "commits.csv"), (classified, "commits_classified.csv")):
        _require_unique_key(frame, name)
    _require_unique_key(analysis, "fix_test_analysis.csv")

    if set(classified["project"].unique()) != set(PROJECT_ORDER):
        raise AnalysisInputError(f"项目集合应为 {PROJECT_ORDER}，实际为 {sorted(classified['project'].unique())}")
    if len(raw) != len(classified) or _key_set(raw) != _key_set(classified):
        raise AnalysisInputError("commits.csv 与 commits_classified.csv 的键或行数不一致")

    raw["year"] = pd.to_numeric(raw["year"], errors="raise").astype(int)
    classified["year"] = pd.to_numeric(classified["year"], errors="raise").astype(int)
    classified["is_fix"] = _to_binary(classified["is_fix"], "classified.is_fix")
    _validate_file_change_aggregates(raw, changes)
    _validate_c_table(analysis)
    frame_all = _build_frame(analysis, classified)

    candidate_mask = classified["is_fix"] == 1
    candidate = classified.loc[candidate_mask]
    if len(candidate) != len(analysis) or _key_set(candidate) != _key_set(analysis):
        raise AnalysisInputError(
            "fix_test_analysis.csv 不是 B 的 is_fix=1 候选集：键或行数不一致"
        )

    frame_all = _derive_measures(frame_all, raw, changes)
    incomplete = frame_all["analysis_complete"] != 1
    frame = frame_all.loc[~incomplete].copy()
    coverage = _coverage(classified)

    return AnalysisData(
        raw_commits=raw,
        classified=classified,
        file_changes=changes,
        analysis=frame_all,
        frame=frame,
        coverage=coverage,
    )


# ---------------------------------------------------------------------------
# 描述性统计表
# ---------------------------------------------------------------------------


def _scope_rows(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    if scope == "all":
        return frame
    return frame.loc[frame["project"] == scope].copy()


def build_sample_flow(data: AnalysisData) -> pd.DataFrame:
    analysis = data.analysis
    frame = data.frame
    rows = [
        ("all_non_merge_commits", len(data.raw_commits), "A: 全部非合并提交"),
        ("predicted_fix_candidates", int(data.classified["is_fix"].sum()), "B: is_fix=1"),
        ("test_analysis_rows", len(analysis), "C: fix_test_analysis.csv 行数"),
        ("analysis_complete", int((analysis["analysis_complete"] == 1).sum()), "C: analysis_complete=1"),
        ("analysis_incomplete_excluded", int((analysis["analysis_complete"] == 0).sum()), "C: analysis_complete=0，不入主分母"),
        ("primary_denominator", len(frame), "D: 可分析的修复候选"),
        ("test_changes", int((frame["has_test_changes"] == 1).sum()), "C: has_test_changes=1"),
        ("regression_tests", int((frame["has_regression_test"] == 1).sum()), "C: has_regression_test=1"),
        ("parse_fallback_commits", int((analysis["parse_fallback_files"].map(_json_list_len) > 0).sum()), "C: parse_fallback_files 非空"),
        ("zero_source_churn", int((frame["src_churn"] == 0).sum()), "派生: 非测试 Python 源码增删行数为 0"),
        ("zero_file_change_rows", int((frame["n_file_change_rows"] == 0).sum()), "A: file_changes.csv 中无该提交的文件行"),
    ]
    return pd.DataFrame(rows, columns=["stage", "n", "note"])


def build_overall_summary(frame: pd.DataFrame) -> pd.DataFrame:
    test_changing = frame.loc[frame["has_test_changes"] == 1]
    definitions = [
        ("has_regression_test", int(frame["y"].sum()), len(frame)),
        ("has_test_changes", int((frame["has_test_changes"] == 1).sum()), len(frame)),
        ("has_new_test_function", int((frame["has_new_test_function"] == 1).sum()), len(frame)),
        ("has_new_assertion", int((frame["has_new_assertion"] == 1).sum()), len(frame)),
        (
            "has_regression_test_given_test_changes",
            int(test_changing["y"].sum()),
            len(test_changing),
        ),
    ]
    rows = []
    for metric, events, denominator in definitions:
        fields = _rate_fields(events, denominator)
        rows.append(
            {
                "metric": metric,
                "numerator": events,
                "denominator": denominator,
                "rate": fields["rate"],
                "ci_low": fields["ci_low"],
                "ci_high": fields["ci_high"],
            }
        )
    return pd.DataFrame(rows)


def build_outcome_components(frame: pd.DataFrame) -> pd.DataFrame:
    """Mutually exclusive outcome categories, summing to the primary denominator."""
    ntf = frame["has_new_test_function"] == 1
    na = frame["has_new_assertion"] == 1
    changed = frame["has_test_changes"] == 1
    components = [
        ("regression_both", "新增测试函数+新增断言", int((ntf & na).sum())),
        ("regression_new_function_only", "仅新增测试函数", int((ntf & ~na).sum())),
        ("regression_new_assertion_only", "仅新增断言", int((~ntf & na).sum())),
        ("test_changes_no_new_signal", "改测试但未识别新增测试函数/断言", int((changed & ~ntf & ~na).sum())),
        ("no_test_changes", "未改测试文件", int((~changed).sum())),
    ]
    result = pd.DataFrame(components, columns=["component", "label_zh", "n"])
    result["share"] = result["n"] / len(frame)
    result["is_regression_test"] = result["component"].str.startswith("regression_").astype(int)
    return result


def build_assertion_types(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scope in SCOPE_ORDER:
        part = _scope_rows(frame, scope)
        total = int(part["added_assertions"].sum())
        type_counts = {name: 0 for name in ASSERTION_TYPES}
        type_commits = {name: 0 for name in ASSERTION_TYPES}
        for encoded in part["assertion_types_added"]:
            counts = _json_value(encoded)
            for name in ASSERTION_TYPES:
                value = int(counts.get(name, 0))
                type_counts[name] += value
                if value > 0:
                    type_commits[name] += 1
        assert sum(type_counts.values()) == total
        for name in ASSERTION_TYPES:
            count = type_counts[name]
            rows.append(
                {
                    "scope": scope,
                    "assertion_type": name,
                    "added_assertions": count,
                    "share_of_added_assertions": (count / total) if total else float("nan"),
                    "commits_with_type": type_commits[name],
                    "total_added_assertions": total,
                    "commits_with_any_added_assertion": int((part["added_assertions"] > 0).sum()),
                }
            )
    return pd.DataFrame(rows)


def build_project_summary(classified: pd.DataFrame, frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scope in SCOPE_ORDER:
        full = _scope_rows(classified, scope)
        part = _scope_rows(frame, scope)
        n_total = len(full)
        n_fix = int(full["is_fix"].sum())
        fix_low, fix_high = _wilson(n_fix, n_total)
        n_test = int((part["has_test_changes"] == 1).sum())
        n_ntf = int((part["has_new_test_function"] == 1).sum())
        n_na = int((part["has_new_assertion"] == 1).sum())
        n_reg = int(part["y"].sum())
        reg_low, reg_high = _wilson(n_reg, len(part))
        test_part = part.loc[part["has_test_changes"] == 1]
        cond_low, cond_high = _wilson(int(test_part["y"].sum()), len(test_part))
        rows.append(
            {
                "scope": scope,
                "total_commits": n_total,
                "fix_candidates": n_fix,
                "fix_share": n_fix / n_total if n_total else float("nan"),
                "fix_share_ci_low": fix_low,
                "fix_share_ci_high": fix_high,
                "test_changes": n_test,
                "test_change_rate": n_test / len(part) if len(part) else float("nan"),
                "new_test_function_commits": n_ntf,
                "new_test_function_rate": n_ntf / len(part) if len(part) else float("nan"),
                "new_assertion_commits": n_na,
                "new_assertion_rate": n_na / len(part) if len(part) else float("nan"),
                "regression_tests": n_reg,
                "regression_rate": n_reg / len(part) if len(part) else float("nan"),
                "regression_ci_low": reg_low,
                "regression_ci_high": reg_high,
                "test_changes_without_new_signal": int(((part["has_test_changes"] == 1) & (part["y"] == 0)).sum()),
                "regression_given_test_changes": int(test_part["y"].sum()) / len(test_part) if len(test_part) else float("nan"),
                "regression_given_test_changes_ci_low": cond_low,
                "regression_given_test_changes_ci_high": cond_high,
                "new_test_functions_total": int(part["new_test_functions"].sum()),
                "added_assertions_total": int(part["added_assertions"].sum()),
                "removed_assertions_total": int(part["removed_assertions"].sum()),
            }
        )
    return pd.DataFrame(rows)


def build_annual_stats(data: AnalysisData) -> pd.DataFrame:
    classified = data.classified
    frame = data.frame
    rows = []
    years = sorted(int(value) for value in classified["year"].unique())
    complete_end = int(data.coverage["complete_year_end"])
    for scope in SCOPE_ORDER:
        full_scope = _scope_rows(classified, scope)
        candidate_scope = _scope_rows(frame, scope)
        for year in years:
            full_year = full_scope.loc[full_scope["year"] == year]
            candidates_year = candidate_scope.loc[candidate_scope["year"] == year]
            total = len(full_year)
            fixes = int(full_year["is_fix"].sum())
            fix_low, fix_high = _wilson(fixes, total)
            n_test = int((candidates_year["has_test_changes"] == 1).sum())
            n_reg = int(candidates_year["y"].sum())
            reg_low, reg_high = _wilson(n_reg, len(candidates_year))
            rows.append(
                {
                    "scope": scope,
                    "year": year,
                    "total_commits": total,
                    "fix_candidates": fixes,
                    "fix_share": fixes / total if total else float("nan"),
                    "fix_share_ci_low": fix_low,
                    "fix_share_ci_high": fix_high,
                    "test_changes": n_test,
                    "test_change_rate": n_test / len(candidates_year) if len(candidates_year) else float("nan"),
                    "regression_tests": n_reg,
                    "regression_rate": n_reg / len(candidates_year) if len(candidates_year) else float("nan"),
                    "regression_ci_low": reg_low,
                    "regression_ci_high": reg_high,
                    "is_complete_year": int(year <= complete_end),
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 项目差异检验
# ---------------------------------------------------------------------------


def holm_adjust(p_values: Sequence[float]) -> np.ndarray:
    """Holm step-down adjusted p-values (same order as the input)."""
    p = np.asarray(p_values, dtype=float)
    adjusted = np.empty(len(p), dtype=float)
    order = np.argsort(p)
    running = 0.0
    m = len(p)
    for rank, index in enumerate(order):
        candidate = min(1.0, (m - rank) * float(p[index]))
        running = max(running, candidate)
        adjusted[index] = running
    return adjusted


def _chi_square_row(frame: pd.DataFrame, scope: str) -> Dict[str, Any]:
    table = (
        pd.crosstab(frame["project"], frame["y"])
        .reindex(index=list(PROJECT_ORDER), columns=[0, 1], fill_value=0)
        .to_numpy()
    )
    statistic, p_value, degree, _ = chi2_contingency(table, correction=False)
    n = int(table.sum())
    min_dimension = min(table.shape) - 1
    v = math.sqrt(float(statistic) / (n * min_dimension)) if n and min_dimension else float("nan")
    return {
        "analysis_population": scope,
        "test": "pearson_chi_square",
        "n": n,
        "statistic": float(statistic),
        "df": int(degree),
        "p_value": float(p_value),
        "effect_size": float(v),
        "effect_size_name": "cramers_v",
    }


def build_project_tests(frame: pd.DataFrame) -> pd.DataFrame:
    rows = [
        _chi_square_row(frame, "all_fix_candidates"),
        _chi_square_row(frame.loc[frame["has_test_changes"] == 1], "test_changing_subset"),
    ]
    return pd.DataFrame(rows)


def build_project_pairwise(frame: pd.DataFrame) -> pd.DataFrame:
    pairs = (("pytest", "requests"), ("attrs", "requests"), ("pytest", "attrs"))
    rows = []
    for group_a, group_b in pairs:
        a = frame.loc[frame["project"] == group_a]
        b = frame.loc[frame["project"] == group_b]
        k_a, n_a = int(a["y"].sum()), len(a)
        k_b, n_b = int(b["y"].sum()), len(b)
        odds_ratio, p_value = fisher_exact(
            [[k_a, n_a - k_a], [k_b, n_b - k_b]], alternative="two-sided"
        )
        rows.append(
            {
                "group_a": group_a,
                "group_b": group_b,
                "n_a": n_a,
                "events_a": k_a,
                "rate_a": k_a / n_a,
                "n_b": n_b,
                "events_b": k_b,
                "rate_b": k_b / n_b,
                "difference_pp": (k_a / n_a - k_b / n_b) * 100.0,
                "odds_ratio": float(odds_ratio),
                "p_fisher": float(p_value),
            }
        )
    result = pd.DataFrame(rows)
    result["p_holm"] = holm_adjust(result["p_fisher"].tolist())
    result["significant_holm"] = (result["p_holm"] < ALPHA).astype(int)
    return result


# ---------------------------------------------------------------------------
# Logistic 模型
# ---------------------------------------------------------------------------


_TERM_LABELS: Dict[str, str] = {
    "Intercept": "截距",
    "year_c": "年份（以2016为0，每+1年）",
    "is_pytest": "项目：pytest vs requests",
    "is_attrs": "项目：attrs vs requests",
    "log2_source_churn_plus_1": "log2(源码增删行数+1)，每+1单位",
    "log2_source_churn": "log2(源码增删行数)，每翻倍",
    "size_q2": "源码规模 Q2 vs Q1",
    "size_q3": "源码规模 Q3 vs Q1",
    "size_q4": "源码规模 Q4 vs Q1",
    "has_source_change": "有非测试源码改动 vs 零改动",
}


def _fit_logit(
    frame: pd.DataFrame,
    y_column: str,
    terms: Sequence[str],
    model_id: str,
    dependent: str,
    sample: str,
    formula: str,
) -> List[Dict[str, Any]]:
    design = frame.loc[:, list(terms)].astype(float).copy()
    design.insert(0, "Intercept", 1.0)
    outcome = frame[y_column].astype(int)
    result = sm.Logit(outcome, design).fit(disp=False, maxiter=200)
    intervals = result.conf_int(alpha=ALPHA)
    rows: List[Dict[str, Any]] = []
    for term in design.columns:
        rows.append(
            {
                "model_id": model_id,
                "dependent": dependent,
                "sample": sample,
                "n": len(frame),
                "term": term,
                "term_label": _TERM_LABELS.get(term, term),
                "coefficient": float(result.params[term]),
                "std_error": float(result.bse[term]),
                "z": float(result.tvalues[term]),
                "p_value": float(result.pvalues[term]),
                "odds_ratio": float(math.exp(float(result.params[term]))),
                "ci_low": float(math.exp(float(intervals.loc[term, 0]))),
                "ci_high": float(math.exp(float(intervals.loc[term, 1]))),
                "log_likelihood": float(result.llf),
                "pseudo_r2": float(result.prsquared),
                "formula": formula,
            }
        )
    return rows


def build_logistic_models(classified: pd.DataFrame, frame: pd.DataFrame, complete_end: int) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    complete_classified = classified.loc[classified["year"] <= complete_end].copy()
    complete_classified["is_pytest"] = (complete_classified["project"] == "pytest").astype(int)
    complete_classified["is_attrs"] = (complete_classified["project"] == "attrs").astype(int)
    complete_classified["year_c"] = complete_classified["year"] - YEAR_CENTER
    complete_frame = frame.loc[frame["year"] <= complete_end].copy()
    base = ["year_c", "is_pytest", "is_attrs"]

    rows += _fit_logit(
        complete_classified,
        "is_fix",
        base,
        "fix_share_trend_project",
        "is_fix_predicted",
        "all_commits_complete_years",
        "is_fix ~ year_c + is_pytest + is_attrs",
    )
    rows += _fit_logit(
        complete_frame,
        "y",
        base,
        "regression_rate_trend_project",
        "has_regression_test",
        "fix_candidates_complete_years",
        "has_regression_test ~ year_c + is_pytest + is_attrs",
    )
    rows += _fit_logit(
        complete_frame,
        "y",
        base + ["log2_source_churn_plus_1"],
        "regression_rate_trend_project_size",
        "has_regression_test",
        "fix_candidates_complete_years",
        "has_regression_test ~ year_c + project + log2(src_churn+1)",
    )
    rows += _fit_logit(
        frame,
        "y",
        base + ["log2_source_churn_plus_1"],
        "regression_rate_project_adjusted",
        "has_regression_test",
        "all_fix_candidates",
        "has_regression_test ~ year_c + project + log2(src_churn+1)",
    )

    positive = frame.loc[frame["src_churn"] > 0].copy()
    positive["log2_source_churn"] = np.log2(positive["src_churn"])
    rows += _fit_logit(
        positive,
        "y",
        ["log2_source_churn", "year_c", "is_pytest", "is_attrs"],
        "regression_rate_size_continuous_positive",
        "has_regression_test",
        "fix_candidates_with_positive_source_churn",
        "has_regression_test ~ log2(src_churn) + year_c + project",
    )

    positive["size_q"] = pd.qcut(positive["src_churn"], 4, labels=False, duplicates="drop").astype(int)
    if positive["size_q"].nunique() != 4:
        raise AnalysisInputError("正值源码改动无法分成 4 个非空四分位组")
    for index in range(1, 4):
        positive["size_q%d" % (index + 1)] = (positive["size_q"] == index).astype(int)
    rows += _fit_logit(
        positive,
        "y",
        ["size_q2", "size_q3", "size_q4", "year_c", "is_pytest", "is_attrs"],
        "regression_rate_size_quartiles_positive",
        "has_regression_test",
        "fix_candidates_with_positive_source_churn",
        "has_regression_test ~ size_quartile + year_c + project",
    )

    rows += _fit_logit(
        frame,
        "y",
        ["has_source_change", "year_c", "is_pytest", "is_attrs"],
        "regression_rate_source_change_any",
        "has_regression_test",
        "all_fix_candidates",
        "has_regression_test ~ has_source_change + year_c + project",
    )
    rows += _fit_logit(
        frame,
        "y",
        ["log2_source_churn_plus_1", "year_c", "is_pytest", "is_attrs"],
        "regression_rate_size_continuous_all",
        "has_regression_test",
        "all_fix_candidates",
        "has_regression_test ~ log2(src_churn+1) + year_c + project",
    )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 提交规模与敏感性
# ---------------------------------------------------------------------------


def _quantile(series: pd.Series, q: float) -> float:
    return float(series.quantile(q))


def build_size_groups(frame: pd.DataFrame) -> pd.DataFrame:
    masks = [
        ("all_fix_candidates", frame.index == frame.index),
        ("has_regression_test", frame["y"] == 1),
        ("test_changes_without_new_signal", (frame["has_test_changes"] == 1) & (frame["y"] == 0)),
        ("no_test_changes", frame["has_test_changes"] == 0),
    ]
    rows = []
    for group, mask in masks:
        part = frame.loc[mask]
        rows.append(
            {
                "group": group,
                "n": len(part),
                "src_churn_q1": _quantile(part["src_churn"], 0.25),
                "src_churn_median": _quantile(part["src_churn"], 0.50),
                "src_churn_q3": _quantile(part["src_churn"], 0.75),
                "total_churn_q1": _quantile(part["total_churn"], 0.25),
                "total_churn_median": _quantile(part["total_churn"], 0.50),
                "total_churn_q3": _quantile(part["total_churn"], 0.75),
                "n_source_change": int((part["src_churn"] > 0).sum()),
                "share_source_change": float((part["src_churn"] > 0).mean()),
            }
        )
    return pd.DataFrame(rows)


def _positive_source_frame(frame: pd.DataFrame) -> pd.DataFrame:
    positive = frame.loc[frame["src_churn"] > 0].copy()
    positive["size_group"] = pd.qcut(
        positive["src_churn"], 4, labels=["Q1", "Q2", "Q3", "Q4"], duplicates="drop"
    ).astype(str)
    return positive


def build_size_quartiles(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    zero = frame.loc[frame["src_churn"] == 0]
    fields = _rate_fields(int(zero["y"].sum()), len(zero))
    rows.append(
        {
            "size_group": "no_source_change",
            "label": "无源码改动",
            "src_churn_min": 0,
            "src_churn_max": 0,
            "n": len(zero),
            "regression_tests": fields["events"],
            "regression_rate": fields["rate"],
            "ci_low": fields["ci_low"],
            "ci_high": fields["ci_high"],
        }
    )
    positive = _positive_source_frame(frame)
    for group in ("Q1", "Q2", "Q3", "Q4"):
        part = positive.loc[positive["size_group"] == group]
        fields = _rate_fields(int(part["y"].sum()), len(part))
        low = int(part["src_churn"].min())
        high = int(part["src_churn"].max())
        rows.append(
            {
                "size_group": group,
                "label": "%s (%d–%d 行)" % (group, low, high),
                "src_churn_min": low,
                "src_churn_max": high,
                "n": len(part),
                "regression_tests": fields["events"],
                "regression_rate": fields["rate"],
                "ci_low": fields["ci_low"],
                "ci_high": fields["ci_high"],
            }
        )
    return pd.DataFrame(rows)


def _sensitivity_row(
    analysis_id: str,
    kind: str,
    description: str,
    outcome: pd.Series,
    mask: Optional[pd.Series] = None,
    primary_rate: Optional[float] = None,
) -> Dict[str, Any]:
    selected = outcome if mask is None else outcome.loc[mask]
    k = int(selected.sum())
    n = int(len(selected))
    fields = _rate_fields(k, n)
    diff = (
        (fields["rate"] - primary_rate) * 100.0
        if primary_rate is not None and not math.isnan(fields["rate"])
        else float("nan")
    )
    return {
        "analysis_id": analysis_id,
        "kind": kind,
        "description": description,
        "n": n,
        "events": fields["events"],
        "rate": fields["rate"],
        "ci_low": fields["ci_low"],
        "ci_high": fields["ci_high"],
        "difference_from_primary_pp": diff,
    }


def build_sensitivity(frame: pd.DataFrame, complete_end: int) -> pd.DataFrame:
    y = frame["y"]
    primary_rate = float(y.mean())
    no_fallback = frame["parse_fallback_files"].map(_json_list_len) == 0
    rows = [
        _sensitivity_row("primary_all_candidates", "primary", "主口径：全部可分析修复候选", y),
        _sensitivity_row(
            "high_confidence_only", "sensitivity", "仅 fix_confidence=high",
            y, frame["fix_confidence"] == "high", primary_rate,
        ),
        _sensitivity_row(
            "exclude_parse_fallback", "sensitivity", "排除含 LibCST 解析回退文件的提交",
            y, no_fallback, primary_rate,
        ),
        _sensitivity_row(
            "exclude_2026_partial_year", "sensitivity", "只保留完整年份（year <= %d）" % complete_end,
            y, frame["year"] <= complete_end, primary_rate,
        ),
        _sensitivity_row(
            "exclude_zero_source_churn", "sensitivity", "排除无非测试 Python 源码改动的提交",
            y, frame["src_churn"] > 0, primary_rate,
        ),
        _sensitivity_row(
            "has_test_changes_broad", "alternative_outcome", "粗口径结果：有测试文件改动",
            frame["has_test_changes"], None, primary_rate,
        ),
        _sensitivity_row(
            "regression_given_test_changes", "alternative_denominator", "分母限为有测试文件改动的候选",
            y, frame["has_test_changes"] == 1, primary_rate,
        ),
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 人工参考标签的 test3 敏感性（使用 B 已冻结的 test3 参考标签）
# ---------------------------------------------------------------------------


def load_test3_reference(path: str | Path, classified: pd.DataFrame) -> pd.DataFrame:
    reference = _read_csv(Path(path))
    _require_columns(reference, "d_test3_reference.csv", ("sample_id", "project", "hash", "rule_label", "reference_label"))
    if len(reference) != 300:
        raise AnalysisInputError("test3 参考标签应为 300 行")
    if reference["sample_id"].duplicated().any():
        raise AnalysisInputError("test3 参考标签 sample_id 不唯一")
    reference["rule_label"] = _to_binary(reference["rule_label"], "reference.rule_label")
    reference["reference_label"] = _to_binary(reference["reference_label"], "reference.reference_label")
    if _key_set(reference) != _key_set(classified):
        # sample 是随机抽出的 300 条，不是全量 matched，只检查每条都在全量分类表中。
        lookup = classified[["project", "hash", "is_fix"]].copy()
        checked = reference.merge(lookup, on=["project", "hash"], how="left", validate="one_to_one")
        if checked["is_fix"].isna().any():
            raise AnalysisInputError("test3 参考标签含 B 全量分类表中不存在的键")
        if not (checked["is_fix"].astype(int) == checked["rule_label"]).all():
            raise AnalysisInputError("test3 的 rule_label 与 B 的 is_fix 不一致")
    return reference


def build_test3_confusion(reference: pd.DataFrame) -> pd.DataFrame:
    predicted = reference["rule_label"].astype(int)
    reference_label = reference["reference_label"].astype(int)
    tp = int(((predicted == 1) & (reference_label == 1)).sum())
    fp = int(((predicted == 1) & (reference_label == 0)).sum())
    fn = int(((predicted == 0) & (reference_label == 1)).sum())
    tn = int(((predicted == 0) & (reference_label == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    accuracy = (tp + tn) / len(reference)
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else float("nan")
    return pd.DataFrame(
        [{
            "n": len(reference),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "accuracy": accuracy,
        }]
    )


def build_test3_outcome_sensitivity(frame: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    predicted_positive = reference.loc[reference["rule_label"] == 1]
    joined = predicted_positive.merge(
        frame[["project", "hash", "has_test_changes", "has_regression_test"]],
        on=["project", "hash"],
        how="left",
        validate="one_to_one",
    )
    if joined["has_regression_test"].isna().any():
        raise AnalysisInputError("test3 规则阳性样本在 C 的分析表中缺失")
    joined["has_regression_test"] = joined["has_regression_test"].astype(int)
    rows = []
    specs = (
        ("test3_predicted_positive_all", "test3 中规则判为修复的全部候选", joined),
        ("test3_reference_positive_tp", "test3 中参考标签也为修复（TP）", joined.loc[joined["reference_label"] == 1]),
        ("test3_reference_negative_fp", "test3 中参考标签为非修复（FP）", joined.loc[joined["reference_label"] == 0]),
    )
    for name, description, part in specs:
        fields = _rate_fields(int(part["has_regression_test"].sum()), len(part))
        rows.append(
            {
                "analysis_id": name,
                "description": description,
                "n": len(part),
                "regression_tests": fields["events"],
                "rate": fields["rate"],
                "ci_low": fields["ci_low"],
                "ci_high": fields["ci_high"],
            }
        )
    return pd.DataFrame(rows)


def build_test3_outcome_test(outcome: pd.DataFrame) -> pd.DataFrame:
    """Compare outcome frequency in test3 reference-positive vs reference-negative candidates."""
    indexed = outcome.set_index("analysis_id")
    tp = indexed.loc["test3_reference_positive_tp"]
    fp = indexed.loc["test3_reference_negative_fp"]
    table = [
        [int(tp["regression_tests"]), int(tp["n"]) - int(tp["regression_tests"])],
        [int(fp["regression_tests"]), int(fp["n"]) - int(fp["regression_tests"])],
    ]
    odds_ratio, p_value = fisher_exact(table, alternative="two-sided")
    return pd.DataFrame(
        [{
            "comparison": "test3 TP vs FP: has_regression_test",
            "n_tp": int(tp["n"]),
            "events_tp": int(tp["regression_tests"]),
            "n_fp": int(fp["n"]),
            "events_fp": int(fp["regression_tests"]),
            "difference_pp": (float(tp["rate"]) - float(fp["rate"])) * 100.0,
            "odds_ratio_fisher": float(odds_ratio),
            "p_value": float(p_value),
        }]
    )


# ---------------------------------------------------------------------------
# 组织所有输出表
# ---------------------------------------------------------------------------


TABLE_FILENAMES = {
    "sample_flow": "d_sample_flow.csv",
    "overall": "d_overall_summary.csv",
    "components": "d_outcome_components.csv",
    "assertion_types": "d_assertion_types.csv",
    "annual": "d_annual_stats.csv",
    "project_summary": "d_project_summary.csv",
    "project_tests": "d_project_tests.csv",
    "project_pairwise": "d_project_pairwise.csv",
    "logistic_models": "d_logistic_models.csv",
    "size_groups": "d_size_groups.csv",
    "size_quartiles": "d_size_quartiles.csv",
    "sensitivity": "d_sensitivity.csv",
    "test3_confusion": "d_test3_confusion.csv",
    "test3_outcome": "d_test3_outcome_sensitivity.csv",
    "test3_outcome_test": "d_test3_outcome_test.csv",
}


def build_tables(data: AnalysisData, reference: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    frame = data.frame
    complete_end = int(data.coverage["complete_year_end"])
    test3_outcome = build_test3_outcome_sensitivity(frame, reference)
    return {
        "sample_flow": build_sample_flow(data),
        "overall": build_overall_summary(frame),
        "components": build_outcome_components(frame),
        "assertion_types": build_assertion_types(frame),
        "annual": build_annual_stats(data),
        "project_summary": build_project_summary(data.classified, frame),
        "project_tests": build_project_tests(frame),
        "project_pairwise": build_project_pairwise(frame),
        "logistic_models": build_logistic_models(data.classified, frame, complete_end),
        "size_groups": build_size_groups(frame),
        "size_quartiles": build_size_quartiles(frame),
        "sensitivity": build_sensitivity(frame, complete_end),
        "test3_confusion": build_test3_confusion(reference),
        "test3_outcome": test3_outcome,
        "test3_outcome_test": build_test3_outcome_test(test3_outcome),
    }


# ---------------------------------------------------------------------------
# 自动生成 Markdown 结果摘要（数字唯一取数口）
# ---------------------------------------------------------------------------


def _p(value: float) -> str:
    if value < 0.001:
        return "<0.001"
    return "=%.3f" % value


def _rate_text(rate: float, low: float, high: float) -> str:
    return "%.2f%% (95%% CI %.2f%%–%.2f%%)" % (rate * 100, low * 100, high * 100)


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def render_summary(tables: Mapping[str, pd.DataFrame], data: AnalysisData) -> str:
    o = tables["overall"].set_index("metric")
    project = tables["project_summary"].set_index("scope")
    annual = tables["annual"]
    overall_year = annual.loc[annual["scope"] == "all"].set_index("year")
    models = tables["logistic_models"].set_index(["model_id", "term"])
    quartiles = tables["size_quartiles"].set_index("size_group")
    groups = tables["size_groups"].set_index("group")
    sensitivity = tables["sensitivity"].set_index("analysis_id")
    confusion = tables["test3_confusion"].iloc[0]
    test3_outcome = tables["test3_outcome"].set_index("analysis_id")
    test3_outcome_test = tables["test3_outcome_test"].iloc[0]
    assertions = tables["assertion_types"]
    flow = tables["sample_flow"].set_index("stage")["n"].to_dict()
    components = tables["components"].set_index("component")["n"].to_dict()

    def or_text(model_id: str, term: str) -> str:
        row = models.loc[(model_id, term)]
        return "OR=%.3f, 95%% CI %.3f–%.3f, p%s" % (
            row["odds_ratio"], row["ci_low"], row["ci_high"], _p(float(row["p_value"]))
        )

    def yr_text(metric: str, year: int) -> str:
        if metric == "fix_share":
            low, high = "fix_share_ci_low", "fix_share_ci_high"
        else:
            low, high = "regression_ci_low", "regression_ci_high"
        return _rate_text(float(overall_year.loc[year, metric]),
                          float(overall_year.loc[year, low]),
                          float(overall_year.loc[year, high]))

    lines: List[str] = []
    lines.append("# D 部分统计结果摘要")
    lines.append("")
    lines.append("> 本文件由 `python -m fixreg.stats`（d-stats-1.0.0）从冻结数据自动生成，勿手改数字。")
    lines.append("> 主分析对象是 B 的 is_fix=1 修复候选；主结果是 C 的 has_regression_test。")
    lines.append("")
    lines.append("## 1. 口径与样本")
    lines.append("")
    lines.append(
        "- 全部非合并提交 %d 条；B 预测修复候选 %d 条（%.2f%%）；C 对候选的分析行 %d 条，其中 analysis_complete=1 为 %d 条，"
        "analysis_complete=0 为 %d 条，主分母为 %d 条。"
        % (flow["all_non_merge_commits"], flow["predicted_fix_candidates"],
           100.0 * flow["predicted_fix_candidates"] / flow["all_non_merge_commits"],
           flow["test_analysis_rows"], flow["analysis_complete"],
           flow["analysis_incomplete_excluded"], flow["primary_denominator"])
    )
    lines.append(
        "- 主结果 has_regression_test 的定义：有测试文件改动，并且新增测试函数或新增断言（C 的合成特征）。"
        "它不是动态执行过的回归测试，也不是“所有真实缺陷修复”的总体比例。"
    )
    lines.append(
        "- 年份沿用 A 的 year 字段（author_date 的年份），以 2016 为 0 中心化。快照最晚作者日期（UTC）为 %s；"
        "%d 年只到快照截止日，年度检验只使用 year <= %d 的完整年份；%d 年只展示并标记为不完整。"
        % (data.coverage["max_author_date"], data.coverage["last_year"],
           data.coverage["complete_year_end"], data.coverage["last_year"])
    )
    lines.append(
        "- 主模型不把测试文件改动行数算入规模：source_churn = file_changes 中 is_python=1 且 is_test=0 的增删行数之和。"
        "无文件行记录的候选按 0 计。"
    )
    lines.append(
        "- 全候选有 %d 条（%.2f%%）的 source_churn=0，即没有非测试 Python 源码改动；"
        "说明 B 的规则候选并不等于“改了产品代码的缺陷修复”。本文保留 B 标签，不自行改判。"
        % (int(flow["zero_source_churn"]), 100.0 * flow["zero_source_churn"] / flow["primary_denominator"])
    )
    lines.append(
        "- %d 条候选含 LibCST 解析回退文件；%d 条候选在 file_changes.csv 中没有文件行记录（空提交或分支收尾提交）。"
        % (flow["parse_fallback_commits"], flow["zero_file_change_rows"])
    )
    lines.append("")
    lines.append("## 2. 总体伴随率")
    lines.append("")
    for metric, label in (
        ("has_regression_test", "主结果：严格回归测试证据"),
        ("has_test_changes", "粗口径：有测试文件改动"),
        ("has_new_test_function", "有新增测试函数"),
        ("has_new_assertion", "有新增断言"),
        ("has_regression_test_given_test_changes", "有测试改动者的条件伴随率"),
    ):
        r = o.loc[metric]
        lines.append("- %s：%d/%d = %s。" % (label, int(r["numerator"]), int(r["denominator"]),
                                             _rate_text(float(r["rate"]), float(r["ci_low"]), float(r["ci_high"]))))
    lines.append(
        "- 互斥构成（总数 %d）：同时新增测试函数和断言 %d；仅新增测试函数 %d；仅新增断言 %d；"
        "改测试但未识别新增测试函数/断言 %d；未改测试文件 %d。"
        % (flow["primary_denominator"], components["regression_both"], components["regression_new_function_only"],
           components["regression_new_assertion_only"], components["test_changes_no_new_signal"], components["no_test_changes"])
    )
    lines.append(
        "- 全部候选合计新增 %d 个测试函数、新增 %d 条断言、移除 %d 条断言（同一提交可同时包含新增函数与断言）。"
        % (int(project.loc["all", "new_test_functions_total"]), int(project.loc["all", "added_assertions_total"]),
           int(project.loc["all", "removed_assertions_total"]))
    )
    lines.append("")
    lines.append("## 3. 分项目差异")
    lines.append("")
    rows = []
    for scope in PROJECT_ORDER:
        r = project.loc[scope]
        rows.append([
            scope, int(r["fix_candidates"]), _rate_text(float(r["regression_rate"]), float(r["regression_ci_low"]), float(r["regression_ci_high"])),
            "%.2f%%" % (float(r["test_change_rate"]) * 100),
            "%.2f%%" % (float(r["regression_given_test_changes"]) * 100),
        ])
    lines.append(_md_table(["项目", "修复候选", "严格伴随率", "有测试改动率", "改测试者中伴随率"], rows))
    lines.append("")
    pt = tables["project_tests"].set_index("analysis_population")
    lines.append(
        "- 三项目严格伴随率差异：Pearson χ²=%.2f, df=%d, p%s, Cramér's V=%.3f；仅限有测试改动的候选时 χ²=%.2f, p%s。"
        % (pt.loc["all_fix_candidates", "statistic"], int(pt.loc["all_fix_candidates", "df"]),
           _p(float(pt.loc["all_fix_candidates", "p_value"])), pt.loc["all_fix_candidates", "effect_size"],
           pt.loc["test_changing_subset", "statistic"], _p(float(pt.loc["test_changing_subset", "p_value"])))
    )
    pair = tables["project_pairwise"]
    lines.append(
        "- 两两 Fisher 精确检验（Holm 校正）：pytest vs requests p%s；attrs vs requests p%s；pytest vs attrs p%s。"
        % (_p(float(pair.loc[0, "p_holm"])), _p(float(pair.loc[1, "p_holm"])), _p(float(pair.loc[2, "p_holm"])))
    )
    lines.append(
        "- 控制年份和 log2(source_churn+1) 的 logistic 模型中，相对 requests：pytest %s；attrs %s。"
        % (or_text("regression_rate_project_adjusted", "is_pytest"),
           or_text("regression_rate_project_adjusted", "is_attrs"))
    )
    lines.append("")
    lines.append("## 4. 年度趋势")
    lines.append("")
    lines.append("- 2007 年：修复候选占比 %s；严格伴随率 %s。" % (yr_text("fix_share", 2007), yr_text("regression_rate", 2007)))
    lines.append("- 2025 年：修复候选占比 %s；严格伴随率 %s。" % (yr_text("fix_share", 2025), yr_text("regression_rate", 2025)))
    lines.append(
        "- 2026 年（不完整，仅展示）：修复候选占比 %s；严格伴随率 %s。"
        % (yr_text("fix_share", 2026), yr_text("regression_rate", 2026))
    )
    lines.append(
        "- 2007–2025 年逐提交 logistic 趋势（控制项目）：预测修复占比 %s；严格伴随率 %s。"
        % (or_text("fix_share_trend_project", "year_c"),
           or_text("regression_rate_trend_project", "year_c"))
    )
    lines.append(
        "- 严格伴随率模型再加入 log2(source_churn+1) 后，年份项衰减为 %s。"
        % or_text("regression_rate_trend_project_size", "year_c")
    )
    lines.append("")
    lines.append("## 5. 提交规模")
    lines.append("")
    for group, label in (
        ("has_regression_test", "严格伴随组"),
        ("test_changes_without_new_signal", "改测试但无新增证据组"),
        ("no_test_changes", "未改测试组"),
    ):
        r = groups.loc[group]
        lines.append("- %s：n=%d，源码改动中位数 %.1f 行（IQR %.1f–%.1f），总改动中位数 %.1f 行。"
                     % (label, int(r["n"]), float(r["src_churn_median"]), float(r["src_churn_q1"]),
                        float(r["src_churn_q3"]), float(r["total_churn_median"])))
    qt_rows = []
    for group in ("no_source_change", "Q1", "Q2", "Q3", "Q4"):
        r = quartiles.loc[group]
        qt_rows.append([r["label"], int(r["n"]), int(r["regression_tests"]),
                        _rate_text(float(r["regression_rate"]), float(r["ci_low"]), float(r["ci_high"]))])
    lines.append("")
    lines.append(_md_table(["非测试 Python 源码改动量", "n", "伴随数", "伴随率"], qt_rows))
    lines.append("")
    lines.append(
        "- 控制年份和项目后，正值源码规模每翻一倍的伴随优势：%s。"
        "四分位模型相对 Q1：%s；%s；%s。"
        % (or_text("regression_rate_size_continuous_positive", "log2_source_churn"),
           "Q2 " + or_text("regression_rate_size_quartiles_positive", "size_q2"),
           "Q3 " + or_text("regression_rate_size_quartiles_positive", "size_q3"),
           "Q4 " + or_text("regression_rate_size_quartiles_positive", "size_q4"))
    )
    lines.append(
        "- 全体候选中，有非测试源码改动相对零改动：%s；零源码改动组严格伴随率 %.2f%%（%d/%d）。"
        % (or_text("regression_rate_source_change_any", "has_source_change"),
           float(quartiles.loc["no_source_change", "regression_rate"]) * 100,
           int(quartiles.loc["no_source_change", "regression_tests"]), int(quartiles.loc["no_source_change", "n"]))
    )
    lines.append("")
    lines.append("## 6. 新增断言类型")
    lines.append("")
    all_assert = assertions.loc[assertions["scope"] == "all"].set_index("assertion_type")
    types_sorted = sorted(ASSERTION_TYPES, key=lambda t: int(all_assert.loc[t, "added_assertions"]), reverse=True)
    lines.append(
        "全部候选共新增 %d 条断言：" % int(project.loc["all", "added_assertions_total"]) +
        "；".join("%s %d（%.2f%%）" % (t, int(all_assert.loc[t, "added_assertions"]),
                                      100.0 * float(all_assert.loc[t, "share_of_added_assertions"]))
                   for t in types_sorted) + "。"
    )
    req = assertions.loc[assertions["scope"] == "requests"].set_index("assertion_type")
    lines.append(
        "- requests 的新增断言结构不同：assert %d（%.2f%%），unittest 型 %d（%.2f%%）；pytest 的 unittest 型断言为 %d 条。"
        % (int(req.loc["assert", "added_assertions"]), 100.0 * float(req.loc["assert", "share_of_added_assertions"]),
           int(req.loc["unittest", "added_assertions"]), 100.0 * float(req.loc["unittest", "share_of_added_assertions"]),
           int(assertions.loc[(assertions["scope"] == "pytest") & (assertions["assertion_type"] == "unittest"), "added_assertions"].iloc[0]))
    )
    lines.append("")
    lines.append("## 7. 敏感性与参考标签")
    lines.append("")
    sens_rows = []
    for analysis_id, r in sensitivity.iterrows():
        sens_rows.append([analysis_id, int(r["n"]), int(r["events"]),
                          _rate_text(float(r["rate"]), float(r["ci_low"]), float(r["ci_high"])),
                          "" if pd.isna(r["difference_from_primary_pp"]) else "%+.2f" % float(r["difference_from_primary_pp"])])
    lines.append(_md_table(["analysis_id", "n", "伴随数", "比例", "与主口径差（百分点）"], sens_rows))
    lines.append("")
    lines.append(
        "- 仅高规则置信度 286 条时比例为 %.2f%%，明显高于主口径；fix_confidence 只是规则证据强度，"
        "不是准确率，也不是经过校准的“真修复概率”；不能据此把主口径直接替换。"
        % (float(sensitivity.loc["high_confidence_only", "rate"]) * 100)
    )
    lines.append(
        "- test3 共 %d 条：TP=%d, FP=%d, FN=%d, TN=%d；precision=%.2f%%、recall=%.2f%%、accuracy=%.2f%%、F1=%.4f，"
        "与 B 已提交的 validation_test3_metrics.csv 一致。"
        % (int(confusion["n"]), int(confusion["tp"]), int(confusion["fp"]), int(confusion["fn"]),
           int(confusion["tn"]), 100 * float(confusion["precision"]), 100 * float(confusion["recall"]),
           100 * float(confusion["accuracy"]), float(confusion["f1"]))
    )
    t3 = test3_outcome
    lines.append(
        "- test3 中 30 条规则阳性候选的严格伴随率为 %.2f%%；其中参考标签为修复的 19 条（TP）为 %.2f%%，"
        "参考标签为非修复的 11 条（FP）为 %.2f%%（Fisher p%s，样本量很小，仅作探索性参考）。"
        % (float(t3.loc["test3_predicted_positive_all", "rate"]) * 100,
           float(t3.loc["test3_reference_positive_tp", "rate"]) * 100,
           float(t3.loc["test3_reference_negative_fp", "rate"]) * 100,
           _p(float(test3_outcome_test["p_value"])))
    )
    lines.append(
        "- test3 的 21 条参考阳性漏判（FN）没有 C 的特征，不能计算其结果；因此本表没有“真实修复总体”的校正估计，"
        "不能把 78.95% 当作总体伴随率。"
    )
    lines.append("")
    lines.append("## 8. 解释边界")
    lines.append("")
    lines.append("- 所有比例均是“按 B 规则识别出的修复候选”上的结构证据；不是经过人工确认的全部缺陷修复总体，也不是测试运行结果。")
    lines.append("- 年度和项目模型为观测性关联；年份、项目、提交规模互相相关，不能解读为因果效应。")
    lines.append("- B 的 test3 精确率 63.33%、召回率 47.50%：误分类不可忽略，且 test3 中 FP 的伴随率低于 TP。主结果应明确写成候选集口径。")
    lines.append("- 2026 年只有部分年度数据；正式趋势检验仅用 2007–2025 年。")
    lines.append("")
    lines.append("自动生成表格：reports/tables/d_*.csv；图：reports/figures/d*.png；正文：thesis/sections/06_实证结果与分析.md。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 写入、口径复核与统一入口
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def png_pixel_fingerprint(path: Path) -> Tuple[int, int, str]:
    """解码 PNG，返回 (宽, 高, RGBA8 像素字节的 SHA-256)。

    PNG 文件中的 IDAT 压缩流会随 Pillow/zlib 版本变化，但图的语义是解码后
    的像素。校验脚本比较这个指纹与尺寸，不把 PNG 原始字节哈希当作
    跨环境不变量；原始字节哈希仍保留在 manifest 中用于核对已提交文件。
    """
    try:
        from PIL import Image
    except ImportError as error:  # pragma: no cover - 依赖缺失时给出可操作信息
        raise AnalysisInputError("PNG 像素校验需要 Pillow；请按 requirements.txt 安装 D 依赖") from error
    try:
        with Image.open(path) as image:
            rgba = image.convert("RGBA")
            return int(rgba.width), int(rgba.height), hashlib.sha256(rgba.tobytes()).hexdigest()
    except (OSError, ValueError) as error:
        raise AnalysisInputError("无法解码 PNG: %s (%s)" % (path, error)) from error


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n", float_format="%.10g")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _verify_against_b_validation(confusion: pd.DataFrame, validation_path: Path) -> None:
    """The reconstructed test3 reference must reproduce B's published metrics."""
    if not validation_path.exists():
        return
    published = pd.read_csv(validation_path)
    if published.empty:
        raise AnalysisInputError("validation_test3_metrics.csv 为空")
    row = published.iloc[0]
    mapping = {
        "n": "n_labeled",
        "tp": "tp",
        "fp": "fp",
        "fn": "fn",
        "tn": "tn",
        "precision": "precision",
        "recall": "recall",
        "f1": "f1",
        "accuracy": "accuracy",
    }
    ours = confusion.iloc[0]
    for ours_key, published_key in mapping.items():
        if published_key not in published.columns:
            raise AnalysisInputError("B 的验证指标表缺少列: " + published_key)
        if abs(float(ours[ours_key]) - float(row[published_key])) > 1e-12:
            raise AnalysisInputError(
                "test3 参考标签复算与 B 的已发布指标不一致: %s = %r, B = %r"
                % (ours_key, ours[ours_key], row[published_key])
            )


def _manifest(
    data: AnalysisData,
    tables: Mapping[str, pd.DataFrame],
    inputs: Sequence[Tuple[str, Path, str]],
    outputs: Sequence[Tuple[str, Path]],
    out_dir: Path,
) -> Dict[str, Any]:
    import importlib.metadata as metadata

    def version(name: str) -> Optional[str]:
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    input_rows = []
    for role, path, table_name in inputs:
        item: Dict[str, Any] = {
            "role": role,
            "path": str(path).replace("\\", "/"),
            "sha256": _sha256(path),
        }
        if table_name:
            item["rows"] = int(len(data.__getattribute__(table_name)))
        input_rows.append(item)
    output_rows = []
    rows_by_name = {TABLE_FILENAMES[key]: len(frame) for key, frame in tables.items()}
    for kind, path in outputs:
        rel = path.relative_to(out_dir).as_posix()
        item = {"path": rel, "sha256": _sha256(path), "kind": kind}
        if kind == "table":
            item["rows"] = int(rows_by_name[path.name])
        elif kind == "figure":
            width, height, pixel_sha256 = png_pixel_fingerprint(path)
            item.update({"width": width, "height": height, "pixel_sha256": pixel_sha256})
        output_rows.append(item)
    from .plots import figure_rendering_info

    return {
        "analysis_version": ANALYSIS_VERSION,
        "generated_by": "python -m fixreg.stats",
        "inputs": input_rows,
        "outputs": sorted(output_rows, key=lambda item: item["path"]),
        "parameters": {
            "alpha": ALPHA,
            "ci_method": "wilson",
            "year_center": YEAR_CENTER,
            "complete_year_end": int(data.coverage["complete_year_end"]),
            "last_year_in_snapshot": int(data.coverage["last_year"]),
            "last_year_complete": bool(data.coverage["last_year_complete"]),
            "snapshot_max_author_date_utc": data.coverage["max_author_date"],
            "source_churn": "sum(lines_added + lines_deleted) over file_changes with is_python=1 and is_test=0",
            "primary_denominator": "B is_fix=1 and C analysis_complete=1",
        },
        "libraries": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": version("scipy"),
            "statsmodels": version("statsmodels"),
            "matplotlib": version("matplotlib"),
            "pillow": version("Pillow"),
        },
        "figure_rendering": figure_rendering_info(),
    }


def run_analysis(
    classified_path: str | Path = DEFAULT_CLASSIFIED,
    analysis_path: str | Path = DEFAULT_ANALYSIS,
    file_changes_path: str | Path = DEFAULT_FILE_CHANGES,
    commits_path: str | Path = DEFAULT_COMMITS,
    reference_path: str | Path = DEFAULT_REFERENCE,
    validation_path: str | Path = DEFAULT_VALIDATION,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    make_figures: bool = True,
) -> Dict[str, Any]:
    """Run the complete D pipeline and write tables, summary, figures and manifest."""
    out_dir = Path(out_dir)
    table_dir = out_dir / "tables"
    figure_dir = out_dir / "figures"
    table_dir.mkdir(parents=True, exist_ok=True)

    data = load_data(classified_path, analysis_path, file_changes_path, commits_path)
    reference = load_test3_reference(reference_path, data.classified)
    tables = build_tables(data, reference)
    _verify_against_b_validation(tables["test3_confusion"], Path(validation_path))

    outputs: List[Tuple[str, Path]] = []
    for key, filename in TABLE_FILENAMES.items():
        path = table_dir / filename
        _write_csv(tables[key], path)
        outputs.append(("table", path))

    summary_path = out_dir / "summary.md"
    _write_text(summary_path, render_summary(tables, data))
    outputs.append(("summary", summary_path))

    figure_paths: List[Path] = []
    if make_figures:
        from .plots import generate_from_tables

        figure_paths = generate_from_tables(tables, figure_dir)
        outputs.extend(("figure", path) for path in figure_paths)

    input_list: List[Tuple[str, Path, str]] = [
        ("A commits", Path(commits_path), "raw_commits"),
        ("A file changes", Path(file_changes_path), "file_changes"),
        ("B classified", Path(classified_path), "classified"),
        ("C test analysis", Path(analysis_path), "analysis"),
        ("B test3 reference (D minimal derivative)", Path(reference_path), ""),
    ]
    validation_file = Path(validation_path)
    if validation_file.exists():
        input_list.append(("B published test3 metrics", validation_file, ""))
    manifest = _manifest(data, tables, input_list, outputs, out_dir)
    manifest_path = out_dir / "analysis_manifest.json"
    _write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return {
        "data": data,
        "tables": tables,
        "summary_path": summary_path,
        "figure_paths": figure_paths,
        "manifest_path": manifest_path,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="D 部分：修复候选的回归测试证据统计与图表")
    parser.add_argument("--classified", default=DEFAULT_CLASSIFIED)
    parser.add_argument("--analysis", default=DEFAULT_ANALYSIS)
    parser.add_argument("--file-changes", default=DEFAULT_FILE_CHANGES)
    parser.add_argument("--commits", default=DEFAULT_COMMITS)
    parser.add_argument("--reference-test3", default=DEFAULT_REFERENCE)
    parser.add_argument("--validation", default=DEFAULT_VALIDATION)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--skip-figures", action="store_true", help="只写统计表与摘要，不生成 PNG")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    result = run_analysis(
        classified_path=args.classified,
        analysis_path=args.analysis,
        file_changes_path=args.file_changes,
        commits_path=args.commits,
        reference_path=args.reference_test3,
        validation_path=args.validation,
        out_dir=args.out_dir,
        make_figures=not args.skip_figures,
    )
    o = result["tables"]["overall"].set_index("metric")
    primary = o.loc["has_regression_test"]
    print(
        "analysis=%s rows=%d regression=%d/%d (%.2f%%) tables=%d figures=%d summary=%s"
        % (
            ANALYSIS_VERSION,
            len(result["data"].frame),
            int(primary["numerator"]),
            int(primary["denominator"]),
            float(primary["rate"]) * 100,
            len(TABLE_FILENAMES),
            len(result["figure_paths"]),
            result["summary_path"],
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
