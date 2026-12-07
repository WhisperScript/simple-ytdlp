"""The texts of the program in other languages than English (so far: German).

The code is written in English. tr("Some text") gives the text in the chosen language; texts with changing parts
are templates: tr("Added {n} links", n=3). Whole windows are translated after they are built (gui.theme.localize
walks through their labels and buttons), so most of the code does not have to care.
"""
from __future__ import annotations

import locale
import os
import re

LANGUAGES = {"en": "English", "de": "Deutsch"}
_lang = "en"
_table: dict = {}
_patterns: list = []
_seen: set | None = set() if os.environ.get("SIMPLE_YTDLP_COLLECT_TEXTS") else None    # for finding untranslated texts


def system_language() -> str:
    """The language of the computer, if the program speaks it - English otherwise."""
    for name in (os.environ.get("LC_ALL"), os.environ.get("LC_MESSAGES"), os.environ.get("LANG")):
        if name and name[:2].lower() in LANGUAGES:
            return name[:2].lower()
        if name and name not in ("C", "POSIX", "C.UTF-8"):
            return "en"
    try:
        if os.name == "nt":
            import ctypes
            code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            name = locale.windows_locale.get(code, "")
        elif os.uname().sysname == "Darwin":
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 timeout=3).stdout
            name = next((part.strip(' ",()\n') for part in out.split(",") if part.strip(' ",()\n')), "")
        else:
            name = locale.getlocale()[0] or ""
    except Exception:
        name = ""
    return name[:2].lower() if name[:2].lower() in LANGUAGES else "en"


def set_language(code: str) -> str:
    """Choose the language: 'en', 'de', or anything else for the computer's. Returns what was chosen."""
    global _lang, _table
    _lang = code if code in LANGUAGES else system_language()
    _table, _patterns[:] = {}, []
    if _lang == "de":
        from .lang_de import PATTERNS, TEXTS
        _table = TEXTS
        _patterns[:] = [(re.compile(p, re.S), t) for p, t in PATTERNS]
    return _lang


def language() -> str:
    return _lang


def collecting() -> bool:
    return _seen is not None


def tr(text: str, **parts) -> str:
    """The text in the chosen language. Texts with changing parts are either templates - tr("{n} links", n=3) -
    or, where they were put together elsewhere, recognised by the patterns of the language."""
    if _seen is not None and isinstance(text, str) and text:
        _seen.add(text)
    if not _table:
        return text.format(**parts) if parts else text
    out = _table.get(text)
    if out is None:
        if parts:
            return text.format(**parts)
        for pattern, template in _patterns:
            m = pattern.fullmatch(text)
            if m:
                return m.expand(template)
        return text
    if parts:
        try:
            return out.format(**parts)
        except (KeyError, IndexError, ValueError):
            return text.format(**parts)
    return out


def seen_texts() -> list[str]:
    return sorted(_seen or ())
