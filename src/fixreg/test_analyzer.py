"""基于 LibCST 的测试变更与断言识别（成员 C）。

本模块只回答“测试代码发生了什么变化”，不判断提交是否属于缺陷修复，也不做
实证统计；缺陷修复标签来自 B 的 ``commits_classified.csv``。

识别口径
--------
* 测试文件：复用 :func:`fixreg.paths.is_test_path`。文件名 ``test_*.py`` /
  ``*_test.py``，或位于 ``test/``、``tests/``、``testing/`` 下的 ``.py``；
  ``conftest.py`` 不算测试用例文件。
* 测试函数：函数名以 ``test`` 开头，包含 ``async def``。
* 断言七类：``assert`` 语句、``pytest.raises``、``pytest.warns``、
  ``unittest`` 的 ``assertXxx``、mock 的 ``assert_called*`` / ``assert_awaited*``、
  ``numpy.testing`` 的 ``assert_*``、``pytest.fail`` / ``self.fail``。
* 断言差分：把断言表示为 ``(类型, 规范化源码文本)`` 的多重集合，修改后减去
  修改前得到新增断言，反向得到删除断言。规范化会去掉注释和空白，因此纯格式
  调整不会被计为新断言。
* 解析失败：LibCST 无法解析（例如历史 Python 2 语法）时退化为逐行正则统计，
  并在 ``parse_fallback_files`` 中记录文件，不直接丢弃提交。

命令行::

    python -m fixreg.test_analyzer \\
        --classified data/processed/commits_classified.csv \\
        --file-changes data/raw/file_changes.csv \\
        --repos-root repos \\
        --output data/processed/fix_test_analysis.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import tokenize
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

try:  # LibCST 是 C 模块的运行时依赖；缺失时给出明确提示。
    import libcst as cst
    from libcst.metadata import MetadataWrapper, PositionProvider
except ImportError as exc:  # pragma: no cover - 依赖缺失时由运行环境报错
    raise ImportError(
        "fixreg.test_analyzer 需要 libcst，请先安装依赖："
        "pip install --target .deps libcst"
    ) from exc

from .gitutils import get_files_at
from .paths import is_test_path


ANALYZER_VERSION = "c-libcst-1.0.0"

# 顺序同时也是 assertion_types_added 中键的稳定顺序。
ASSERTION_TYPES = (
    "assert",
    "pytest.raises",
    "pytest.warns",
    "unittest",
    "mock",
    "numpy.testing",
    "fail",
)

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


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TestFunction:
    """一个测试函数定义及其在文件中的起始行。"""

    # pytest 会把名字以 Test 开头的类误当测试类；这里明确排除。
    __test__ = False

    name: str
    line: int


@dataclass(frozen=True)
class Assertion:
    """一条断言及其规范化源码文本。"""

    kind: str
    code: str
    line: int
    function: str | None = None


@dataclass(frozen=True)
class SourceAnalysis:
    """单个文件版本的语法树分析结果。"""

    test_functions: tuple[TestFunction, ...] = ()
    assertions: tuple[Assertion, ...] = ()
    parse_fallback: bool = False
    fallback_reason: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class SourceDiff:
    """同一测试文件修改前后的差异。"""

    added_assertions: tuple[Assertion, ...] = ()
    removed_assertions: tuple[Assertion, ...] = ()
    new_test_functions: tuple[TestFunction, ...] = ()
    removed_test_functions: tuple[TestFunction, ...] = ()


@dataclass(frozen=True)
class FileReadError:
    """读取某个历史版本文件失败。"""

    side: str
    path: str
    message: str


@dataclass(frozen=True)
class TestFileModification:
    """一个测试文件改动及其前后分析结果。"""

    # pytest 会把名字以 Test 开头的类误当测试类；这里明确排除。
    __test__ = False

    path: str
    change_type: str
    before: SourceAnalysis | None = None
    after: SourceAnalysis | None = None
    old_path: str = ""
    errors: tuple[FileReadError, ...] = ()


@dataclass(frozen=True)
class CommitAnalysis:
    """一个提交下多个测试文件改动的聚合结果。"""

    n_test_files_changed: int = 0
    n_test_files_analyzed: int = 0
    new_test_functions: int = 0
    removed_test_functions: int = 0
    new_test_function_details: tuple[dict[str, Any], ...] = ()
    removed_test_function_details: tuple[dict[str, Any], ...] = ()
    added_assertions: int = 0
    removed_assertions: int = 0
    assertion_types_added: dict[str, int] | None = None
    added_assertion_details: tuple[dict[str, Any], ...] = ()
    removed_assertion_details: tuple[dict[str, Any], ...] = ()
    parse_fallback_files: tuple[str, ...] = ()
    parse_fallback_details: tuple[dict[str, Any], ...] = ()
    parse_error_files: tuple[str, ...] = ()
    analysis_errors: tuple[dict[str, Any], ...] = ()

    @property
    def has_test_changes(self) -> bool:
        return self.n_test_files_changed > 0

    @property
    def has_new_test_function(self) -> bool:
        return self.new_test_functions > 0

    @property
    def has_new_assertion(self) -> bool:
        return self.added_assertions > 0

    @property
    def has_regression_test(self) -> bool:
        return self.has_test_changes and (
            self.has_new_test_function or self.has_new_assertion
        )

    @property
    def analysis_complete(self) -> bool:
        return not self.analysis_errors

    def as_fields(self) -> dict[str, str | int]:
        """转换为写 CSV 所需的字段；计数为 0/1 的布尔值也写 0/1。"""

        types = self.assertion_types_added or {}
        return {
            "has_test_changes": int(self.has_test_changes),
            "n_test_files_changed": self.n_test_files_changed,
            "n_test_files_analyzed": self.n_test_files_analyzed,
            "has_new_test_function": int(self.has_new_test_function),
            "new_test_functions": self.new_test_functions,
            "new_test_function_details": _json(self.new_test_function_details),
            "removed_test_functions": self.removed_test_functions,
            "removed_test_function_details": _json(self.removed_test_function_details),
            "has_new_assertion": int(self.has_new_assertion),
            "added_assertions": self.added_assertions,
            "assertion_types_added": _json(
                {kind: types[kind] for kind in ASSERTION_TYPES if types.get(kind)}
            ),
            "removed_assertions": self.removed_assertions,
            "added_assertion_details": _json(self.added_assertion_details),
            "removed_assertion_details": _json(self.removed_assertion_details),
            "has_regression_test": int(self.has_regression_test),
            "parse_fallback_files": _json(self.parse_fallback_files),
            "parse_fallback_details": _json(self.parse_fallback_details),
            "parse_error_files": _json(self.parse_error_files),
            "analysis_errors": _json(self.analysis_errors),
            "analysis_complete": int(self.analysis_complete),
            "analyzer_version": ANALYZER_VERSION,
        }


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------------------
# 源码规范化与断言分类
# ---------------------------------------------------------------------------

_MOCK_EXACT = {
    "assert_any_call",
    "assert_has_calls",
    "assert_not_called",
    "assert_any_await",
    "assert_has_awaits",
    "assert_not_awaited",
}
_MOCK_PREFIXES = ("assert_called", "assert_awaited")
_UNITTEST_ASSERT_RE = re.compile(r"^assert[A-Z]")
_EMPTY_MODULE = cst.Module([])


def _token_normalized(code: str) -> str:
    """去掉注释和空白，保留 token 序列，得到可比较的源码文本。"""

    parts: list[str] = []
    tokens = tokenize.generate_tokens(io.StringIO(code).readline)
    skip = {
        tokenize.ENCODING,
        tokenize.ENDMARKER,
        tokenize.NEWLINE,
        tokenize.NL,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.COMMENT,
    }
    for tok in tokens:
        if tok.type in skip:
            continue
        parts.append(tok.string)
    return " ".join(parts)


def normalize_code(code: str) -> str:
    """规范化一段源码文本，用于断言多重集合的键。

    优先用 ``tokenize`` 去掉注释、换行与空白；对无法 token 化的片段退化为
    空白折叠和粗略去注释。该函数不改变字符串和表达式的语义。
    """

    try:
        return _token_normalized(code)
    except (IndentationError, SyntaxError, tokenize.TokenError, ValueError):
        stripped = re.sub(r"#.*", "", code)
        return " ".join(stripped.split())


def _dotted_name(node: cst.CSTNode | None) -> str | None:
    if isinstance(node, cst.Name):
        return node.value
    if isinstance(node, cst.Attribute):
        base = _dotted_name(node.value)
        if base is None:
            return None
        return f"{base}.{node.attr.value}"
    return None


@dataclass(frozen=True)
class _RawCall:
    """延迟分类的调用：import 可能在函数定义之后，别名需遍历完再解析。"""

    qname: str
    node: cst.Call
    function: str | None


@dataclass(frozen=True)
class _RawAssert:
    """延迟取行号的 assert 语句。"""

    code: str
    node: cst.Assert
    function: str | None


@dataclass(frozen=True)
class _RawFunction:
    """延迟取行号的测试函数定义。"""

    name: str
    node: cst.CSTNode


def _resolve_qname(name: str, aliases: Mapping[str, str]) -> str:
    parts = name.split(".")
    if parts and parts[0] in aliases:
        return aliases[parts[0]] + (("." + ".".join(parts[1:])) if len(parts) > 1 else "")
    return name


def classify_assertion_call(qname: str) -> str | None:
    """把已经解析过别名的可调用名映射到七类断言之一。"""

    last = qname.rsplit(".", 1)[-1]
    if qname == "pytest.raises":
        return "pytest.raises"
    if qname == "pytest.warns":
        return "pytest.warns"
    if qname in {"pytest.fail", "self.fail"}:
        return "fail"
    if qname.startswith("numpy.testing.") and last.startswith("assert"):
        return "numpy.testing"
    if last in _MOCK_EXACT or last.startswith(_MOCK_PREFIXES):
        return "mock"
    if _UNITTEST_ASSERT_RE.match(last):
        return "unittest"
    return None


class _Collector(cst.CSTVisitor):
    """遍历语法树，收集测试函数与断言；调用先存下，遍历完再按别名分类。"""

    def __init__(self) -> None:
        super().__init__()
        self.aliases: dict[str, str] = {}
        self.functions: list[TestFunction] = []
        self.assertions: list[Assertion] = []
        self._entries: list[_RawAssert | _RawCall] = []
        self._raw_functions: list[_RawFunction] = []
        self._function_stack: list[str] = []

    def visit_Import(self, node: cst.Import) -> None:
        for alias in node.names:
            target = _dotted_name(alias.name)
            if not target:
                continue
            if alias.asname is not None:
                self.aliases[alias.asname.name.value] = target
            else:
                root = target.split(".", 1)[0]
                self.aliases.setdefault(root, root)

    def visit_ImportFrom(self, node: cst.ImportFrom) -> bool:
        if node.relative:
            return False
        module = _dotted_name(node.module)
        if not module:
            return False
        if isinstance(node.names, cst.ImportStar):
            return False
        for alias in node.names:
            if alias.name.value == "*":
                continue
            target = f"{module}.{alias.name.value}"
            local = alias.asname.name.value if alias.asname is not None else alias.name.value
            self.aliases[local] = target
        return False

    def _enter_function(self, node: cst.FunctionDef) -> None:
        name = node.name.value
        self._function_stack.append(name)
        if name.startswith("test"):
            self._raw_functions.append(_RawFunction(name=name, node=node.name))

    def _leave_function(self) -> None:
        self._function_stack.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        self._enter_function(node)

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:
        self._leave_function()

    def visit_AsyncFunctionDef(self, node: cst.FunctionDef) -> None:
        self._enter_function(node)

    def leave_AsyncFunctionDef(self, node: cst.FunctionDef) -> None:
        self._leave_function()

    def _current_function(self) -> str | None:
        return self._function_stack[-1] if self._function_stack else None

    def visit_Assert(self, node: cst.Assert) -> None:
        self._entries.append(
            _RawAssert(
                code=normalize_code(_EMPTY_MODULE.code_for_node(node.test)),
                node=node,
                function=self._current_function(),
            )
        )

    def visit_Call(self, node: cst.Call) -> None:
        qname = _dotted_name(node.func)
        if qname is not None:
            self._entries.append(_RawCall(qname=qname, node=node, function=self._current_function()))

    def finish(self, positions: Mapping[cst.CSTNode, Any]) -> None:
        """遍历结束后统一解析 import 别名、分类并补上行号。"""

        self.functions = [
            TestFunction(name=item.name, line=positions[item.node].start.line)
            for item in self._raw_functions
        ]
        result: list[Assertion] = []
        for entry in self._entries:
            if isinstance(entry, _RawAssert):
                kind, code, node = "assert", entry.code, entry.node
            else:
                kind = classify_assertion_call(_resolve_qname(entry.qname, self.aliases))
                if kind is None:
                    continue
                code = normalize_code(_EMPTY_MODULE.code_for_node(entry.node))
                node = entry.node
            result.append(
                Assertion(
                    kind=kind,
                    code=code,
                    line=positions[node].start.line,
                    function=entry.function,
                )
            )
        self.assertions = result
        self._entries = []
        self._raw_functions = []


# ---------------------------------------------------------------------------
# LibCST 分析与解析回退
# ---------------------------------------------------------------------------


def analyze_source(source: str) -> SourceAnalysis:
    """分析一个测试文件的源码。

    LibCST 解析或遍历失败时退化为逐行正则统计；回退结果仍保留行号、函数
    上下文和规范化文本，并在 ``parse_fallback`` 标记。只有回退本身也失败时
    才把 ``error`` 设为非空。
    """

    try:
        module = cst.parse_module(source)
        wrapper = MetadataWrapper(module, unsafe_skip_copy=True)
        collector = _Collector()
        wrapper.visit(collector)
        positions = wrapper.resolve(PositionProvider)
        collector.finish(positions)
        return SourceAnalysis(
            test_functions=tuple(collector.functions),
            assertions=tuple(collector.assertions),
        )
    except Exception as exc:  # noqa: BLE001 - LibCST 的语法错误类型较多
        reason = f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}".strip()
        return _analyze_source_regex(source, reason)


_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+(\w+)\s*\(")
_ASSERT_STMT_RE = re.compile(r"^\s*assert\b(.*)$")
# 匹配 ``pytest.raises`` / ``self.assertEqual`` / ``npt.assert_allclose`` 等链式调用。
_CALL_RE = re.compile(r"(?<![\w.])((?:[A-Za-z_]\w*)(?:\.[A-Za-z_]\w*)*)\s*\(")
_FROM_IMPORT_RE = re.compile(r"^\s*from\s+([\w.]+)\s+import\s+(.+)$")
_IMPORT_RE = re.compile(r"^\s*import\s+(.+)$")
_KEYWORDS = {
    "and",
    "as",
    "assert",
    "async",
    "await",
    "break",
    "class",
    "continue",
    "def",
    "del",
    "elif",
    "else",
    "except",
    "finally",
    "for",
    "from",
    "global",
    "if",
    "import",
    "in",
    "is",
    "lambda",
    "nonlocal",
    "not",
    "or",
    "pass",
    "raise",
    "return",
    "try",
    "while",
    "with",
    "yield",
}


def _strip_comment(line: str) -> str:
    """去掉行尾注释，保留字符串内的 ``#``（单行近似）。"""

    quote: str | None = None
    escaped = False
    for i, char in enumerate(line):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in {"'", '"'}:
            quote = char
        elif char == "#":
            return line[:i]
    return line


def _fallback_aliases(lines: Sequence[str]) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for raw in lines:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        match = _FROM_IMPORT_RE.match(line)
        if match:
            module = match.group(1)
            for part in match.group(2).split(","):
                part = part.strip()
                if not part or part == "*":
                    continue
                if " as " in part:
                    name, local = (x.strip() for x in part.split(" as ", 1))
                else:
                    name = local = part
                aliases[local] = f"{module}.{name}"
            continue
        match = _IMPORT_RE.match(line)
        if match:
            for part in match.group(1).split(","):
                part = part.strip()
                if not part:
                    continue
                if " as " in part:
                    target, local = (x.strip() for x in part.split(" as ", 1))
                else:
                    target = local = part
                if "." not in local:
                    aliases.setdefault(local, target)
    return aliases


def _extract_call_text(line: str, start: int) -> str:
    """从函数名起点截取到配对右括号（找不到则截到行尾）。"""

    open_at = line.find("(", start)
    if open_at == -1:
        return line[start:].strip()
    depth = 0
    quote: str | None = None
    escaped = False
    for i in range(open_at, len(line)):
        char = line[i]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return line[start : i + 1]
    return line[start:].strip()


def _analyze_source_regex(source: str, reason: str) -> SourceAnalysis:
    """Python 2 等无法解析源码的逐行回退。"""

    lines = source.splitlines()
    aliases = _fallback_aliases(lines)
    functions: list[TestFunction] = []
    assertions: list[Assertion] = []
    scope: list[tuple[int, str]] = []

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        indent = len(raw) - len(raw.lstrip())
        definition = _DEF_RE.match(raw)
        if definition is not None:
            while scope and scope[-1][0] >= indent:
                scope.pop()
            name = definition.group(2)
            scope.append((indent, name))
            if name.startswith("test"):
                functions.append(TestFunction(name=name, line=lineno))
            continue
        while scope and scope[-1][0] >= indent:
            scope.pop()
        current = scope[-1][1] if scope else None

        code = _strip_comment(raw)
        assert_match = _ASSERT_STMT_RE.match(code)
        if assert_match is not None:
            expression = assert_match.group(1).strip()
            if expression:
                assertions.append(
                    Assertion(
                        kind="assert",
                        code=normalize_code(expression),
                        line=lineno,
                        function=current,
                    )
                )

        for call in _CALL_RE.finditer(code):
            qname = call.group(1)
            if qname in _KEYWORDS:
                continue
            kind = classify_assertion_call(_resolve_qname(qname, aliases))
            if kind is None:
                continue
            call_text = _extract_call_text(code, call.start(1))
            assertions.append(
                Assertion(
                    kind=kind,
                    code=normalize_code(call_text),
                    line=lineno,
                    function=current,
                )
            )

    return SourceAnalysis(
        test_functions=tuple(functions),
        assertions=tuple(assertions),
        parse_fallback=True,
        fallback_reason=reason,
    )


# ---------------------------------------------------------------------------
# 差分与聚合
# ---------------------------------------------------------------------------


def _select_added(
    before: Sequence[Assertion], after: Sequence[Assertion]
) -> tuple[tuple[Assertion, ...], tuple[Assertion, ...]]:
    before_counts = Counter((item.kind, item.code) for item in before)
    after_counts = Counter((item.kind, item.code) for item in after)
    added_counts = after_counts - before_counts
    removed_counts = before_counts - after_counts

    added: list[Assertion] = []
    remaining = Counter(added_counts)
    # 取修改后文件中该断言文本的最后若干次出现作为证据。计数严格按多重集；
    # 相同文本在多处出现时，具体哪一行算“新增”无法仅凭多重集区分。
    for item in reversed(after):
        key = (item.kind, item.code)
        if remaining[key] > 0:
            added.append(item)
            remaining[key] -= 1
    added.reverse()

    removed: list[Assertion] = []
    remaining = Counter(removed_counts)
    for item in reversed(before):
        key = (item.kind, item.code)
        if remaining[key] > 0:
            removed.append(item)
            remaining[key] -= 1
    removed.reverse()
    return tuple(added), tuple(removed)


def compare_sources(
    before: SourceAnalysis | None, after: SourceAnalysis | None
) -> SourceDiff:
    """比较同一文件修改前后的分析结果。"""

    before_analysis = before or SourceAnalysis()
    after_analysis = after or SourceAnalysis()
    added, removed = _select_added(before_analysis.assertions, after_analysis.assertions)

    before_names = {item.name for item in before_analysis.test_functions}
    after_names = {item.name for item in after_analysis.test_functions}
    new_names = after_names - before_names
    removed_names = before_names - after_names

    new_functions: list[TestFunction] = []
    seen: set[str] = set()
    for item in after_analysis.test_functions:
        if item.name in new_names and item.name not in seen:
            new_functions.append(item)
            seen.add(item.name)

    removed_functions: list[TestFunction] = []
    seen = set()
    for item in before_analysis.test_functions:
        if item.name in removed_names and item.name not in seen:
            removed_functions.append(item)
            seen.add(item.name)

    return SourceDiff(
        added_assertions=added,
        removed_assertions=removed,
        new_test_functions=tuple(new_functions),
        removed_test_functions=tuple(removed_functions),
    )


def _assertion_detail(item: Assertion, file: str) -> dict[str, Any]:
    return {
        "type": item.kind,
        "code": item.code,
        "file": file,
        "line": item.line,
        "function": item.function,
    }


def _function_detail(item: TestFunction, file: str) -> dict[str, Any]:
    return {"name": item.name, "file": file, "line": item.line}


def aggregate_modifications(
    modifications: Sequence[TestFileModification],
) -> CommitAnalysis:
    """把同一提交下多个测试文件的改动聚合为提交级特征。"""

    new_functions: list[dict[str, Any]] = []
    removed_functions: list[dict[str, Any]] = []
    added_details: list[dict[str, Any]] = []
    removed_details: list[dict[str, Any]] = []
    fallback_details: list[dict[str, Any]] = []
    fallback_files: list[str] = []
    errors: list[dict[str, Any]] = []
    analyzed = 0

    for modification in modifications:
        after_path = modification.path
        before_path = modification.old_path or modification.path
        issues: list[dict[str, Any]] = []
        for error in modification.errors:
            issues.append({"file": error.path, "side": error.side, "error": error.message})
        for side, analysis, path in (
            ("before", modification.before, before_path),
            ("after", modification.after, after_path),
        ):
            if analysis is None:
                continue
            if analysis.error:
                issues.append({"file": path, "side": side, "error": analysis.error})
            if analysis.parse_fallback:
                fallback_details.append(
                    {"file": path, "side": side, "error": analysis.fallback_reason or "LibCST 解析失败"}
                )
                if path not in fallback_files:
                    fallback_files.append(path)
        if issues:
            errors.extend(issues)
            continue
        analyzed += 1

        diff = compare_sources(modification.before, modification.after)
        added_details.extend(_assertion_detail(item, after_path) for item in diff.added_assertions)
        removed_details.extend(
            _assertion_detail(item, before_path) for item in diff.removed_assertions
        )
        new_functions.extend(_function_detail(item, after_path) for item in diff.new_test_functions)
        removed_functions.extend(
            _function_detail(item, before_path) for item in diff.removed_test_functions
        )

    type_counts = Counter(detail["type"] for detail in added_details)
    error_files: list[str] = []
    for error in errors:
        if error["file"] not in error_files:
            error_files.append(error["file"])

    return CommitAnalysis(
        n_test_files_changed=len(modifications),
        n_test_files_analyzed=analyzed,
        new_test_functions=len(new_functions),
        removed_test_functions=len(removed_functions),
        new_test_function_details=tuple(new_functions),
        removed_test_function_details=tuple(removed_functions),
        added_assertions=len(added_details),
        removed_assertions=len(removed_details),
        assertion_types_added=dict(type_counts),
        added_assertion_details=tuple(added_details),
        removed_assertion_details=tuple(removed_details),
        parse_fallback_files=tuple(fallback_files),
        parse_fallback_details=tuple(fallback_details),
        parse_error_files=tuple(error_files),
        analysis_errors=tuple(errors),
    )


# ---------------------------------------------------------------------------
# 读取提交并分析仓库
# ---------------------------------------------------------------------------


def _read_selected_commits(
    classified_path: Path, scope: str, projects: Sequence[str] | None
) -> list[dict[str, str]]:
    selected: list[dict[str, str]] = []
    wanted = set(projects) if projects else None
    with classified_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"分类结果没有表头: {classified_path}")
        for column in ("project", "hash", "is_fix", "num_parents"):
            if column not in reader.fieldnames:
                raise ValueError(f"分类结果缺少 {column} 列: {classified_path}")
        for row in reader:
            if scope == "fix" and row.get("is_fix") != "1":
                continue
            if wanted is not None and row.get("project") not in wanted:
                continue
            selected.append(
                {
                    "project": row["project"],
                    "hash": row["hash"],
                    "is_fix": row["is_fix"],
                    "fix_confidence": row.get("fix_confidence", ""),
                    "classifier_version": row.get("classifier_version", ""),
                    "num_parents": row["num_parents"],
                }
            )
    return selected


def _read_test_changes(
    file_changes_path: Path, selected_keys: set[tuple[str, str]]
) -> dict[tuple[str, str], list[dict[str, str]]]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    with file_changes_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"文件改动表没有表头: {file_changes_path}")
        for row in reader:
            key = (row["project"], row["hash"])
            if key not in selected_keys:
                continue
            path = row.get("path", "")
            old_path = row.get("old_path", "")
            if not (is_test_path(path) or is_test_path(old_path)):
                continue
            grouped.setdefault(key, []).append(
                {
                    "path": path,
                    "old_path": old_path,
                    "change_type": row.get("change_type", "").upper(),
                }
            )
    return grouped


def _expected_sides(change_type: str, num_parents: int) -> tuple[bool, bool]:
    """返回 (是否需要旧版本, 是否需要新版本)。"""

    change_type = change_type.upper()
    if change_type == "ADD":
        return False, True
    if change_type == "DELETE":
        return True, False
    if change_type in {"MODIFY", "RENAME"}:
        return True, True
    if num_parents == 0:
        return False, True
    return True, True


def analyze_commits(
    classified_path: str | Path,
    file_changes_path: str | Path,
    repos_root: str | Path,
    output_path: str | Path,
    scope: str = "fix",
    projects: Sequence[str] | None = None,
) -> list[dict[str, str]]:
    """分析候选提交并写出 ``fix_test_analysis.csv``。

    ``scope='fix'`` 只分析 B 的预测正类；``scope='all'`` 分析分类表中的全部
    提交。输出始终保留 ``is_fix``，D 可按需筛选。
    """

    if scope not in {"fix", "all"}:
        raise ValueError("scope 只能是 fix 或 all")
    classified_path = Path(classified_path)
    file_changes_path = Path(file_changes_path)
    repos_root = Path(repos_root)
    output_path = Path(output_path)

    selected = _read_selected_commits(classified_path, scope, projects)
    selected_keys = {(row["project"], row["hash"]) for row in selected}
    changes = _read_test_changes(file_changes_path, selected_keys)

    rows_by_key: dict[tuple[str, str], dict[str, str]] = {}
    projects_in_order = list(dict.fromkeys(row["project"] for row in selected))
    for project in projects_in_order:
        repo = repos_root / project
        project_commits = [row for row in selected if row["project"] == project]
        project_changes = [
            (row, changes.get((project, row["hash"]), [])) for row in project_commits
        ]
        if not repo.is_dir():
            if any(mods for _, mods in project_changes):
                raise FileNotFoundError(
                    f"找不到仓库 {repo}；请先运行 scripts/clone_repos.sh 并检出冻结 HEAD"
                )
            # 没有测试文件改动的项目不需要读取仓库内容。
            for row, _ in project_changes:
                rows_by_key[(project, row["hash"])] = _output_row(row, CommitAnalysis())
            continue

        requests: list[tuple[str, str]] = []
        prepared: list[
            tuple[dict[str, str], list[tuple[dict[str, str], str | None, str | None]]]
        ] = []
        for row, mods in project_changes:
            num_parents = int(row["num_parents"] or 0)
            parent = f"{row['hash']}^" if num_parents > 0 else None
            plan: list[tuple[dict[str, str], str | None, str | None]] = []
            for change in mods:
                change_type = change["change_type"]
                need_before, need_after = _expected_sides(change_type, num_parents)
                old_path = change["old_path"] or change["path"]
                before_rev = parent if need_before else None
                after_rev = row["hash"] if need_after else None
                if before_rev is not None:
                    requests.append((before_rev, old_path))
                if after_rev is not None:
                    requests.append((after_rev, change["path"]))
                plan.append((change, before_rev, after_rev))
            prepared.append((row, plan))

        contents = get_files_at(repo, requests) if requests else {}
        cache: dict[str, SourceAnalysis] = {}

        def cached_analysis(text: str | None) -> SourceAnalysis | None:
            if text is None:
                return None
            analysis = cache.get(text)
            if analysis is None:
                analysis = analyze_source(text)
                cache[text] = analysis
            return analysis

        for row, plan in prepared:
            num_parents = int(row["num_parents"] or 0)
            modifications: list[TestFileModification] = []
            for change, before_rev, after_rev in plan:
                old_path = change["old_path"] or change["path"]
                change_type = change["change_type"]
                need_before, need_after = _expected_sides(change_type, num_parents)
                errors: list[FileReadError] = []
                before_text: str | None = None
                after_text: str | None = None
                if need_before:
                    if before_rev is None:
                        errors.append(
                            FileReadError("before", old_path, "父提交不存在，无法读取修改前内容")
                        )
                    else:
                        before_content = contents.get((before_rev, old_path))
                        if before_content is None:
                            errors.append(
                                FileReadError(
                                    "before",
                                    old_path,
                                    f"在 {before_rev}:{old_path} 未找到文件内容",
                                )
                            )
                        else:
                            before_text = before_content
                if need_after:
                    if after_rev is None:
                        errors.append(
                            FileReadError("after", change["path"], "目标提交不存在，无法读取修改后内容")
                        )
                    else:
                        after_content = contents.get((after_rev, change["path"]))
                        if after_content is None:
                            errors.append(
                                FileReadError(
                                    "after",
                                    change["path"],
                                    f"在 {after_rev}:{change['path']} 未找到文件内容",
                                )
                            )
                        else:
                            after_text = after_content
                modifications.append(
                    TestFileModification(
                        path=change["path"],
                        change_type=change_type,
                        before=cached_analysis(before_text),
                        after=cached_analysis(after_text),
                        old_path=change["old_path"],
                        errors=tuple(errors),
                    )
                )
            rows_by_key[(row["project"], row["hash"])] = _output_row(
                row, aggregate_modifications(modifications)
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_rows = [rows_by_key[(row["project"], row["hash"])] for row in selected]
    with output_path.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(output_rows)
    return output_rows


def _output_row(row: Mapping[str, str], analysis: CommitAnalysis) -> dict[str, str]:
    output = {
        "project": row["project"],
        "hash": row["hash"],
        "is_fix": row["is_fix"],
        "fix_confidence": row.get("fix_confidence", ""),
        "classifier_version": row.get("classifier_version", ""),
    }
    output.update({key: str(value) for key, value in analysis.as_fields().items()})
    return output


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="用 LibCST 识别提交中的测试函数与断言变化")
    parser.add_argument(
        "--classified",
        default="data/processed/commits_classified.csv",
        help="B 的分类结果 CSV（默认 data/processed/commits_classified.csv）",
    )
    parser.add_argument(
        "--file-changes",
        default="data/raw/file_changes.csv",
        help="A 的文件改动明细（默认 data/raw/file_changes.csv）",
    )
    parser.add_argument(
        "--repos-root",
        default="repos",
        help="三个仓库所在目录（默认 repos）",
    )
    parser.add_argument(
        "--output",
        default="data/processed/fix_test_analysis.csv",
        help="输出 CSV（默认 data/processed/fix_test_analysis.csv）",
    )
    parser.add_argument(
        "--scope",
        choices=("fix", "all"),
        default="fix",
        help="fix：只分析 B 的预测正类（默认）；all：分析全量提交",
    )
    parser.add_argument(
        "--projects",
        help="可选：逗号分隔的项目名，只分析这些项目",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    projects = [item.strip() for item in args.projects.split(",") if item.strip()] if args.projects else None
    rows = analyze_commits(
        classified_path=args.classified,
        file_changes_path=args.file_changes,
        repos_root=args.repos_root,
        output_path=args.output,
        scope=args.scope,
        projects=projects,
    )
    with_test = sum(int(row["has_test_changes"]) for row in rows)
    regression = sum(int(row["has_regression_test"]) for row in rows)
    incomplete = sum(1 - int(row["analysis_complete"]) for row in rows)
    fallback = sum(bool(json.loads(row["parse_fallback_files"])) for row in rows)
    print(
        f"analyzer={ANALYZER_VERSION} scope={args.scope} rows={len(rows)} "
        f"with_test_changes={with_test} has_regression_test={regression} "
        f"fallback_commits={fallback} incomplete={incomplete}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
