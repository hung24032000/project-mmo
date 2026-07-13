import json
import os
from pathlib import Path

import config

SETTINGS_PATH = Path(os.getenv("DEVICE_SCAN_SETTINGS_PATH", "data/device_scan_rois.json"))


def _env_default_scan_rois():
    return os.getenv("SCAN_ROIS", config.SCAN_ROIS_RAW)


def _env_default_viewer_roi():
    return os.getenv("VIEWER_ROI", config.VIEWER_ROI_RAW)


def _env_default_popup_timer_roi():
    return os.getenv("POPUP_TIMER_ROI", config.POPUP_TIMER_ROI_RAW)


def _log_invalid_roi(label, value):
    print(f"[scan_settings] invalid {label}, using fallback: {value}")


def normalize_scan_rois(raw, fallback=None, label="scan_rois"):
    if isinstance(raw, list):
        valid = []
        for index, item in enumerate(raw):
            roi = config.parse_roi_entry(item)
            if roi:
                valid.append(roi)
            else:
                _log_invalid_roi(f"{label}[{index}]", item)
        value = config.format_rois(valid)
        if value:
            return value
        _log_invalid_roi(label, raw)
        raw = fallback or _env_default_scan_rois()

    raw = str(raw or "").strip()
    if not raw:
        raw = fallback or _env_default_scan_rois()

    rois = []
    for index, chunk in enumerate(raw.split(";")):
        chunk = chunk.strip()
        if not chunk:
            continue
        roi = config.parse_roi_entry(chunk)
        if roi:
            rois.append(roi)
        else:
            _log_invalid_roi(f"{label}[{index}]", chunk)
    if not rois:
        _log_invalid_roi(label, raw)
        return fallback or _env_default_scan_rois()

    return config.format_rois(rois) or raw


def normalize_viewer_roi(raw, fallback=None, label="viewer_roi"):
    if isinstance(raw, dict):
        raw = ",".join([
            str(raw.get("name", "roi")),
            str(raw.get("x", 0)),
            str(raw.get("y", 0)),
            str(raw.get("w", 0)),
            str(raw.get("h", 0)),
        ])

    raw = str(raw or "").strip()
    if not raw:
        raw = fallback or _env_default_viewer_roi()

    if not config.parse_roi_entry(raw):
        _log_invalid_roi(label, raw)
        return fallback or _env_default_viewer_roi()
    return raw


def normalize_popup_timer_roi(raw, fallback=None, label="popup_timer_roi"):
    if isinstance(raw, dict):
        raw = ",".join([
            str(raw.get("name", "roi")),
            str(raw.get("x", 0)),
            str(raw.get("y", 0)),
            str(raw.get("w", 0)),
            str(raw.get("h", 0)),
        ])

    raw = str(raw or "").strip()
    if not raw:
        raw = fallback or _env_default_popup_timer_roi()

    if not config.parse_roi_entry(raw):
        _log_invalid_roi(label, raw)
        return fallback or _env_default_popup_timer_roi()
    return raw


def default_settings():
    return {
        "default_scan_rois": normalize_scan_rois(_env_default_scan_rois()),
        "default_viewer_roi": normalize_viewer_roi(_env_default_viewer_roi()),
        "default_popup_timer_roi": normalize_popup_timer_roi(_env_default_popup_timer_roi()),
        "devices": {},
        "workers": {}
    }


def normalize_worker_settings(value, fallback=None, label="worker"):
    fallback = fallback or {}
    if isinstance(value, dict):
        return {
            "scan_rois": normalize_scan_rois(value.get("scan_rois"), fallback.get("scan_rois"), f"{label}.scan_rois"),
            "viewer_roi": normalize_viewer_roi(value.get("viewer_roi"), fallback.get("viewer_roi"), f"{label}.viewer_roi"),
            "popup_timer_roi": normalize_popup_timer_roi(value.get("popup_timer_roi"), fallback.get("popup_timer_roi"), f"{label}.popup_timer_roi"),
        }

    return {
        "scan_rois": normalize_scan_rois(value, fallback.get("scan_rois"), f"{label}.scan_rois"),
        "viewer_roi": normalize_viewer_roi(fallback.get("viewer_roi") or _env_default_viewer_roi()),
        "popup_timer_roi": normalize_popup_timer_roi(fallback.get("popup_timer_roi") or _env_default_popup_timer_roi()),
    }


def load_scan_settings():
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not SETTINGS_PATH.exists():
        data = default_settings()
        save_scan_settings(data)
        return data

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = default_settings()

    changed = False
    if "default_scan_rois" not in data:
        data["default_scan_rois"] = _env_default_scan_rois()
        changed = True
    if "default_viewer_roi" not in data:
        data["default_viewer_roi"] = _env_default_viewer_roi()
        changed = True
    if "default_popup_timer_roi" not in data:
        data["default_popup_timer_roi"] = _env_default_popup_timer_roi()
        changed = True
    if "devices" not in data:
        data["devices"] = {}
        changed = True
    if "workers" not in data:
        data["workers"] = {}
        changed = True

    data["default_scan_rois"] = normalize_scan_rois(data["default_scan_rois"])
    data["default_viewer_roi"] = normalize_viewer_roi(data["default_viewer_roi"])
    data["default_popup_timer_roi"] = normalize_popup_timer_roi(data["default_popup_timer_roi"])
    default_fallback = {
        "scan_rois": data["default_scan_rois"],
        "viewer_roi": data["default_viewer_roi"],
        "popup_timer_roi": data["default_popup_timer_roi"],
    }
    for device_id, value in list(data["devices"].items()):
        normalized = normalize_worker_settings(value, default_fallback, f"device:{device_id}")
        if normalized != value:
            changed = True
        data["devices"][device_id] = normalized

    for worker_id, value in list(data["workers"].items()):
        normalized = normalize_worker_settings(value, default_fallback, f"worker:{worker_id}")
        if normalized != value:
            changed = True
        data["workers"][worker_id] = normalized

    if changed:
        save_scan_settings(data)

    return data


def save_scan_settings(data):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_scan_settings_for(worker_id=None, device_id=None):
    data = load_scan_settings()
    default_value = {
        "scan_rois": normalize_scan_rois(data.get("default_scan_rois")),
        "viewer_roi": normalize_viewer_roi(data.get("default_viewer_roi")),
        "popup_timer_roi": normalize_popup_timer_roi(data.get("default_popup_timer_roi")),
        "roi_source": "default",
    }

    device_id = str(device_id or "").strip()
    if device_id and device_id in data.get("devices", {}):
        value = normalize_worker_settings(data["devices"][device_id], default_value, f"device:{device_id}")
        value["roi_source"] = f"device:{device_id}"
        return value

    if worker_id:
        worker_id = str(worker_id).strip()
        if worker_id and worker_id in data.get("workers", {}):
            value = normalize_worker_settings(data["workers"][worker_id], default_value, f"worker:{worker_id}")
            value["roi_source"] = f"worker:{worker_id}"
            return value

    return default_value


def get_scan_rois_for_worker(worker_id=None, device_id=None):
    return get_scan_settings_for(worker_id, device_id)["scan_rois"]


def get_viewer_roi_for_worker(worker_id=None, device_id=None):
    return get_scan_settings_for(worker_id, device_id)["viewer_roi"]


def get_popup_timer_roi_for_worker(worker_id=None, device_id=None):
    return get_scan_settings_for(worker_id, device_id)["popup_timer_roi"]


def set_default_scan_rois(raw):
    data = load_scan_settings()
    data["default_scan_rois"] = normalize_scan_rois(raw)
    save_scan_settings(data)
    return data


def set_default_viewer_roi(raw):
    data = load_scan_settings()
    data["default_viewer_roi"] = normalize_viewer_roi(raw)
    save_scan_settings(data)
    return data


def set_default_popup_timer_roi(raw):
    data = load_scan_settings()
    data["default_popup_timer_roi"] = normalize_popup_timer_roi(raw)
    save_scan_settings(data)
    return data


def set_worker_scan_settings(worker_id, scan_rois=None, viewer_roi=None, popup_timer_roi=None):
    worker_id = str(worker_id or "").strip()
    if not worker_id:
        return load_scan_settings()

    data = load_scan_settings()
    data.setdefault("workers", {})
    current = normalize_worker_settings(data["workers"].get(worker_id, {}))
    if scan_rois is not None:
        current["scan_rois"] = normalize_scan_rois(scan_rois)
    if viewer_roi is not None:
        current["viewer_roi"] = normalize_viewer_roi(viewer_roi)
    if popup_timer_roi is not None:
        current["popup_timer_roi"] = normalize_popup_timer_roi(popup_timer_roi)
    data["workers"][worker_id] = current
    save_scan_settings(data)
    return data


def set_worker_scan_rois(worker_id, raw):
    return set_worker_scan_settings(worker_id, scan_rois=raw)


def remove_worker_scan_override(worker_id):
    worker_id = str(worker_id or "").strip()
    data = load_scan_settings()
    data.setdefault("workers", {})
    if worker_id in data["workers"]:
        del data["workers"][worker_id]
    save_scan_settings(data)
    return data
