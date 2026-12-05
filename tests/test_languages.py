"""Языки: определение языка системы, данные для названий и описаний, фразы расписания на каждом языке."""
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from publisher import i18n
from publisher.exporter import LANG_DATA, TEXT_KEYS, build_context, parse_times, text_defaults

# --- определение языка ---
for tag, expected in [("ru-RU", "ru"), ("pt-BR", "pt"), ("pt_PT.UTF-8", "pt"), ("de_AT", "de"), ("fr-CA", "fr"),
                      ("es-419", "es"), ("en-US", "en"), ("Spanish_Spain", "es"), ("German_Germany", "de"),
                      ("ja-JP", "en"), ("zh-Hans-CN", "en"), ("", "en"), (None, "en")]:
    assert i18n.language_from_tag(tag) == expected, (tag, i18n.language_from_tag(tag))

mac = '(\n    "pt-BR",\n    "en-US"\n)\n'
assert i18n.language_from_apple_languages(mac) == "pt"
assert i18n.language_from_apple_languages('(\n    "zh-Hans-CN",\n    "en-US"\n)') == "en"
assert i18n.language_from_apple_languages('(\n    "fr"\n)') == "fr"
assert i18n.language_from_apple_languages("") == "en"

# --- переключение и запасной язык ---
for code in i18n.STRINGS:
    i18n.set_language(code)
    assert i18n.get_language() == code
    assert i18n.t("common.cancel") == i18n.STRINGS[code]["common.cancel"]
i18n.set_language("xx")
assert i18n.get_language() == "ru"
i18n.STRINGS["de"].pop("common.close")                                       # нет перевода: берём английский
i18n.set_language("de")
assert i18n.t("common.close") == "Close"
i18n.STRINGS["de"]["common.close"] = "Schließen"
i18n.set_language("ru")

# --- данные для текстов пинов ---
photo = datetime(2020, 3, 5, 14, 30)
item = {"path": "/a/Reise 2020/x.jpg", "filename": "x.jpg", "id": 3}
expected_dates = {"en": "5 March 2020", "ru": "5 марта 2020", "es": "5 de marzo de 2020",
                  "pt": "5 de março de 2020", "de": "5. März 2020", "fr": "5 mars 2020"}
for code in i18n.STRINGS:
    assert code in LANG_DATA, f"нет данных для текстов пинов: {code}"
    data = LANG_DATA[code]
    assert len(data["months"]) == len(data["months_date"]) == 12
    assert sorted(data["seasons"]) == list(range(1, 13))
    defaults = text_defaults(code)
    assert all(defaults.get(key, "").strip() for key in TEXT_KEYS), code
    assert len([w for w in defaults["memory_words"].split(",") if w.strip()]) >= 5
    context = build_context(item, 1, photo, [w.strip() for w in defaults["memory_words"].split(",")], code)
    assert context["date"] == expected_dates[code], (code, context["date"])
    assert str(photo.year) in context["month_year"] and str(photo.year) in context["season_year"]
    assert "{" not in context["date"] + context["month_year"]
assert "Verão" in LANG_DATA["pt"]["seasons"][1] and "Inverno" == LANG_DATA["pt"]["seasons"][7]   # южное полушарие (Бразилия)

# --- фразы расписания: пример из подсказки на каждом языке должен работать ---
def times_for(phrase):
    return [t.strftime("%H:%M") for t in parse_times(phrase)]

for code, table in i18n.STRINGS.items():
    hint = table["exp.times_hint"]
    quoted = re.findall(r"[“«„]\s*([^”»“]+?)\s*[”»“]", hint)
    examples = [q for q in quoted if ":" in q]
    assert examples, f"в подсказке {code} нет примера фразы"
    result = times_for(examples[0])
    assert result[0] == "08:00" and result[-1] == "22:00" and len(result) == 15, (code, examples[0], result)
    assert len(examples) == 2, (code, examples)
    half_hour = times_for(examples[1])
    assert half_hour[0] == "09:00" and half_hour[-1] == "18:00" and len(half_hour) == 19, (code, half_hour)

phrases = {
    "cada hora 08:00-22:00": 15, "cada 30 minutos 10:00-12:00": 5, "cada 2 horas 08:00-12:00": 3,
    "a cada hora 08:00-22:00": 15, "a cada 2 horas 08:00-12:00": 3, "a cada 30 minutos 10:00-11:00": 3,
    "stündlich 08:00-22:00": 15, "alle 30 Minuten 10:00-12:00": 5, "alle 2 Stunden 08:00-12:00": 3,
    "toutes les heures 08:00-22:00": 15, "toutes les 30 minutes 10:00-12:00": 5, "toutes les 2 heures 08:00-12:00": 3,
    "chaque heure 08:00-22:00": 15, "every hour 08:00-22:00": 15, "каждые 2 часа 08:00-12:00": 3,
}
for phrase, count in phrases.items():
    assert len(parse_times(phrase)) == count, (phrase, len(parse_times(phrase)))
assert times_for("09:00, 14:00, 19:00") == ["09:00", "14:00", "19:00"]       # обычный список по-прежнему работает
print("LANGUAGES OK")
