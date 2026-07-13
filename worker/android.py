import re
import subprocess
import time
from pathlib import Path
import config


def adb_cmd(args, timeout=30):
    cmd = ["adb"]
    if config.ANDROID_DEVICE_ID:
        cmd += ["-s", config.ANDROID_DEVICE_ID]
    cmd += args

    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout
    )


def open_url(url):
    result = adb_cmd([
        "shell", "am", "start",
        "-a", "android.intent.action.VIEW",
        "-d", url
    ])
    if result.returncode != 0:
        print("[adb open_url]", result.stderr.decode("utf-8", errors="ignore"))
    return result.returncode == 0


def screenshot(output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    result = adb_cmd(["exec-out", "screencap", "-p"], timeout=30)

    if result.returncode != 0 or not result.stdout:
        print("[adb screenshot]", result.stderr.decode("utf-8", errors="ignore"))
        return False

    output_path.write_bytes(result.stdout)
    return True


def tap(x, y):
    result = adb_cmd(["shell", "input", "tap", str(int(x)), str(int(y))])
    return result.returncode == 0


def back():
    result = adb_cmd(["shell", "input", "keyevent", "4"])
    return result.returncode == 0


def swipe(x1, y1, x2, y2, duration_ms=300):
    result = adb_cmd([
        "shell", "input", "swipe",
        str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(duration_ms)),
    ])
    return result.returncode == 0


_SCREEN_SIZE = None


def screen_size():
    """(width, height) in pixels; prefers the override size when set."""
    global _SCREEN_SIZE
    if _SCREEN_SIZE:
        return _SCREEN_SIZE

    result = adb_cmd(["shell", "wm size"], timeout=10)
    matches = re.findall(rb"(\d+)x(\d+)", result.stdout or b"")
    if matches:
        w, h = matches[-1]
        _SCREEN_SIZE = (int(w), int(h))
    else:
        _SCREEN_SIZE = (720, 1600)
    return _SCREEN_SIZE


def wait(seconds):
    time.sleep(seconds)


_TIME_MARKER_RE = re.compile(r"^\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$")


def device_time_marker():
    """Device-local timestamp usable as a `logcat -t` cutoff.

    Uses the device's own clock so it stays valid even when the phone's
    time/timezone differs from the PC. The format string is passed as one
    shell string because `adb shell` joins arguments with plain spaces.
    """
    result = adb_cmd(["shell", "date '+%m-%d %H:%M:%S.000'"], timeout=10)
    if result.returncode != 0:
        return ""
    marker = result.stdout.decode("utf-8", errors="ignore").strip()
    return marker if _TIME_MARKER_RE.match(marker) else ""


# Substrings identifying TikTok navigation events in logcat. Matching is kept
# loose on purpose: log formats differ between Android builds.
_NAV_SUBJECT_HINTS = ("AppLinkHandler", "LivePlayActivity", "com.ss.android.ugc")
_NAV_ACTION_HINTS = ("START u0", "Changing focus", "onActivityPreCreated", "AppLinkHandler")


def screen_navigated_since(marker):
    """Check logcat for a TikTok screen change after `marker`.

    Returns True when a fresh navigation event is found, False when none is,
    and None when the answer is unknown (no marker / logcat unavailable) so
    callers can fall back to other checks.
    """
    if not marker or not _TIME_MARKER_RE.match(marker):
        return None

    try:
        result = adb_cmd(["shell", f"logcat -d -t '{marker}'"], timeout=15)
    except Exception as e:
        print("[adb logcat]", e)
        return None

    if result.returncode != 0:
        return None

    text = result.stdout.decode("utf-8", errors="ignore")
    for line in text.splitlines():
        if any(h in line for h in _NAV_SUBJECT_HINTS) and any(a in line for a in _NAV_ACTION_HINTS):
            return True
    return False
