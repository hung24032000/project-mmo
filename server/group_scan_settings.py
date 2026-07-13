import json
import os
from pathlib import Path

GROUPS = ["S", "A", "B", "C", "D"]
SETTINGS_PATH = Path(os.getenv("GROUP_SCAN_SETTINGS_PATH", "data/group_scan_settings.json"))


def normalize_groups(values):
    selected = []
    for value in values or []:
        group = str(value or "").strip().upper()
        if group in GROUPS and group not in selected:
            selected.append(group)
    return selected or GROUPS[:]


def default_settings():
    raw = os.getenv("SCAN_ENABLED_GROUPS", ",".join(GROUPS))
    return {"enabled_groups": normalize_groups(raw.split(","))}


def load_group_scan_settings():
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not SETTINGS_PATH.exists():
        data = default_settings()
        save_group_scan_settings(data)
        return data

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = default_settings()

    normalized = {"enabled_groups": normalize_groups(data.get("enabled_groups"))}
    if normalized != data:
        save_group_scan_settings(normalized)
    return normalized


def save_group_scan_settings(data):
    normalized = {"enabled_groups": normalize_groups(data.get("enabled_groups"))}
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def set_enabled_groups(groups):
    return save_group_scan_settings({"enabled_groups": groups})


def get_enabled_groups():
    return load_group_scan_settings()["enabled_groups"]
