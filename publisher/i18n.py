"""Тексты интерфейса на двух языках. t("ключ", имя=значение) возвращает строку на текущем языке."""
import os
import sys

from .strings_de import DE
from .strings_en import EN
from .strings_es import ES
from .strings_fr import FR
from .strings_pt import PT
from .strings_ru import RU

# Чистые названия языков (на самом языке). Для языков интерфейса, переведённых без проверки носителем, в списке
# добавляется пометка (beta).
LANGUAGE_NAMES = {"ru": "Русский", "en": "English", "es": "Español", "pt": "Português (Brasil)",
                  "de": "Deutsch", "fr": "Français"}
BETA_LANGUAGES = {"es", "pt", "de", "fr"}
LANGUAGES = {code: name + (" (beta)" if code in BETA_LANGUAGES else "") for code, name in LANGUAGE_NAMES.items()}
STRINGS = {"ru": RU, "en": EN, "es": ES, "pt": PT, "de": DE, "fr": FR}
_current = "ru"


def language_from_tag(tag, default="en"):
    """Код поддерживаемого языка по тегу локали системы («pt-BR», «de_AT.UTF-8», «Spanish_Spain»...)."""
    text = (tag or "").strip().lower().replace("_", "-")
    names = {"russian": "ru", "english": "en", "spanish": "es", "portuguese": "pt", "german": "de", "french": "fr"}
    head = text.split("-")[0].split(".")[0].split("@")[0]
    head = names.get(head, head)
    return head if head in STRINGS else default


def language_from_apple_languages(text, default="en"):
    """Первый язык из вывода `defaults read -g AppleLanguages` на macOS."""
    import re
    match = re.search(r'"?([A-Za-z]{2,3})(?:-[A-Za-z0-9]+)*"?\s*[,)]', text or "")
    return language_from_tag(match.group(1), default) if match else default


def set_language(code):
    global _current
    _current = code if code in STRINGS else "ru"


def get_language():
    return _current


def _plain_symbols():
    """В Linux цветные эмодзи через Tk/Xft на части систем роняют программу (ошибка X BadLength), поэтому по
    умолчанию там они заменяются простыми символами. BATCHMOUSE_EMOJI=1 возвращает эмодзи."""
    return sys.platform.startswith("linux") and os.environ.get("BATCHMOUSE_EMOJI") != "1"


_SYMBOL_MAP = {"\U0001F512": "\u25A0"}          # замок -> закрашенный квадрат; остальные эмодзи убираются


def glyphs(text):
    """Текст для показа: в Linux цветные эмодзи заменяются/убираются, на других системах без изменений."""
    if not text or not _plain_symbols():
        return text
    out = []
    for ch in text:
        if ch in _SYMBOL_MAP:
            out.append(_SYMBOL_MAP[ch])
        elif ord(ch) > 0xFFFF or ch == "\ufe0f":
            continue
        else:
            out.append(ch)
    return "".join(out)


def t(key, **values):
    # нет перевода: для русского интерфейса — русский, для всех остальных — английский
    text = STRINGS[_current].get(key) or STRINGS["en"].get(key) or STRINGS["ru"].get(key) or key
    if values:
        try:
            return glyphs(text.format(**values))
        except (KeyError, IndexError, ValueError):
            return glyphs(text)
    return glyphs(text)
