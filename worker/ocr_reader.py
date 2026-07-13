from pathlib import Path
from PIL import Image
import pytesseract
import config
from worker.roi import scale_roi
from worker.scan_config import get_current_popup_timer_roi, get_current_viewer_roi


def setup_tesseract():
    if getattr(config, "TESSERACT_CMD", ""):
        pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD


def crop_by_roi(image_path, roi_tuple_or_dict, output_path):
    img = Image.open(image_path)
    width, height = img.size

    if isinstance(roi_tuple_or_dict, dict):
        roi = roi_tuple_or_dict
    else:
        x, y, w, h = roi_tuple_or_dict
        roi = {"name": "ocr_roi", "x": x, "y": y, "w": w, "h": h}

    safe = scale_roi(roi, width, height)
    x, y, w, h = safe["x"], safe["y"], safe["w"], safe["h"]

    crop = img.crop((x, y, x + w, y + h))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    crop.save(output_path)
    return output_path


def ocr_image(image_path):
    setup_tesseract()
    try:
        return pytesseract.image_to_string(Image.open(image_path), lang=config.OCR_LANG)
    except Exception as e:
        return f"[OCR_ERROR] {e}"


def read_roi_text(screen_path, roi, output_crop_path):
    crop_path = crop_by_roi(screen_path, roi, output_crop_path)
    text = ocr_image(crop_path)
    return text, str(crop_path)


def read_popup_text(screen_path, output_crop_path):
    return read_roi_text(screen_path, config.POPUP_ROI, output_crop_path)


def read_popup_timer_text(screen_path, output_crop_path):
    return read_roi_text(screen_path, get_current_popup_timer_roi(), output_crop_path)


def read_viewer_text(screen_path, output_crop_path):
    text, _ = read_roi_text(screen_path, get_current_viewer_roi(), output_crop_path)
    return text
