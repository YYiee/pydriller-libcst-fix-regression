"""从五份冻结表重建 B 的参考标签和诊断结果。"""
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fixreg.check_review import check
from fixreg.labeling import (
    MANUAL_COLUMNS, RATER_COLUMNS, RATER_IDS, _read_csv, _write_csv,
    draft_consensus, evaluate_files, labeling_status,
)


def rebuild(root: Path) -> None:
    labels = root / "data/labels"
    source = labels / "independent_clean"
    check(root / "data")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    hashes = {item["rater"]: item["sha256_filled"] for item in manifest["files"]}
    decisions = _read_csv(labels / "adjudication_log.csv")

    with TemporaryDirectory(dir=root) as temp:
        stage = Path(temp)
        work = stage / "data/labels"
        tables = stage / "reports/tables"
        audit = []
        notes = {}
        for rater in RATER_IDS:
            path = source / f"manual_labels_{rater}.csv"
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != hashes[rater]:
                raise ValueError(f"{rater} 与冻结清单不一致")
            rows = _read_csv(path)
            for row in rows:
                row["annotator_id"] = rater
                notes.setdefault(row["sample_id"], row["label_note"])
            _write_csv(work / path.name, RATER_COLUMNS, rows)
            audit.append(dict(rater=rater, source=path.relative_to(root).as_posix(),
                              sha256=digest, rows=len(rows)))
        _write_csv(tables / "annotation_import_audit.csv", list(audit[0]), audit)
        status = labeling_status(work)
        _write_csv(tables / "validation_status.csv", list(status[0]), status)
        counts = draft_consensus(work)
        draft = _read_csv(work / "manual_labels_draft.csv")
        if len(draft) != 525 or sum(row["assigned"] for row in status) != 705:
            raise ValueError("样本数量或分配总数错误")
        for row in draft:
            row["label_note"] = notes[row["sample_id"]]
        _write_csv(work / "manual_labels_draft.csv", MANUAL_COLUMNS, draft)
        final = {row["sample_id"]: row.copy() for row in draft}
        pending = {row["sample_id"]: row for row in _read_csv(work / "adjudication_queue.csv")}
        for decision in decisions:
            sid = decision["sample_id"]
            initial = pending.pop(sid, None)
            if initial is None or any(initial[k] != decision[k] for k in ("set", "initial_labels")):
                raise ValueError(f"裁决重复、初标不一致或样本未进入裁决队列 {sid}")
            if decision["final_label"] not in {"0", "1"} or not decision["reason"].strip() or not decision["date"]:
                raise ValueError(f"裁决信息不完整 {sid}")
            final[sid].update(manual_label=decision["final_label"], label_note=decision["reason"])
        _write_csv(work / "manual_labels.csv", MANUAL_COLUMNS, final.values())
        queue = list(pending.values())
        counts.update(adjudicated=len(decisions), pending=len(queue))
        commits = {r["sample_id"]: r for path in labels.glob("*_blind.csv")
                   for r in _read_csv(path)}
        repos = {r["project"]: r["repo_url"].removesuffix(".git")
                 for r in _read_csv(root / "data/raw/projects_meta.csv")}
        for row in queue:
            sid = row["sample_id"]
            commit = commits[sid]
            project = commit["project"]
            row.update(queue_reason=notes[sid], project=project,
                       message=commit["message"],
                       commit_url=f"{repos[project]}/commit/{commit['hash']}",
                       review_by="全组讨论" if row["set"] == "pilot" else "第二名成员复核")
        _write_csv(work / "adjudication_queue.csv",
                   ["sample_id", "set", "initial_labels", "queue_reason", "project",
                    "message", "commit_url", "review_by"], queue)

        pilot = [row for row in draft if row["set"] == "pilot"]
        summary = dict(set="pilot", n_assigned=len(pilot),
                       n_items=sum(bool(row["manual_label"]) for row in pilot),
                       n_with_uncertain=sum(not row["manual_label"] for row in pilot),
                       percent_agreement="", fleiss_kappa="", status="shared_labels")
        _write_csv(tables / "agreement_pilot.csv", list(summary), [summary])
        metrics = evaluate_files(work / "manual_labels.csv", labels / "test3_key.csv",
                                 tables / "validation_test3_metrics.csv")
        metrics["reference"] = "shared_review"
        _write_csv(tables / "validation_test3_metrics.csv", list(metrics), [metrics])
        for path in stage.rglob("*.csv"):
            target = root / path.relative_to(stage)
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)
        print(counts, metrics)


if __name__ == "__main__":
    rebuild(ROOT)
