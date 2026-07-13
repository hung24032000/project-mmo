import re
import struct
import subprocess
import time
from pathlib import Path


PREVIEW_DIR = Path("data/roi_previews")


def safe_name(value):
    value = str(value or "default").strip() or "default"
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def run_adb(args, device_id=None, timeout=20):
    cmd = ["adb"]
    if device_id:
        cmd += ["-s", device_id]
    cmd += args
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def list_adb_devices():
    try:
        result = run_adb(["devices"], timeout=10)
    except Exception:
        return []
    if result.returncode != 0:
        return []
    devices = []
    for line in result.stdout.decode("utf-8", errors="ignore").splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def list_adb_devices_with_size():
    return [
        {"device_id": device_id, "size": adb_screen_size(device_id)}
        for device_id in list_adb_devices()
    ]


def png_size(path):
    try:
        with Path(path).open("rb") as f:
            header = f.read(24)
        if header[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        return struct.unpack(">II", header[16:24])
    except Exception:
        return None


def adb_screen_size(device_id=None):
    try:
        result = run_adb(["shell", "wm", "size"], device_id=device_id, timeout=10)
    except Exception:
        return None
    text = (result.stdout or b"").decode("utf-8", errors="ignore")
    match = re.search(r"Physical size:\s*(\d+)x(\d+)", text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def preview_path(key):
    return PREVIEW_DIR / f"{safe_name(key)}.png"


def capture_preview(key="default", device_id=None):
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    path = preview_path(key)
    result = run_adb(["exec-out", "screencap", "-p"], device_id=device_id, timeout=30)
    if result.returncode != 0 or not result.stdout:
        err = (result.stderr or b"").decode("utf-8", errors="ignore").strip()
        return {"ok": False, "error": err or "adb screenshot failed"}
    path.write_bytes(result.stdout)
    size = png_size(path) or adb_screen_size(device_id)
    return {
        "ok": True,
        "path": path,
        "width": size[0] if size else None,
        "height": size[1] if size else None,
        "captured_at": int(time.time()),
    }


def preview_info(key):
    path = preview_path(key)
    if not path.exists():
        return None
    size = png_size(path)
    stat = path.stat()
    return {
        "key": safe_name(key),
        "path": path,
        "url": f"/scan-settings/preview-image/{safe_name(key)}?v={int(stat.st_mtime)}",
        "width": size[0] if size else None,
        "height": size[1] if size else None,
        "mtime": int(stat.st_mtime),
    }
