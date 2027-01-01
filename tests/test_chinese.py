"""Test the actual font selection and CJK rendering across platforms."""

import warnings
from pathlib import Path

import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.image import imread
from matplotlib import font_manager, ft2font
import numpy as np
import pytest

from mplfonts.conf import FONT_DIR
from mplfonts.util.manage import use_font

FONT_CASES = [
    ("Noto Sans Mono CJK SC", "NotoSansMonoCJKsc-Regular.otf", "Noto等宽"),
    ("Noto Serif CJK SC", "NotoSerifCJKsc-Regular.otf", "Noto宋体"),
    ("Noto Sans CJK SC", "NotoSansCJKsc-Regular.otf", "Noto黑体"),
    ("Source Han Serif SC", "SourceHanSerifSC-Regular.otf", "思源宋体"),
    ("Source Han Mono SC", "SourceHanMonoSC-Regular.otf", "思源等宽"),
    ("SimHei", "SimHei.ttf", "微软雅黑"),
]


@pytest.mark.parametrize("font_name,filename,description", FONT_CASES)
def test_chinese(font_name, filename, description, tmp_path):
    # Exact pixels vary with FreeType/Matplotlib versions and platforms.
    # Verify identity, glyph coverage and actual rendering instead.
    with matplotlib.rc_context():
        use_font(font_name)
        props = font_manager.FontProperties(family=["sans-serif"])
        path = font_manager.findfont(props, fallback_to_default=False)
        assert Path(path).name.casefold() == filename.casefold()
        reference_path = Path(FONT_DIR) / filename
        assert reference_path.is_file()
        cmap = ft2font.FT2Font(path).get_charmap()
        assert all(ord(char) in cmap for char in description if not char.isspace())
        fig = Figure(figsize=(4, 1), facecolor="white")
        FigureCanvasAgg(fig)
        try:
            fig.text(0.1, 0.6, font_name, fontsize=20, color="black")
            fig.text(0.1, 0.2, description, fontsize=20, color="black")
            output = tmp_path / "font.png"
            with warnings.catch_warnings():
                warnings.filterwarnings("error", message=r"Glyph .* missing from.*")
                fig.savefig(output, format="png", facecolor="white")
            image = imread(output)
            # Both rows must contain actual ink, including the Chinese row.
            midpoint = image.shape[0] // 2
            assert np.any(image[:midpoint, :, :3] < 0.5)
            assert np.any(image[midpoint:, :, :3] < 0.5)

            # Draw a reference with the precise bundled file, on this same
            # platform/renderer. No version-dependent tolerance or fallback.
            expected = Figure(figsize=(4, 1), facecolor="white")
            FigureCanvasAgg(expected)
            try:
                exact_font = font_manager.FontProperties(fname=str(reference_path))
                expected.text(0.1, 0.6, font_name, fontsize=20,
                              fontproperties=exact_font, color="black")
                expected.text(0.1, 0.2, description, fontsize=20,
                              fontproperties=exact_font, color="black")
                reference = tmp_path / "reference.png"
                with warnings.catch_warnings():
                    warnings.filterwarnings("error", message=r"Glyph .* missing from.*")
                    expected.savefig(reference, format="png", facecolor="white")
                assert np.array_equal(image, imread(reference))
            finally:
                expected.clear()
        finally:
            fig.clear()
