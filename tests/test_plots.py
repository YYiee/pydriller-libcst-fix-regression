"""D 绘图模块的端到端与可复现性测试。"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg.plots import FIGURE_FILENAMES, generate_all, load_tables  # noqa: E402
from fixreg.stats import AnalysisInputError, png_pixel_fingerprint, run_analysis  # noqa: E402


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PlotPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._temp.name) / "reports"
        cls.result = run_analysis(out_dir=cls.out, make_figures=True)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def test_all_six_figures_generated(self):
        figures = self.out / "figures"
        manifest = json.loads((self.out / "analysis_manifest.json").read_text(encoding="utf-8"))
        figure_items = {item["path"]: item for item in manifest["outputs"] if item["kind"] == "figure"}
        for filename in FIGURE_FILENAMES.values():
            path = figures / filename
            self.assertTrue(path.is_file(), filename)
            self.assertGreater(path.stat().st_size, 20_000, filename)
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            item = figure_items["figures/" + filename]
            width, height, pixel_sha256 = png_pixel_fingerprint(path)
            self.assertEqual((item["width"], item["height"]), (width, height), filename)
            self.assertEqual(item["pixel_sha256"], pixel_sha256, filename)
        self.assertEqual(len(list(figures.glob("d*.png"))), 6)

    def test_plot_tables_are_loaded(self):
        tables = load_tables(self.out / "tables")
        self.assertEqual(tables["overall"].shape, (5, 6))
        self.assertEqual(tables["annual"].shape[0], 80)

    def test_regeneration_is_byte_identical(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as temp:
            second = Path(temp) / "figures"
            generate_all(self.out / "tables", second)
            for filename in FIGURE_FILENAMES.values():
                self.assertEqual(_digest(second / filename), _digest(self.out / "figures" / filename), filename)

            # 同一环境重画字节一致；不同 zlib 压缩级别只改变 PNG 压缩字节。
            # 交付校验必须按解码后的 RGBA 像素认定内容一致，不能按文件 SHA-256。
            sys.path.insert(0, str(ROOT / "tools"))
            from verify_d_delivery import compare_png_pixels

            source = self.out / "figures" / FIGURE_FILENAMES["overall"]
            alternative = Path(temp) / "reencoded.png"
            with Image.open(source) as image:
                image.save(alternative, format="PNG", compress_level=1)
            self.assertNotEqual(_digest(source), _digest(alternative))
            self.assertEqual(png_pixel_fingerprint(source)[2], png_pixel_fingerprint(alternative)[2])
            compare_png_pixels(source, alternative)

            # 即使只改一个像素，也必须被像素级校验拒绝。
            with Image.open(alternative) as image:
                changed = image.copy()
            pixel = changed.getpixel((0, 0))
            changed.putpixel((0, 0), ((pixel[0] + 1) % 256,) + tuple(pixel[1:]))
            changed.save(alternative, format="PNG")
            with self.assertRaises(AnalysisInputError):
                compare_png_pixels(source, alternative)

    def test_png_dimensions_are_publication_sized(self):
        from PIL import Image

        expected_min = {
            "d01_overall_rates.png": (1800, 800),
            "d02_annual_trends.png": (1800, 1300),
            "d03_project_differences.png": (1800, 800),
            "d04_size_gradient.png": (1800, 800),
            "d05_assertion_types.png": (1800, 800),
            "d06_sensitivity.png": (1800, 900),
        }
        for filename, (min_w, min_h) in expected_min.items():
            with Image.open(self.out / "figures" / filename) as image:
                self.assertGreaterEqual(image.width, min_w)
                self.assertGreaterEqual(image.height, min_h)


if __name__ == "__main__":
    unittest.main()
