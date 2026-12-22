"""核对 A 的主表、B 的分类结果与五份复核表。"""

import argparse
from collections import Counter
from pathlib import Path

from .labeling import RATER_IDS, _read_csv


def check(data: Path) -> None:
    raw = _read_csv(data / "raw/commits.csv")
    classified = _read_csv(data / "processed/commits_classified.csv")
    commits = {(r["project"], r["hash"]): r for r in raw}
    if len(commits) != len(raw) or len(raw) != len(classified):
        raise ValueError("提交重复或分类行数与主表不一致")
    seen = set()
    for row in classified:
        key = row["project"], row["hash"]
        if key in seen or key not in commits or row["is_fix"] not in {"0", "1"}:
            raise ValueError(f"分类记录异常 {key}")
        if any(row[k] != v for k, v in commits[key].items()):
            raise ValueError(f"分类结果改变了主表字段 {key}")
        seen.add(key)

    labels = data / "labels"
    assigned = Counter()
    expected = {}
    for rater in RATER_IDS:
        tasks = _read_csv(labels / f"assignment_{rater}.csv")
        pending = {r["sample_id"]: r for r in tasks}
        if len(pending) != len(tasks):
            raise ValueError(f"{rater} 分配表存在重复编号")
        rows = _read_csv(labels / "independent_clean" / f"manual_labels_{rater}.csv")
        for row in rows:
            sid = row["sample_id"]
            task = pending.pop(sid, None)
            if not task or task["set"] != row["set"]:
                raise ValueError(f"{rater} 样本错配或重复 {sid}")
            key = task["project"], task["hash"]
            identity = (key, task["set"])
            if expected.setdefault(sid, identity) != identity:
                raise ValueError(f"跨表编号冲突 {sid}")
            if row["project"] != key[0] or row["message"] != commits[key]["message"]:
                raise ValueError(f"{rater} 提交说明错配 {sid}")
            label = row["manual_label"]
            flag = row["needs_discussion"]
            if label not in {"0", "1", "uncertain"} or flag not in {"yes", "no"}:
                raise ValueError(f"{rater} 标注值无效 {sid}")
            if label == "uncertain" and (flag != "yes" or not row["label_note"].strip()):
                raise ValueError(f"{rater} 待议项缺少理由或标记 {sid}")
            assigned[sid] += 1
        if pending:
            raise ValueError(f"{rater} 缺少 {len(pending)} 条记录")
        print(rater, dict(Counter(r["manual_label"] for r in rows)))
    for sid, (_, group) in expected.items():
        if assigned[sid] != (len(RATER_IDS) if group == "pilot" else 1):
            raise ValueError(f"分配次数异常 {sid}")
    print(f"提交 {len(seen)}，样本 {len(expected)}，复核行 {sum(assigned.values())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    check(parser.parse_args().data)
