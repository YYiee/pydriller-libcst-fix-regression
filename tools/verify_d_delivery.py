"""校验 D 交付：manifest 哈希、输出完整性，并在临时目录重新运行比较内容。

表与 summary 按字节比较；图按 Pillow 解码后的尺寸与 RGBA 像素比较，
避免把随 Pillow/zlib 版本变化的 PNG 压缩字节误判为图形内容变化。

从仓库根目录运行::

    python tools/verify_d_delivery.py

成功时最后一行打印 D DELIVERY OK。
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg.stats import (  # noqa: E402
    TABLE_FILENAMES,
    AnalysisInputError,
    png_pixel_fingerprint,
    run_analysis,
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_png_pixels(expected: Path, actual: Path) -> None:
    """要求两张图可解码、尺寸相同且 RGBA 像素逐点相同（不比较 PNG 压缩字节）。"""
    try:
        before_w, before_h, before_sha = png_pixel_fingerprint(expected)
        after_w, after_h, after_sha = png_pixel_fingerprint(actual)
    except AnalysisInputError as error:
        raise AnalysisInputError("PNG 像素校验失败: %s" % error) from error
    if (before_w, before_h) != (after_w, after_h):
        raise AnalysisInputError(
            "PNG 尺寸不一致: %s 已提交 %dx%d vs 重跑 %dx%d"
            % (expected.name, before_w, before_h, after_w, after_h)
        )
    if before_sha != after_sha:
        raise AnalysisInputError("PNG RGBA 像素不一致: %s" % expected.name)


def check_manifest(manifest: dict, out_dir: Path, verify_inputs: bool = True) -> None:
    outputs = manifest.get("outputs", [])
    kinds = {kind: sum(1 for item in outputs if item.get("kind") == kind) for kind in {o["kind"] for o in outputs}}
    if kinds.get("table") != len(TABLE_FILENAMES) or kinds.get("figure") != 6 or kinds.get("summary") != 1:
        raise AnalysisInputError("manifest 输出类别/数量异常: %r" % kinds)
    for item in outputs:
        path = out_dir / item["path"]
        if not path.is_file():
            raise AnalysisInputError("manifest 列出的输出不存在: %s" % path)
        if digest(path) != item["sha256"]:
            raise AnalysisInputError("输出 sha256 与 manifest 不一致: %s" % path)
        if item.get("kind") == "figure":
            width, height, pixel_sha256 = png_pixel_fingerprint(path)
            if (item.get("width"), item.get("height")) != (width, height):
                raise AnalysisInputError("图尺寸与 manifest 不一致: %s" % path)
            if item.get("pixel_sha256") != pixel_sha256:
                raise AnalysisInputError("图 RGBA 像素指纹与 manifest 不一致: %s" % path)
        if "rows" in item and item["kind"] == "table":
            actual = sum(1 for _ in path.open("r", encoding="utf-8")) - 1
            if actual != int(item["rows"]):
                raise AnalysisInputError("表行数与 manifest 不一致: %s" % path)
    if verify_inputs:
        for item in manifest.get("inputs", []):
            path = ROOT / item["path"]
            if not path.is_file():
                raise AnalysisInputError("manifest 列出的输入不存在: %s" % path)
            if digest(path) != item["sha256"]:
                raise AnalysisInputError("输入 sha256 与 manifest 不一致: %s" % path)


def main() -> int:
    out_dir = ROOT / "reports"
    manifest_path = out_dir / "analysis_manifest.json"
    summary_path = out_dir / "summary.md"
    if not manifest_path.is_file() or not summary_path.is_file():
        raise AnalysisInputError("缺少 reports/analysis_manifest.json 或 reports/summary.md；先运行 python -m fixreg.stats")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    check_manifest(manifest, out_dir, verify_inputs=True)

    with tempfile.TemporaryDirectory() as temp:
        temp_out = Path(temp) / "reports"
        result = run_analysis(out_dir=temp_out, make_figures=True)
        temp_manifest = json.loads((temp_out / "analysis_manifest.json").read_text(encoding="utf-8"))
        check_manifest(temp_manifest, temp_out, verify_inputs=False)
        before = {item["path"]: item["sha256"] for item in manifest["outputs"] if item["kind"] != "figure"}
        after = {item["path"]: item["sha256"] for item in temp_manifest["outputs"] if item["kind"] != "figure"}
        if before != after:
            differing = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
            raise AnalysisInputError("临时目录重跑与已提交输出的 sha256 不一致: %s" % differing)
        before_figures = {item["path"] for item in manifest["outputs"] if item["kind"] == "figure"}
        after_figures = {item["path"] for item in temp_manifest["outputs"] if item["kind"] == "figure"}
        if before_figures != after_figures:
            raise AnalysisInputError(
                "临时目录重跑的图文件集合不一致: %s" % sorted(before_figures ^ after_figures)
            )
        for figure in sorted(before_figures):
            compare_png_pixels(out_dir / figure, temp_out / figure)
        if (temp_out / "summary.md").read_bytes() != summary_path.read_bytes():
            raise AnalysisInputError("summary.md 重跑字节不一致")

    overall = result["tables"]["overall"].set_index("metric")
    primary = overall.loc["has_regression_test"]
    if (int(primary["numerator"]), int(primary["denominator"])) != (818, 1963):
        raise AnalysisInputError("主口径发生了非预期变化；若为有意更新请同步论文与摘要")

    chapter = ROOT / "thesis/sections/06_实证结果与分析.md"
    if not chapter.is_file():
        raise AnalysisInputError("缺少 D 主笔的第 5 章: %s" % chapter)
    chapter_text = chapter.read_text(encoding="utf-8")
    required_claims = (
        "818 条满足严格回归测试证据", "41.67%", "56.75%", "73.43%",
        "47.33%", "19.40%", "47.19%", "101.59", "χ²=2.36", "p=0.307",
        "OR=1.019", "p=0.102", "32.99%", "64.99%", "1.329",
        "88.66%", "43.06%", "59.09%", "63.33%", "78.95%",
    )
    for claim in required_claims:
        if claim not in chapter_text:
            raise AnalysisInputError("第 5 章缺少或改坏了关键统计表述: %s" % claim)
    if chapter_text.count("**表 5-") != 9 or chapter_text.count("**图 5-") != 6:
        raise AnalysisInputError("第 5 章表/图数与预期不一致（应为 9 表 6 图）")
    for item in manifest["outputs"]:
        if item["kind"] == "figure" and ("../../reports/" + item["path"]) not in chapter_text:
            raise AnalysisInputError("第 5 章没有引用图文件: %s" % item["path"])

    print("input_files=%d output_files=%d tables=%d figures=%d" % (
        len(manifest.get("inputs", [])), len(manifest["outputs"]), len(TABLE_FILENAMES), 6
    ))
    print("chapter=06_实证结果与分析.md claims=OK tables=9 figures=6")
    print("primary=818/1963=41.67%% summary_sha256=%s" % digest(summary_path))
    print("D DELIVERY OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AnalysisInputError as error:
        print("D DELIVERY FAILED: %s" % error, file=sys.stderr)
        raise SystemExit(1)
