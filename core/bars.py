from config import GLYPHS, BAR_LEN
from core.data_processing import precipitation_trend

# --- PrecipitationVisualizer class ---
# Encapsulates logic for rendering precipitation bars and glyphs.
# Keeps configuration (glyphs, bar length, etc.) together for clarity and extensibility.
class PrecipitationVisualizer:
    def __init__(self, glyphs, bar_len=41, max_mm=30.0, filled_char='━', empty_char='─'):
        self.glyphs = glyphs
        self.bar_len = bar_len
        self.max_mm = max_mm
        self.filled_char = filled_char
        self.empty_char = empty_char

    # --- Bar rendering logic ---
    # Returns a string bar visualizing precipitation amount.
    def build_bar(self, mm):
        if self.bar_len <= 0:
            return ""
        max_mm = self.max_mm if self.max_mm > 0 else 1.0
        filled = int(min(mm / max_mm, 1.0) * self.bar_len)
        return self.filled_char * filled + self.empty_char * (self.bar_len - filled)

    # --- Glyph selection logic ---
    # Returns a glyph string representing precipitation trend.
    def choose_glyph(self, vals, future=False):
        trend = precipitation_trend(vals, future=future)
        glyph_map = {
            'missing': self.glyphs.get('ambivalent', '') + ' ' + self.glyphs.get('unpredictable', ''),
            'dry': self.glyphs.get('ambivalent', ''),
            'trace': self.glyphs.get('ambivalent', ''),
            'stable': self.glyphs.get('turnover', ''),
            'turnover': self.glyphs.get('turnover', ''),
            'unpredictable': self.glyphs.get('unpredictable', ''),
            'reversal_up_down': self.glyphs.get('turnover', '') + self.glyphs.get('strong_down', ''),
            'reversal_down_up': self.glyphs.get('turnover', '') + self.glyphs.get('strong_up', ''),
            'small_up': self.glyphs.get('small_up', ''),
            'med_up': self.glyphs.get('med_up', ''),
            'strong_up': self.glyphs.get('strong_up', ''),
            'small_down': self.glyphs.get('small_down', ''),
            'med_down': self.glyphs.get('med_down', ''),
            'strong_down': self.glyphs.get('strong_down', ''),
        }
        return glyph_map[trend]

# --- Example usage for other modules ---
# Instantiates a default visualizer with config constants.
visualizer = PrecipitationVisualizer(glyphs=GLYPHS, bar_len=BAR_LEN)

# --- Standalone wrappers for legacy compatibility ---
# These allow membrane/adapter.py and other modules to use the pure functions directly.
def build_bar(mm, bar_len=BAR_LEN, max_mm=30.0, filled_char='━', empty_char='─'):
    return PrecipitationVisualizer(
        glyphs=GLYPHS, bar_len=bar_len, max_mm=max_mm,
        filled_char=filled_char, empty_char=empty_char
    ).build_bar(mm)

def choose_glyph(vals, glyphs=GLYPHS, future=False, timestamps=None):
    trend = precipitation_trend(vals, future=future, timestamps=timestamps)
    glyph_map = {
        'missing': glyphs.get('ambivalent', '') + ' ' + glyphs.get('unpredictable', ''),
        'dry': glyphs.get('ambivalent', ''),
        'trace': glyphs.get('ambivalent', ''),
        'stable': glyphs.get('turnover', ''),
        'turnover': glyphs.get('turnover', ''),
        'unpredictable': glyphs.get('unpredictable', ''),
        'reversal_up_down': glyphs.get('turnover', '') + glyphs.get('strong_down', ''),
        'reversal_down_up': glyphs.get('turnover', '') + glyphs.get('strong_up', ''),
        'small_up': glyphs.get('small_up', ''),
        'med_up': glyphs.get('med_up', ''),
        'strong_up': glyphs.get('strong_up', ''),
        'small_down': glyphs.get('small_down', ''),
        'med_down': glyphs.get('med_down', ''),
        'strong_down': glyphs.get('strong_down', ''),
    }
    return glyph_map[trend]
