def _to_number(v):
    if isinstance(v, (int, float)):
        return float(v)

    s = str(v).strip()

    if s.endswith("%"):
        return float(s[:-1]) / 100.0

    return float(s)


def scale_roi(roi, image_width, image_height):
    x = roi.get("x", 0)
    y = roi.get("y", 0)
    w = roi.get("w", 0)
    h = roi.get("h", 0)

    x_num = _to_number(x)
    y_num = _to_number(y)
    w_num = _to_number(w)
    h_num = _to_number(h)

    raw_values = [str(x), str(y), str(w), str(h)]
    has_percent_symbol = any("%" in v for v in raw_values)
    all_ratio = all(0 <= v <= 1 for v in [x_num, y_num, w_num, h_num])

    if has_percent_symbol or all_ratio:
        sx = int(round(x_num * image_width))
        sy = int(round(y_num * image_height))
        sw = int(round(w_num * image_width))
        sh = int(round(h_num * image_height))
    else:
        sx = int(round(x_num))
        sy = int(round(y_num))
        sw = int(round(w_num))
        sh = int(round(h_num))

    sx = max(0, min(sx, image_width - 1))
    sy = max(0, min(sy, image_height - 1))
    sw = max(1, min(sw, image_width - sx))
    sh = max(1, min(sh, image_height - sy))

    return {"name": roi.get("name", "roi"), "x": sx, "y": sy, "w": sw, "h": sh}


def roi_around_detection(detection, image_width, image_height, right_expand=3.2, top_pad=0.35, bottom_pad=0.45):
    x = int(detection.get("x", 0))
    y = int(detection.get("y", 0))
    w = int(detection.get("w", 1))
    h = int(detection.get("h", 1))

    rx = max(0, int(x - w * 0.15))
    ry = max(0, int(y - h * top_pad))
    rw = int(w * right_expand)
    rh = int(h * (1 + top_pad + bottom_pad))

    rw = max(1, min(rw, image_width - rx))
    rh = max(1, min(rh, image_height - ry))

    return {"name": "timer_around_chest", "x": rx, "y": ry, "w": rw, "h": rh}
