"""B 交付物的只读一致性核验（标准库实现）。

运行::

    python tools/verify_b_delivery.py

不修改任何正式数据；返回码 0 表示快照、分类、抽样材料与分配约束全部通过。
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from tempfile import TemporaryDirectory
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fixreg.commit_classifier import CLASSIFIER_VERSION, OUTPUT_COLUMNS  # noqa: E402
from fixreg.labeling import (  # noqa: E402
    build_labeling_materials,
    evaluate_files,
    BLIND_COLUMNS,
    MANUAL_COLUMNS,
    RATER_COLUMNS,
    RATER_IDS,
    SET_ORDER,
)


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    raw = ROOT / "data" / "raw"
    manifest = json.loads((raw / "MANIFEST.json").read_text(encoding="utf-8"))
    normalized_equivalents: list[str] = []
    for name, meta in manifest["files"].items():
        path = raw / name
        check(path.exists(), f"原始快照缺少 {name}")
        payload = path.read_bytes()
        if len(payload) == meta["bytes"] and hashlib.sha256(payload).hexdigest() == meta["sha256"]:
            continue
        # GitHub 的 ZIP/raw 副本把 A 生成的部分 CRLF CSV 规范为 LF；内容等价但字节哈希不同。
        converted = payload.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") if b"\r\n" not in payload else b""
        check(
            len(converted) == meta["bytes"] and hashlib.sha256(converted).hexdigest() == meta["sha256"],
            f"{name} 的字节数和 SHA-256 与 MANIFEST 不一致（且不是纯换行差异）",
        )
        normalized_equivalents.append(name)
    if normalized_equivalents:
        print(
            "WARN raw manifest: 以下文件在 GitHub 副本中被规范为 LF，仅恢复 CRLF 后与 MANIFEST 字节一致；"
            f"B 未修改 data/raw/: {', '.join(normalized_equivalents)}"
        )
    else:
        print("OK raw manifest: all files match exact bytes")

    raw_fields, raw_rows = read(raw / "commits.csv")
    fields, rows = read(ROOT / "data" / "processed" / "commits_classified.csv")
    check(fields == raw_fields + OUTPUT_COLUMNS, "分类列不是原始 18 列后追加预期 6 列")
    check(len(raw_rows) == len(rows) == 20114, "主表不是 20,114 行")
    check(len({r["hash"] for r in rows}) == len(rows), "hash 不唯一")
    for i, (before, after) in enumerate(zip(raw_rows, rows), start=2):
        check(all(before[k] == after[k] for k in raw_fields), f"分类输出第 {i} 行修改了原始列")
        check(after["classifier_version"] == CLASSIFIER_VERSION, f"第 {i} 行版本不一致")
        check(after["fix_confidence"] in {"high", "medium", "low"}, f"第 {i} 行置信层非法")
        check(after["is_fix"] in {"0", "1"}, f"第 {i} 行 is_fix 非法")
        for column in ("fix_evidence", "noise_evidence"):
            evidence = json.loads(after[column])
            check(isinstance(evidence, list), f"第 {i} 行 {column} 不是数组")
            for item in evidence:
                check(set(item) == {"rule_id", "field", "span"}, f"第 {i} 行证据字段形状错误")
                if column == "fix_evidence":
                    # FIX_VERB 等规则在屏蔽括号/保护词的等长串上匹配，span 仍应是原标题子串。
                    check(item["span"] and item["span"] in after["message_first_line"], f"第 {i} 行证据 span 不回指原标题")
        if after["is_fix"] == "1":
            check(bool(json.loads(after["fix_evidence"])), f"第 {i} 行预测正类无正向证据")
    print("OK classification: original columns preserved; 20,114 unique rows; evidence JSON valid")

    _, summary = read(ROOT / "reports" / "tables" / "classification_summary.csv")
    check(sum(int(x["n"]) for x in summary) == len(rows), "classification_summary 合计不等于主表")
    counts = Counter((r["project"], r["is_fix"], r["fix_confidence"]) for r in rows)
    check(all(int(x["n"]) == counts[(x["project"], x["is_fix"], x["fix_confidence"])] for x in summary), "分类汇总与全量不一致")
    positives = sum(c for (_, is_fix, _), c in counts.items() if is_fix == "1")
    check(positives == 1963, f"当前冻结版本预期 1,963 条预测正类，实际 {positives}")
    print(f"OK summary: predicted positive={positives}/{len(rows)} ({positives / len(rows):.2%})")

    labels = ROOT / "data" / "labels"
    frozen = json.loads((labels / "freeze_manifest.json").read_text(encoding="utf-8"))
    for name, digest in frozen["sha256"].items():
        check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"冻结文件变化 {name}")
    with TemporaryDirectory(dir=ROOT) as tmp:
        scratch = Path(tmp)
        build_labeling_materials(ROOT / "data/processed/commits_classified.csv", scratch)
        generated = {name: read(scratch / f"{name}_key.csv")[1] for name in SET_ORDER}
        metrics = evaluate_files(labels / "manual_labels.csv", scratch / "test3_key.csv", scratch / "metrics.csv")
        stored = read(ROOT / "reports/tables/validation_test3_metrics.csv")[1][0]
        check(all(str(v) == stored[k] for k, v in metrics.items()), "test3 指标不匹配")
    _, processed = fields, rows
    processed_by_hash = {r["hash"]: r for r in processed}
    all_hashes: list[str] = []
    all_ids: set[str] = set()
    keys_by_set: dict[str, list[dict[str, str]]] = {}
    for name in SET_ORDER:
        blind_fields, blind = read(labels / f"{name}_blind.csv")
        key = generated[name]
        local = labels / f"{name}_key.csv"
        if local.exists():
            check(read(local)[1] == key, f"{name} 本地 key 与复抽结果不符")
        check(blind_fields == BLIND_COLUMNS, f"{name}_blind.csv 列头泄露/错误")
        keys_by_set[name] = key
        check(len(blind) == len(key), f"{name} 盲标与 key 行数不等")
        for b, k in zip(blind, key):
            check(b["sample_id"] == k["sample_id"] and b["hash"] == k["hash"], f"{name} 盲标/key 对齐错误")
            check(b["hash"] in processed_by_hash, f"{name} 哈希不在主表")
            check(not any(col in b for col in ("is_fix", "fix_score", "fix_confidence", "fix_evidence", "noise_evidence", "rule_label", "stratum")), f"{name} 盲标表出现标签字段")
            check(b["message"] == processed_by_hash[b["hash"]]["message"], f"{name} 盲标 message 与原表不同")
            source = processed_by_hash[b["hash"]]
            check(k["rule_label"] == source["is_fix"] and k["rule_score"] == source["fix_score"], f"{name} key 与全量预测不符")
            all_hashes.append(b["hash"])
            all_ids.add(b["sample_id"])
    check(len(all_hashes) == len(set(all_hashes)) == 525, "五个集合不是 525 条互不重叠提交")
    check(len(all_ids) == 525, "sample_id 不唯一")
    expected_sizes = {"pilot": 45, "dev": 60, "test1": 60, "test2": 60, "test3": 300}
    check(all(len(keys_by_set[n]) == n_expected for n, n_expected in expected_sizes.items()), "集合规模不符")
    print("OK blind/key: 525 disjoint commits; blind headers contain no classifier output")

    by_sample: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for rater in RATER_IDS:
        rfields, rrows = read(labels / f"manual_labels_{rater}.csv")
        check(rfields == RATER_COLUMNS, f"{rater} 模板列头错误")
        check(len(rrows) == 141, f"{rater} 分配不是 141 条")
        check(Counter(r["set"] for r in rrows) == Counter({"pilot": 45, "dev": 12, "test1": 12, "test2": 12, "test3": 60}), f"{rater} 集合分配不均")
        check(all(r["annotator_id"] == rater for r in rrows), f"{rater} annotator_id 错误")
        for r in rrows:
            check(r["manual_label"] in {"", "0", "1", "uncertain"}, f"{rater} 存在非法初标值 {r['manual_label']!r}")
            by_sample[r["sample_id"]].append((rater, r["manual_label"]))
    check(set(by_sample) == all_ids, "分配表与盲标 sample_id 不相等")
    for name in SET_ORDER:
        for k in keys_by_set[name]:
            assigned = [rater for rater, _ in by_sample[k["sample_id"]]]
            expected_raters = list(RATER_IDS) if name == "pilot" else None
            if expected_raters is not None:
                check(assigned == expected_raters, f"{k['sample_id']} pilot 未分给全部五人")
            else:
                check(len(assigned) == 1, f"{k['sample_id']} 非 pilot 样本分配人数不为 1")
    print("OK rater sheets: each rater=141 [pilot45/dev12/test1-12/test2-12/test3-60], values valid")

    mfields, mrows = read(labels / "manual_labels.csv")
    check(mfields == MANUAL_COLUMNS and len(mrows) == 525, "最终共识模板不完整")
    check({r["sample_id"] for r in mrows} == all_ids, "最终共识模板 sample_id 不匹配")
    final = {r["sample_id"]: r["manual_label"] for r in mrows}
    reference = read(ROOT / "data/processed/d_test3_reference.csv")[1]
    expected = {}
    for row in generated["test3"]:
        sid = row["sample_id"]
        expected[sid] = {k: row[k] for k in ("sample_id", "project", "hash", "stratum", "rule_label")}
        expected[sid]["reference_label"] = final[sid]
    check(len(reference) == 300 and {r["sample_id"]: r for r in reference} == expected,
          "D 的 test3 参考表与冻结标签不一致")
    print("OK D reference: 300 rows, six fields and metrics verified")
    filled = sum(r["manual_label"] != "" for r in mrows)
    source = labels / "independent_clean"
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    for item in manifest["files"]:
        name = f"manual_labels_{item['rater']}.csv"
        path = source / name
        check(hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256_filled"], f"{name} 来源变化")
        original = {r["sample_id"]: r for r in read(path)[1]}
        for row in read(labels / name)[1]:
            check(all(row[k] == original[row["sample_id"]][k]
                      for k in ("set", "manual_label", "label_note", "needs_discussion")),
                  f"{name} 与来源不一致 {row['sample_id']}")
    pending = {r["sample_id"] for r in read(labels / "adjudication_queue.csv")[1]}
    decisions = {r["sample_id"]: r["final_label"] for r in read(labels / "adjudication_log.csv")[1]
                 if r["final_label"] in {"0", "1"}}
    check(pending.isdisjoint(decisions) and pending == {r["sample_id"] for r in mrows if not r["manual_label"]},
          "待议队列与汇总不一致")
    for row in mrows:
        votes = {v for _, v in by_sample[row["sample_id"]]}
        expected = next(iter(votes)) if votes in ({"0"}, {"1"}) else ""
        check(row["manual_label"] == decisions.get(row["sample_id"], expected),
              f"汇总标签异常 {row['sample_id']}")
    print(f"INFO final consensus currently filled: {filled}/525 (空白不是 0 标签)")

    manifest_path = labels / "sampling_manifest.json"
    sm = json.loads(manifest_path.read_text(encoding="utf-8"))
    check(sm["total_unique"] == 525 and all(v == 141 for v in sm["judgments_per_rater"].values()), "抽样清单与文件不一致")
    print("ALL B DELIVERY CHECKS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
