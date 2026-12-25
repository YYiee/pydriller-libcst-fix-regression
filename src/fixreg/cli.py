"""统一命令行入口（成员 E：工具集成、测试与复现）。

设计目标
--------
1. 用法集中：``collect``、``classify``、``test-analysis``、``analyze``、
   ``figures``、``pipeline``、``labeling``、``doctor`` 覆盖 A/B/C/D 的入口。
2. 路径以项目根目录为基准，不依赖调用时的当前目录；根目录可用 ``--root``
   或环境变量 ``FIXREG_ROOT`` 覆盖。
3. 依赖按子命令延迟导入：``python run.py --help``、``classify`` 等不需要
   安装 PyDriller/LibCST/pandas；只有真正执行到对应阶段时才导入。
4. 统一日志与退出码：数据/输入错误、依赖缺失、参数错误与未预期异常使用
   不同的非零退出码；失败时不会用旧结果冒充新结果。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable, Sequence

from . import __version__

CLI_VERSION = "e-cli-1.0.0"

# src/fixreg/cli.py -> 仓库根目录
REPO_ROOT = Path(__file__).resolve().parents[2]

PROJECTS: tuple[str, ...] = ("pytest", "requests", "attrs")

# 采集 -> 分类 -> 测试识别 -> 统计分析。任务只按这个固定依赖顺序执行。
PIPELINE_STAGES: tuple[str, ...] = ("collect", "classify", "test-analysis", "analyze")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_INPUT = 3
EXIT_DEPENDENCY = 4

# 模块 -> 发行包名。pytest 是 E 测试依赖；其余是运行主流程所需依赖。
DEPENDENCIES: tuple[tuple[str, str], ...] = (
    ("pandas", "pandas"),
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("statsmodels", "statsmodels"),
    ("matplotlib", "matplotlib"),
    ("pydriller", "pydriller"),
    ("libcst", "libcst"),
    ("pytest", "pytest"),
)


class CliError(RuntimeError):
    """带退出码的命令行错误。"""

    def __init__(self, message: str, exit_code: int = EXIT_ERROR) -> None:
        super().__init__(message)
        self.exit_code = exit_code


# ---------------------------------------------------------------------------
# 命令行定义
# ---------------------------------------------------------------------------


def _add_projects_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--projects",
        default=None,
        metavar="LIST",
        help="逗号分隔的项目名（pytest,requests,attrs），默认全部",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description=(
            "缺陷修复提交是否伴随回归测试：统一命令行入口"
            "（采集 A / 分类 B / 测试识别 C / 统计 D / 集成测试与复现 E）"
        ),
    )
    parser.add_argument(
        "--root",
        default=None,
        help="项目根目录；默认 run.py 所在目录，也可用环境变量 FIXREG_ROOT 指定",
    )
    parser.add_argument("-v", "--verbose", action="count", default=0, help="输出调试日志")
    parser.add_argument("-q", "--quiet", action="store_true", help="只输出警告与错误")
    parser.add_argument("--log-file", default=None, help="同时把日志写入的 UTF-8 文件")
    parser.add_argument("--debug", action="store_true", help="异常时输出完整堆栈")
    parser.add_argument(
        "--version",
        action="version",
        version=f"fixreg {__version__} / {CLI_VERSION}",
    )

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p_collect = sub.add_parser("collect", help="A：从本地 git 仓库采集冻结快照")
    p_collect.add_argument("--repos-root", default=None, help="克隆仓库所在目录（默认 repos/）")
    p_collect.add_argument("--out", default=None, help="原始快照输出目录（默认 data/raw/）")
    _add_projects_argument(p_collect)

    p_classify = sub.add_parser("classify", help="B：按提交标题生成缺陷修复候选")
    p_classify.add_argument("--input", default=None, help="A 的 commits.csv（默认 data/raw/commits.csv）")
    p_classify.add_argument(
        "--output", default=None, help="分类结果（默认 data/processed/commits_classified.csv）"
    )
    p_classify.add_argument(
        "--summary", default=None, help="分类汇总（默认 reports/tables/classification_summary.csv）"
    )

    p_test = sub.add_parser("test-analysis", help="C：用 LibCST 识别测试函数与断言变化")
    p_test.add_argument("--classified", default=None, help="B 的分类结果")
    p_test.add_argument("--file-changes", default=None, help="A 的文件改动明细")
    p_test.add_argument("--repos-root", default=None, help="三个仓库所在目录（默认 repos/）")
    p_test.add_argument("--output", default=None, help="C 的输出（默认 data/processed/fix_test_analysis.csv）")
    p_test.add_argument(
        "--scope",
        choices=("fix", "all"),
        default="fix",
        help="fix：只分析 B 的预测正类（默认）；all：全量",
    )
    _add_projects_argument(p_test)

    p_analyze = sub.add_parser("analyze", help="D：统计表、摘要与图表")
    p_analyze.add_argument("--classified", default=None, help="B 的分类结果")
    p_analyze.add_argument("--analysis", default=None, help="C 的测试分析表")
    p_analyze.add_argument("--file-changes", default=None, help="A 的文件改动明细")
    p_analyze.add_argument("--commits", default=None, help="A 的提交主表")
    p_analyze.add_argument("--reference-test3", default=None, help="B test3 参考标签的最小派生表")
    p_analyze.add_argument("--validation", default=None, help="B 的 test3 指标表（可选，用于复核）")
    p_analyze.add_argument("--out-dir", default=None, help="报告输出目录（默认 reports/）")
    p_analyze.add_argument("--skip-figures", action="store_true", help="只写表与摘要，不生成 PNG")

    p_figures = sub.add_parser("figures", help="D：仅从已生成的统计表重画 6 张图")
    p_figures.add_argument("--tables-dir", default=None, help="D 统计表目录（默认 reports/tables/）")
    p_figures.add_argument("--out-dir", default=None, help="图片输出目录（默认 reports/figures/）")

    p_pipeline = sub.add_parser(
        "pipeline", help="按固定顺序执行多个阶段（默认 collect,classify,test-analysis,analyze）"
    )
    p_pipeline.add_argument(
        "--stages",
        default=",".join(PIPELINE_STAGES),
        metavar="LIST",
        help="要执行的阶段，逗号分隔；按 collect→classify→test-analysis→analyze 固定顺序执行",
    )
    p_pipeline.add_argument("--repos-root", default=None, help="克隆仓库所在目录（默认 repos/）")
    p_pipeline.add_argument(
        "--scope", choices=("fix", "all"), default="fix", help="C 的分析范围（仅 test-analysis 阶段）"
    )
    p_pipeline.add_argument("--skip-figures", action="store_true", help="analyze 阶段不生成 PNG")
    _add_projects_argument(p_pipeline)

    p_label = sub.add_parser(
        "labeling",
        help="B：盲标/共识/指标子命令（原样转发给 fixreg.labeling）",
        description=(
            "把参数原样转发给 `python -m fixreg.labeling`，例如："
            "run.py labeling status --labels-dir data/labels"
        ),
    )
    p_label.add_argument("labeling_args", nargs=argparse.REMAINDER, help="labeling 子命令及其参数")

    p_doctor = sub.add_parser("doctor", help="E：检查环境、依赖、输入文件与关键数据衔接")
    p_doctor.add_argument("--json", action="store_true", help="以 JSON 输出检查结果")

    return parser


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


def _log() -> logging.Logger:
    return logging.getLogger("fixreg")


def _resolve_root(value: str | None) -> Path:
    raw = value or os.environ.get("FIXREG_ROOT") or str(REPO_ROOT)
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise CliError(f"项目根目录不存在：{root}", EXIT_INPUT)
    return root


def _resolve_path(root: Path, value: str | None, default: str) -> Path:
    path = Path(value).expanduser() if value else Path(default)
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _manifest_input_path(root: Path, path: Path) -> str:
    """D 的 analysis_manifest 记录输入路径时使用相对仓库根的 POSIX 路径。

    冻结的 ``reports/analysis_manifest.json`` 里输入是 ``data/raw/commits.csv``
    这样的相对路径；若 E 把 ``--root`` 解析后的绝对路径直接传给 D，manifest
    会写入绝对路径，导致跨机器不可移植、也与冻结 manifest 不一致。这里在
    能相对化时转成相对 root 的 POSIX 路径，并由 ``cmd_analyze`` 临时切到
    root 后调用 D；root 之外的显式绝对输入仍保留绝对路径。
    """

    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _configure_logging(args: argparse.Namespace, root: Path) -> None:
    if args.debug or args.verbose:
        level = logging.DEBUG
    elif args.quiet:
        level = logging.WARNING
    else:
        level = logging.INFO

    logger = logging.getLogger()
    logger.setLevel(level)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)

    formatter = logging.Formatter("%(levelname)s %(message)s")
    stream = logging.StreamHandler(sys.stderr)
    stream.setLevel(level)
    stream.setFormatter(formatter)
    logger.addHandler(stream)

    if args.log_file:
        path = _resolve_path(root, args.log_file, str(root / "logs" / "run.log"))
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        logger.addHandler(file_handler)
        _log().info("日志同时写入 %s", path)


def _require_file(path: Path, label: str, hint: str = "") -> None:
    if not path.is_file():
        suffix = f"；{hint}" if hint else ""
        raise CliError(f"找不到{label}：{path}{suffix}", EXIT_INPUT)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_lf(path: Path) -> None:
    """把文本输出统一为 LF，避免 Windows 的 CRLF 造成跨平台哈希漂移。

    B 的分类器与 A 的采集模块都用 ``csv``/pandas 写文件，Windows 上默认写出
    CRLF；而仓库里的冻结文件是 LF（``.gitattributes`` 也按 LF 锁定字节）。
    E 在统一入口的输出边界做规范化，不改动模块内的算法或字段值。
    """

    if not path.is_file():
        return
    raw = path.read_bytes()
    normalized = raw.replace(b"\r\n", b"\n")
    if normalized != raw:
        path.write_bytes(normalized)
        _log().debug("normalize LF: %s", path)


def _refresh_manifest_hashes(raw_dir: Path, manifest: dict) -> None:
    """采集后刷新 MANIFEST 中每个文件的 SHA-256 与字节数。

    ``mine_all`` 在写 MANIFEST 前按当时（可能是 CRLF）的字节计算哈希；E 在
    输出边界统一 LF 后必须重新计算，保证 MANIFEST 与磁盘文件一致。
    """

    for name, info in manifest.get("files", {}).items():
        path = raw_dir / name
        if path.is_file():
            info["sha256"] = _sha256(path)
            info["bytes"] = path.stat().st_size
    manifest_path = raw_dir / "MANIFEST.json"
    with manifest_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


def _parse_projects(value: str | Sequence[str] | None) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        items = [item.strip() for item in value.split(",")]
    else:
        items = [str(item).strip() for item in value]
    projects = [item for item in items if item]
    if not projects:
        raise CliError("--projects 不能为空", EXIT_USAGE)
    unknown = [item for item in projects if item not in PROJECTS]
    if unknown:
        raise CliError(
            f"未知项目 {', '.join(unknown)}；可选值为 {', '.join(PROJECTS)}", EXIT_USAGE
        )
    # 去重并保持用户给定顺序
    return list(dict.fromkeys(projects))


def _parse_stages(value: str) -> list[str]:
    stages = [item.strip() for item in value.split(",") if item.strip()]
    if not stages:
        raise CliError("--stages 不能为空", EXIT_USAGE)
    unknown = [item for item in stages if item not in PIPELINE_STAGES]
    if unknown:
        raise CliError(
            f"未知阶段 {', '.join(unknown)}；可选值为 {', '.join(PIPELINE_STAGES)}", EXIT_USAGE
        )
    return [stage for stage in PIPELINE_STAGES if stage in stages]


# ---------------------------------------------------------------------------
# 各阶段命令
# ---------------------------------------------------------------------------


def cmd_collect(
    root: Path,
    *,
    repos_root: str | None = None,
    out: str | None = None,
    projects: str | Sequence[str] | None = None,
) -> int:
    from fixreg.mining import mine_all

    repos = _resolve_path(root, repos_root, str(root / "repos"))
    target = _resolve_path(root, out, str(root / "data" / "raw"))
    selected = _parse_projects(projects)
    _log().info("collect: repos=%s out=%s projects=%s", repos, target, selected or "全部")
    manifest = mine_all(repos, target, selected, logger=_log().info)
    # 统一为 LF 并刷新 MANIFEST，保证 Windows 与 Linux 的冻结数据字节一致。
    for csv_path in sorted(target.glob("*.csv")):
        _normalize_lf(csv_path)
    _refresh_manifest_hashes(target, manifest)
    rows = manifest.get("projects", [])
    commits = sum(int(item.get("mined_commits", 0)) for item in rows)
    changes = sum(int(item.get("py_change_rows", 0)) for item in rows)
    if commits == 0:
        _log().warning("collect: 采集到 0 条提交，请检查仓库是否为空或 HEAD 是否正确")
    print(f"OK collect: projects={len(rows)} commits={commits} file_changes={changes} out={target}")
    return EXIT_OK


def cmd_classify(
    root: Path,
    *,
    input_path: str | None = None,
    output: str | None = None,
    summary: str | None = None,
) -> int:
    from fixreg.commit_classifier import CLASSIFIER_VERSION, classify_csv

    src = _resolve_path(root, input_path, str(root / "data" / "raw" / "commits.csv"))
    dst = _resolve_path(root, output, str(root / "data" / "processed" / "commits_classified.csv"))
    summary_path = _resolve_path(
        root, summary, str(root / "reports" / "tables" / "classification_summary.csv")
    )
    _require_file(src, "A 的提交主表", "请先运行 python run.py collect")
    _log().info("classify: %s -> %s", src, dst)
    counts = classify_csv(src, dst, summary_path)
    _normalize_lf(dst)
    _normalize_lf(summary_path)
    total = sum(counts.values())
    positives = sum(n for (_, is_fix, _), n in counts.items() if is_fix == "1")
    ratio = positives / total if total else 0.0
    if total == 0:
        _log().warning("classify: 输入表没有数据行")
    print(
        f"OK classify: classifier={CLASSIFIER_VERSION} rows={total} "
        f"is_fix=1={positives} ({ratio:.2%}) output={dst}"
    )
    return EXIT_OK


def cmd_test_analysis(
    root: Path,
    *,
    classified: str | None = None,
    file_changes: str | None = None,
    repos_root: str | None = None,
    output: str | None = None,
    scope: str = "fix",
    projects: str | Sequence[str] | None = None,
) -> int:
    from fixreg.test_analyzer import ANALYZER_VERSION, analyze_commits

    classified_path = _resolve_path(
        root, classified, str(root / "data" / "processed" / "commits_classified.csv")
    )
    changes_path = _resolve_path(root, file_changes, str(root / "data" / "raw" / "file_changes.csv"))
    repos = _resolve_path(root, repos_root, str(root / "repos"))
    dst = _resolve_path(
        root, output, str(root / "data" / "processed" / "fix_test_analysis.csv")
    )
    selected = _parse_projects(projects)
    _require_file(classified_path, "B 的分类结果", "请先运行 python run.py classify")
    _require_file(changes_path, "A 的文件改动明细", "请先运行 python run.py collect")
    _log().info("test-analysis: scope=%s repos=%s", scope, repos)
    rows = analyze_commits(
        classified_path=classified_path,
        file_changes_path=changes_path,
        repos_root=repos,
        output_path=dst,
        scope=scope,
        projects=selected,
    )
    with_test = sum(int(row["has_test_changes"]) for row in rows)
    regression = sum(int(row["has_regression_test"]) for row in rows)
    incomplete = sum(1 - int(row["analysis_complete"]) for row in rows)
    fallback = sum(bool(json.loads(row["parse_fallback_files"])) for row in rows)
    if not rows:
        _log().warning("test-analysis: 没有符合条件的提交，已写出仅含表头的输出")
    print(
        f"OK test-analysis: analyzer={ANALYZER_VERSION} scope={scope} rows={len(rows)} "
        f"with_test_changes={with_test} has_regression_test={regression} "
        f"fallback_commits={fallback} incomplete={incomplete} output={dst}"
    )
    return EXIT_OK


def cmd_analyze(
    root: Path,
    *,
    classified: str | None = None,
    analysis: str | None = None,
    file_changes: str | None = None,
    commits: str | None = None,
    reference: str | None = None,
    validation: str | None = None,
    out_dir: str | None = None,
    make_figures: bool = True,
) -> int:
    from fixreg.stats import ANALYSIS_VERSION, run_analysis

    classified_path = _resolve_path(
        root, classified, str(root / "data" / "processed" / "commits_classified.csv")
    )
    analysis_path = _resolve_path(
        root, analysis, str(root / "data" / "processed" / "fix_test_analysis.csv")
    )
    changes_path = _resolve_path(root, file_changes, str(root / "data" / "raw" / "file_changes.csv"))
    commits_path = _resolve_path(root, commits, str(root / "data" / "raw" / "commits.csv"))
    reference_path = _resolve_path(
        root, reference, str(root / "data" / "processed" / "d_test3_reference.csv")
    )
    validation_path = _resolve_path(
        root, validation, str(root / "reports" / "tables" / "validation_test3_metrics.csv")
    )
    target = _resolve_path(root, out_dir, str(root / "reports"))

    for path, label, hint in (
        (classified_path, "B 的分类结果", "请先运行 python run.py classify"),
        (analysis_path, "C 的测试分析表", "请先运行 python run.py test-analysis"),
        (changes_path, "A 的文件改动明细", ""),
        (commits_path, "A 的提交主表", ""),
        (reference_path, "B test3 参考标签表", ""),
    ):
        _require_file(path, label, hint)
    if not validation_path.is_file():
        _log().warning("analyze: 未找到 B 的 test3 指标表，D 将跳过指标复核：%s", validation_path)

    _log().info("analyze: out=%s figures=%s", target, make_figures)
    # D 的 run_analysis 把传入的路径字符串原样写入 analysis_manifest.json。
    # 统一入口传相对 root 的路径，并在调用期间切到 root，既保证路径可移植，
    # 也保证从任意当前目录调用 `run.py --root ... analyze` 都能工作。
    previous_cwd = Path.cwd()
    try:
        os.chdir(root)
        result = run_analysis(
            classified_path=_manifest_input_path(root, classified_path),
            analysis_path=_manifest_input_path(root, analysis_path),
            file_changes_path=_manifest_input_path(root, changes_path),
            commits_path=_manifest_input_path(root, commits_path),
            reference_path=_manifest_input_path(root, reference_path),
            validation_path=_manifest_input_path(root, validation_path),
            out_dir=target,
            make_figures=make_figures,
        )
    finally:
        os.chdir(previous_cwd)
    overall = result["tables"]["overall"].set_index("metric").loc["has_regression_test"]
    print(
        f"OK analyze: analyzer={ANALYSIS_VERSION} rows={len(result['data'].frame)} "
        f"regression={int(overall['numerator'])}/{int(overall['denominator'])} "
        f"({float(overall['rate']):.2%}) tables={len(result['tables'])} "
        f"figures={len(result['figure_paths'])} summary={result['summary_path']}"
    )
    return EXIT_OK


def cmd_figures(root: Path, *, tables_dir: str | None = None, out_dir: str | None = None) -> int:
    from fixreg.plots import generate_all

    tables = _resolve_path(root, tables_dir, str(root / "reports" / "tables"))
    target = _resolve_path(root, out_dir, str(root / "reports" / "figures"))
    if not tables.is_dir():
        raise CliError(
            f"找不到 D 统计表目录：{tables}；请先运行 python run.py analyze", EXIT_INPUT
        )
    paths = generate_all(tables, target)
    print(f"OK figures: n={len(paths)} out={target}")
    return EXIT_OK


def cmd_pipeline(root: Path, args: argparse.Namespace) -> int:
    stages = _parse_stages(args.stages)
    projects = _parse_projects(args.projects)
    _log().info("pipeline: stages=%s", ",".join(stages))
    for stage in stages:
        started = time.perf_counter()
        _log().info("pipeline: >>> %s", stage)
        try:
            if stage == "collect":
                cmd_collect(root, repos_root=args.repos_root, projects=projects)
            elif stage == "classify":
                cmd_classify(root)
            elif stage == "test-analysis":
                cmd_test_analysis(
                    root,
                    repos_root=args.repos_root,
                    scope=args.scope,
                    projects=projects,
                )
            elif stage == "analyze":
                cmd_analyze(root, make_figures=not args.skip_figures)
        except Exception:
            _log().error("pipeline: 阶段 %s 失败，后续阶段不再执行", stage)
            raise
        _log().info("pipeline: <<< %s 完成（%.2fs）", stage, time.perf_counter() - started)
    print(f"OK pipeline: stages={','.join(stages)}")
    return EXIT_OK


def cmd_labeling(root: Path, argv: Sequence[str]) -> int:
    from fixreg import labeling

    forwarded = list(argv)
    if not forwarded:
        forwarded = ["--help"]
    previous = Path.cwd()
    try:
        os.chdir(root)
        result = labeling.main(forwarded)
    finally:
        os.chdir(previous)
    return int(result or 0)


# ---------------------------------------------------------------------------
# 环境与数据健康检查
# ---------------------------------------------------------------------------


def _csv_rows(path: Path) -> Iterable[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"CSV 没有表头：{path}")
        yield from reader


def _package_version(module: str, distribution: str) -> str:
    if importlib.util.find_spec(module) is None:
        return ""
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _doctor_checks(root: Path) -> list[dict[str, object]]:
    checks: list[dict[str, object]] = []

    def add(name: str, status: str, detail: str, code: int = EXIT_OK) -> None:
        checks.append({"name": name, "status": status, "detail": detail, "exit_code": code})

    # 1) 解释器
    py_version = platform.python_version()
    if sys.version_info < (3, 9):
        add("python", "fail", f"{py_version}；需要 Python >= 3.9", EXIT_DEPENDENCY)
    elif sys.version_info < (3, 11):
        add("python", "warn", f"{py_version}；项目主验证环境为 Python 3.11")
    else:
        add("python", "ok", py_version)

    # 2) git
    git = shutil.which("git")
    if not git:
        add("git", "fail", "未找到 git；collect 与 test-analysis 需要 Git", EXIT_DEPENDENCY)
    else:
        try:
            out = subprocess.run(
                [git, "--version"], capture_output=True, text=True, check=False, timeout=15
            ).stdout.strip()
        except OSError:
            out = "git --version 执行失败"
        add("git", "ok", out or git)

    # 3) Python 依赖
    missing: list[str] = []
    versions: list[str] = []
    for module, distribution in DEPENDENCIES:
        version = _package_version(module, distribution)
        if not version:
            missing.append(module)
        else:
            versions.append(f"{module}={version}")
    if missing:
        add(
            "dependencies",
            "fail",
            "缺少 " + ", ".join(missing) + "；执行 python -m pip install -r requirements.txt",
            EXIT_DEPENDENCY,
        )
    else:
        add("dependencies", "ok", ", ".join(versions))

    # 4) 主流程输入文件
    raw_dir = root / "data" / "raw"
    processed_dir = root / "data" / "processed"
    required = [
        ("A commits", raw_dir / "commits.csv"),
        ("A file_changes", raw_dir / "file_changes.csv"),
        ("A projects_meta", raw_dir / "projects_meta.csv"),
        ("A MANIFEST", raw_dir / "MANIFEST.json"),
        ("B classified", processed_dir / "commits_classified.csv"),
        ("C fix_test_analysis", processed_dir / "fix_test_analysis.csv"),
        ("B/D test3 reference", processed_dir / "d_test3_reference.csv"),
    ]
    missing_files = [f"{label} ({path})" for label, path in required if not path.is_file()]
    if missing_files:
        add("input_files", "fail", "缺少 " + "；".join(missing_files), EXIT_INPUT)
    else:
        add("input_files", "ok", "7 个主流程输入文件齐全")

    # 5) A 的行数/键一致性
    commits_path = raw_dir / "commits.csv"
    changes_path = raw_dir / "file_changes.csv"
    if commits_path.is_file() and changes_path.is_file():
        try:
            commit_rows = 0
            files_changed_sum = 0
            commit_keys: set[tuple[str, str]] = set()
            for row in _csv_rows(commits_path):
                commit_rows += 1
                commit_keys.add((row["project"], row["hash"]))
                files_changed_sum += int(row.get("files_changed") or 0)
            change_rows = 0
            change_keys: set[tuple[str, str, str, str]] = set()
            for row in _csv_rows(changes_path):
                change_rows += 1
                change_keys.add(
                    (row["project"], row["hash"], row.get("path", ""), row.get("old_path", ""))
                )
            problems: list[str] = []
            if len(commit_keys) != commit_rows:
                problems.append("commits 存在重复 (project,hash)")
            if len(change_keys) != change_rows:
                problems.append("file_changes 存在重复键")
            if files_changed_sum != change_rows:
                problems.append(
                    f"sum(files_changed)={files_changed_sum} != file_changes 行数={change_rows}"
                )
            if problems:
                add("A_consistency", "fail", "；".join(problems), EXIT_INPUT)
            else:
                add(
                    "A_consistency",
                    "ok",
                    f"commits={commit_rows}，file_changes={change_rows}，键唯一",
                )
        except (KeyError, ValueError) as exc:
            add("A_consistency", "fail", f"读取 A 数据失败：{exc}", EXIT_INPUT)

    # 6) B 覆盖全部提交、C 与 B 键衔接、C 的合成特征自洽
    classified_path = processed_dir / "commits_classified.csv"
    analysis_path = processed_dir / "fix_test_analysis.csv"
    if classified_path.is_file() and analysis_path.is_file():
        try:
            classified_rows = 0
            classified_keys: set[tuple[str, str]] = set()
            fix_rows = 0
            for row in _csv_rows(classified_path):
                classified_rows += 1
                key = (row["project"], row["hash"])
                classified_keys.add(key)
                if row.get("is_fix") == "1":
                    fix_rows += 1
            if commits_path.is_file():
                if classified_rows == commit_rows:
                    add("B_coverage", "ok", f"classified={classified_rows} 与 commits 行数一致")
                else:
                    add(
                        "B_coverage",
                        "fail",
                        f"classified={classified_rows} != commits={commit_rows}",
                        EXIT_INPUT,
                    )

            analysis_rows = 0
            analysis_keys: set[tuple[str, str]] = set()
            incomplete = 0
            scope_all = False
            formula_bad = 0
            unknown_keys = 0
            for row in _csv_rows(analysis_path):
                analysis_rows += 1
                key = (row["project"], row["hash"])
                analysis_keys.add(key)
                if row.get("is_fix") == "0":
                    scope_all = True
                if row.get("analysis_complete") == "0":
                    incomplete += 1
                expected = "1" if (
                    row.get("has_test_changes") == "1"
                    and (row.get("has_new_test_function") == "1" or row.get("has_new_assertion") == "1")
                ) else "0"
                if row.get("has_regression_test") != expected:
                    formula_bad += 1
                if key not in classified_keys:
                    unknown_keys += 1
            problems = []
            if len(analysis_keys) != analysis_rows:
                problems.append("fix_test_analysis 存在重复 (project,hash)")
            if unknown_keys:
                problems.append(f"{unknown_keys} 行的键不在 B 分类表中")
            if formula_bad:
                problems.append(f"{formula_bad} 行的 has_regression_test 与合成定义不一致")
            if problems:
                add("C_consistency", "fail", "；".join(problems), EXIT_INPUT)
            else:
                add(
                    "C_consistency",
                    "ok",
                    f"analysis={analysis_rows}，incomplete={incomplete}，合成定义一致，键均来自 B",
                )
            if scope_all:
                add(
                    "B_C_scope",
                    "ok",
                    f"C 为全量范围（analysis={analysis_rows}，classified={classified_rows}）",
                )
            elif analysis_rows == fix_rows:
                add("B_C_scope", "ok", "C 覆盖 B 的全部修复候选")
            else:
                add(
                    "B_C_scope",
                    "warn",
                    f"C 行数={analysis_rows}，B 修复候选={fix_rows}；可能使用了 --scope/--projects 过滤",
                )
        except (KeyError, ValueError) as exc:
            add("B_C_consistency", "fail", f"读取 B/C 数据失败：{exc}", EXIT_INPUT)

    # 7) 可选资源与已生成报告
    repos = root / "repos"
    if repos.is_dir():
        add("repos", "ok", f"{repos} 存在（collect/test-analysis 可重跑）")
    else:
        add("repos", "warn", f"{repos} 不存在；analyze 可用冻结数据运行，但不能重跑 C")
    labels = root / "data" / "labels"
    if labels.is_dir() and any(labels.iterdir()):
        add("labels", "ok", f"{labels} 存在")
    else:
        add("labels", "warn", "data/labels/ 不存在；无法从仓库内复核 B 的人工标注链")
    summary = root / "reports" / "summary.md"
    if summary.is_file():
        add("reports", "ok", f"{summary} 存在")
    else:
        add("reports", "warn", f"{summary} 不存在；可运行 python run.py analyze 生成")
    return checks


def cmd_doctor(root: Path, *, as_json: bool = False) -> int:
    checks = _doctor_checks(root)
    failures = [c for c in checks if c["status"] == "fail"]
    warnings = [c for c in checks if c["status"] == "warn"]
    if as_json:
        print(
            json.dumps(
                {
                    "root": str(root),
                    "ok": not failures,
                    "failures": len(failures),
                    "warnings": len(warnings),
                    "checks": checks,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for check in checks:
            print(f"[{str(check['status']).upper()}] {check['name']}: {check['detail']}")
        print(
            f"doctor: checks={len(checks)} failures={len(failures)} warnings={len(warnings)}"
        )
    if failures:
        codes = {int(c["exit_code"]) for c in failures}
        return EXIT_DEPENDENCY if EXIT_DEPENDENCY in codes else EXIT_INPUT
    return EXIT_OK


# ---------------------------------------------------------------------------
# 分发与入口
# ---------------------------------------------------------------------------


def _dispatch(args: argparse.Namespace, root: Path) -> int:
    if args.command == "collect":
        return cmd_collect(
            root, repos_root=args.repos_root, out=args.out, projects=args.projects
        )
    if args.command == "classify":
        return cmd_classify(
            root, input_path=args.input, output=args.output, summary=args.summary
        )
    if args.command == "test-analysis":
        return cmd_test_analysis(
            root,
            classified=args.classified,
            file_changes=args.file_changes,
            repos_root=args.repos_root,
            output=args.output,
            scope=args.scope,
            projects=args.projects,
        )
    if args.command == "analyze":
        return cmd_analyze(
            root,
            classified=args.classified,
            analysis=args.analysis,
            file_changes=args.file_changes,
            commits=args.commits,
            reference=args.reference_test3,
            validation=args.validation,
            out_dir=args.out_dir,
            make_figures=not args.skip_figures,
        )
    if args.command == "figures":
        return cmd_figures(root, tables_dir=args.tables_dir, out_dir=args.out_dir)
    if args.command == "pipeline":
        return cmd_pipeline(root, args)
    if args.command == "labeling":
        return cmd_labeling(root, args.labeling_args)
    if args.command == "doctor":
        return cmd_doctor(root, as_json=args.json)
    raise CliError(f"未知命令：{args.command}", EXIT_USAGE)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_USAGE

    try:
        root = _resolve_root(args.root)
        _configure_logging(args, root)
    except CliError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return exc.exit_code

    try:
        return _dispatch(args, root)
    except CliError as exc:
        if args.debug:
            _log().exception("命令失败：%s", exc)
        else:
            _log().error("%s", exc)
        return exc.exit_code
    except KeyboardInterrupt:
        _log().error("已中断")
        return 130
    except ImportError as exc:
        _log().error("缺少依赖：%s；请执行 python -m pip install -r requirements.txt", exc)
        if args.debug:
            _log().exception("依赖导入失败")
        return EXIT_DEPENDENCY
    except FileNotFoundError as exc:
        _log().error("找不到文件或仓库：%s", exc)
        if args.debug:
            _log().exception("文件不存在")
        return EXIT_INPUT
    except (KeyError, ValueError) as exc:
        # 包括 fixreg.stats.AnalysisInputError 与各模块的输入校验错误。
        _log().error("输入数据或参数不满足要求：%s", exc)
        if args.debug:
            _log().exception("输入校验失败")
        return EXIT_INPUT
    except Exception as exc:  # noqa: BLE001 - 顶层统一错误出口
        _log().error("执行失败：%s: %s", type(exc).__name__, exc)
        if args.debug:
            _log().exception("未预期异常")
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
