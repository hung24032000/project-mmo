"""Calibrate the daily-rank board screenshot signature (SCAFFOLD support).

The Daily ranking board is a Lynx overlay uiautomator cannot read, so a reopen
is verified with a screenshot ROI instead (see LiveCrawler.board_open_verified).
This tool prints that ROI's stats so you can pick expected_rgb / color_tolerance
/ min_match_ratio / (optional) max_variance for the device's
`ranking.board_signature` block in data/live_crawler_device_settings.json.

DB is never touched. The device screen is only READ (screencap); nothing is
tapped or swiped.

How to use (device idle; no scanner worker / crawler controlling it):

  1. Open the Daily ranking board on the phone, then run:
       python -m new_id_collector.calibrate_board_signature --device SERIAL --label board
  2. Back out to a plain LIVE room, then run:
       python -m new_id_collector.calibrate_board_signature --device SERIAL --label room
  3. Pick expected_rgb ~= the BOARD mean_rgb, and a color_tolerance that yields a
     HIGH match_ratio on the board and a LOW one on the room. Set enabled=true.
     If the two colors overlap, also set use_variance=true and choose a
     max_variance between the board (low) and room (high) variance.

Override flags let you experiment without editing the settings file first.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from worker import android
from new_id_collector.live_crawler import LiveCrawler, load_device_settings


def _parse_ints(text, count, name):
    parts = [p.strip() for p in str(text).split(",") if p.strip() != ""]
    if len(parts) != count:
        raise ValueError(f"--{name} needs {count} comma-separated numbers, got {text!r}")
    return [int(float(p)) for p in parts]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Calibrate daily-rank board screenshot signature")
    parser.add_argument("--device", default=os.getenv("ANDROID_DEVICE_ID", ""))
    parser.add_argument("--label", default="cal", help="screenshot filename tag, e.g. board / room")
    parser.add_argument("--roi", default="", help="override ROI as x,y,w,h percents (e.g. 6,40,88,8)")
    parser.add_argument("--expected", default="", help="override expected_rgb as r,g,b")
    parser.add_argument("--tolerance", type=int, default=None, help="override color_tolerance")
    parser.add_argument("--step", type=int, default=None, help="override sample_step")
    args = parser.parse_args(argv)

    device = args.device.strip()
    config.ANDROID_DEVICE_ID = device
    android._SCREEN_SIZE = None  # force re-read for this device

    settings = load_device_settings(device)
    sig = dict(settings["ranking"]["board_signature"])
    if args.roi:
        rx, ry, rw, rh = _parse_ints(args.roi, 4, "roi")
        sig.update(roi_x_percent=rx, roi_y_percent=ry, roi_w_percent=rw, roi_h_percent=rh)
    if args.expected:
        sig["expected_rgb"] = _parse_ints(args.expected, 3, "expected")
    if args.tolerance is not None:
        sig["color_tolerance"] = args.tolerance
    if args.step is not None:
        sig["sample_step"] = args.step

    try:
        from PIL import Image
    except Exception as exc:  # pragma: no cover - environment dependent
        print(f"[calibrate] Pillow (PIL) is required: {exc}")
        return 2

    path = Path("data") / f"live_crawler_{device or 'default'}_boardcal_{args.label}.png"
    if not android.screenshot(path):
        print(f"[calibrate] screenshot failed for device={device or 'default'} "
              f"(check `adb devices` shows it as 'device')")
        return 1
    try:
        img = Image.open(path).convert("RGB")
    except Exception as exc:
        print(f"[calibrate] cannot open screenshot {path}: {exc}")
        return 1

    w, h = img.size
    x0 = w * float(sig["roi_x_percent"]) / 100.0
    y0 = h * float(sig["roi_y_percent"]) / 100.0
    x1 = x0 + w * float(sig["roi_w_percent"]) / 100.0
    y1 = y0 + h * float(sig["roi_h_percent"]) / 100.0
    stats = LiveCrawler.region_signature_stats(
        img, (x0, y0, x1, y1),
        sig["expected_rgb"], float(sig["color_tolerance"]), int(sig["sample_step"]),
    )

    print(f"[calibrate] device={device or 'default'} label={args.label} screenshot={path}")
    print(f"[calibrate] image={w}x{h} roi_px={[int(x0), int(y0), int(x1), int(y1)]} "
          f"roi_percent={[sig['roi_x_percent'], sig['roi_y_percent'], sig['roi_w_percent'], sig['roi_h_percent']]}")
    print(f"[calibrate] samples={stats['samples']} mean_rgb={stats['mean_rgb']} "
          f"variance={stats['variance']}")
    print(f"[calibrate] match_ratio (vs expected_rgb={sig['expected_rgb']} tol={sig['color_tolerance']}) "
          f"= {stats['match_ratio']:.3f}")
    suggestion = {
        "enabled": True,
        "roi_x_percent": sig["roi_x_percent"],
        "roi_y_percent": sig["roi_y_percent"],
        "roi_w_percent": sig["roi_w_percent"],
        "roi_h_percent": sig["roi_h_percent"],
        "expected_rgb": [int(round(c)) for c in stats["mean_rgb"]],
        "color_tolerance": int(sig["color_tolerance"]),
        "min_match_ratio": 0.7,
        "use_variance": False,
        "max_variance": 900.0,
        "sample_step": int(sig["sample_step"]),
    }
    print("[calibrate] starter board_signature (put under devices.<SERIAL>.ranking, tune thresholds):")
    print(json.dumps({"ranking": {"board_signature": suggestion}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
