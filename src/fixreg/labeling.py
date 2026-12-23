"""人工盲标材料生成、进展核对与分类器验证。

本模块不生成任何“人工标签”。它只负责：

1. 用固定随机种子从全量提交中抽取互不重叠的盲标集；
2. 写出不含分类器结果的盲标表，以及单独保存的对照 key；
3. 读取五位成员实际填写的标签，计算一致性和分类器指标。

标注集设计
----------
* ``pilot``：45 条，供五人共同试标、修订规范和计算标注者一致性；
* ``dev`` / ``test1`` / ``test2``：各 60 条，类别富集的诊断集，用于规则误差
  分析；它们不能直接当作总体准确率的无偏估计；
* ``test3``：300 条，按项目规模比例分配的分层随机样本。若分类器在抽取
  test3 后未再根据其标签调参，则其总体指标可作为未参与调参的最终验证结果。

标签值：``1`` 表示缺陷修复提交，``0`` 表示非缺陷修复提交，
``uncertain`` 只用于第一轮独立标注；共识表 ``manual_labels.csv`` 只能为 0/1。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Mapping, Sequence


DEFAULT_SEED = "20261221"
RATER_IDS = tuple(f"rater_{i}" for i in range(1, 6))
SET_ORDER = ("pilot", "dev", "test1", "test2", "test3")
SET_PREFIX = {"pilot": "P", "dev": "D", "test1": "T1", "test2": "T2", "test3": "T3"}

# 每个项目在诊断集中的配额。pytest/requests/attrs 使用同一配额，便于比较误差类型；
# 这不是总体比例抽样，因此诊断集指标不能直接外推总体。
PILOT_QUOTAS = {"pos_high": 3, "pos_other": 3, "boundary": 4, "neg_other": 5}
DIAG_QUOTAS = {"pos_high": 2, "pos_other": 6, "boundary": 4, "neg_other": 8}
FINAL_TEST_SIZE = 300

BLIND_COLUMNS = ["sample_id", "project", "hash", "date", "message"]
KEY_COLUMNS = [
    "sample_id",
    "set",
    "project",
    "hash",
    "stratum",
    "rule_label",
    "rule_score",
    "rule_confidence",
    "rule_evidence",
    "noise_evidence",
    "classifier_version",
]
RATER_COLUMNS = [
    "sample_id",
    "set",
    "annotator_id",
    "manual_label",
    "label_note",
    "needs_discussion",
]
MANUAL_COLUMNS = ["sample_id", "set", "manual_label", "label_note"]
METRIC_COLUMNS = [
    "n_labeled",
    "tp",
    "fp",
    "fn",
    "tn",
    "precision",
    "recall",
    "f1",
    "accuracy",
]


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _write_csv(path: str | Path, columns: Sequence[str], rows: Iterable[Mapping[str, object]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _rank(seed: str, *parts: str) -> str:
    payload = "|".join((seed, *parts)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def stratum_of(row: Mapping[str, str]) -> str:
    is_fix = str(row["is_fix"])
    confidence = str(row["fix_confidence"])
    if is_fix == "1" and confidence == "high":
        return "pos_high"
    if is_fix == "1":
        return "pos_other"
    if is_fix == "0" and confidence == "low":
        return "boundary"
    if is_fix == "0":
        return "neg_other"
    raise ValueError(f"未知分类结果: is_fix={is_fix!r}, confidence={confidence!r}")


def _take_quota(
    pool: list[dict[str, str]],
    quota: int,
    seed: str,
    set_name: str,
    project: str,
    stratum: str,
) -> list[dict[str, str]]:
    if len(pool) < quota:
        raise ValueError(
            f"{set_name}/{project}/{stratum} 需要 {quota} 条但只有 {len(pool)} 条；"
            "请调整配额或先更新分类规则，不能静默少抽。"
        )
    ranked = sorted(pool, key=lambda r: _rank(seed, set_name, project, stratum, r["hash"]))
    return ranked[:quota]


def _apportion(counts: Mapping[str, int], total: int) -> dict[str, int]:
    """最大余数法按项目规模分配最终测试集名额。"""

    population = sum(counts.values())
    if total > population:
        raise ValueError("抽样数不能超过总体")
    exact = {k: total * v / population for k, v in counts.items()}
    base = {k: math.floor(v) for k, v in exact.items()}
    remaining = total - sum(base.values())
    order = sorted(counts, key=lambda k: (-(exact[k] - base[k]), k))
    for key in order[:remaining]:
        base[key] += 1
    return base


def draw_samples(
    rows: Sequence[Mapping[str, str]],
    seed: str = DEFAULT_SEED,
    final_size: int = FINAL_TEST_SIZE,
) -> dict[str, list[dict[str, str]]]:
    """从已分类全量数据中抽取四个非重叠集合（含 pilot）。"""

    needed = {"hash", "project", "is_fix", "fix_confidence"}
    if rows and not needed.issubset(rows[0]):
        raise ValueError(f"输入分类表缺少列: {sorted(needed - set(rows[0]))}")
    if len({r["hash"] for r in rows}) != len(rows):
        raise ValueError("输入分类表 hash 不唯一")
    remaining: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        remaining[row["project"]].append(dict(row))
    projects = sorted(remaining)
    selected: dict[str, list[dict[str, str]]] = {name: [] for name in SET_ORDER}

    def take_strata(set_name: str, quotas: Mapping[str, int]) -> None:
        for project in projects:
            for stratum, quota in quotas.items():
                pool = [r for r in remaining[project] if stratum_of(r) == stratum]
                chosen = _take_quota(pool, quota, seed, set_name, project, stratum)
                chosen_hashes = {r["hash"] for r in chosen}
                remaining[project] = [r for r in remaining[project] if r["hash"] not in chosen_hashes]
                for row in chosen:
                    item = dict(row)
                    item["_set"] = set_name
                    item["_stratum"] = stratum
                    selected[set_name].append(item)

    take_strata("pilot", PILOT_QUOTAS)
    for set_name in ("dev", "test1", "test2"):
        take_strata(set_name, DIAG_QUOTAS)

    allocation = _apportion({p: len(remaining[p]) for p in projects}, final_size)
    for project in projects:
        quota = allocation[project]
        ranked = sorted(remaining[project], key=lambda r: _rank(seed, "test3", project, r["hash"]))
        if len(ranked) < quota:
            raise ValueError(f"test3/{project} 剩余样本不足: {len(ranked)} < {quota}")
        for row in ranked[:quota]:
            item = dict(row)
            item["_set"] = "test3"
            # 最终集不按预测结果分层；stratum 仅作为未展示的事后分析标记。
            item["_stratum"] = stratum_of(item)
            selected["test3"].append(item)

    # 同一集合内再次按哈希打乱，sample_id 不透露规则命中/置信度。
    for set_name in SET_ORDER:
        selected[set_name].sort(key=lambda r: _rank(seed, "order", set_name, r["hash"]))
    return selected


def _blind_row(row: Mapping[str, str], sample_id: str) -> dict[str, str]:
    return {
        "sample_id": sample_id,
        "project": row["project"],
        "hash": row["hash"],
        "date": row.get("author_date", "")[:10],
        "message": row.get("message", ""),
    }


def _key_row(row: Mapping[str, str], sample_id: str) -> dict[str, str]:
    return {
        "sample_id": sample_id,
        "set": row["_set"],
        "project": row["project"],
        "hash": row["hash"],
        "stratum": row["_stratum"],
        "rule_label": str(row["is_fix"]),
        "rule_score": str(row["fix_score"]),
        "rule_confidence": str(row["fix_confidence"]),
        "rule_evidence": row.get("fix_evidence", ""),
        "noise_evidence": row.get("noise_evidence", ""),
        "classifier_version": row.get("classifier_version", ""),
    }


def build_labeling_materials(
    classified_path: str | Path,
    labels_dir: str | Path,
    seed: str = DEFAULT_SEED,
    final_size: int = FINAL_TEST_SIZE,
) -> dict[str, object]:
    """写出盲标表、私有 key、分发/回填模板及抽样清单。"""

    rows = _read_csv(classified_path)
    selected = draw_samples(rows, seed=seed, final_size=final_size)
    labels_dir = Path(labels_dir)
    labels_dir.mkdir(parents=True, exist_ok=True)

    id_by_hash: dict[str, str] = {}
    assignments: dict[str, list[dict[str, str]]] = {r: [] for r in RATER_IDS}
    manifest_sets: dict[str, object] = {}
    all_keys: list[dict[str, str]] = []
    all_consensus: list[dict[str, str]] = []

    for set_name in SET_ORDER:
        chunk = selected[set_name]
        prefix = SET_PREFIX[set_name]
        blind_rows: list[dict[str, str]] = []
        key_rows: list[dict[str, str]] = []
        for index, row in enumerate(chunk, start=1):
            sample_id = f"{prefix}-{index:03d}"
            id_by_hash[row["hash"]] = sample_id
            blind_rows.append(_blind_row(row, sample_id))
            key_row = _key_row(row, sample_id)
            key_rows.append(key_row)
            all_keys.append(key_row)
            all_consensus.append({"sample_id": sample_id, "set": set_name, "manual_label": "", "label_note": ""})

        _write_csv(labels_dir / f"{set_name}_blind.csv", BLIND_COLUMNS, blind_rows)
        _write_csv(labels_dir / f"{set_name}_key.csv", KEY_COLUMNS, key_rows)

        if set_name == "pilot":
            for rater in RATER_IDS:
                for row in blind_rows:
                    assignments[rater].append(
                        {
                            "sample_id": row["sample_id"],
                            "set": set_name,
                            "annotator_id": rater,
                            "manual_label": "",
                            "label_note": "",
                            "needs_discussion": "",
                            "_project": row["project"],
                            "_hash": row["hash"],
                        }
                    )
        else:
            # 每名成员在本集合恰好分到 n/5 条；按集合内乱序 round-robin，避免整块分给同一人。
            for i, row in enumerate(blind_rows):
                rater = RATER_IDS[i % len(RATER_IDS)]
                assignments[rater].append(
                    {
                        "sample_id": row["sample_id"],
                        "set": set_name,
                        "annotator_id": rater,
                        "manual_label": "",
                        "label_note": "",
                        "needs_discussion": "",
                        "_project": row["project"],
                        "_hash": row["hash"],
                    }
                )

        strata = Counter(row["stratum"] for row in key_rows)
        projects = Counter(row["project"] for row in key_rows)
        manifest_sets[set_name] = {
            "n": len(chunk),
            "prefix": prefix,
            "per_project": dict(sorted(projects.items())),
            "classifier_strata": dict(sorted(strata.items())),
            "role": (
                "试标与一致性校准，不进入最终准确率"
                if set_name == "pilot"
                else "类别富集的诊断集，不用于外推总体准确率"
                if set_name != "test3"
                else "按项目比例的分层随机最终测试集；规则冻结后不得据其调参"
            ),
        }

    for rater in RATER_IDS:
        rows_for_rater = sorted(assignments[rater], key=lambda r: (SET_ORDER.index(r["set"]), r["sample_id"]))
        _write_csv(labels_dir / f"manual_labels_{rater}.csv", RATER_COLUMNS, rows_for_rater)
        # 同时给出每人的盲标阅读顺序表，便于按行对照，不暴露 key。
        read_rows = []
        for assignment in rows_for_rater:
            read_rows.append(
                {
                    "sample_id": assignment["sample_id"],
                    "set": assignment["set"],
                    "project": assignment["_project"],
                    "hash": assignment["_hash"],
                }
            )
        _write_csv(labels_dir / f"assignment_{rater}.csv", ["sample_id", "set", "project", "hash"], read_rows)

    _write_csv(labels_dir / "manual_labels.csv", MANUAL_COLUMNS, all_consensus)
    _write_csv(labels_dir / "adjudication_log.csv", [
        "sample_id", "set", "initial_labels", "final_label", "reason", "adjudicators", "date"
    ], [])

    manifest = {
        "seed": seed,
        "population_n": len(rows),
        "final_test_n": final_size,
        "classifier_version": rows[0].get("classifier_version", "") if rows else "",
        "rater_ids": list(RATER_IDS),
        "sets": manifest_sets,
        "total_unique": sum(v["n"] for v in manifest_sets.values()),  # type: ignore[index]
        "judgments_per_rater": {r: len(assignments[r]) for r in RATER_IDS},
        "notes": [
            "pilot 由五人全部标注；其余集合按 sample_id 的集合内随机顺序等量分配。",
            "所有 *_key.csv 在五人的初始标签全部提交并锁定前不得给标注者查看。",
            "最终准确率主表只使用 test3 共识标签；dev/test1/test2 仅用于透明的误差分析。",
            "若 test3 生成后修改了分类规则，必须将旧 test3 标记为退役并用新版本重新抽样。",
        ],
    }
    (labels_dir / "sampling_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def _parse_binary(value: str, *, allow_uncertain: bool = False) -> int | None:
    value = str(value).strip().lower()
    if value in {"1", "0"}:
        return int(value)
    if allow_uncertain and value in {"uncertain", "u", "?"}:
        return -1
    return None


def metrics_from_labels(
    predictions: Mapping[str, int],
    gold: Mapping[str, int],
) -> dict[str, object]:
    """计算二分类指标；gold 应已经是裁决后的 0/1。"""

    missing = sorted(set(predictions) - set(gold))
    if missing:
        raise ValueError(f"缺少 {len(missing)} 条人工共识标签，例如 {missing[:3]}")
    common = sorted(gold)
    if not common:
        raise ValueError("没有可评估的人工标签")
    tp = fp = fn = tn = 0
    for sample_id in common:
        pred = int(predictions[sample_id])
        true = int(gold[sample_id])
        if pred not in (0, 1) or true not in (0, 1):
            raise ValueError("预测与人工共识标签都必须是 0/1")
        if pred == 1 and true == 1:
            tp += 1
        elif pred == 1 and true == 0:
            fp += 1
        elif pred == 0 and true == 1:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    accuracy = (tp + tn) / len(common)
    return {
        "n_labeled": len(common),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": accuracy,
    }


def fleiss_kappa(ratings: Sequence[Sequence[int]]) -> dict[str, object]:
    """完全设计（每项由同样 m 位评分者评 0/1）的 Fleiss' kappa。"""

    if not ratings:
        raise ValueError("没有可计算一致性的评分")
    m = len(ratings[0])
    if m < 2 or any(len(row) != m for row in ratings):
        raise ValueError("ratings 必须是非空等长方阵，且每项至少两位评分者")
    n_items = len(ratings)
    # n_ij: 每个类别被多少评分者选中。
    counts = [[sum(1 for x in row if x == 0), sum(1 for x in row if x == 1)] for row in ratings]
    p_i = [(sum(nij * nij for nij in row) - m) / (m * (m - 1)) for row in counts]
    p_bar = sum(p_i) / n_items
    p_categories = [sum(row[j] for row in counts) / (n_items * m) for j in range(2)]
    p_e = sum(p * p for p in p_categories)
    if abs(1 - p_e) < 1e-15:
        kappa = None
    else:
        kappa = (p_bar - p_e) / (1 - p_e)
    return {
        "n_items": n_items,
        "n_raters": m,
        "percent_agreement": p_bar,
        "fleiss_kappa": kappa,
    }


def agreement_from_rater_files(
    labels_dir: str | Path,
    set_name: str = "pilot",
    allowed_raters: Sequence[str] = RATER_IDS,
) -> dict[str, object]:
    """在公共试标集上计算一致性；未填/uncertain 的样本整项排除，并报告数量。"""

    rows_by_sample: dict[str, dict[str, int | None]] = defaultdict(dict)
    for rater in allowed_raters:
        for row in _read_csv(Path(labels_dir) / f"manual_labels_{rater}.csv"):
            if row.get("set") != set_name:
                continue
            rows_by_sample[row["sample_id"]][rater] = _parse_binary(row.get("manual_label", ""), allow_uncertain=True)
    if not rows_by_sample:
        raise ValueError(f"{set_name} 没有可读取的标注")
    ratings: list[list[int]] = []
    incomplete = uncertain = 0
    for sample in sorted(rows_by_sample):
        by_rater = rows_by_sample[sample]
        if len(by_rater) != len(allowed_raters) or any(r not in by_rater for r in allowed_raters):
            raise ValueError(f"{sample} 缺少部分评分者，无法做完全设计一致性分析")
        values = [by_rater[r] for r in allowed_raters]
        if any(v is None for v in values):
            incomplete += 1
            continue
        if any(v == -1 for v in values):
            uncertain += 1
            continue
        ratings.append([int(v) for v in values])  # type: ignore[arg-type]
    result = fleiss_kappa(ratings) if ratings else {"n_items": 0, "n_raters": len(allowed_raters), "percent_agreement": None, "fleiss_kappa": None}
    result["set"] = set_name
    result["n_assigned"] = len(rows_by_sample)
    result["n_blank_or_invalid"] = incomplete
    result["n_with_uncertain"] = uncertain
    return result


def draft_consensus(labels_dir: str | Path) -> dict[str, int]:
    """把已提交的独立标签汇总为``manual_labels_draft.csv``与待裁决队列。

    只自动接受两种无争议情形：
    * pilot：五人均给出数值标签且完全一致；
    * 其余集合：唯一分配到的评分者给出数值标签。

    有 uncertain、空白、异议的样本不自动生成最终标签，进入
    ``adjudication_queue.csv``，由组员复核后再写入 ``manual_labels.csv``。
    """

    labels_dir = Path(labels_dir)
    observed: dict[str, list[tuple[str, str]]] = defaultdict(list)
    set_by_sample: dict[str, str] = {}
    order: list[str] = []
    for rater in RATER_IDS:
        path = labels_dir / f"manual_labels_{rater}.csv"
        if not path.exists():
            continue
        for row in _read_csv(path):
            sid = row["sample_id"]
            if sid not in observed:
                order.append(sid)
            observed[sid].append((rater, str(row.get("manual_label", "")).strip()))
            set_by_sample[sid] = row["set"]
    # 保持生成时的集合内编号顺序：pilot, dev, test1, test2, test3。
    def key(sid: str) -> tuple[int, str]:
        set_name = set_by_sample[sid]
        return (SET_ORDER.index(set_name), sid)

    draft_rows: list[dict[str, str]] = []
    queue: list[dict[str, str]] = []
    accepted = queued = 0
    for sid in sorted(order, key=key):
        set_name = set_by_sample[sid]
        labels = observed[sid]
        raw = ";".join(f"{rater}={value if value else '<blank>'}" for rater, value in sorted(labels))
        parsed = [_parse_binary(value, allow_uncertain=True) for _, value in labels]
        numeric = all(value in (0, 1) for value in parsed)
        reason = ""
        final: int | None = None
        if set_name == "pilot":
            if len(labels) != len(RATER_IDS):
                reason = "missing_rater"
            elif not numeric:
                reason = "uncertain_or_blank"
            elif len(set(parsed)) != 1:
                reason = "non_unanimous"
            else:
                final = int(parsed[0])  # type: ignore[arg-type]
        else:
            if len(labels) != 1:
                reason = "unexpected_assignment_count"
            elif not numeric:
                reason = "uncertain_or_blank"
            else:
                final = int(parsed[0])  # type: ignore[arg-type]
        if final is None:
            queued += 1
            queue.append({"sample_id": sid, "set": set_name, "initial_labels": raw, "queue_reason": reason})
            draft_rows.append({"sample_id": sid, "set": set_name, "manual_label": "", "label_note": f"待裁决：{reason}"})
        else:
            accepted += 1
            note = "五人独立初标一致（5/5）" if set_name == "pilot" else "单人初标，未有异议"
            draft_rows.append({"sample_id": sid, "set": set_name, "manual_label": str(final), "label_note": note})
    _write_csv(labels_dir / "manual_labels_draft.csv", MANUAL_COLUMNS, draft_rows)
    _write_csv(labels_dir / "adjudication_queue.csv", ["sample_id", "set", "initial_labels", "queue_reason"], queue)
    return {"total": len(order), "accepted": accepted, "queued_for_adjudication": queued}


def evaluate_files(
    labels_path: str | Path,
    key_path: str | Path,
    metrics_out: str | Path,
) -> dict[str, object]:
    """用最终人工共识表评估一个集合，写 validation*_metrics.csv。"""

    labels = _read_csv(labels_path)
    keys = _read_csv(key_path)
    predictions = {row["sample_id"]: int(row["rule_label"]) for row in keys}
    gold: dict[str, int] = {}
    for row in labels:
        if row["sample_id"] not in predictions:
            # 允许传入包含全部集合的总共识表；本命令只评估 key 对应的集合。
            continue
        parsed = _parse_binary(row.get("manual_label", ""))
        if parsed is None:
            # 空/uncertain 表示尚未形成最终标签；仅忽略该条并报告 n_labeled 减少。
            continue
        gold[row["sample_id"]] = parsed
    result = metrics_from_labels({sid: predictions[sid] for sid in gold}, gold)
    result["set"] = keys[0]["set"] if keys else Path(key_path).stem.replace("_key", "")
    result["n_missing_or_nonbinary"] = len(predictions) - len(gold)
    result["classifier_version"] = keys[0].get("classifier_version", "") if keys else ""
    _write_csv(metrics_out, ["set", "classifier_version", *METRIC_COLUMNS, "n_missing_or_nonbinary"], [result])
    return result


def labeling_status(labels_dir: str | Path) -> list[dict[str, object]]:
    """统计每名评分者/集合的已填数，便于开工前检查。"""

    labels_dir = Path(labels_dir)
    status: list[dict[str, object]] = []
    for rater in RATER_IDS:
        path = labels_dir / f"manual_labels_{rater}.csv"
        rows = _read_csv(path) if path.exists() else []
        for set_name in SET_ORDER:
            subset = [r for r in rows if r["set"] == set_name]
            numeric = sum(_parse_binary(r.get("manual_label", "")) is not None for r in subset)
            uncertain = sum(str(r.get("manual_label", "")).strip().lower() in {"uncertain", "u", "?"} for r in subset)
            status.append({
                "rater": rater, "set": set_name, "assigned": len(subset),
                "numeric": numeric, "uncertain": uncertain, "blank": len(subset) - numeric - uncertain,
            })
    return status


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="B 模块：盲标材料、一致性及分类指标")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="从分类结果生成盲标表、key 与回填模板")
    p_build.add_argument("--classified", required=True)
    p_build.add_argument("--labels-dir", required=True)
    p_build.add_argument("--seed", default=DEFAULT_SEED)
    p_build.add_argument("--final-size", type=int, default=FINAL_TEST_SIZE)

    p_status = sub.add_parser("status", help="查看各评分者/集合回填进度")
    p_status.add_argument("--labels-dir", required=True)
    p_status.add_argument("--out")

    p_agree = sub.add_parser("agreement", help="在公共试标集计算 Fleiss' kappa")
    p_agree.add_argument("--labels-dir", required=True)
    p_agree.add_argument("--set", dest="set_name", default="pilot")
    p_agree.add_argument("--out", required=True)

    p_eval = sub.add_parser("evaluate", help="用最终共识标签计算分类器指标")
    p_eval.add_argument("--labels", required=True, help="manual_labels.csv（或集合专用共识表）")
    p_eval.add_argument("--key", required=True)
    p_eval.add_argument("--out", required=True)

    p_consensus = sub.add_parser("consensus", help="从已提交的独立标签生成共识草稿和待裁决队列")
    p_consensus.add_argument("--labels-dir", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "build":
        manifest = build_labeling_materials(args.classified, args.labels_dir, args.seed, args.final_size)
        print(json.dumps({"total_unique": manifest["total_unique"], "judgments_per_rater": manifest["judgments_per_rater"]}, ensure_ascii=False))
    elif args.command == "status":
        status = labeling_status(args.labels_dir)
        if args.out:
            _write_csv(args.out, ["rater", "set", "assigned", "numeric", "uncertain", "blank"], status)
        for row in status:
            print(row)
    elif args.command == "agreement":
        result = agreement_from_rater_files(args.labels_dir, args.set_name)
        _write_csv(args.out, ["set", "n_assigned", "n_items", "n_raters", "percent_agreement", "fleiss_kappa", "n_blank_or_invalid", "n_with_uncertain"], [result])
        print(json.dumps(result, ensure_ascii=False))
    elif args.command == "evaluate":
        result = evaluate_files(args.labels, args.key, args.out)
        print(json.dumps(result, ensure_ascii=False))
    elif args.command == "consensus":
        result = draft_consensus(args.labels_dir)
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
