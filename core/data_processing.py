from dataclasses import dataclass, replace
from datetime import date, datetime
import math
from typing import Dict, Iterable, List, Optional


@dataclass(frozen=True)
class DailyPrecipitation:
    date: date
    precipitation_mm: Optional[float]
    rain_mm: Optional[float]
    snowfall_cm: Optional[float]
    source: str
    raw_precipitation_mm: Optional[float] = None
    raw_rain_mm: Optional[float] = None
    raw_snowfall_cm: Optional[float] = None
    normalized_artifact: bool = False
    reconciliation: str = "unknown"


@dataclass(frozen=True)
class HourlyPrecipitation:
    time: datetime
    precipitation_mm: Optional[float]
    rain_mm: Optional[float]
    snowfall_cm: Optional[float]
    raw_precipitation_mm: Optional[float] = None
    raw_rain_mm: Optional[float] = None
    raw_snowfall_cm: Optional[float] = None
    normalized_artifact: bool = False


@dataclass(frozen=True)
class Rain7Data:
    historical: Dict[date, DailyPrecipitation]
    forecast: Dict[date, DailyPrecipitation]
    hourly: Dict[date, List[HourlyPrecipitation]]
    archive_stale: bool = False
    forecast_stale: bool = False
    archive_updated_at: Optional[str] = None
    forecast_updated_at: Optional[str] = None


def _number(value) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


ECMWF_NEGATIVE_ARTIFACT_THRESHOLD_MM = 0.25
ECMWF_NEGATIVE_ARTIFACT_THRESHOLD_CM = 0.025


def normalize_ecmwf_value(value, source: str, snowfall: bool = False):
    raw = _raw_number(value)
    if raw is None:
        return None, None, False
    threshold = ECMWF_NEGATIVE_ARTIFACT_THRESHOLD_CM if snowfall else ECMWF_NEGATIVE_ARTIFACT_THRESHOLD_MM
    if "ecmwf_ifs025" not in source:
        normalized = raw if raw >= 0 else None
        return normalized, raw, False
    if raw < 0:
        if raw >= -threshold:
            return 0.0, raw, True
        return None, raw, False
    return raw, raw, False


def _raw_number(value) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _daily(raw: dict, source: str) -> Dict[date, DailyPrecipitation]:
    daily = raw.get("daily") or {}
    times = daily.get("time") or []
    precip = daily.get("precipitation_sum") or []
    rain = daily.get("rain_sum") or []
    snowfall = daily.get("snowfall_sum") or []
    result = {}
    for index, time_text in enumerate(times):
        try:
            day = datetime.fromisoformat(time_text).date()
        except (TypeError, ValueError):
            continue
        precipitation, raw_precipitation, precipitation_artifact = normalize_ecmwf_value(
            precip[index] if index < len(precip) else None, source
        )
        normalized_rain, raw_rain, rain_artifact = normalize_ecmwf_value(
            rain[index] if index < len(rain) else None, source
        )
        normalized_snowfall, raw_snowfall, snowfall_artifact = normalize_ecmwf_value(
            snowfall[index] if index < len(snowfall) else None, source, snowfall=True
        )
        result[day] = DailyPrecipitation(
            date=day,
            precipitation_mm=precipitation,
            rain_mm=normalized_rain,
            snowfall_cm=normalized_snowfall,
            source=source,
            raw_precipitation_mm=raw_precipitation,
            raw_rain_mm=raw_rain,
            raw_snowfall_cm=raw_snowfall,
            normalized_artifact=precipitation_artifact or rain_artifact or snowfall_artifact,
        )
    return result


def process_data(
    archive_raw: dict,
    forecast_raw: dict,
    archive_stale: bool = False,
    forecast_stale: bool = False,
    archive_updated_at: Optional[str] = None,
    forecast_updated_at: Optional[str] = None,
) -> Rain7Data:
    historical = _daily(archive_raw, "open-meteo archive ecmwf_ifs025")
    forecast = _daily(forecast_raw, "open-meteo forecast ecmwf_ifs025")

    hourly = {}
    hourly_sources = (
        ("open-meteo archive ecmwf_ifs025", archive_raw.get("hourly") or {}),
        ("open-meteo forecast ecmwf_ifs025", forecast_raw.get("hourly") or {}),
    )
    for source, raw_hourly in hourly_sources:
        times = raw_hourly.get("time") or []
        precipitation = raw_hourly.get("precipitation") or []
        rain = raw_hourly.get("rain") or []
        snowfall = raw_hourly.get("snowfall") or []
        for index, time_text in enumerate(times):
            try:
                timestamp = datetime.fromisoformat(time_text)
            except (TypeError, ValueError):
                continue
            normalized_precipitation, raw_precipitation, precipitation_artifact = normalize_ecmwf_value(
                precipitation[index] if index < len(precipitation) else None, source
            )
            rain_value, raw_rain, rain_artifact = normalize_ecmwf_value(
                rain[index] if index < len(rain) else None, source
            )
            snowfall_value, raw_snowfall, snowfall_artifact = normalize_ecmwf_value(
                snowfall[index] if index < len(snowfall) else None, source, snowfall=True
            )
            hourly.setdefault(timestamp.date(), []).append(HourlyPrecipitation(
                time=timestamp,
                precipitation_mm=normalized_precipitation,
                rain_mm=rain_value,
                snowfall_cm=snowfall_value,
                raw_precipitation_mm=raw_precipitation,
                raw_rain_mm=raw_rain,
                raw_snowfall_cm=raw_snowfall,
                normalized_artifact=precipitation_artifact or rain_artifact or snowfall_artifact,
            ))
    for hours in hourly.values():
        hours.sort(key=lambda hour: hour.time)

    for source_name, records in (("forecast", forecast), ("archive", historical)):
        for day, record in list(records.items()):
            hours = hourly.get(day, [])
            hourly_sum = sum(
                hour.precipitation_mm or 0 for hour in hours
            ) if hours else None
            if record.precipitation_mm is None:
                reconciliation = "missing_or_invalid"
            elif hourly_sum is None:
                reconciliation = "hourly_unavailable"
            elif abs(hourly_sum - record.precipitation_mm) <= 0.5:
                reconciliation = "consistent"
            else:
                reconciliation = "daily_hourly_mismatch"
            records[day] = replace(record, reconciliation=reconciliation)
    return Rain7Data(
        historical=historical,
        forecast=forecast,
        hourly=hourly,
        archive_stale=archive_stale,
        forecast_stale=forecast_stale,
        archive_updated_at=archive_updated_at,
        forecast_updated_at=forecast_updated_at,
    )


def precipitation_trend(
    values: Iterable[Optional[float]],
    future: bool = False,
    timestamps: Optional[Iterable[datetime]] = None,
) -> str:
    sequence = list(values)
    if not sequence:
        return "missing"

    times = list(timestamps) if timestamps is not None else None
    if times is not None and len(times) != len(sequence):
        times = None

    valid = [value for value in sequence if value is not None]
    coverage = len(valid) / len(sequence)
    if len(valid) < 6 or coverage < 0.75:
        return "missing"

    if all(value == 0 for value in valid):
        return "dry"

    segments = [[] for _ in range(4)]
    segment_sizes = [0] * 4
    last_time = None
    for index, (value, timestamp) in enumerate(
        zip(sequence, times) if times is not None else zip(sequence, [None] * len(sequence))
    ):
        if times is None:
            segment = min(3, index * 4 // len(sequence))
        else:
            if timestamp is None:
                segment = min(3, index * 4 // len(sequence))
            else:
                segment = min(3, timestamp.hour // 6)
        segment_sizes[segment] += 1
        if value is not None:
            segments[segment].append(value)

    segment_valid = [len(segment) for segment in segments]
    segment_totals = [sum(segment) for segment in segments]
    required_segment_values = 3 if len(sequence) >= 12 else 1
    if any(count < required_segment_values for count in segment_valid):
        return "missing"

    total = sum(segment_totals)
    if total <= 0:
        return "dry"

    wet_hours = sum(value is not None and value >= 0.1 for value in sequence)
    peak = max(valid)
    significant = (
        total >= 1.0
        or (total >= 0.5 and wet_hours >= 3 and peak >= 0.15)
        or peak >= 0.5
    )
    if not significant:
        return "trace"

    if max(valid) - min(valid) < 0.5 and max(valid) < 0.5:
        return "stable"

    distribution = [segment / total for segment in segment_totals]

    adjacent_changes = []
    for index in range(1, len(sequence)):
        left = sequence[index - 1]
        right = sequence[index]
        if left is None or right is None:
            continue
        if times is not None:
            elapsed = (times[index] - times[index - 1]).total_seconds() / 3600
            if elapsed != 1:
                continue
        adjacent_changes.append(right - left)

    meaningful_changes = [
        change for change in adjacent_changes
        if abs(change) >= 0.5 and abs(change) / total >= 0.01
    ]
    relative_variation = (
        sum(abs(change) for change in adjacent_changes) / (2 * total)
        if adjacent_changes and total > 0 else 0
    )

    wet_duration = wet_hours / len(sequence)
    event_count = 0
    in_event = False
    for value in sequence:
        wet = value is not None and value >= 0.1
        if wet and not in_event:
            event_count += 1
        in_event = wet

    directions = [1 if change > 0 else (-1 if change < 0 else 0) for change in meaningful_changes]
    direction_changes = sum(
        1 for left, right in zip(directions, directions[1:])
        if left and right and left != right
    )

    segment_changes = [right - left for left, right in zip(segment_totals, segment_totals[1:])]
    meaningful_segment_changes = [
        change for change in segment_changes
        if abs(change) >= 0.5 and abs(change) / total >= 0.05
    ]

    if len(meaningful_segment_changes) >= 2:
        signs = [1 if change > 0 else (-1 if change < 0 else 0) for change in meaningful_segment_changes]
        if any(left != right for left, right in zip(signs, signs[1:])):
            return "reversal_up_down" if signs[-1] < 0 else "reversal_down_up"

    if (
        relative_variation >= 0.25
        and (len(meaningful_changes) >= 3 or direction_changes >= 2)
    ):
        return "unpredictable"

    if meaningful_segment_changes:
        up = sum(change > 0 for change in meaningful_segment_changes)
        down = sum(change < 0 for change in meaningful_segment_changes)
        if up >= 2 and up / len(meaningful_segment_changes) >= 0.6:
            magnitude = segment_totals[-1] - segment_totals[0]
            if magnitude >= 2 and magnitude / total >= 0.2:
                return "strong_up"
            if magnitude >= 0.5:
                return "med_up"
            return "small_up"
        if down >= 2 and down / len(meaningful_segment_changes) >= 0.6:
            magnitude = segment_totals[0] - segment_totals[-1]
            if magnitude >= 2 and magnitude / total >= 0.2:
                return "strong_down"
            if magnitude >= 0.5:
                return "med_down"
            return "small_down"

    if wet_duration <= 0.50 and event_count <= 2 and max(distribution) >= 0.35:
        return "stable"
    if relative_variation <= 0.20 and wet_duration >= 0.25:
        return "stable"
    return "turnover"
