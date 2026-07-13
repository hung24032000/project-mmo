import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET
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


def dump_ui(local_path="data/window.xml"):
    local_path = Path(local_path)
    local_path.parent.mkdir(parents=True, exist_ok=True)

    adb_cmd(["shell", "uiautomator", "dump", "/sdcard/window.xml"], timeout=15)
    result = adb_cmd(["pull", "/sdcard/window.xml", str(local_path)], timeout=15)

    if result.returncode != 0:
        return None

    return local_path


def read_ui_text(local_path="data/window.xml"):
    path = dump_ui(local_path)
    if not path or not path.exists():
        return ""

    texts = []
    try:
        root = ET.parse(path).getroot()
        for node in root.iter("node"):
            text = (node.attrib.get("text") or "").strip()
            desc = (node.attrib.get("content-desc") or "").strip()
            if text:
                texts.append(text)
            if desc:
                texts.append(desc)
    except Exception as e:
        return f"[UI_PARSE_ERROR] {e}"

    return "\n".join(texts)
