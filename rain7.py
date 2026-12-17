#!/usr/bin/env python3
import sys
import os
import argparse
import shutil
import requests
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from colorama import init, Fore, Style

# Omogućava Pythonu da pronađe lokalne module u projektu
current_dir = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, current_dir)

from membrane.adapter import styled_glyph
from core.data_processing import process_data
from core.palette import PALETTE
from core.retrieval import fetch_json, validate_archive, validate_forecast, read_cache, write_cache

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "rain7"

# === Initialization ===
init(autoreset=True)
DEFAULT_LAT, DEFAULT_LON = 44.139972, 20.313056
DEFAULT_ELEVATION = 488
LOCATION_TIMEZONE = "Europe/Belgrade"
FORECAST_MODEL = "ecmwf_ifs025"

GLYPHS = {
    'ambivalent':    '▫',
    'turnover':      '∿',
    'unpredictable': '!?',
    'small_up':      '▴',
    'med_up':        '△',
    'strong_up':     '▲',
    'small_down':    '▾',
    'med_down':      '▽',
    'strong_down':   '▼',
}

def get_local_now():
    return datetime.now().astimezone()

def fetch_yr(lat, lon):
    today = datetime.now(ZoneInfo(LOCATION_TIMEZONE)).date()
    archive_start = today - timedelta(days=7)
    archive_end = today - timedelta(days=1)

    archive_params = {
        'latitude': lat,
        'longitude': lon,
        'start_date': archive_start.isoformat(),
        'end_date': archive_end.isoformat(),
        'daily': 'precipitation_sum,rain_sum,snowfall_sum',
        'hourly': 'precipitation,rain,snowfall',
        'timezone': LOCATION_TIMEZONE,
        'models': FORECAST_MODEL,
    }
    if abs(lat - DEFAULT_LAT) < 1e-5 and abs(lon - DEFAULT_LON) < 1e-5:
        archive_params['elevation'] = DEFAULT_ELEVATION

    archive_json, archive_error = fetch_json(
        'https://archive-api.open-meteo.com/v1/archive',
        archive_params,
        validate_archive,
    )
    archive_stale = False
    archive_updated_at = None
    if archive_json is None:
        archive_json, archive_updated_at = read_cache(CACHE_DIR, "archive", lat, lon)
        archive_stale = archive_json is not None
    else:
        archive_updated_at = write_cache(CACHE_DIR, "archive", lat, lon, archive_json)

    forecast_params = {
        'latitude': lat,
        'longitude': lon,
        'daily': 'precipitation_sum,rain_sum,snowfall_sum',
        'hourly': 'precipitation,rain,snowfall',
        'timezone': LOCATION_TIMEZONE,
        'forecast_days': 8,
        'models': FORECAST_MODEL,
    }
    if abs(lat - DEFAULT_LAT) < 1e-5 and abs(lon - DEFAULT_LON) < 1e-5:
        forecast_params['elevation'] = DEFAULT_ELEVATION

    forecast_json, forecast_error = fetch_json(
        'https://api.open-meteo.com/v1/forecast',
        forecast_params,
        validate_forecast,
    )
    forecast_stale = False
    forecast_updated_at = None
    if forecast_json is None:
        forecast_json, forecast_updated_at = read_cache(CACHE_DIR, "forecast", lat, lon)
        forecast_stale = forecast_json is not None
    else:
        forecast_updated_at = write_cache(CACHE_DIR, "forecast", lat, lon, forecast_json)

    return process_data(
        archive_json or {},
        forecast_json or {},
        archive_stale=archive_stale,
        forecast_stale=forecast_stale,
        archive_updated_at=archive_updated_at,
        forecast_updated_at=forecast_updated_at,
    )

def print_report(lat, lon, data=None):
    now = datetime.now(ZoneInfo(LOCATION_TIMEZONE))
    today = now.date()
    now_str = now.strftime('%H:%M')
    if data is None:
        data = fetch_yr(lat, lon)

    hourly_by_day = {}
    for d in data.hourly:
        hourly_by_day[d] = [None] * 24
        for item in data.hourly[d]:
            if 0 <= item.time.hour < 24:
                hourly_by_day[d][item.time.hour] = item.precipitation_mm

    valid_hourly = [
        value
        for day_hours in hourly_by_day.values()
        for value in day_hours
        if value is not None and value > 0
    ]
    common_max = max(valid_hourly) if valid_hourly else 0.0
    common_max = max(common_max, 0.1)

    header_elements = [
        "Rain7 Report",
        f"Time: {now_str}",
        f"Location: {lat:.5f},{lon:.5f}",
        f"Scale: 0–{common_max:.2f} mm/h",
    ]
    header_lines = []
    current = []
    current_width = 0
    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    for element in header_elements:
        separator = 3 if current else 0
        if current and current_width + separator + len(element) > width:
            header_lines.append("   ".join(current))
            current = [element]
            current_width = len(element)
        else:
            current.append(element)
            current_width += separator + len(element)
    if current:
        header_lines.append("   ".join(current))
    for line in header_lines:
        print(f"{PALETTE['primary']}{line}{Style.RESET_ALL}")

    stale = []
    if data.forecast_stale:
        stale.append(f"forecast {data.forecast_updated_at or 'unknown'}")
    if data.archive_stale:
        stale.append(f"archive {data.archive_updated_at or 'unknown'}")
    if stale:
        print(f"{PALETTE['history']}STALE data: " + "; ".join(stale) + Style.RESET_ALL)

    blocks = '▁▂▃▄▅▆▇█'
    axis = ' ' * 13 + '00         12         24'
    print(PALETTE['primary'] + axis + Style.RESET_ALL)

    # Hronološki redosled: 7 dana pre danas, danas (NOW), 7 dana posle
    days_before = [today - timedelta(i) for i in range(7, 0, -1)]
    days_after = [today + timedelta(i) for i in range(1, 8)]
    all_days = days_before + [today] + days_after

    for d in all_days:
        is_now = (d == today)
        day = "TODAY" if is_now else d.strftime("%a")
        day_col = PALETTE["history"] if d < today else PALETTE["primary"]
        if d < today:
            record = data.historical.get(d)
            mm = record.precipitation_mm if record else None
            hourly_values = [
                item.precipitation_mm
                for item in data.hourly.get(d, [])
            ]
            hourly_times = [item.time for item in data.hourly.get(d, [])]
            glyph = styled_glyph(hourly_values, future=False, timestamps=hourly_times, color=PALETTE["history"])
            if mm is None:
                track = day_col + "─" * 24 + Style.RESET_ALL
                print(f"{day_col}{d.strftime('%m.%d.')} {day:<5}{Style.RESET_ALL}{track}  {day_col}[N/A] unavailable{Style.RESET_ALL}")
                continue
        else:
            record = data.forecast.get(d)
            mm = record.precipitation_mm if record else None
            hourly_values = [
                item.precipitation_mm
                for item in data.hourly.get(d, [])
            ]
            hourly_times = [item.time for item in data.hourly.get(d, [])]
            glyph = styled_glyph(hourly_values, future=(d > today), timestamps=hourly_times, color=PALETTE["primary"])

        if mm is None:
            track = day_col + "─" * 24 + Style.RESET_ALL
            print(f"{day_col}{d.strftime('%m.%d.')} {day:<5}{Style.RESET_ALL}{track}  {day_col}[N/A] unavailable{Style.RESET_ALL}")
            continue

        hours = hourly_by_day.get(d, [None] * 24)
        cells = []
        for value in hours:
            if value is None:
                cells.append(Style.DIM + (PALETTE["history"] if d < today else PALETTE["primary"]) + '·' + Style.RESET_ALL)
            elif value <= 0:
                cells.append(Style.DIM + (PALETTE["history"] if d < today else PALETTE["primary"]) + '▁' + Style.RESET_ALL)
            else:
                level = min(len(blocks) - 1, int((value / common_max) * len(blocks)))
                if level <= 0:
                    level = 0
                glyph_char = blocks[level]
                color = PALETTE["history"] if d < today else PALETTE["primary"]
                cells.append(color + glyph_char + Style.RESET_ALL)

        hourly_bar = ''.join(cells)
        rain_col = PALETTE["history"] if d < today else PALETTE["primary"]
        print(f"{day_col}{d.strftime('%m.%d.')} {day:<5}{Style.RESET_ALL} {hourly_bar}  {rain_col}{mm:>4.1f} mm  {glyph}")

def print_menu(lat, lon):
    print(f"{PALETTE['primary']}Rain7/menu Options{Style.RESET_ALL}")
    print(f"Rain7 Location: {PALETTE['primary']}{lat:.5f},{lon:.5f}{Style.RESET_ALL}\n")
    print("Data & methodology:")
    print(f"  {PALETTE['primary']}Open-Meteo archive and forecast; ECMWF IFS 0.25°; {LOCATION_TIMEZONE}{Style.RESET_ALL}")
    print(f"  {PALETTE['primary']}Default elevation: {DEFAULT_ELEVATION} m; precipitation includes rain/snow as mm. See README.md.{Style.RESET_ALL}\n")
    print("Set new location:")
    print(f"  {PALETTE['primary']}rain7 --loc [LAT,LON]   xx.xxxx,yy.yyyy{Style.RESET_ALL}\n")
    print("Read help manual:")
    print(f"  {PALETTE['primary']}rain7 --help{Style.RESET_ALL}\n")

def load_saved_location():
    return DEFAULT_LAT, DEFAULT_LON

def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--menu', action='store_true')
    p.add_argument('--loc', type=str, metavar="LAT,LON")
    p.add_argument('--help', action='store_true')
    args = p.parse_args()

    if args.help:
        p.print_help()
        sys.exit(0)

    if args.loc:
        try:
            lat, lon = map(float, args.loc.split(','))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except Exception:
            print("❗  --loc must be LAT,LON within valid coordinate ranges")
            sys.exit(1)
    else:
        lat, lon = load_saved_location()

    if args.menu:
        print_menu(lat, lon)
        sys.exit(0)

    if sys.stdin.isatty() and sys.stdout.isatty():
        from rain7_tui import run
        run(sys.modules[__name__], lat, lon)
    else:
        print_report(lat, lon)

if __name__ == "__main__":
    main()
