# Rain7

Rain7 is a compact Textual terminal application for inspecting hourly and
daily precipitation for a configured location.

## Installation

Requires Python 3.10 or newer.

```sh
cd /path/to/Rain7
python3 -m venv .venv
.venv/bin/python -m pip install -e .
rain7
```

## Usage

```sh
rain7
rain7 --loc 44.139972,20.313056
rain7 --menu
rain7 --help
```

Rain7 starts with latitude `44.139972` and longitude `20.313056`. Coordinates
entered in the Location panel remain in effect for the current session; closing
and restarting Rain7 restores the defaults.

In the TUI:

- `S` — Symbols
- `D` — Sources
- `L` — Location
- `C` — Contact
- Left/right navigates menu items.
- Up/down navigates coordinate fields.
- Tab/Shift+Tab preserve normal Input navigation.
- Enter confirms the location; Escape closes a panel.
- Q or Ctrl+C exits.

## Data

Rain7 uses Open-Meteo:

- Forecast: `https://api.open-meteo.com/v1/forecast`
- Archive: `https://archive-api.open-meteo.com/v1/archive`
- Requested model: `ecmwf_ifs025` (ECMWF IFS 0.25°)

Requests use `Europe/Belgrade`, daily/hourly precipitation, rain and snowfall
fields, and explicit elevation 488 m for the default location. Archive data is
model/reanalysis-style historical data, not station observations.

## Processing

Rain7 uses provider daily precipitation sums and normalized hourly
precipitation for the 24-hour visualization and pattern analysis. Invalid,
missing and non-finite values remain unavailable rather than becoming zero.

For requested ECMWF IFS precipitation fields, negative magnitudes up to
0.25 mm (snowfall 0.025 cm) are provider numerical-artifact candidates and are
normalized to zero; original values remain available internally. Larger
negatives remain unavailable.

Pattern symbols describe hourly precipitation intensity patterns within each
day. They do not compare consecutive days and are not forecast uncertainty:

- `▫` No clear pattern
- `∿` Non-directional
- `!?` Highly variable
- `▴`/`△`/`▲` Slight/moderate/strong increase
- `▾`/`▽`/`▼` Slight/moderate/strong decrease
- `∿▼` Rising then falling
- `∿▲` Falling then rising

## Retrieval and cache

Archive and forecast requests are independent. Temporary failures, server
errors and 429 responses are retried with bounded backoff and `Retry-After`
support. Responses are structurally validated before processing. Successful
per-location raw responses are cached; failed retrieval may display cached
data marked stale.

## Structure

- `rain7.py` — CLI, retrieval orchestration and report presentation.
- `rain7_tui.py` — Textual inline TUI.
- `core/data_processing.py` — internal models, normalization and classification.
- `core/retrieval.py` — retries, validation and cache.
- `core/bars.py` — bar/glyph support.
- `core/palette.py` — terminal palette.
- `membrane/adapter.py` — glyph styling adapter.
- `tests/` — processing and retrieval tests.

## Tests

```sh
python -m unittest tests/test_data_processing.py tests/test_retrieval.py
```

## Known limitations

- Open-Meteo's provider grid may differ from the requested coordinates.
- Archive data is not station-observed ground truth.
- Model availability and provider response quality can vary.
- Rain/snow components and probability fields are not fully exposed in the
  report.
