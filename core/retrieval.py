import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests


TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


def validate_forecast(payload):
    if not isinstance(payload, dict) or payload.get("error"):
        return False
    daily = payload.get("daily")
    hourly = payload.get("hourly")
    return (
        isinstance(daily, dict)
        and isinstance(daily.get("time"), list)
        and isinstance(daily.get("precipitation_sum"), list)
        and len(daily["time"]) == len(daily["precipitation_sum"])
        and isinstance(hourly, dict)
        and isinstance(hourly.get("time"), list)
        and isinstance(hourly.get("precipitation"), list)
        and len(hourly["time"]) == len(hourly["precipitation"])
    )


def validate_archive(payload):
    return validate_forecast(payload)


def retry_after_seconds(response):
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def fetch_json(url, params, validator, session=None, attempts=3, backoff=0.25, sleeper=time.sleep):
    client = session or requests
    last_error = None
    for attempt in range(attempts):
        try:
            response = client.get(url, params=params, timeout=30)
            if response.status_code in TRANSIENT_STATUS_CODES:
                last_error = f"HTTP {response.status_code}"
                if attempt + 1 < attempts:
                    retry_after = retry_after_seconds(response)
                    sleeper(retry_after if retry_after is not None else backoff * (2 ** attempt))
                continue
            response.raise_for_status()
            payload = response.json()
            if not validator(payload):
                return None, "invalid response structure"
            return payload, None
        except (requests.RequestException, ValueError) as exc:
            last_error = str(exc)
            if attempt + 1 < attempts:
                sleeper(backoff * (2 ** attempt))
    return None, last_error or "retrieval failed"


def cache_path(cache_dir, kind, lat, lon):
    return Path(cache_dir) / f"{kind}-{lat:.5f}-{lon:.5f}.json"


def read_cache(cache_dir, kind, lat, lon):
    path = cache_path(cache_dir, kind, lat, lon)
    try:
        payload = json.loads(path.read_text())
        return payload["data"], payload["updated_at"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None, None


def write_cache(cache_dir, kind, lat, lon, data):
    directory = Path(cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = cache_path(directory, kind, lat, lon)
    updated_at = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps({"updated_at": updated_at, "data": data}))
    return updated_at
