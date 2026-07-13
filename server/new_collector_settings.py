import json
import os
import re
from pathlib import Path

SETTINGS_PATH = Path(os.getenv("NEW_COLLECTOR_SETTINGS_PATH", "data/new_collector_settings.json"))
COUNTRY_CODE_RE = re.compile(r"^[A-Za-z]{0,3}$")


def normalize_country_code(value):
    country_code = str(value or "").strip().upper()
    if not COUNTRY_CODE_RE.match(country_code):
        return ""
    return country_code


def normalize_country_name(value):
    return str(value or "").strip()


def default_settings():
    return {
        "default_country_code": normalize_country_code(os.getenv("NEW_COLLECTOR_DEFAULT_COUNTRY_CODE", "")),
        "default_country_name": normalize_country_name(os.getenv("NEW_COLLECTOR_DEFAULT_COUNTRY_NAME", "")),
    }


def load_new_collector_settings():
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not SETTINGS_PATH.exists():
        data = default_settings()
        save_new_collector_settings(data)
        return data

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = default_settings()

    normalized = {
        "default_country_code": normalize_country_code(data.get("default_country_code")),
        "default_country_name": normalize_country_name(data.get("default_country_name")),
    }
    if normalized != data:
        save_new_collector_settings(normalized)
    return normalized


def save_new_collector_settings(data):
    normalized = {
        "default_country_code": normalize_country_code(data.get("default_country_code")),
        "default_country_name": normalize_country_name(data.get("default_country_name")),
    }
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def set_default_country(country_code, country_name):
    return save_new_collector_settings({
        "default_country_code": country_code,
        "default_country_name": country_name,
    })
