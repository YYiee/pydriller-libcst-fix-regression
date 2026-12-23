"""透明、可复算的缺陷修复提交规则分类器（成员 B）。

设计目标
--------
* 仅根据提交说明（标题）判定，不使用测试是否变化、LibCST 结果或人工标签，
  避免下游结果反向泄漏到分类标签中。
* 每个预测和排除决定都保留规则编号与原始片段，便于人工抽检和误差分析。
* 规则表达“证据强弱”，不是经过校准的概率。最终的人工验证指标由
  :mod:`fixreg.labeling` 在独立盲标集上计算。

命令行::

    python -m fixreg.commit_classifier \
        --input data/raw/commits.csv \
        --output data/processed/commits_classified.csv \
        --summary reports/tables/classification_summary.csv

本模块只依赖 Python 标准库，便于 E 集成到统一入口。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


CLASSIFIER_VERSION = "b-rules-1.0.0"

OUTPUT_COLUMNS = [
    "is_fix",
    "fix_score",
    "fix_confidence",
    "fix_evidence",
    "noise_evidence",
    "classifier_version",
]


@dataclass(frozen=True)
class Evidence:
    """一条可定位的规则证据。``span`` 为原始标题中的匹配片段。"""

    rule_id: str
    span: str
    field: str = "message_first_line"

    def as_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "field": self.field, "span": self.span}


@dataclass(frozen=True)
class FixClassification:
    """单条提交说明的分类结果。"""

    is_fix: int
    fix_score: int
    fix_confidence: str
    fix_evidence: tuple[Evidence, ...]
    noise_evidence: tuple[Evidence, ...]

    def as_fields(self) -> dict[str, str | int]:
        return {
            "is_fix": self.is_fix,
            "fix_score": self.fix_score,
            "fix_confidence": self.fix_confidence,
            "fix_evidence": _evidence_json(self.fix_evidence),
            "noise_evidence": _evidence_json(self.noise_evidence),
            "classifier_version": CLASSIFIER_VERSION,
        }


def _evidence_json(items: Iterable[Evidence]) -> str:
    return json.dumps(
        [item.as_dict() for item in items],
        ensure_ascii=False,
        separators=(",", ":"),
    )


# ---------------------------------------------------------------------------
# 规范化与规则表
# ---------------------------------------------------------------------------

# 只屏蔽括号内部、保持字符下标不变，防止 PR 编号/括号里的说明被当标题主张。
# 原生标题只取首行，正常不会嵌套很深的括号；循环可处理常见的两层嵌套。
_PARENS_RE = re.compile(r"\([^()]*\)")

# 先保护常见非缺陷词，避免把其中的 fix 当动词（如 fixture、prefix、postfix）。
# 实际上词边界已经排除了这些情况；这里保留显式规则用于说明和回归测试。
_NON_DEFECT_FIX_WORDS = re.compile(
    r"\b(?:fixtures?|prefix(?:es|ed)?|suffix(?:es)?|postfix|affix(?:es)?|"
    r"transfix|infix)\b",
    re.IGNORECASE,
)

_FIX_VERBS = re.compile(
    r"(?<![a-z0-9])(?:hotfix(?:es|ed|ing)?|bugfix(?:es|ed|ing)?|"
    r"fix(?:es|ed|ing)?)(?![a-z0-9])",
    re.IGNORECASE,
)

_CORRECT_VERBS = re.compile(
    r"^\s*(?:[a-z][a-z0-9_-]{0,24}:\s*)?"
    r"(?:correct(?:s|ed|ing|ly)?|rectif(?:y|ies|ied|ying))(?![a-z0-9])",
    re.IGNORECASE,
)

_ISSUE_RESOLUTION = re.compile(
    r"(?<![a-z0-9])(?:fix(?:es|ed|ing)?|resolv(?:e|es|ed|ing)|"
    r"address(?:es|ed|ing)?|clos(?:e|es|ed|ing))\s+(?:issue\s*)?[#]?\d+\b",
    re.IGNORECASE,
)

_BUGFIX_PHRASE = re.compile(
    r"(?<![a-z0-9])(?:bug\s*fix(?:es|ed|ing)?|bugfix(?:es|ed|ing)?)(?![._-])|"
    r"(?<![a-z0-9])(?:"
    r"fix(?:es|ed|ing)?\s+(?:a\s+|the\s+)?bugs?\b|"
    r"fix(?:es|ed|ing)?\s+(?:an?\s+|the\s+)?(?:issues?|errors?|problems?)\b|"
    r"fixed\s+(?:issue|bug)s?\b)",
    re.IGNORECASE,
)

_HARD_DEFECT_RE = re.compile(
    r"(?<![a-z0-9])(?:crash(?:es|ed|ing)?|segfault(?:s)?|exception(?:s)?|"
    r"traceback(?:s)?|deadlock(?:s)?|data\s+race|race\s+condition(?:s)?|"
    r"infinite\s+loop(?:s)?|memory\s+leak(?:s)?|leak(?:s|ed|ing)?|"
    r"regression(?:s)?|vulnerabilit(?:y|ies)|CVE-\d{4}-\d+|security\s+(?:issue|bug|flaw)|"
    r"typeerror|valueerror|keyerror|attributeerror|importerror|modulenotfounderror|"
    r"indexerror|runtimeerror|oserror|ioerror|zerodivisionerror|"
    r"nameerror|lookuperror|assertionerror|timeout(?:s)?|"
    r"overflowerror|unicodedecodeerror|unicodeencodeerror)(?![a-z0-9])",
    re.IGNORECASE,
)

_SOFT_DEFECT_RE = re.compile(
    r"(?<![a-z0-9])(?:bug(?:s|gy)?|error(?:s)?|fail(?:s|ed|ing|ure|ures)?|"
    r"broken|breaks|incorrect(?:ly)?|wrong(?:ly)?|invalid|missing|"
    r"unexpected(?:ly)?|hang(?:s|ing)?|hung|corrupt(?:s|ed|ion)?|"
    r"duplicat(?:e|es|ed|ion)|regress(?:es|ed|ing)?|glitch(?:es)?|"
    r"flak(?:y|iness)|off[- ]by[- ]one|doesn'?t\s+work|does\s+not\s+work|"
    r"not\s+working|won'?t\s+work|not\s+rendered|not\s+working)(?![a-z0-9])",
    re.IGNORECASE,
)

_CORRECTIVE_SAFETY_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"(?:don'?t|do\s+not|never|avoid|prevent|stop)\s+(?:[a-z][a-z0-9_'.-]*\s+){0,4}"
    r"(?:crash(?:es|ed|ing)?|fail(?:s|ed|ing|ure)?|error(?:s)?|exception(?:s)?|"
    r"hang(?:s|ing)?|leak(?:s|ing)?|overwrit(?:e|es|ing)|double\s+decode|"
    r"rais(?:e|es|ing)\s+(?:an?\s+)?(?:error|exception))"
    r"|(?:crash(?:es|ed|ing)?|fail(?:s|ed|ing)?|break(?:s|ing)?)\s+(?:when|if|with|on)\b"
    r"|(?:no\s+longer|not)\s+(?:crash(?:es|ed|ing)?|fail(?:s|ed|ing)?|break(?:s|ing)?)"
    r"|(?:handle|treat|make|ensure|make\s+sure)\b.{0,65}\b"
    r"(?:correctly|properly|gracefully|safely)\b"
    r")(?![a-z0-9])",
    re.IGNORECASE,
)

# 明确不是本课题正类的维护活动。命中即否决，分数不能覆盖。
# 注意：维护词出现在“when/for ...”语境不一定是否定证据，因此多数规则检查
# “动作词 + 宾语窗口”，而不是对 docs/tests/build 等词做全标题封杀。
_DIRECT_OBJECT_PREFIX = (
    r"(?:fix(?:es|ed|ing)?|correct(?:s|ed|ing|ly)?|rectif(?:y|ies|ied|ying))"
    r"\s+(?:(?:up|out|a|an|the|some|any|minor|small|more|various|few|several|"
    r"broken|flaky|failing|wrong|missing|bad|trailing|unnecessary|remaining|"
    r"inconsistent|outdated|obsolete|incorrect|excessive)\s+){0,4}"
)

_VETO_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "VETO_REVERT",
        re.compile(r"^\s*revert\b|^\s*revert\s*:", re.IGNORECASE),
    ),
    (
        "VETO_AUTOFIX",
        re.compile(
            r"pre-commit\.ci.*auto\s*fix|auto(?:matically)?\s+fix(?:es|ed)?\s+(?:from|by)\s+pre-commit|"
            r"\bautofix(?:es)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_MAINTENANCE_SCOPE",
        re.compile(
            r"^\s*(?:docs?|documentation|changelog|readme|style|lint|typing|mypy|ruff|"
            r"pre-commit|ci|build|chore|release|packaging|tests?|testing)\s*(?:\([^)]*\))?\s*:",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_CHORE_LEADING_ACTION",
        re.compile(
            r"^\s*(?:rename|move|relocate|reorganize|reorganise|document|clean\s*up|"
            r"reformat|format|lint|remove|drop|deprecate|modernize|modernise|"
            r"simplify|refactor|revert)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_CONFIG_FILE_TITLE",
        re.compile(
            r"^\s*[a-z0-9_.-]+\.(?:ini|toml|cfg|conf|yml|yaml|txt|rst|md)\s*:",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_NOMINAL_FIX",
        re.compile(
            r"^\s*(?:a\s+|an\s+|the\s+)?(?:possible|potential|proposed|quick|small|minor|"
            r"temporary|fallback)?\s*(?:style|lint|typing|test|docs?|coverage|build|ci|"
            r"formatting|whitespace)\s+fix(?:es)?\b|"
            r"^\s*(?:fixes|changes)\s+to\s+(?:docs?|tests?|style|lint|typing|coverage|build|ci)\b|"
            r"^\s*(?:some|various|minor|small|more|remaining|additional|assorted)\s+fix(?:es)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_UPDATE_DEPENDENCY",
        re.compile(
            r"^\s*(?:update|upgrade|bump)\s+[a-z0-9_.-]+\s+(?:to|from)\b|"
            r"^\s*(?:update|upgrade|bump)\s+(?:deps?|dependencies|requirements?|"
            r"pre-commit|urllib3|setuptools|packaging|typing[-_]extensions)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_TYPO_SPELLING",
        re.compile(
            r"(?<![a-z0-9])(?:typos?|typoes|misspelling(?:s)?|spelling|grammar|"
            r"capitalization|capitalisation|punctuation|wording|stylistic|spacing|"
            r"line\s+endings?)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_MAINTENANCE_OBJECT",
        re.compile(
            _DIRECT_OBJECT_PREFIX
            + r"(?:docs?|documentation|docstrings?|comments?|readme|changelog|links?|"
            r"badges?|anchors?|markup|sphinx|doctests?|doctesting|examples?|rst|newsfragments?|"
            r"release\s+notes?|versionadded|versionchanged|mention|intersphinx|rtd|"
            r"readthedocs|restructured\s*text|reST|website|"
            r"tests?|test_[a-z0-9_]+|testsuite|test\s+suite|test\s+cases?|"
            r"flake8|lint(?:ing)?|style|code[- ]style|formatting|indent(?:ation)?|"
            r"isort|unused|imports?|typing|mypy|pyright|pylint|ruff|coverage|codecov|"
            r"whitespace|white[- ]space|pre-commit|travis|appveyor|ci|"
            r"github\s+actions?|workflows?|pipelines?|build|packaging|release|"
            r"deps?|dependencies|requirements?|setuptools|wheel)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_DOC_FILE",
        re.compile(
            r"(?<![a-z0-9])(?:history|news|changes|readme|changelog|authors|contributing)"
            r"(?:\.[a-z0-9]+)?\s+file\b|\.(?:rst|md)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_STATIC_ANALYSIS_TOOL",
        re.compile(
            r"(?<![a-z0-9])(?:flake8|pycodestyle|pep8|isort|pre-commit|ruff|pylint|mypy|"
            r"pyright|type[- ]?(?:checking|annotations?|hints?|ignores?)|coverage|codecov)"
            r"(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "VETO_CI_BUILD_RELEASE",
        re.compile(
            r"(?<![a-z0-9])(?:travis|appveyor|dependabot|setuptools|wheel|changelog|"
            r"newsfragments?|release\s+notes?|metadata|license|authors?|"
            r"github\s+profile|funding|sponsor(?:s|ship)?|tidelift|azure(?:\s+pipelines?)?|"
            r"toctree|regendoc|faq|makefile|makefle)"
            r"(?![a-z0-9])|^\s*(?:ci|build|release|bump|chore|packaging)\s*(?:\([^)]*\))?\s*:",
            re.IGNORECASE,
        ),
    ),
)

# 这些否定只降低把握/分数，不单独否决（例如标题既有维护活动又确指运行时缺陷）。
_NOISE_RULES: tuple[tuple[str, re.Pattern[str], int], ...] = (
    (
        "NOISE_ADD_FEATURE",
        re.compile(
            r"^\s*(?:add|allow|support|introduce|implement|improve|enhance|refactor|"
            r"simplify|modernize|update|upgrade|remove|drop|deprecate|rename|move)\b",
            re.IGNORECASE,
        ),
        -1,
    ),
    (
        "NOISE_DOC_CONTEXT",
        re.compile(
            r"(?<![a-z0-9])(?:docs?|documentation|docstrings?|comments?|readme|changelog|"
            r"links?|badges?|markup|sphinx|examples?|rst)(?![a-z0-9])",
            re.IGNORECASE,
        ),
        -1,
    ),
)


def _mask_parentheses(title: str) -> str:
    """屏蔽括号内容但保持长度，证据下标仍能映射回原串。"""

    masked = title
    while True:
        updated = _PARENS_RE.sub(lambda m: " " * len(m.group(0)), masked)
        if updated == masked:
            return masked
        masked = updated


def _all_matches(pattern: re.Pattern[str], text: str, original: str | None = None) -> list[str]:
    """返回匹配证据片段。

    ``text`` 可能是屏蔽括号/保护词后的等长副本；传入 ``original`` 时按相同的
    ``start:end`` 下标切回原标题，确保证据片段是原始标题的真实子串。
    """

    source = text if original is None else original
    return [source[m.start() : m.end()].strip() for m in pattern.finditer(text)]


def _dedupe_evidence(items: Sequence[Evidence]) -> tuple[Evidence, ...]:
    seen: set[tuple[str, str]] = set()
    kept: list[Evidence] = []
    for item in items:
        key = (item.rule_id, item.span.lower())
        if key not in seen:
            seen.add(key)
            kept.append(item)
    return tuple(kept)


def classify_message(title: str) -> FixClassification:
    """对提交说明标题进行分类。

    规则：
      * 先识别明确维护性/回退类否定证据（一票否决）；
      * 修复动词 + 缺陷证据打分，避免固定把裸 ``fix`` 当作高置信正类；
      * 得分 >= 2 判为修复；得分 == 1 为低置信边界样本（保守判 0）；
      * 其余保守判 0，并保留可供抽检的噪声证据。

    ``title`` 传入 ``message_first_line`` 最合适；若传入完整 message，只使用
    第一行，和冻结快照中的标题字段保持同一口径。
    """

    first_line = next((line.strip() for line in str(title).splitlines() if line.strip()), "")
    if not first_line:
        return FixClassification(0, 0, "low", (), ())

    masked = _mask_parentheses(first_line)

    positive: list[Evidence] = []
    negative: list[Evidence] = []
    score = 0
    vetoed = False

    # 1) 否决规则：先收集所有反证，避免只看第一个关键词。
    for rule_id, pattern in _VETO_RULES:
        hits = _all_matches(pattern, first_line)
        if hits:
            vetoed = True
            negative.extend(Evidence(rule_id, span) for span in hits)
            score -= 4

    # 2) 修复/纠正动词。只匹配括号之外且不是 fixture/prefix 等词的动词。
    #    清除保护词，防止像 "fixture" 这种词虽然不满足词边界，也被误以为动词。
    protected = _NON_DEFECT_FIX_WORDS.sub(lambda m: " " * len(m.group(0)), masked)
    fix_hits = _all_matches(_FIX_VERBS, protected, first_line)
    if fix_hits:
        positive.extend(Evidence("FIX_VERB", span) for span in fix_hits)
        score += 2

    correct_hits = _all_matches(_CORRECT_VERBS, protected, first_line)
    if correct_hits:
        positive.extend(Evidence("CORRECTIVE_VERB", span) for span in correct_hits)
        score += 2

    issue_hits = _all_matches(_ISSUE_RESOLUTION, masked, first_line)
    if issue_hits:
        positive.extend(Evidence("ISSUE_RESOLUTION", span) for span in issue_hits)
        # 关联/关闭 issue 只是辅助证据：Feature Request 也会被 close。
        score += 1

    bugfix_hits = _all_matches(_BUGFIX_PHRASE, masked, first_line)
    if bugfix_hits:
        positive.extend(Evidence("BUGFIX_PHRASE", span) for span in bugfix_hits)
        score += 2

    safety_hits = _all_matches(_CORRECTIVE_SAFETY_RE, masked, first_line)
    if safety_hits:
        positive.extend(Evidence("CORRECTIVE_SAFETY", span) for span in safety_hits)
        score += 2

    hard_hits = _all_matches(_HARD_DEFECT_RE, masked, first_line)
    if hard_hits:
        positive.extend(Evidence("HARD_DEFECT_TERM", span) for span in hard_hits)
        score += min(2, len(set(h.lower() for h in hard_hits)))

    soft_hits = _all_matches(_SOFT_DEFECT_RE, masked, first_line)
    if soft_hits:
        # 去重后计分，避免一个 soft 词在多个模式里重复加分。
        positive.extend(Evidence("SOFT_DEFECT_TERM", span) for span in soft_hits)
        score += min(2, len(set(h.lower() for h in soft_hits)))

    # 3) 仅作减分的语境信号。
    for rule_id, pattern, delta in _NOISE_RULES:
        hits = _all_matches(pattern, first_line)
        if hits:
            negative.extend(Evidence(rule_id, span) for span in hits)
            score += delta

    positive_tuple = _dedupe_evidence(positive)
    negative_tuple = _dedupe_evidence(negative)

    # 4) 判定。阈值的选择是工程先验，不是准确率结论；需在标注后校准。
    has_positive_action = bool(fix_hits or correct_hits or bugfix_hits or safety_hits)
    if vetoed:
        is_fix = 0
        confidence = "high"
    elif score >= 4 and has_positive_action:
        is_fix, confidence = 1, "high"
    elif score >= 2 and has_positive_action:
        is_fix, confidence = 1, "medium"
    elif score == 1 or (score >= 2 and not has_positive_action):
        # 仅有缺陷名词而没有修复动作，或仅弱信号：不把它硬判为修复。
        is_fix, confidence = 0, "low"
    elif score == 0:
        is_fix, confidence = 0, "medium"
    else:
        is_fix, confidence = 0, "high"

    return FixClassification(
        is_fix=is_fix,
        fix_score=int(score),
        fix_confidence=confidence,
        fix_evidence=positive_tuple,
        noise_evidence=negative_tuple,
    )


def classify_row(row: dict[str, str]) -> dict[str, str]:
    """为 commits.csv 的一行追加 B 的分类字段，不修改原始字段。"""

    result = dict(row)
    result.update(classify_message(row.get("message_first_line", "")).as_fields())
    return result


def classify_rows(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    return [classify_row(row) for row in rows]


def classify_csv(
    input_path: str | Path,
    output_path: str | Path,
    summary_path: str | Path | None = None,
) -> Counter[tuple[str, str, str]]:
    """读取原始主表，写出全量逐提交分类结果和可选的汇总表。"""

    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames is None:
            raise ValueError(f"输入 CSV 没有表头: {input_path}")
        if "message_first_line" not in reader.fieldnames:
            raise ValueError("输入主表缺少 message_first_line 列")
        original_fields = list(reader.fieldnames)
        if any(col in original_fields for col in OUTPUT_COLUMNS):
            raise ValueError("输入表已经包含分类字段，拒绝覆盖以免重复追加")
        rows = [classify_row(row) for row in reader]

    with output_path.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=original_fields + OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    counts: Counter[tuple[str, str, str]] = Counter()
    for row in rows:
        counts[(row["project"], str(row["is_fix"]), row["fix_confidence"])] += 1

    if summary_path is not None:
        summary_path = Path(summary_path)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_path.open("w", encoding="utf-8", newline="") as dst:
            writer = csv.writer(dst)
            writer.writerow(["project", "is_fix", "fix_confidence", "n"])
            for (project, is_fix, confidence), n in sorted(counts.items()):
                writer.writerow([project, is_fix, confidence, n])

    return counts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="按提交标题输出可解释的缺陷修复分类字段")
    parser.add_argument("--input", required=True, help="A 的冻结 commits.csv")
    parser.add_argument("--output", required=True, help="追加分类字段后的全量输出 CSV")
    parser.add_argument("--summary", help="可选：按项目/预测/置信层的汇总 CSV")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    counts = classify_csv(args.input, args.output, args.summary)
    n = sum(counts.values())
    n_fix = sum(v for (_, is_fix, _), v in counts.items() if is_fix == "1")
    print(f"classifier={CLASSIFIER_VERSION} rows={n} is_fix=1={n_fix} ({n_fix / n:.2%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
