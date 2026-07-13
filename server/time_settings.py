import json
import os
from pathlib import Path

SETTINGS_PATH = Path(os.getenv("TIME_SETTINGS_PATH", "data/time_settings.json"))
DEFAULT_UTC_OFFSET = 7
MIN_UTC_OFFSET = -12
MAX_UTC_OFFSET = 14


def normalize_utc_offset(value):
    try:
        offset = int(value)
    except Exception:
        offset = DEFAULT_UTC_OFFSET
    return max(MIN_UTC_OFFSET, min(MAX_UTC_OFFSET, offset))


def default_settings():
    return {"utc_offset_hours": normalize_utc_offset(os.getenv("UTC_OFFSET_HOURS", DEFAULT_UTC_OFFSET))}


def load_time_settings():
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not SETTINGS_PATH.exists():
        data = default_settings()
        save_time_settings(data)
        return data

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = default_settings()

    data["utc_offset_hours"] = normalize_utc_offset(data.get("utc_offset_hours"))
    save_time_settings(data)
    return data


def save_time_settings(data):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["utc_offset_hours"] = normalize_utc_offset(data.get("utc_offset_hours"))
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def set_utc_offset(value):
    return save_time_settings({"utc_offset_hours": normalize_utc_offset(value)})


def get_utc_offset():
    return normalize_utc_offset(load_time_settings().get("utc_offset_hours"))


def timezone_label(offset=None):
    offset = get_utc_offset() if offset is None else normalize_utc_offset(offset)
    sign = "+" if offset >= 0 else "-"
    return f"UTC{sign}{abs(offset):02d}:00"
