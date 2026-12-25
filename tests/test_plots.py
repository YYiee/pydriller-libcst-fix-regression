"""D 绘图模块的端到端与可复现性测试。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

from fixreg.plots import FIGURE_FILENAMES, generate_all, load_tables  # noqa: E402
from fixreg.stats import run_analysis  # noqa: E402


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
        for filename in FIGURE_FILENAMES.values():
            path = figures / filename
            self.assertTrue(path.is_file(), filename)
            self.assertGreater(path.stat().st_size, 20_000, filename)
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(len(list(figures.glob("d*.png"))), 6)

    def test_plot_tables_are_loaded(self):
        tables = load_tables(self.out / "tables")
        self.assertEqual(tables["overall"].shape, (5, 6))
        self.assertEqual(tables["annual"].shape[0], 80)

    def test_regeneration_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as temp:
            second = Path(temp) / "figures"
            generate_all(self.out / "tables", second)
            for filename in FIGURE_FILENAMES.values():
                self.assertEqual(_digest(second / filename), _digest(self.out / "figures" / filename), filename)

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
