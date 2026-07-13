"""Shared pause/resume state for server and workers.

State is intentionally JSON-based so the dashboard can pause scans without a
schema migration and workers can keep polling safely.
"""

import json
import os
from pathlib import Path
from threading import Lock

_CONTROL_PATH = Path(os.getenv("SCAN_CONTROL_PATH", "data/scan_control.json"))
_LOCK = Lock()


def _default_state():
    return {"paused": False, "paused_workers": []}


def _normalize_state(data):
    if not isinstance(data, dict):
        data = {}
    paused_workers = data.get("paused_workers") or []
    if not isinstance(paused_workers, list):
        paused_workers = []
    return {
        "paused": bool(data.get("paused", False)),
        "paused_workers": sorted({str(w).strip() for w in paused_workers if str(w).strip()}),
    }


def load_scan_control():
    _CONTROL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        if not _CONTROL_PATH.exists():
            state = _default_state()
            _CONTROL_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            return state
        try:
            state = _normalize_state(json.loads(_CONTROL_PATH.read_text(encoding="utf-8")))
        except Exception:
            state = _default_state()
        return state


def save_scan_control(paused=False, paused_workers=None):
    state = _normalize_state({"paused": paused, "paused_workers": paused_workers or []})
    _CONTROL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        _CONTROL_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def is_scan_paused(worker_id=None):
    state = load_scan_control()
    if state.get("paused"):
        return True
    worker_id = str(worker_id or "").strip()
    return bool(worker_id and worker_id in set(state.get("paused_workers") or []))


def set_worker_paused(worker_id, paused=True):
    worker_id = str(worker_id or "").strip()
    state = load_scan_control()
    workers = set(state.get("paused_workers") or [])
    if worker_id:
        if paused:
            workers.add(worker_id)
        else:
            workers.discard(worker_id)
    return save_scan_control(state.get("paused", False), sorted(workers))
