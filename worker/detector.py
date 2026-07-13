from pathlib import Path
import cv2
import config
from worker.roi import scale_roi
from worker.scan_config import get_current_scan_rois


def load_templates(template_dir="templates"):
    templates = []
    for path in Path(template_dir).glob("*.png"):
        color_img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if color_img is None:
            continue
        img = cv2.cvtColor(color_img, cv2.COLOR_BGR2GRAY)

        for scale in config.DETECT_TEMPLATE_SCALES:
            if scale == 1.0:
                scaled = img
                scaled_color = color_img
            else:
                new_w = max(8, int(round(img.shape[1] * scale)))
                new_h = max(8, int(round(img.shape[0] * scale)))
                scaled = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
                scaled_color = cv2.resize(color_img, (new_w, new_h), interpolation=cv2.INTER_AREA)

            templates.append({
                "name": path.stem,
                "path": str(path),
                "scale": scale,
                "image": scaled,
                "color_image": scaled_color,
                "w": scaled.shape[1],
                "h": scaled.shape[0],
            })
    return templates


def crop_roi(img, roi):
    height, width = img.shape[:2]
    safe_roi = scale_roi(roi, width, height)
    x, y, w, h = safe_roi["x"], safe_roi["y"], safe_roi["w"], safe_roi["h"]
    return img[y:y+h, x:x+w], safe_roi


def chest_color_ratio(img_bgr):
    if img_bgr is None or img_bgr.size == 0:
        return 0.0

    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    purple = cv2.inRange(hsv, (120, 35, 60), (170, 255, 255))
    yellow = cv2.inRange(hsv, (15, 55, 90), (45, 255, 255))
    pink = cv2.inRange(hsv, (140, 30, 120), (179, 180, 255))

    mask = cv2.bitwise_or(cv2.bitwise_or(purple, yellow), pink)
    return float(cv2.countNonZero(mask)) / float(img_bgr.shape[0] * img_bgr.shape[1])


def match_templates_in_roi(screen_gray, screen_color, templates, roi):
    roi_img, safe_roi = crop_roi(screen_gray, roi)
    roi_color, _ = crop_roi(screen_color, roi)
    best = None

    for tpl in templates:
        if roi_img.shape[0] < tpl["h"] or roi_img.shape[1] < tpl["w"]:
            continue

        res = cv2.matchTemplate(roi_img, tpl["image"], cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        x, y = max_loc
        color_crop = roi_color[y:y + tpl["h"], x:x + tpl["w"]]
        color_ratio = chest_color_ratio(color_crop)

        if config.COLOR_CONFIRM_ENABLED and color_ratio < config.COLOR_CONFIRM_MIN_RATIO:
            max_val = max_val * 0.65

        if best is None or max_val > best["score"]:
            best = {
                "template": tpl["name"],
                "score": float(max_val),
                "color_ratio": float(color_ratio),
                "x": safe_roi["x"] + x,
                "y": safe_roi["y"] + y,
                "w": tpl["w"],
                "h": tpl["h"],
                "scale": tpl.get("scale", 1.0),
                "roi": safe_roi["name"],
                "roi_x": safe_roi["x"],
                "roi_y": safe_roi["y"],
                "roi_w": safe_roi["w"],
                "roi_h": safe_roi["h"],
            }

    return best


def detect_icon(screen_path, templates):
    img = cv2.imread(str(screen_path))
    if img is None:
        return None

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    best = None

    for roi in get_current_scan_rois():
        candidate = match_templates_in_roi(gray, img, templates, roi)
        if candidate and (best is None or candidate["score"] > best["score"]):
            best = candidate

    if best and best["score"] >= config.ICON_THRESHOLD:
        best["center_x"] = best["x"] + best["w"] / 2
        best["center_y"] = best["y"] + best["h"] / 2
        return best

    return None


def confirm_icon(screen_paths, templates):
    detections = []
    for path in screen_paths:
        det = detect_icon(path, templates)
        if det:
            det["screen_path"] = str(path)
            detections.append(det)

    if len(detections) >= config.FRAME_CONFIRM_REQUIRED:
        return max(detections, key=lambda d: d["score"])

    return None


def draw_detection(screen_path, detection, output_path):
    img = cv2.imread(str(screen_path))
    if img is None or not detection:
        return None

    x, y, w, h = int(detection["x"]), int(detection["y"]), int(detection["w"]), int(detection["h"])
    cv2.rectangle(img, (x, y), (x + w, y + h), (0, 0, 255), 4)

    rx = int(detection.get("roi_x", 0))
    ry = int(detection.get("roi_y", 0))
    rw = int(detection.get("roi_w", 0))
    rh = int(detection.get("roi_h", 0))
    if rw > 0 and rh > 0:
        cv2.rectangle(img, (rx, ry), (rx + rw, ry + rh), (255, 0, 0), 3)

    label = f'{detection["template"]} {detection["score"]:.2f} c{detection.get("color_ratio",0):.2f} s{detection.get("scale",1.0):.2f} {detection.get("roi","")}'
    cv2.putText(img, label, (x, max(40, y - 15)), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3)

    output_path = str(output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(output_path, img)
    return output_path


def draw_scan_rois(screen_path, output_path):
    img = cv2.imread(str(screen_path))
    if img is None:
        return None

    height, width = img.shape[:2]
    for roi in get_current_scan_rois():
        safe = scale_roi(roi, width, height)
        x, y, w, h = safe["x"], safe["y"], safe["w"], safe["h"]
        cv2.rectangle(img, (x, y), (x + w, y + h), (255, 0, 0), 3)
        cv2.putText(img, safe["name"], (x + 8, max(35, y + 28)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 0), 2)

    output_path = str(output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(output_path, img)
    return output_path
