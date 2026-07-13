import config
from worker.lang_config import contains_any


def _as_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def _as_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _add_signal(signals, key, value=True):
    signals[key] = value


def _has_chest_text(text):
    if not text:
        return False
    return (
        contains_any(text, "reward_keywords")
        or contains_any(text, "reward_units")
        or contains_any(text, "slot_keywords")
    )


def _contains_keyword(text, keywords):
    text_norm = str(text or "").lower()
    for keyword in keywords or []:
        keyword = str(keyword or "").strip().lower()
        if keyword and keyword in text_norm:
            return keyword
    return ""


def _count_independent_signals(signals):
    groups = set()

    if signals.get("template_match_score", 0) >= config.ICON_THRESHOLD:
        groups.add("template")
    if signals.get("chest_color_ratio", 0) >= getattr(config, "COLOR_CONFIRM_MIN_RATIO", 0.08):
        groups.add("color")
    if signals.get("stable_frame_count", 0) >= max(1, int(config.FRAME_CONFIRM_REQUIRED)):
        groups.add("stable_position")
    if signals.get("countdown_seconds") is not None:
        groups.add("countdown")
    if signals.get("ocr_keyword"):
        groups.add("ocr_text")
    if signals.get("xml_keyword"):
        groups.add("xml_text")
    if signals.get("reward_value") is not None or signals.get("slot_count") is not None:
        groups.add("reward_structure")
    if signals.get("popup_state") == "opened_with_text":
        groups.add("popup")

    return len(groups), sorted(groups)


def negative_signals(detection, parsed, xml_text, ocr_text, popup_opened):
    reasons = []
    signals = {}
    combined_text = "\n".join([xml_text or "", ocr_text or ""])

    negative_keyword = _contains_keyword(combined_text, getattr(config, "DETECTION_NEGATIVE_KEYWORDS", []))
    if negative_keyword:
        reasons.append("negative_keyword")
        signals["negative_keyword"] = negative_keyword

    if getattr(config, "DETECTION_REJECT_WITHOUT_COUNTDOWN", True) and parsed.get("countdown_seconds") is None:
        reasons.append("no_countdown")
        signals["no_countdown"] = True

    required_frames = max(1, int(config.FRAME_CONFIRM_REQUIRED))
    confirm_frames = _as_int(detection.get("confirm_frames"), 1)
    if getattr(config, "DETECTION_REJECT_UNSTABLE_POSITION", True) and confirm_frames < required_frames:
        reasons.append("unstable_frame_position")
        signals["unstable_frame_position"] = confirm_frames

    allowed_rois = getattr(config, "DETECTION_ALLOWED_ROIS", [])
    roi_name = str(detection.get("roi") or "")
    if allowed_rois and roi_name not in allowed_rois:
        reasons.append("wrong_roi_area")
        signals["wrong_roi_area"] = roi_name

    if popup_opened and combined_text.strip() and not _has_chest_text(combined_text) and parsed.get("countdown_seconds") is None:
        reasons.append("unrelated_popup")
        signals["unrelated_popup"] = True

    if parsed.get("countdown_seconds") is not None and _as_int(parsed.get("countdown_seconds")) <= 0:
        reasons.append("expired_or_closed_chest")
        signals["expired_or_closed_chest"] = parsed.get("countdown_seconds")

    return reasons, signals


def stage1_cheap_signal(pre_ui_text):
    score = 0
    reasons = []
    signals = {}

    if pre_ui_text:
        score += 1
        reasons.append("visible_live_room_state")
        _add_signal(signals, "visible_live_room_state", True)

    if _has_chest_text(pre_ui_text):
        score += 1
        reasons.append("xml_keyword")
        _add_signal(signals, "xml_keyword", True)

    return {"stage": "cheap", "score": score, "reasons": reasons, "signals": signals}


def stage2_medium_validation(detection):
    score = 0
    reasons = []
    signals = {}

    icon_score = _as_float(detection.get("score"))
    color_ratio = _as_float(detection.get("color_ratio"))
    confirm_frames = _as_int(detection.get("confirm_frames"), 1)
    required_frames = max(1, int(config.FRAME_CONFIRM_REQUIRED))
    high_score = _as_float(getattr(config, "DETECTION_HIGH_CONFIDENCE_SCORE", 0.90), 0.90)
    min_color = _as_float(getattr(config, "COLOR_CONFIRM_MIN_RATIO", 0.08), 0.08)

    if icon_score >= high_score:
        score += 2
        reasons.append("template_match_score")
    elif icon_score >= config.ICON_THRESHOLD:
        score += 1
        reasons.append("template_match_score")
    _add_signal(signals, "template_match_score", round(icon_score, 4))

    roi_name = detection.get("roi")
    if roi_name:
        score += 1
        reasons.append("roi_name")
        _add_signal(signals, "roi_name", roi_name)

    if color_ratio >= min_color:
        score += 1
        reasons.append("chest_color_ratio")
    _add_signal(signals, "chest_color_ratio", round(color_ratio, 4))

    if confirm_frames >= required_frames:
        score += 1
        reasons.append("stable_frame_position")
    _add_signal(signals, "stable_frame_count", confirm_frames)

    if detection.get("x") is not None and detection.get("roi_x") is not None:
        score += 1
        reasons.append("icon_position_check")
        _add_signal(signals, "icon_position_check", True)

    return {"stage": "medium", "score": score, "reasons": reasons, "signals": signals}


def stage3_expensive_confirmation(parsed, xml_text, ocr_text, popup_opened):
    score = 0
    reasons = []
    signals = {}
    combined_text = "\n".join([xml_text or "", ocr_text or ""])

    countdown_seconds = parsed.get("countdown_seconds")
    if countdown_seconds is not None:
        score += 2
        reasons.append("countdown_seconds")
        _add_signal(signals, "countdown_seconds", countdown_seconds)

    if _has_chest_text(ocr_text):
        score += 1
        reasons.append("ocr_keyword")
        _add_signal(signals, "ocr_keyword", True)

    if _has_chest_text(xml_text):
        score += 1
        reasons.append("xml_keyword")
        _add_signal(signals, "xml_keyword", True)

    if parsed.get("total_reward") is not None:
        score += 1
        reasons.append("reward_value")
        _add_signal(signals, "reward_value", parsed.get("total_reward"))

    if parsed.get("slots") is not None:
        score += 1
        reasons.append("slot_count")
        _add_signal(signals, "slot_count", parsed.get("slots"))

    if parsed.get("participants") is not None:
        score += 1
        reasons.append("participant_count")
        _add_signal(signals, "participant_count", parsed.get("participants"))

    if popup_opened and combined_text.strip():
        score += 1
        reasons.append("popup_state")
        _add_signal(signals, "popup_state", "opened_with_text")
    elif popup_opened:
        _add_signal(signals, "popup_state", "opened_no_text")
    else:
        _add_signal(signals, "popup_state", "not_opened")

    return {"stage": "expensive", "score": score, "reasons": reasons, "signals": signals}


def build_staged_detection_result(detection, parsed, pre_ui_text, popup_ui_text, raw_ocr_text, popup_opened):
    full_xml_text = "\n".join([pre_ui_text or "", popup_ui_text or ""]).strip()
    stages = [
        stage1_cheap_signal(pre_ui_text),
        stage2_medium_validation(detection),
        stage3_expensive_confirmation(parsed, full_xml_text, raw_ocr_text, popup_opened),
    ]

    total_score = sum(stage["score"] for stage in stages)
    stage_scores = {stage["stage"]: stage["score"] for stage in stages}
    reasons = []
    signals = {}

    for stage in stages:
        reasons.extend(stage["reasons"])
        signals.update(stage["signals"])

    negative_reasons, negative = negative_signals(
        detection=detection,
        parsed=parsed,
        xml_text=full_xml_text,
        ocr_text=raw_ocr_text,
        popup_opened=popup_opened,
    )
    signals.update(negative)
    independent_count, independent_groups = _count_independent_signals(signals)

    required_total = int(getattr(config, "DETECTION_MIN_EVIDENCE_SCORE", 4))
    required_independent = int(getattr(config, "DETECTION_MIN_INDEPENDENT_SIGNALS", 2))
    required_stage1 = int(getattr(config, "DETECTION_STAGE1_MIN_SCORE", 0))
    required_stage2 = int(getattr(config, "DETECTION_STAGE2_MIN_SCORE", 2))
    required_stage3 = int(getattr(config, "DETECTION_STAGE3_MIN_SCORE", 1))

    positive = (
        total_score >= required_total
        and independent_count >= required_independent
        and not negative_reasons
        and stage_scores["cheap"] >= required_stage1
        and stage_scores["medium"] >= required_stage2
        and stage_scores["expensive"] >= required_stage3
    )

    reject_reasons = []
    if total_score < required_total:
        reject_reasons.append("below_min_confidence_score")
    if independent_count < required_independent:
        reject_reasons.append("not_enough_independent_signals")
    reject_reasons.extend(negative_reasons)
    if stage_scores["cheap"] < required_stage1:
        reject_reasons.append("stage1_cheap_signal_too_weak")
    if stage_scores["medium"] < required_stage2:
        reject_reasons.append("stage2_template_roi_too_weak")
    if stage_scores["expensive"] < required_stage3:
        reject_reasons.append("stage3_confirmation_too_weak")

    return {
        "positive": positive,
        "score": total_score,
        "required": required_total,
        "independent_signal_count": independent_count,
        "independent_signal_required": required_independent,
        "independent_signal_groups": independent_groups,
        "stage_scores": stage_scores,
        "stage_required": {
            "cheap": required_stage1,
            "medium": required_stage2,
            "expensive": required_stage3,
        },
        "reasons": reasons,
        "reject_reasons": reject_reasons,
        "signals": signals,
    }
