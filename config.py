import os
from dotenv import load_dotenv

load_dotenv()

SERVER_URL = os.getenv("SERVER_URL", "http://127.0.0.1:5050")

ANDROID_DEVICE_ID = os.getenv("ANDROID_DEVICE_ID", "")

ENABLE_POPUP_TAP = os.getenv("ENABLE_POPUP_TAP", "false").lower() == "true"

DETECTION_DEBUG = os.getenv("DETECTION_DEBUG", "false").lower() == "true"
ICON_THRESHOLD = float(os.getenv("ICON_THRESHOLD", "0.82"))
COLOR_CONFIRM_ENABLED = os.getenv("COLOR_CONFIRM_ENABLED", "true").lower() == "true"
COLOR_CONFIRM_MIN_RATIO = float(os.getenv("COLOR_CONFIRM_MIN_RATIO", "0.08"))
FRAME_CONFIRM_REQUIRED = int(os.getenv("FRAME_CONFIRM_REQUIRED", "3"))
FRAME_CONFIRM_TOTAL = int(os.getenv("FRAME_CONFIRM_TOTAL", "5"))
DETECTION_STABLE_MAX_DISTANCE = float(os.getenv("DETECTION_STABLE_MAX_DISTANCE", "90"))
DETECTION_HIGH_CONFIDENCE_SCORE = float(os.getenv("DETECTION_HIGH_CONFIDENCE_SCORE", "0.90"))
DETECTION_MIN_EVIDENCE_SCORE = int(os.getenv("DETECTION_MIN_EVIDENCE_SCORE", "4"))
DETECTION_MIN_INDEPENDENT_SIGNALS = int(os.getenv("DETECTION_MIN_INDEPENDENT_SIGNALS", "2"))
DETECTION_STAGE1_MIN_SCORE = int(os.getenv("DETECTION_STAGE1_MIN_SCORE", "0"))
DETECTION_STAGE2_MIN_SCORE = int(os.getenv("DETECTION_STAGE2_MIN_SCORE", "2"))
DETECTION_STAGE3_MIN_SCORE = int(os.getenv("DETECTION_STAGE3_MIN_SCORE", "1"))
DETECTION_REJECT_WITHOUT_COUNTDOWN = os.getenv("DETECTION_REJECT_WITHOUT_COUNTDOWN", "true").lower() == "true"
DETECTION_REJECT_UNSTABLE_POSITION = os.getenv("DETECTION_REJECT_UNSTABLE_POSITION", "true").lower() == "true"
DETECTION_ALLOWED_ROIS_RAW = os.getenv("DETECTION_ALLOWED_ROIS", "")
DETECTION_NEGATIVE_KEYWORDS_RAW = os.getenv(
    "DETECTION_NEGATIVE_KEYWORDS",
    "gift panel,gift shop,send gift,send gifts,expired,closed,ended,finished,not available,try again"
)
DETECT_TEMPLATE_SCALES_RAW = os.getenv("DETECT_TEMPLATE_SCALES", "0.85,0.9,1.0,1.1,1.2")
REALTIME_SCAN_SECONDS = float(os.getenv("REALTIME_SCAN_SECONDS", "6"))
REALTIME_FRAME_INTERVAL_SECONDS = float(os.getenv("REALTIME_FRAME_INTERVAL_SECONDS", "0.5"))

# While a scan runs, the worker keeps the server-side job lock alive with a
# heartbeat every N seconds (the lock itself expires after 90s).
SCAN_HEARTBEAT_SECONDS = float(os.getenv("SCAN_HEARTBEAT_SECONDS", "30"))

# Verify via logcat that TikTok actually switched screens after opening a live
# link. Disable per device if its logcat format defeats the check.
NAV_LOGCAT_CHECK_ENABLED = os.getenv("NAV_LOGCAT_CHECK_ENABLED", "true").lower() == "true"

LIVE_LOAD_SECONDS = float(os.getenv("LIVE_LOAD_SECONDS", "8"))
LIVE_ENDED_CONFIRM_SECONDS = float(os.getenv("LIVE_ENDED_CONFIRM_SECONDS", "2"))
LIVE_ENDED_POLL_SECONDS = float(os.getenv("LIVE_ENDED_POLL_SECONDS", "2"))
POPUP_LOAD_SECONDS = float(os.getenv("POPUP_LOAD_SECONDS", "1.2"))
SCAN_INTERVAL_SECONDS = float(os.getenv("SCAN_INTERVAL_SECONDS", "1"))

ALERT_COUNTDOWN_MAX_SECONDS = int(os.getenv("ALERT_COUNTDOWN_MAX_SECONDS", "120"))

TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
OCR_LANG = os.getenv("OCR_LANG", "vie+eng")

# Workers write screenshots/OCR crops/UI XML dumps on every scan; prune them by
# age so long-running scans do not fill the disk. 0 disables cleanup.
DATA_ARTIFACT_RETENTION_HOURS = float(os.getenv("DATA_ARTIFACT_RETENTION_HOURS", "24"))
DATA_CLEANUP_INTERVAL_MINUTES = float(os.getenv("DATA_CLEANUP_INTERVAL_MINUTES", "60"))

LANGUAGE_DIR = os.getenv("LANGUAGE_DIR", "data/languages")
ENABLED_LANGUAGES = os.getenv("ENABLED_LANGUAGES", "vi,en,th")

SCAN_ROIS_RAW = os.getenv("SCAN_ROIS", "left_chest_top_big,0%,5.4%,20.5%,14.7%")
POPUP_TIMER_ROI_RAW = os.getenv("POPUP_TIMER_ROI", "popup_timer,48%,39%,24%,6%")
POPUP_ROI_RAW = os.getenv("POPUP_ROI", "5%,22%,90%,58%")
VIEWER_ROI_RAW = os.getenv("VIEWER_ROI", "79%,3%,15%,5.5%")


def parse_roi_value(v):
    s = str(v).strip()
    if s.endswith("%"):
        return s

    try:
        f = float(s)
        if f.is_integer():
            return int(f)
        return f
    except Exception:
        return s


def is_roi_value_valid(v):
    s = str(v).strip()
    try:
        if s.endswith("%"):
            float(s[:-1])
        else:
            float(s)
        return True
    except Exception:
        return False


def parse_rois(raw):
    if isinstance(raw, list):
        rois = []
        for item in raw:
            roi = parse_roi_entry(item)
            if roi:
                rois.append(roi)
        return rois

    rois = []
    for chunk in str(raw or "").split(";"):
        parts = [p.strip() for p in chunk.strip().split(",")]
        if len(parts) != 5:
            continue

        name, x, y, w, h = parts
        roi = parse_roi_entry({"name": name, "x": x, "y": y, "w": w, "h": h})
        if roi:
            rois.append(roi)
    return rois


def parse_roi_entry(value):
    if isinstance(value, dict):
        name = str(value.get("name") or "roi").strip() or "roi"
        raw_values = [value.get("x", 0), value.get("y", 0), value.get("w", 0), value.get("h", 0)]
        if not all(is_roi_value_valid(v) for v in raw_values):
            return None
        try:
            return {
                "name": name,
                "x": parse_roi_value(value.get("x", 0)),
                "y": parse_roi_value(value.get("y", 0)),
                "w": parse_roi_value(value.get("w", 0)),
                "h": parse_roi_value(value.get("h", 0)),
            }
        except Exception:
            return None

    parts = [p.strip() for p in str(value or "").split(",")]
    if len(parts) in (4, 5):
        raw_values = parts[-4:]
        if not all(is_roi_value_valid(v) for v in raw_values):
            return None
        return parse_roi(str(value or ""))
    return None


def format_rois(rois):
    values = []
    for roi in parse_rois(rois):
        values.append(",".join([
            str(roi.get("name", "roi")),
            str(roi.get("x", 0)),
            str(roi.get("y", 0)),
            str(roi.get("w", 0)),
            str(roi.get("h", 0)),
        ]))
    return ";".join(values)


def parse_roi(raw):
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) == 5:
        name, x, y, w, h = parts
    elif len(parts) == 4:
        name = "roi"
        x, y, w, h = parts
    else:
        return {"name": "roi", "x": 0, "y": 0, "w": 1, "h": 1}

    return {
        "name": name,
        "x": parse_roi_value(x),
        "y": parse_roi_value(y),
        "w": parse_roi_value(w),
        "h": parse_roi_value(h),
    }


def parse_float_list(raw):
    values = []
    for item in str(raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            value = float(item)
        except Exception:
            continue
        if value > 0 and value not in values:
            values.append(value)
    return values or [1.0]


def parse_string_list(raw):
    values = []
    for item in str(raw or "").split(","):
        item = item.strip()
        if item and item not in values:
            values.append(item)
    return values


SCAN_ROIS = parse_rois(SCAN_ROIS_RAW)
POPUP_TIMER_ROI = parse_roi(POPUP_TIMER_ROI_RAW)
POPUP_ROI = parse_roi(POPUP_ROI_RAW)
VIEWER_ROI = parse_roi(VIEWER_ROI_RAW)
DETECT_TEMPLATE_SCALES = parse_float_list(DETECT_TEMPLATE_SCALES_RAW)
DETECTION_ALLOWED_ROIS = parse_string_list(DETECTION_ALLOWED_ROIS_RAW)
DETECTION_NEGATIVE_KEYWORDS = parse_string_list(DETECTION_NEGATIVE_KEYWORDS_RAW)
