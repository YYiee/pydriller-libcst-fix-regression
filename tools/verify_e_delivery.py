"""E 的综合交付校验：统一入口、测试、冻结重跑、哈希与像素级比对。

从仓库根目录运行::

    python tools/verify_e_delivery.py

成功时最后一行打印 ``E DELIVERY OK``。它不重写仓库里的任何冻结产物：
D 的重跑写入临时目录；所有比对均为只读。与 ``verify_d_delivery.py`` 的区别是：
图用 Pillow 解码后的 RGBA 像素字节的 SHA-256 比较（PNG 压缩字节依赖 Pillow/zlib，
跨环境不稳定）；图的渲染像素还依赖 matplotlib 版本，请用 requirements-lock.txt
的固定版本环境运行。另额外核验 E 的 classify 输出与冻结 B 表逐字节一致、全量 pytest 套件通过。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def fail(message: str) -> None:
    print(f"E DELIVERY FAILED: {message}", file=sys.stderr)
    raise SystemExit(1)


def check_committed_manifest() -> int:
    manifest_path = ROOT / "reports" / "analysis_manifest.json"
    if not manifest_path.is_file():
        fail("缺少 reports/analysis_manifest.json；先运行 python run.py analyze")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    outputs = manifest.get("outputs", [])
    kinds = {kind: sum(1 for item in outputs if item.get("kind") == kind) for kind in {o["kind"] for o in outputs}}
    if kinds.get("table") != 15 or kinds.get("figure") != 6 or kinds.get("summary") != 1:
        fail(f"已提交 manifest 的输出类别/数量异常：{kinds}")
    for item in outputs:
        path = ROOT / "reports" / item["path"]
        if not path.is_file():
            fail(f"manifest 列出的输出不存在：{path}")
        if digest(path) != item["sha256"]:
            fail(f"已提交输出与 manifest 哈希不一致：{path}")
    for item in manifest.get("inputs", []):
        path = ROOT / item["path"]
        if not path.is_file():
            fail(f"manifest 列出的输入不存在：{path}")
        if digest(path) != item["sha256"]:
            fail(f"已提交输入与 manifest 哈希不一致：{path}")
    return len(outputs)


def compare_pixels(a_path: Path, b_path: Path) -> None:
    """比较解码后的尺寸与 RGBA8 像素字节（不看 PNG 压缩字节）。

    注意：不能用 ``ImageChops.difference(a, b).getbbox()`` 判断 RGBA 图是否有差异——
    Pillow 的 ``getbbox()`` 默认只看 alpha 通道（``alpha_only=True``）；两图 alpha 都为 255
    时即使 RGB 不同也会返回 None。这里对 RGBA 原始字节做 SHA-256，alpha 也在比较范围内。
    """

    from PIL import Image

    with Image.open(a_path) as a_img, Image.open(b_path) as b_img:
        a = a_img.convert("RGBA")
        b = b_img.convert("RGBA")
    if a.size != b.size:
        fail(f"图像尺寸不同：{a_path.name} 已提交 {a.size} vs 重跑 {b.size}")
    a_hash = hashlib.sha256(a.tobytes()).hexdigest()
    b_hash = hashlib.sha256(b.tobytes()).hexdigest()
    if a_hash != b_hash:
        fail(
            f"图像 RGBA 像素不同：{a_path.name}（已提交 {a_hash[:16]}… vs 重跑 {b_hash[:16]}…）。"
            "图的渲染像素依赖 matplotlib 版本；请用 requirements-lock.txt 的固定版本环境重跑，"
            "或运行 python tools/verify_d_delivery.py 查看 D 的像素/版本诊断。"
        )


def main() -> int:
    print("[1/6] 检查主流程输入与数据衔接（run.py doctor）")
    proc = run([sys.executable, str(ROOT / "run.py"), "--quiet", "doctor", "--json"])
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        fail(f"doctor 返回 {proc.returncode}")
    doctor = json.loads(proc.stdout)
    print(f"      checks={len(doctor['checks'])} failures={doctor['failures']} warnings={doctor['warnings']}")

    print("[2/6] 检查已提交 D 产物与 analysis_manifest 的 SHA-256")
    n_outputs = check_committed_manifest()
    print(f"      outputs={n_outputs}（表 15 + 图 6 + summary 1）哈希一致")

    with tempfile.TemporaryDirectory() as td:
        temp = Path(td)

        print("[3/6] 用 run.py classify 重跑 B，核对与冻结 classified 表逐字节一致")
        classified = temp / "commits_classified.csv"
        summary = temp / "classification_summary.csv"
        proc = run(
            [
                sys.executable,
                str(ROOT / "run.py"),
                "--quiet",
                "classify",
                "--output",
                str(classified),
                "--summary",
                str(summary),
            ]
        )
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            fail(f"run.py classify 返回 {proc.returncode}")
        frozen_classified = ROOT / "data" / "processed" / "commits_classified.csv"
        if classified.read_bytes() != frozen_classified.read_bytes():
            fail("run.py classify 输出与冻结 commits_classified.csv 字节不一致")
        if summary.read_bytes() != (ROOT / "reports" / "tables" / "classification_summary.csv").read_bytes():
            fail("run.py classify 的汇总表与冻结 classification_summary.csv 不一致")
        print(f"      classified sha256={digest(classified)}")

        print("[4/6] 用 run.py analyze 在临时目录重跑 D，核对 15 表与 summary 逐字节一致")
        out_dir = temp / "reports"
        proc = run(
            [
                sys.executable,
                str(ROOT / "run.py"),
                "--quiet",
                "analyze",
                "--out-dir",
                str(out_dir),
                "--skip-figures",
            ]
        )
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            fail(f"run.py analyze 返回 {proc.returncode}")
        tables = sorted((out_dir / "tables").glob("d_*.csv"))
        if len(tables) != 15:
            fail(f"重跑的 D 表数量为 {len(tables)}，应为 15")
        for table in tables:
            committed = ROOT / "reports" / "tables" / table.name
            if table.read_bytes() != committed.read_bytes():
                fail(f"D 表重跑字节不一致：{table.name}")
        if (out_dir / "summary.md").read_bytes() != (ROOT / "reports" / "summary.md").read_bytes():
            fail("D 的 summary.md 重跑字节不一致")
        committed_manifest = json.loads(
            (ROOT / "reports" / "analysis_manifest.json").read_text(encoding="utf-8")
        )
        temp_manifest = json.loads(
            (out_dir / "analysis_manifest.json").read_text(encoding="utf-8")
        )
        if temp_manifest.get("inputs") != committed_manifest.get("inputs"):
            fail("run.py analyze 的 manifest inputs 与已提交 analysis_manifest 不一致（路径应为相对 root 的 POSIX 路径）")
        committed_non_figure = {
            item["path"]: item["sha256"]
            for item in committed_manifest.get("outputs", [])
            if item["kind"] in ("table", "summary")
        }
        temp_non_figure = {
            item["path"]: item["sha256"]
            for item in temp_manifest.get("outputs", [])
            if item["kind"] in ("table", "summary")
        }
        if temp_non_figure != committed_non_figure:
            fail("run.py analyze 重跑的 table/summary manifest 输出哈希与已提交 manifest 不一致")
        print("      tables=15 summary=byte-identical")

        print("[5/6] 用 run.py figures 从重跑表重画 6 图，按解码后的 RGBA 像素比对")
        proc = run(
            [
                sys.executable,
                str(ROOT / "run.py"),
                "--quiet",
                "figures",
                "--tables-dir",
                str(out_dir / "tables"),
                "--out-dir",
                str(out_dir / "figures"),
            ]
        )
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            fail(f"run.py figures 返回 {proc.returncode}")
        figures = sorted((out_dir / "figures").glob("d*.png"))
        if len(figures) != 6:
            fail(f"重画的图数量为 {len(figures)}，应为 6")
        for figure in figures:
            committed = ROOT / "reports" / "figures" / figure.name
            if not committed.is_file():
                fail(f"缺少已提交图：{committed}")
            compare_pixels(committed, figure)
        print("      figures=6 pixel-identical（PNG 压缩字节可随 Pillow/zlib 版本不同）")

    print("[6/6] 运行全量 pytest 测试（B/C/D 原有 65 项 + E 新增 15 项）")
    env = os.environ.copy()
    paths = [str(ROOT / "src"), str(ROOT / ".deps")]
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONUTF8"] = "1"
    proc = run([sys.executable, "-m", "pytest", "tests", "-q"], env=env)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        fail(f"pytest 返回 {proc.returncode}")
    last_line = [line for line in proc.stdout.splitlines() if line.strip()][-1]
    print("      " + last_line)

    print("E DELIVERY OK: classify byte-identical; tables=15 summary=byte-identical; figures=6 pixel-identical; tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
