"""C 交付物的只读一致性核验（标准库实现，不依赖 LibCST / 仓库）。

运行::

    python tools/verify_c_delivery.py

默认核验 ``data/processed/fix_test_analysis.csv`` 与 B 的分类结果、C 声称的
计数是否自洽；返回码 0 表示通过。
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ANALYZER_VERSION = "c-libcst-1.0.0"
ASSERTION_TYPES = {
    "assert",
    "pytest.raises",
    "pytest.warns",
    "unittest",
    "mock",
    "numpy.testing",
    "fail",
}
OUTPUT_COLUMNS = [
    "project",
    "hash",
    "is_fix",
    "fix_confidence",
    "classifier_version",
    "has_test_changes",
    "n_test_files_changed",
    "n_test_files_analyzed",
    "has_new_test_function",
    "new_test_functions",
    "new_test_function_details",
    "removed_test_functions",
    "removed_test_function_details",
    "has_new_assertion",
    "added_assertions",
    "assertion_types_added",
    "removed_assertions",
    "added_assertion_details",
    "removed_assertion_details",
    "has_regression_test",
    "parse_fallback_files",
    "parse_fallback_details",
    "parse_error_files",
    "analysis_errors",
    "analysis_complete",
    "analyzer_version",
]


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def parse_json(row: dict[str, str], column: str, expected_type: type) -> object:
    value = json.loads(row[column])
    check(isinstance(value, expected_type), f"{row['hash']} 的 {column} 不是 {expected_type.__name__}")
    return value


def check_detail_list(row: dict[str, str], column: str, item_keys: set[str]) -> list[dict[str, object]]:
    value = parse_json(row, column, list)
    check(isinstance(value, list), f"{row['hash']} 的 {column} 不是数组")
    for item in value:
        check(isinstance(item, dict), f"{row['hash']} 的 {column} 元素不是对象")
        check(set(item) == item_keys, f"{row['hash']} 的 {column} 字段形状错误")
    return value  # type: ignore[return-value]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="核验 C 的 fix_test_analysis.csv")
    parser.add_argument(
        "--output",
        default=str(ROOT / "data" / "processed" / "fix_test_analysis.csv"),
        help="C 的输出 CSV",
    )
    parser.add_argument(
        "--classified",
        default=str(ROOT / "data" / "processed" / "commits_classified.csv"),
        help="B 的分类结果 CSV",
    )
    parser.add_argument(
        "--scope",
        choices=("fix", "all"),
        default="fix",
        help="输出是只含 fix 候选还是全量提交",
    )
    args = parser.parse_args(argv)

    output_path = Path(args.output)
    _, rows = read(output_path)
    fields, classified = read(Path(args.classified))
    check(fields is not None, "分类结果没有表头")
    output_fields = read(output_path)[0]
    check(output_fields == OUTPUT_COLUMNS, "输出列与 C 模块约定不一致")
    check(len(rows) == len({(r["project"], r["hash"]) for r in rows}), "输出存在重复 (project, hash)")

    if args.scope == "fix":
        expected = [r for r in classified if r["is_fix"] == "1"]
    else:
        expected = classified
    expected_keys = [(r["project"], r["hash"]) for r in expected]
    output_keys = [(r["project"], r["hash"]) for r in rows]
    check(output_keys == expected_keys, "输出键集合或顺序与 B 的分类结果不一致")
    by_key = {(r["project"], r["hash"]): r for r in classified}

    for row in rows:
        source = by_key[(row["project"], row["hash"])]
        label = row["hash"]
        check(row["is_fix"] == source["is_fix"], f"{label} 的 is_fix 未原样保留")
        check(
            row["fix_confidence"] == source.get("fix_confidence", ""),
            f"{label} 的 fix_confidence 未原样保留",
        )
        check(
            row["classifier_version"] == source.get("classifier_version", ""),
            f"{label} 的 classifier_version 未原样保留",
        )
        check(row["analyzer_version"] == ANALYZER_VERSION, f"{label} 的 analyzer_version 不一致")

        for column in ("has_test_changes", "has_new_test_function", "has_new_assertion", "has_regression_test", "analysis_complete"):
            check(row[column] in {"0", "1"}, f"{label} 的 {column} 不是 0/1")
        check(row["n_test_files_changed"].isdigit(), f"{label} 的 n_test_files_changed 不是非负整数")
        check(row["n_test_files_analyzed"].isdigit(), f"{label} 的 n_test_files_analyzed 不是非负整数")
        check(
            row["n_test_files_changed"] == source["test_files_changed"],
            f"{label} 的 n_test_files_changed 与 A 的 test_files_changed 不一致",
        )
        n_changed = int(row["n_test_files_changed"])
        n_analyzed = int(row["n_test_files_analyzed"])
        check(n_analyzed <= n_changed, f"{label} 的分析文件数超过改动文件数")

        new_functions = check_detail_list(
            row, "new_test_function_details", {"name", "file", "line"}
        )
        removed_functions = check_detail_list(
            row, "removed_test_function_details", {"name", "file", "line"}
        )
        added = check_detail_list(
            row, "added_assertion_details", {"type", "code", "file", "line", "function"}
        )
        removed = check_detail_list(
            row, "removed_assertion_details", {"type", "code", "file", "line", "function"}
        )
        for detail in new_functions + removed_functions:
            check(str(detail["name"]).startswith("test"), f"{label} 的函数证据名称不是 test*")
            check(str(detail["file"]), f"{label} 的函数证据缺少文件")
            check(isinstance(detail["line"], int) and detail["line"] > 0, f"{label} 的函数行号非法")
        for detail in added + removed:
            check(detail["type"] in ASSERTION_TYPES, f"{label} 出现未知断言类型 {detail['type']}")
            check(str(detail["code"]), f"{label} 的断言证据代码为空")
            check(str(detail["file"]), f"{label} 的断言证据缺少文件")
            check(isinstance(detail["line"], int) and detail["line"] > 0, f"{label} 的断言行号非法")

        check(int(row["new_test_functions"]) == len(new_functions), f"{label} 新增测试函数计数与明细不符")
        check(int(row["removed_test_functions"]) == len(removed_functions), f"{label} 删除测试函数计数与明细不符")
        check(int(row["added_assertions"]) == len(added), f"{label} 新增断言计数与明细不符")
        check(int(row["removed_assertions"]) == len(removed), f"{label} 删除断言计数与明细不符")

        types = parse_json(row, "assertion_types_added", dict)
        check(set(types) <= ASSERTION_TYPES, f"{label} 的 assertion_types_added 含未知类型")
        check(sum(int(v) for v in types.values()) == int(row["added_assertions"]), f"{label} 断言类型合计不符")
        actual_types = Counter(detail["type"] for detail in added)
        check(dict(actual_types) == {k: int(v) for k, v in types.items()}, f"{label} 断言类型明细不符")

        fallback_files = parse_json(row, "parse_fallback_files", list)
        fallback_details = check_detail_list(row, "parse_fallback_details", {"file", "side", "error"})
        error_files = parse_json(row, "parse_error_files", list)
        errors = check_detail_list(row, "analysis_errors", {"file", "side", "error"})
        check(len(fallback_files) == len(set(fallback_files)), f"{label} parse_fallback_files 有重复")
        check(len(error_files) == len(set(error_files)), f"{label} parse_error_files 有重复")
        check(
            set(fallback_files) == {item["file"] for item in fallback_details},
            f"{label} parse_fallback_files 与明细不一致",
        )
        check(
            set(error_files) == {item["file"] for item in errors},
            f"{label} parse_error_files 与分析错误明细不一致",
        )
        for item in fallback_details + errors:
            check(item["side"] in {"before", "after"}, f"{label} 的文件问题 side 非法")
            check(str(item["error"]), f"{label} 的文件问题缺少原因")

        check(
            int(row["has_test_changes"]) == int(n_changed > 0),
            f"{label} has_test_changes 与文件数不一致",
        )
        check(
            int(row["has_new_test_function"]) == int(int(row["new_test_functions"]) > 0),
            f"{label} has_new_test_function 与计数不一致",
        )
        check(
            int(row["has_new_assertion"]) == int(int(row["added_assertions"]) > 0),
            f"{label} has_new_assertion 与计数不一致",
        )
        expected_regression = int(
            n_changed > 0 and (int(row["new_test_functions"]) > 0 or int(row["added_assertions"]) > 0)
        )
        check(
            int(row["has_regression_test"]) == expected_regression,
            f"{label} has_regression_test 与定义不一致",
        )
        check(
            int(row["analysis_complete"]) == int(not errors),
            f"{label} analysis_complete 与错误明细不一致",
        )
        if int(row["analysis_complete"]):
            check(n_analyzed == n_changed, f"{label} 完整分析时 analyzed 应等于 changed")
        else:
            check(n_analyzed < n_changed, f"{label} 不完整分析时 analyzed 应小于 changed")

    with_test = sum(int(row["has_test_changes"]) for row in rows)
    regression = sum(int(row["has_regression_test"]) for row in rows)
    incomplete = sum(1 - int(row["analysis_complete"]) for row in rows)
    fallback_commits = sum(bool(json.loads(row["parse_fallback_files"])) for row in rows)
    print(
        f"OK C delivery: rows={len(rows)} with_test_changes={with_test} "
        f"has_regression_test={regression} fallback_commits={fallback_commits} "
        f"incomplete={incomplete}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
