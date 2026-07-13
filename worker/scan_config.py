"""Runtime scan ROI configuration used by worker-side detection/OCR.

The server can override ROI values per worker/device while workers are running.
This module keeps a small in-memory copy and falls back to .env defaults from
config.py when the server is unavailable.
"""

import config

_runtime_scan_rois_raw = config.SCAN_ROIS_RAW
_runtime_viewer_roi_raw = config.VIEWER_ROI_RAW
_runtime_popup_timer_roi_raw = config.POPUP_TIMER_ROI_RAW


def _normalize_scan_rois(raw):
    value = config.format_rois(config.parse_rois(raw))
    return value or config.SCAN_ROIS_RAW


def _normalize_roi(raw, fallback):
    roi = config.parse_roi_entry(raw)
    if not roi:
        roi = config.parse_roi_entry(fallback)
    if not roi:
        return fallback
    return ",".join([
        str(roi.get("name", "roi")),
        str(roi.get("x", 0)),
        str(roi.get("y", 0)),
        str(roi.get("w", 0)),
        str(roi.get("h", 0)),
    ])


def set_runtime_scan_rois(raw):
    global _runtime_scan_rois_raw
    _runtime_scan_rois_raw = _normalize_scan_rois(raw)
    return _runtime_scan_rois_raw


def set_runtime_viewer_roi(raw):
    global _runtime_viewer_roi_raw
    _runtime_viewer_roi_raw = _normalize_roi(raw, config.VIEWER_ROI_RAW)
    return _runtime_viewer_roi_raw


def set_runtime_popup_timer_roi(raw):
    global _runtime_popup_timer_roi_raw
    _runtime_popup_timer_roi_raw = _normalize_roi(raw, config.POPUP_TIMER_ROI_RAW)
    return _runtime_popup_timer_roi_raw


def get_current_scan_rois_raw():
    return _runtime_scan_rois_raw or config.SCAN_ROIS_RAW


def get_current_viewer_roi_raw():
    return _runtime_viewer_roi_raw or config.VIEWER_ROI_RAW


def get_current_popup_timer_roi_raw():
    return _runtime_popup_timer_roi_raw or config.POPUP_TIMER_ROI_RAW


def get_current_scan_rois():
    rois = config.parse_rois(get_current_scan_rois_raw())
    return rois or config.SCAN_ROIS


def get_current_viewer_roi():
    roi = config.parse_roi_entry(get_current_viewer_roi_raw())
    return roi or config.VIEWER_ROI


def get_current_popup_timer_roi():
    roi = config.parse_roi_entry(get_current_popup_timer_roi_raw())
    return roi or config.POPUP_TIMER_ROI
