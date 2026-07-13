import json
import os
from pathlib import Path

SETTINGS_PATH = Path(os.getenv("DEVICE_LANGUAGE_SETTINGS_PATH", "data/device_languages.json"))

AVAILABLE_LANGUAGES = {
    "vi": "Tiếng Việt",
    "en": "English",
    "th": "ภาษาไทย",
}


def _env_default_languages():
    raw = os.getenv("ENABLED_LANGUAGES", "vi")
    langs = [x.strip() for x in raw.split(",") if x.strip()]
    langs = [x for x in langs if x in AVAILABLE_LANGUAGES]
    return (langs or ["vi"])[:1]


def default_settings():
    return {
        "default_enabled_languages": _env_default_languages(),
        "workers": {}
    }


def normalize_languages(languages):
    if isinstance(languages, str):
        languages = [x.strip() for x in languages.split(",") if x.strip()]

    clean = []
    for lang in languages or []:
        lang = str(lang).strip()
        if lang in AVAILABLE_LANGUAGES and lang not in clean:
            clean.append(lang)

    return (clean or ["vi"])[:1]


def load_settings():
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not SETTINGS_PATH.exists():
        data = default_settings()
        save_settings(data)
        return data

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = default_settings()

    if "default_enabled_languages" not in data:
        data["default_enabled_languages"] = _env_default_languages()
    if "workers" not in data:
        data["workers"] = {}

    data["default_enabled_languages"] = normalize_languages(data["default_enabled_languages"])
    for worker_id, langs in list(data["workers"].items()):
        data["workers"][worker_id] = normalize_languages(langs)

    save_settings(data)
    return data


def save_settings(data):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_languages_for_worker(worker_id=None):
    data = load_settings()

    if worker_id:
        worker_id = str(worker_id).strip()
        if worker_id and worker_id in data.get("workers", {}):
            return normalize_languages(data["workers"][worker_id])

    return normalize_languages(data.get("default_enabled_languages"))


def set_default_languages(languages):
    data = load_settings()
    data["default_enabled_languages"] = normalize_languages(languages)
    save_settings(data)
    return data


def set_worker_languages(worker_id, languages):
    worker_id = str(worker_id or "").strip()
    if not worker_id:
        return load_settings()

    data = load_settings()
    data.setdefault("workers", {})
    data["workers"][worker_id] = normalize_languages(languages)
    save_settings(data)
    return data


def remove_worker_override(worker_id):
    worker_id = str(worker_id or "").strip()
    data = load_settings()
    data.setdefault("workers", {})
    if worker_id in data["workers"]:
        del data["workers"][worker_id]
    save_settings(data)
    return data
