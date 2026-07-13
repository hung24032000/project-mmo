import argparse
import json
import re
import threading
import time
from pathlib import Path

import requests
from PIL import Image

import config
from worker import android
from worker.cleanup import maybe_cleanup
from worker.detector import load_templates, detect_icon, draw_detection, draw_scan_rois
from worker.ocr_reader import read_popup_text, read_popup_timer_text, read_viewer_text, read_roi_text
from worker.parser import parse_all
from worker.detection_pipeline import build_staged_detection_result
from worker.rate import quality_score
from worker.roi import roi_around_detection
from worker.lang_config import set_runtime_languages, get_current_languages, contains_any
from worker.scan_config import (
    set_runtime_scan_rois,
    set_runtime_viewer_roi,
    set_runtime_popup_timer_roi,
    get_current_scan_rois_raw,
    get_current_viewer_roi_raw,
    get_current_popup_timer_roi_raw,
)

_LAST_LANG_SYNC_AT = 0
_LAST_LANG_VALUE = None
_LAST_SCAN_SYNC_AT = 0
_LAST_SCAN_ROIS_VALUE = None
_LAST_VIEWER_ROI_VALUE = None
_LAST_POPUP_TIMER_ROI_VALUE = None
_LAST_ROI_SOURCE_VALUE = None
_LAST_SERVER_ERROR_LOG_AT = {}


def log_server_error(label, error, interval=15):
    now = time.time()
    last = _LAST_SERVER_ERROR_LOG_AT.get(label, 0)
    if now - last < interval:
        return

    _LAST_SERVER_ERROR_LOG_AT[label] = now
    print(f"[{label}] server unavailable at {config.SERVER_URL}. Start/restart server and this worker will retry.")


def api_post(path, payload):
    url = config.SERVER_URL.rstrip("/") + path
    return requests.post(url, json=payload, timeout=15)


def api_get(path, params=None):
    url = config.SERVER_URL.rstrip("/") + path
    return requests.get(url, params=params or {}, timeout=15)


def sync_language_settings(worker_id, force=False):
    global _LAST_LANG_SYNC_AT, _LAST_LANG_VALUE

    now = time.time()
    if not force and now - _LAST_LANG_SYNC_AT < 30:
        return

    _LAST_LANG_SYNC_AT = now

    try:
        r = api_get("/api/language-settings", {"worker_id": worker_id})
        data = r.json()
        langs = data.get("enabled_languages")
        if langs:
            value = ",".join(langs)
            if value != _LAST_LANG_VALUE:
                set_runtime_languages(langs)
                _LAST_LANG_VALUE = value
                print(f"[language] worker={worker_id} enabled_languages={value}")
    except requests.RequestException as e:
        log_server_error("language", e)
    except Exception as e:
        print("[language] sync error, using local .env:", e)


def sync_scan_settings(worker_id, force=False):
    global _LAST_SCAN_SYNC_AT, _LAST_SCAN_ROIS_VALUE, _LAST_VIEWER_ROI_VALUE, _LAST_POPUP_TIMER_ROI_VALUE, _LAST_ROI_SOURCE_VALUE

    now = time.time()
    if not force and now - _LAST_SCAN_SYNC_AT < 30:
        return

    _LAST_SCAN_SYNC_AT = now

    try:
        r = api_get("/api/scan-settings", {"worker_id": worker_id, "device_id": config.ANDROID_DEVICE_ID})
        data = r.json()
        roi_source = data.get("roi_source") or "default"
        if roi_source != _LAST_ROI_SOURCE_VALUE:
            _LAST_ROI_SOURCE_VALUE = roi_source
            print(f"[scan] worker={worker_id} device={config.ANDROID_DEVICE_ID or 'default'} roi_source={roi_source}")

        raw = data.get("scan_rois")
        if raw and raw != _LAST_SCAN_ROIS_VALUE:
            set_runtime_scan_rois(raw)
            _LAST_SCAN_ROIS_VALUE = raw
            print(f"[scan] worker={worker_id} source={roi_source} scan_rois={raw}")

        viewer_roi = data.get("viewer_roi")
        if viewer_roi and viewer_roi != _LAST_VIEWER_ROI_VALUE:
            set_runtime_viewer_roi(viewer_roi)
            _LAST_VIEWER_ROI_VALUE = viewer_roi
            print(f"[scan] worker={worker_id} viewer_roi={viewer_roi}")

        popup_timer_roi = data.get("popup_timer_roi")
        if popup_timer_roi and popup_timer_roi != _LAST_POPUP_TIMER_ROI_VALUE:
            set_runtime_popup_timer_roi(popup_timer_roi)
            _LAST_POPUP_TIMER_ROI_VALUE = popup_timer_roi
            print(f"[scan] worker={worker_id} popup_timer_roi={popup_timer_roi}")
    except requests.RequestException as e:
        log_server_error("scan", e)
    except Exception as e:
        print("[scan] sync error, using local .env:", e)


def heartbeat(worker_id, status="IDLE", current_job_id=None):
    try:
        api_post("/worker/heartbeat", {
            "worker_id": worker_id,
            "status": status,
            "current_job_id": current_job_id,
            "enabled_languages": get_current_languages(),
            "scan_rois": get_current_scan_rois_raw(),
            "viewer_roi": get_current_viewer_roi_raw(),
            "popup_timer_roi": get_current_popup_timer_roi_raw(),
        })
    except requests.RequestException as e:
        log_server_error("heartbeat", e)
    except Exception as e:
        print("[heartbeat] error:", e)


def get_next_job(worker_id):
    try:
        r = api_get("/job/next", {"worker_id": worker_id})
        data = r.json()
        return data.get("job")
    except requests.RequestException as e:
        log_server_error("get_next_job", e)
    except Exception as e:
        print("[get_next_job] error:", e)
        return None


def submit_result(payload):
    try:
        r = api_post("/job/result", payload)
        print("[submit_result]", r.status_code, r.text[:200])
    except requests.RequestException as e:
        log_server_error("submit_result", e)
    except Exception as e:
        print("[submit_result] error:", e)


def compact_log_text(value, limit=140):
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) > limit:
        return text[:limit - 3] + "..."
    return text


def log_detection_debug(worker_id, username, detection, detection_result, raw_ocr_text, decision):
    if not getattr(config, "DETECTION_DEBUG", False):
        return

    signals = detection_result.get("signals") or {}
    reject_reasons = detection_result.get("reject_reasons") or []
    device_id = config.ANDROID_DEVICE_ID or "default"
    countdown = signals.get("countdown_seconds")
    xml_keyword = bool(signals.get("xml_keyword"))
    roi_name = detection.get("roi") or "?"
    template_name = detection.get("template") or "?"
    template_score = detection.get("score")

    try:
        template_score = f"{float(template_score):.4f}"
    except Exception:
        template_score = str(template_score or "?")

    print(
        "[detection_debug] "
        f"user={username} "
        f"device_id={device_id} "
        f"roi_name={roi_name} "
        f"template={template_name} "
        f"template_score={template_score} "
        f"xml_keyword={xml_keyword} "
        f"countdown={countdown if countdown is not None else 'none'} "
        f"decision={decision} "
        f"rejection_reason={','.join(reject_reasons) if reject_reasons else '-'} "
        f"ocr_text=\"{compact_log_text(raw_ocr_text)}\""
    )


def log_no_icon_detection_debug(worker_id, username, pre_ui_text):
    if not getattr(config, "DETECTION_DEBUG", False):
        return

    xml_keyword = (
        contains_any(pre_ui_text, "reward_keywords")
        or contains_any(pre_ui_text, "reward_units")
        or contains_any(pre_ui_text, "slot_keywords")
    )
    print(
        "[detection_debug] "
        f"user={username} "
        f"device_id={config.ANDROID_DEVICE_ID or 'default'} "
        "roi_name=none "
        "template=none "
        "template_score=none "
        "ocr_text=\"\" "
        f"xml_keyword={bool(xml_keyword)} "
        "countdown=none "
        "decision=rejected "
        "rejection_reason=no_template_match"
    )


def detection_distance(a, b):
    ax = float(a.get("center_x", a.get("x", 0)))
    ay = float(a.get("center_y", a.get("y", 0)))
    bx = float(b.get("center_x", b.get("x", 0)))
    by = float(b.get("center_y", b.get("y", 0)))
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5


def stable_detection_from_frames(detections):
    if not detections:
        return None

    max_distance = float(getattr(config, "DETECTION_STABLE_MAX_DISTANCE", 90))
    required = max(1, int(config.FRAME_CONFIRM_REQUIRED))
    best_group = []

    for det in detections:
        group = [
            item for item in detections
            if item.get("template") == det.get("template")
            and item.get("roi") == det.get("roi")
            and detection_distance(item, det) <= max_distance
        ]
        if len(group) > len(best_group):
            best_group = group

    if len(best_group) < required:
        return None

    best = max(best_group, key=lambda d: d["score"])
    best["confirm_frames"] = len(best_group)
    best["confirm_required"] = required
    return best


def capture_until_icon_confirm(worker_id, job_id, templates):
    paths = []
    detections = []
    scan_seconds = max(0.1, float(getattr(config, "REALTIME_SCAN_SECONDS", 0)))
    frame_interval = max(0.1, float(getattr(config, "REALTIME_FRAME_INTERVAL_SECONDS", 0.5)))
    max_frames = max(config.FRAME_CONFIRM_TOTAL, int(scan_seconds / frame_interval))
    started = time.time()

    print(f"[{worker_id}] realtime detect window={scan_seconds:.1f}s interval={frame_interval:.1f}s max_frames={max_frames}")

    for i in range(max_frames):
        path = Path("data/screenshots") / f"{worker_id}_{job_id}_frame_{i}_{int(time.time())}.png"
        path.parent.mkdir(parents=True, exist_ok=True)

        ok = android.screenshot(path)
        if ok:
            paths.append(path)
            det = detect_icon(path, templates)
            if det:
                det["screen_path"] = str(path)
                detections.append(det)

                stable = stable_detection_from_frames(detections)
                if stable:
                    return paths, stable

        elapsed = time.time() - started
        if elapsed >= scan_seconds:
            break

        time.sleep(min(frame_interval, max(0.1, scan_seconds - elapsed)))

    return paths, None


def read_screen_ui_text(worker_id, job_id, stage="screen"):
    try:
        from worker.ui_reader import read_ui_text
        return read_ui_text(f"data/{worker_id}_{job_id}_{stage}_window.xml")
    except Exception as e:
        print("[ui_reader] error:", e)
        return ""


def is_live_ended_text(text):
    return contains_any(text, "live_ended")


def confirm_live_ended(worker_id, job_id, first_text):
    if not is_live_ended_text(first_text):
        return False, first_text

    if config.LIVE_ENDED_CONFIRM_SECONDS <= 0:
        return True, first_text

    android.wait(config.LIVE_ENDED_CONFIRM_SECONDS)
    second_text = read_screen_ui_text(worker_id, job_id, stage="pre_confirm")
    combined_text = "\n".join([first_text or "", second_text or ""]).strip()
    return is_live_ended_text(second_text), combined_text


def wait_for_live_load_or_end(worker_id, job_id):
    total_wait = max(0, float(config.LIVE_LOAD_SECONDS))
    poll_wait = max(0, float(getattr(config, "LIVE_ENDED_POLL_SECONDS", 0)))

    if poll_wait <= 0:
        android.wait(total_wait)
        text = read_screen_ui_text(worker_id, job_id, stage="pre")
        live_ended, text = confirm_live_ended(worker_id, job_id, text)
        return live_ended, text

    started = time.time()

    android.wait(min(poll_wait, total_wait))
    first_text = read_screen_ui_text(worker_id, job_id, stage="pre_check_1")
    live_ended, checked_text = confirm_live_ended(worker_id, job_id, first_text)
    if live_ended:
        return True, checked_text

    remaining = total_wait - (time.time() - started)
    if remaining > 0:
        android.wait(remaining)

    # The ended screen can appear after the early poll on slow devices; read
    # again after the full load so a not-live room is not misreported as
    # LIVE_NO_CHEST.
    second_text = read_screen_ui_text(worker_id, job_id, stage="pre_check_2")
    live_ended, confirmed_text = confirm_live_ended(worker_id, job_id, second_text)

    # Only the freshest read feeds the parser/state: the early read can still
    # show the previous account's screen while TikTok is navigating.
    return live_ended, (confirmed_text or checked_text)


_LAST_SCREEN = {"username": None, "text": "", "nickname": ""}

# "Follow <nickname>" (live room) or a bare follow button right after the
# nickname (ended screen) reveals which streamer the phone is showing.
_FOLLOW_WORDS = ("follow", "theo dõi", "ติดตาม")


def _last_screen_path():
    device = config.ANDROID_DEVICE_ID or "default"
    return Path("data") / f"last_screen_{device}.json"


def load_last_screen():
    try:
        data = json.loads(_last_screen_path().read_text(encoding="utf-8"))
        _LAST_SCREEN["username"] = data.get("username")
        _LAST_SCREEN["text"] = str(data.get("text") or "")
        _LAST_SCREEN["nickname"] = str(data.get("nickname") or "")
    except Exception:
        pass


def normalized_screen_text(text):
    # Digits are stripped so re-rendered counters (viewers, likes) do not make
    # the same screen look different between reads.
    text = re.sub(r"\d+", "", str(text or "").lower())
    return re.sub(r"\s+", " ", text).strip()


def extract_room_nickname(text):
    """Best-effort streamer nickname of the room currently on screen."""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    for i, line in enumerate(lines):
        low = line.lower()
        for word in _FOLLOW_WORDS:
            if low.startswith(word + " ") and len(line) > len(word) + 1:
                return line[len(word) + 1:].strip()
        if low in _FOLLOW_WORDS and i > 0:
            return lines[i - 1].strip()
    return ""


def is_stale_screen(username, text):
    """Detect that the phone still shows the PREVIOUS job's room although a
    different username was requested (TikTok deep link did not navigate).

    Primary signal: the streamer nickname on screen equals the previous job's
    nickname (robust against moving chat in live rooms). Fallback: the whole
    screen text is identical after digit-stripping (static ended screens).
    """
    prev_user = _LAST_SCREEN["username"]
    if not prev_user or prev_user == username:
        return False

    current_nick = extract_room_nickname(text)
    if current_nick and _LAST_SCREEN["nickname"] and current_nick == _LAST_SCREEN["nickname"]:
        return True

    current = normalized_screen_text(text)
    return bool(current and _LAST_SCREEN["text"] and current == _LAST_SCREEN["text"])


def remember_screen(username, text):
    _LAST_SCREEN["username"] = username
    _LAST_SCREEN["text"] = normalized_screen_text(text)
    _LAST_SCREEN["nickname"] = extract_room_nickname(text)
    try:
        _last_screen_path().parent.mkdir(parents=True, exist_ok=True)
        _last_screen_path().write_text(
            json.dumps(_LAST_SCREEN, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as e:
        print("[remember_screen] cannot persist:", e)


def prime_screen_baseline(worker_id, job_id):
    """Before the first scan, capture whatever the phone currently shows so a
    non-navigating TikTok cannot pass that screen off as the scan result."""
    if _LAST_SCREEN["text"] or _LAST_SCREEN["nickname"]:
        return
    text = read_screen_ui_text(worker_id, job_id, stage="pre_open")
    if text:
        remember_screen("__baseline__", text)


def classify_chest_by_countdown(countdown_seconds):
    if countdown_seconds is None:
        return "CHEST_TIME_UNKNOWN"

    if int(countdown_seconds) <= config.ALERT_COUNTDOWN_MAX_SECONDS:
        return "CHEST_READY"

    return "CHEST_TOO_EARLY"


def read_timer_near_detection(screen_path, detection, worker_id, job_id):
    try:
        img = Image.open(screen_path)
        width, height = img.size
        timer_roi = roi_around_detection(detection, width, height)

        out_path = f"data/popup/{worker_id}_{job_id}_timer_crop.png"
        text, crop_path = read_roi_text(screen_path, timer_roi, out_path)
        return text or "", crop_path
    except Exception as e:
        print("[timer_ocr] error:", e)
        return "", None


def open_live_and_wait(worker_id, job_id, username, live_url):
    """Open the live URL and wait for load; verify TikTok really navigated.

    Primary check: a fresh navigation event in logcat after open (positive OS
    evidence, catches even a moving old live room). Fallback when logcat is
    unavailable/disabled: the screen text must differ from the previous job's.
    Returns (live_ended, pre_ui_text, nav_failed_reason) with reason "" on
    success.
    """
    prime_screen_baseline(worker_id, job_id)
    nav_marker = android.device_time_marker() if getattr(config, "NAV_LOGCAT_CHECK_ENABLED", True) else ""
    android.open_url(live_url)
    live_ended, pre_ui_text = wait_for_live_load_or_end(worker_id, job_id)

    navigated = android.screen_navigated_since(nav_marker)
    if navigated is False:
        return live_ended, pre_ui_text, "no_screen_change"

    # Checked even when logcat saw navigation: TikTok can start a fresh
    # activity and still render the previously watched room.
    if is_stale_screen(username, pre_ui_text):
        return live_ended, pre_ui_text, "stale_screen"

    return live_ended, pre_ui_text, ""


def scan_job(worker_id, job, templates):
    job_id = job["job_id"]
    username = job["username"]
    live_url = job["live_url"]

    started = time.time()
    print(f"[{worker_id}] scan @{username} job={job_id}")

    live_ended, pre_ui_text, nav_failed_reason = open_live_and_wait(worker_id, job_id, username, live_url)

    if nav_failed_reason:
        print(f"[{worker_id}] navigation failed for @{username} ({nav_failed_reason}), retrying once")
        live_ended, pre_ui_text, nav_failed_reason = open_live_and_wait(worker_id, job_id, username, live_url)

    if nav_failed_reason:
        return {
            "status": "ERROR",
            "error": f"navigation_failed_{nav_failed_reason}",
            "raw_ui_text": pre_ui_text,
            "scan_time_seconds": round(time.time() - started, 2),
            "enabled_languages": get_current_languages(),
        }

    remember_screen(username, pre_ui_text)

    if live_ended:
        screen_path = Path("data/screenshots") / f"{worker_id}_{job_id}_not_live_{int(time.time())}.png"
        android.screenshot(screen_path)
        return {
            "status": "NOT_LIVE",
            "screenshot_path": str(screen_path),
            "raw_ui_text": pre_ui_text,
            "scan_time_seconds": round(time.time() - started, 2),
            "enabled_languages": get_current_languages(),
        }

    frame_paths, detection = capture_until_icon_confirm(worker_id, job_id, templates)

    if not frame_paths:
        return {"status": "ERROR", "error": "screenshot_failed", "enabled_languages": get_current_languages()}

    if not detection:
        debug_path = Path("data/screenshots") / f"{worker_id}_{job_id}_debug_no_chest_{int(time.time())}.png"
        draw_scan_rois(frame_paths[-1], debug_path)
        log_no_icon_detection_debug(worker_id, username, pre_ui_text)
        return {
            "status": "LIVE_NO_CHEST",
            "screenshot_path": str(debug_path),
            "raw_ui_text": pre_ui_text,
            "scan_time_seconds": round(time.time() - started, 2),
            "enabled_languages": get_current_languages(),
        }

    debug_path = Path("data/screenshots") / f"{worker_id}_{job_id}_debug_detect_{int(time.time())}.png"
    draw_detection(detection.get("screen_path") or frame_paths[-1], detection, debug_path)

    if getattr(config, "DETECTION_DEBUG", False):
        print(f"[{worker_id}] icon found @{username}: {detection}")
        print(f"[{worker_id}] debug image: {debug_path}")

    raw_ui_text = ""
    raw_ocr_text_parts = []
    popup_path = None
    viewer_text = ""
    popup_opened = False

    timer_text, _ = read_timer_near_detection(
        detection.get("screen_path") or frame_paths[-1],
        detection,
        worker_id,
        job_id,
    )
    if timer_text:
        raw_ocr_text_parts.append(timer_text)

    if config.ENABLE_POPUP_TAP:
        android.tap(detection["center_x"], detection["center_y"])
        android.wait(config.POPUP_LOAD_SECONDS)
        popup_opened = True

        raw_ui_text = read_screen_ui_text(worker_id, job_id, stage="popup")

        popup_screen = Path("data/screenshots") / f"{worker_id}_{job_id}_popup_{int(time.time())}.png"
        android.screenshot(popup_screen)

        popup_timer_text, popup_timer_path = read_popup_timer_text(
            popup_screen,
            f"data/popup/{worker_id}_{job_id}_popup_timer_crop.png",
        )
        if popup_timer_text:
            raw_ocr_text_parts.insert(0, popup_timer_text)

        popup_text, popup_path = read_popup_text(popup_screen, f"data/popup/{worker_id}_{job_id}_popup_crop.png")
        if popup_text:
            raw_ocr_text_parts.append(popup_text)

        viewer_text = read_viewer_text(popup_screen, f"data/view/{worker_id}_{job_id}_viewer_crop.png")
        android.back()
    else:
        viewer_text = read_viewer_text(frame_paths[-1], f"data/view/{worker_id}_{job_id}_viewer_crop.png")

    raw_ocr_text = "\n".join(raw_ocr_text_parts).strip()
    full_ui_text = "\n".join([pre_ui_text, raw_ui_text]).strip()
    all_text = "\n".join([full_ui_text, raw_ocr_text]).strip()
    parsed = parse_all(all_text, viewer_text=viewer_text)
    detection_result = build_staged_detection_result(
        detection=detection,
        parsed=parsed,
        pre_ui_text=pre_ui_text,
        popup_ui_text=raw_ui_text,
        raw_ocr_text=raw_ocr_text,
        popup_opened=popup_opened,
    )

    if not detection_result["positive"]:
        log_detection_debug(worker_id, username, detection, detection_result, raw_ocr_text, "rejected")
        return {
            "status": "LIVE_NO_CHEST",
            "icon_score": detection["score"],
            "icon_template": detection["template"],
            "detection_evidence_score": detection_result["score"],
            "detection_evidence_reasons": ",".join(detection_result["reasons"]),
            "detection_reject_reasons": ",".join(detection_result["reject_reasons"]),
            "detection_independent_signals": ",".join(detection_result["independent_signal_groups"]),
            "detection_stage_scores": str(detection_result["stage_scores"]),
            "detection_signals": str(detection_result["signals"]),
            "screenshot_path": str(debug_path),
            "raw_ui_text": full_ui_text,
            "raw_ocr_text": raw_ocr_text,
            "scan_time_seconds": round(time.time() - started, 2),
            "enabled_languages": get_current_languages(),
        }

    status = classify_chest_by_countdown(parsed.get("countdown_seconds"))

    score, stats = quality_score(
        total_reward=parsed.get("total_reward"),
        slots=parsed.get("slots"),
        participants=parsed.get("participants"),
        viewers=parsed.get("viewers"),
        countdown_seconds=parsed.get("countdown_seconds"),
    )

    screenshot_for_alert = str(popup_path or debug_path or frame_paths[-1])

    log_detection_debug(worker_id, username, detection, detection_result, raw_ocr_text, "accepted")

    return {
        "status": status,
        "icon_score": detection["score"],
        "icon_template": detection["template"],
        "detection_evidence_score": detection_result["score"],
        "detection_evidence_reasons": ",".join(detection_result["reasons"]),
        "detection_reject_reasons": ",".join(detection_result["reject_reasons"]),
        "detection_independent_signals": ",".join(detection_result["independent_signal_groups"]),
        "detection_stage_scores": str(detection_result["stage_scores"]),
        "detection_signals": str(detection_result["signals"]),
        "screenshot_path": screenshot_for_alert,
        "raw_ui_text": full_ui_text,
        "raw_ocr_text": raw_ocr_text,
        "total_reward": parsed.get("total_reward"),
        "slots": parsed.get("slots"),
        "participants": parsed.get("participants"),
        "viewers": parsed.get("viewers"),
        "countdown_seconds": parsed.get("countdown_seconds"),
        "tasks": parsed.get("tasks"),
        "task_text": parsed.get("task_text"),
        "comment_text": parsed.get("comment_text"),
        "task_level": parsed.get("task_level"),
        "avg_per_winner": stats.get("avg_per_winner"),
        "true_rate": stats.get("true_rate"),
        "viewer_rate": stats.get("viewer_rate"),
        "join_ratio": stats.get("join_ratio"),
        "quality_score": score,
        "scan_time_seconds": round(time.time() - started, 2),
        "enabled_languages": get_current_languages(),
    }


def scan_job_with_lock_keepalive(worker_id, job, templates):
    """Run scan_job while a background heartbeat keeps the job lock alive.

    The server releases a job back to PENDING when locked_until (90s) passes,
    so a scan slower than that (ADB lag, OCR, popup) would let another device
    grab the same username. Heartbeats with current_job_id extend the lock.
    """
    stop = threading.Event()
    interval = max(5.0, float(getattr(config, "SCAN_HEARTBEAT_SECONDS", 30)))

    def keep_lock_alive():
        while not stop.wait(interval):
            heartbeat(worker_id, status="RUNNING", current_job_id=job["job_id"])

    beat = threading.Thread(target=keep_lock_alive, daemon=True)
    beat.start()
    try:
        return scan_job(worker_id, job, templates)
    finally:
        stop.set()
        beat.join(timeout=5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker-id", required=True)
    args = parser.parse_args()

    worker_id = args.worker_id

    sync_language_settings(worker_id, force=True)
    sync_scan_settings(worker_id, force=True)
    maybe_cleanup(force=True)
    load_last_screen()

    templates = load_templates("templates")
    if not templates:
        print("Chưa có ảnh mẫu trong templates/. Hãy thêm template .png trước.")
        return

    print(f"Worker {worker_id} started. templates={len(templates)} languages={','.join(get_current_languages())} scan_rois={get_current_scan_rois_raw()} viewer_roi={get_current_viewer_roi_raw()} popup_timer_roi={get_current_popup_timer_roi_raw()}")
    heartbeat(worker_id, status="IDLE")

    while True:
        sync_language_settings(worker_id)
        sync_scan_settings(worker_id)
        maybe_cleanup()

        job = get_next_job(worker_id)
        if not job:
            heartbeat(worker_id, status="IDLE")
            time.sleep(2)
            continue

        heartbeat(worker_id, status="RUNNING", current_job_id=job["job_id"])

        try:
            result = scan_job_with_lock_keepalive(worker_id, job, templates)
        except Exception as e:
            result = {"status": "ERROR", "error": str(e), "enabled_languages": get_current_languages()}

        payload = {"job_id": job["job_id"], "worker_id": worker_id, "username": job["username"], **result}
        # Telegram alerts are sent only by the server (/job/result) after the
        # scheduler dedupes against chest_states, so the worker never sends.
        submit_result(payload)
        heartbeat(worker_id, status="IDLE")
        time.sleep(config.SCAN_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
