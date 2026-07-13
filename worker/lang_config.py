import json
import os
from pathlib import Path
from functools import lru_cache

DEFAULT_LANGUAGE_DIR = "data/languages"
_RUNTIME_ENABLED_LANGUAGES = None
SUPPORTED_LANGUAGES = {"vi", "en", "th"}


def set_runtime_languages(languages):
    global _RUNTIME_ENABLED_LANGUAGES

    if isinstance(languages, str):
        languages = [x.strip() for x in languages.split(",") if x.strip()]

    clean = []
    for lang in languages or []:
        lang = str(lang).strip()
        if lang in SUPPORTED_LANGUAGES and lang not in clean:
            clean.append(lang)

    _RUNTIME_ENABLED_LANGUAGES = (clean or ["vi"])[:1]
    load_language_config.cache_clear()


def get_current_languages():
    return _enabled_languages()


def _enabled_languages():
    if _RUNTIME_ENABLED_LANGUAGES:
        return list(_RUNTIME_ENABLED_LANGUAGES)

    raw = os.getenv("ENABLED_LANGUAGES", "vi")
    langs = [x.strip() for x in raw.split(",") if x.strip() in SUPPORTED_LANGUAGES]
    return (langs or ["vi"])[:1]


@lru_cache(maxsize=1)
def load_language_config():
    lang_dir = Path(os.getenv("LANGUAGE_DIR", DEFAULT_LANGUAGE_DIR))
    enabled = _enabled_languages()
    configs = {}

    for lang in enabled:
        path = lang_dir / f"{lang}.json"
        if not path.exists():
            print(f"[lang_config] missing language file: {path}")
            continue

        try:
            configs[lang] = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[lang_config] cannot load {path}: {e}")

    return configs


def reload_language_config():
    load_language_config.cache_clear()
    return load_language_config()


def get_terms(section_name):
    cfg = load_language_config()
    terms = []

    for lang_data in cfg.values():
        values = lang_data.get(section_name, [])
        if isinstance(values, list):
            terms.extend(values)
        elif isinstance(values, str):
            terms.append(values)

    clean = []
    seen = set()
    for t in terms:
        t = str(t).strip().lower()
        if t and t not in seen:
            clean.append(t)
            seen.add(t)

    clean.sort(key=len, reverse=True)
    return clean


def contains_any(text, section_name):
    text = (text or "").lower()
    return any(term in text for term in get_terms(section_name))


def regex_alt(section_name):
    import re
    terms = get_terms(section_name)
    if not terms:
        return r"$^"
    return "|".join(re.escape(t) for t in terms)
