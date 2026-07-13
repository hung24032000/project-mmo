"""Launch and track the LIVE ranking crawler from the dashboard.

The dashboard lets the user enter a seed username and start a daily_ranking
collection on a chosen device. The crawler is a separate process that controls
the phone via ADB, so it is spawned detached and tracked by PID in a JSON state
file (same pattern as scan_control). Only one crawl runs at a time, and a device
already used by an active scanner worker is refused to honor the rule that a
scanner and crawler must not share a device.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from server.database import SessionLocal
from server.models import Worker
from server.time_utils import utc_now

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = Path(os.getenv("LIVE_CRAWLER_RUN_STATE", "data/live_crawler_run.json"))
RUN_LOG_PATH = Path(os.getenv("LIVE_CRAWLER_RUN_LOG", "data/live_crawler_run.log"))
VALID_MODES = ("daily_ranking", "popular", "feed")

# Kept in-process so we can poll()/terminate the child while this server lives.
_PROC = None


def _read_state():
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(data):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _pid_alive(pid):
    if not pid:
        return False
    if _PROC is not None and _PROC.pid == pid:
        return _PROC.poll() is None
    # No in-process handle (e.g. after a server restart): ask the OS.
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
        )
        return str(pid) in out.stdout.decode("utf-8", errors="ignore")
    except Exception:
        return False


def device_busy_worker(device_id):
    """Return the worker_id of an active scanner using this device, else None."""
    device_id = str(device_id or "").strip()
    if not device_id:
        return None
    db = SessionLocal()
    try:
        now = utc_now()
        for w in db.query(Worker).all():
            if device_id in (w.worker_id or "") and (w.status or "").upper() == "RUNNING":
                if w.last_seen and (now - w.last_seen).total_seconds() <= 120:
                    return w.worker_id
        return None
    finally:
        db.close()


def status():
    state = _read_state()
    pid = state.get("pid")
    running = _pid_alive(pid)
    state["running"] = running
    if not running and state.get("pid"):
        # Process finished since the last write; keep the record as the last run.
        state["finished"] = True
    return state


def start(seed="", device="", max_rooms=20, mode="daily_ranking"):
    mode = mode if mode in VALID_MODES else "daily_ranking"
    seed = str(seed or "").strip().lstrip("@")
    device = str(device or "").strip()

    try:
        limit = 99 if mode in ("daily_ranking", "popular") else 200
        max_rooms = max(1, min(limit, int(max_rooms)))
    except (TypeError, ValueError):
        max_rooms = 20

    if status().get("running"):
        return {"ok": False, "error": "Đang có một phiên thu ID chạy. Dừng trước khi bắt đầu phiên mới."}

    if mode in ("daily_ranking", "popular") and not seed:
        return {"ok": False, "error": "Cần nhập seed username cho chế độ daily_ranking."}

    busy = device_busy_worker(device)
    if busy:
        return {"ok": False, "error": f"Thiết bị {device} đang được worker {busy} quét. Hãy tạm dừng worker đó trước."}

    cmd = [
        sys.executable, "-m", "new_id_collector.feed_live",
        "--mode", mode, "--max-rooms", str(max_rooms),
    ]
    if device:
        cmd += ["--device", device]
    if seed:
        cmd += ["--seed", seed]

    RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log_file = RUN_LOG_PATH.open("a", encoding="utf-8")
    log_file.write(f"\n===== start {mode} seed={seed or '-'} device={device or 'default'} "
                   f"max_rooms={max_rooms} at {utc_now().isoformat()} =====\n")
    log_file.flush()

    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    global _PROC
    _PROC = subprocess.Popen(
        cmd, cwd=str(PROJECT_ROOT),
        stdout=log_file, stderr=subprocess.STDOUT,
        creationflags=creationflags,
    )

    state = {
        "running": True,
        "pid": _PROC.pid,
        "mode": mode,
        "seed": seed,
        "device": device,
        "max_rooms": max_rooms,
        "started_at": utc_now().isoformat(),
        "finished": False,
    }
    _write_state(state)
    return {"ok": True, "pid": _PROC.pid, "state": state}


def stop():
    state = _read_state()
    pid = state.get("pid")
    if not _pid_alive(pid):
        state["running"] = False
        _write_state(state)
        return {"ok": True, "message": "Không có phiên nào đang chạy."}

    global _PROC
    try:
        if _PROC is not None and _PROC.pid == pid:
            _PROC.terminate()
            try:
                _PROC.wait(timeout=8)
            except Exception:
                _PROC.kill()
        else:
            subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    state["running"] = False
    state["stopped_at"] = utc_now().isoformat()
    _write_state(state)
    return {"ok": True, "message": "Đã dừng phiên thu ID."}


def recent_log(max_lines=25):
    try:
        lines = RUN_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(lines[-max_lines:])
    except Exception:
        return ""
