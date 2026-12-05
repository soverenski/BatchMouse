"""Проверка: все тексты, которые просит код, есть во всех языках, а подстановки и переносы строк совпадают."""
import ast
import glob
import re
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from publisher.strings_en import EN
from publisher.strings_ru import RU
from publisher.i18n import STRINGS, LANGUAGES, LANGUAGE_NAMES, BETA_LANGUAGES
from publisher import batches, hosting

NAMESPACES = ("badge", "check", "clean", "col", "common", "err", "exp", "filter", "gallery", "host", "main", "next",
              "ob", "report", "rules", "set", "stage", "status", "unit", "viewer", "warn")
PATTERN = re.compile(r"^(" + "|".join(NAMESPACES) + r")\.[a-z0-9_.]+$")


def literal_keys():
    found = set()
    files = glob.glob(str(ROOT / "ui" / "*.py")) + glob.glob(str(ROOT / "publisher" / "**" / "*.py"), recursive=True)
    for name in files:
        if Path(name).name.startswith("strings_"):
            continue
        for node in ast.walk(ast.parse(Path(name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and PATTERN.match(node.value) and not node.value.endswith((".", "_")):
                found.add(node.value)
    return found


def dynamic_keys():
    keys = set()
    for key in hosting.PROVIDERS:
        keys.add(f"host.{key}.name")
        keys.add(f"host.{key}.help")
        keys.add(f"host.{key}.test_ok")
        for field in hosting.PROVIDERS[key].fields:
            keys.add(f"host.{key}.{field.key}")
    for stage in batches.STAGES:
        keys.add(f"stage.{stage}")
    for action in ("upload", "manual_check", "check", "confirm_pinterest", "clean", "done", "none"):
        keys.update({f"next.{action}", f"next.{action}_hint"})
    for n in range(1, 7):
        keys.update({f"ob.{n}.icon", f"ob.{n}.title", f"ob.{n}.text"})
    for n in range(1, 9):
        keys.add(f"rules.{n}")
    for theme in ("system", "light", "dark"):
        keys.add(f"set.theme_{theme}")
    return keys


def main():
    problems = []
    needed = literal_keys() | dynamic_keys()
    fmt = string.Formatter()
    for lang, table in STRINGS.items():
        for key in sorted(needed):
            if key not in table:
                problems.append(f"нет ключа {key} в {lang}")
        if set(table) != set(EN):
            problems.append(f"{lang}: наборы ключей различаются: {sorted(set(table) ^ set(EN))[:10]}")
        same = 0
        for key, value in table.items():
            if key not in EN:
                continue
            if not value.strip():
                problems.append(f"{lang}: пустой текст {key}")
            a = {x[1] for x in fmt.parse(value) if x[1]}
            b = {x[1] for x in fmt.parse(EN[key]) if x[1]}
            if a != b:
                problems.append(f"{lang}: разные подстановки в {key}: {a} / {b}")
            if value.count("\n") != EN[key].count("\n"):
                problems.append(f"{lang}: другое число переносов строки в {key}")
            if "BatchMouse" in EN[key] and "BatchMouse" not in value:
                problems.append(f"{lang}: нет названия программы в {key}")
            if re.search(r"PinCrate|Pacepost", value):
                problems.append(f"{lang}: старое название в {key}")
            same += value == EN[key]
        if lang != "en" and same > len(EN) * 0.30:
            problems.append(f"{lang}: слишком много текстов совпадает с английским ({same}); перевод не закончен?")
    for code in STRINGS:
        if code not in LANGUAGE_NAMES or code not in LANGUAGES:
            problems.append(f"язык {code} не внесён в список названий")
    if not BETA_LANGUAGES <= set(STRINGS):
        problems.append("в списке beta есть неизвестный язык")
    unused = sorted(set(RU) - needed)
    print("языков:", len(STRINGS), "| проверено ключей:", len(needed), "| лишних (не найдены в коде):", len(unused))
    if unused:
        print("  лишние:", unused[:40])
    for p in problems:
        print("ПРОБЛЕМА:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
