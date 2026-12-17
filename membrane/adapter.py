from colorama import Style

try:
    from config import GLYPHS
except ImportError:
    GLYPHS = {}

from core.bars import choose_glyph


def styled_glyph(vals, future=False, destination="rain7", timestamps=None, color=None):
    raw_glyph = choose_glyph(vals, glyphs=GLYPHS, future=future, timestamps=timestamps)
    return (color or "") + raw_glyph + Style.RESET_ALL
