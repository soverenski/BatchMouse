"""Подготовка выгрузки для массовой загрузки Pinterest (Bulk create Pins).

Оригиналы никогда не изменяются: программа создаёт облегчённые копии
(без EXIF/GPS) в отдельной папке выгрузки и CSV-файл(ы) рядом с ними.
"""
import csv
import random
from collections import Counter
import re
from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageOps

from .i18n import t

try:  # HEIC поддерживается, только если установлен pillow-heif
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:
    pass

CSV_COLUMNS = [
    "Title", "Media URL", "Pinterest board", "Thumbnail",
    "Description", "Link", "Publish date", "Keywords",
]
TITLE_LIMIT = 100
DESCRIPTION_LIMIT = 500
MAX_ROWS_PER_CSV = 200      # лимит Pinterest: до 200 пинов в одной массовой загрузке

def detect_timezone():
    """Часовой пояс компьютера (IANA-название), иначе UTC."""
    try:
        import tzlocal
        return str(tzlocal.get_localzone_name()) or "UTC"
    except Exception:
        return "UTC"


# Настройки, не зависящие от языка текстов
EXPORT_DEFAULTS = {
    "board": "",
    "link": "",
    "start_date": "",
    "times": "09:00, 14:00, 19:00",
    "tz": "",
    "max_pins": "60",
    "max_side": "2000",
    "shuffle": "1",
    "content_lang": "en",
}

# Шаблоны текстов для каждого языка (хранятся отдельно: title_tpl_ru, title_tpl_en и т.д.)
LANG_DATA = {
    "en": {
        "months": ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"],
        "months_date": ["January", "February", "March", "April", "May", "June",
                        "July", "August", "September", "October", "November", "December"],
        "seasons": {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
                    6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn", 10: "Autumn", 11: "Autumn"},
        "defaults": {
            "title_tpl": "{memory} {date}",
            "desc_tpl": "{season_year}. A moment from my personal photo archive.",
            "keywords": "nostalgia, memories, photo archive, vintage, retro",
            "memory_words": "Memory, Nostalgia, From the Archive, That Day, Throwback, Old Days",
        },
    },
    "ru": {
        "months": ["январь", "февраль", "март", "апрель", "май", "июнь",
                   "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
        "months_date": ["января", "февраля", "марта", "апреля", "мая", "июня",
                        "июля", "августа", "сентября", "октября", "ноября", "декабря"],
        "seasons": {12: "зима", 1: "зима", 2: "зима", 3: "весна", 4: "весна", 5: "весна",
                    6: "лето", 7: "лето", 8: "лето", 9: "осень", 10: "осень", 11: "осень"},
        "defaults": {
            "title_tpl": "{memory} {date}",
            "desc_tpl": "{season_year}. Кадр из личного фотоархива.",
            "keywords": "ностальгия, воспоминания, фотоархив, ретро",
            "memory_words": "Воспоминание, Ностальгия, Из архива, Тот самый день, Кадр из прошлого, Давние дни",
        },
    },
}

LANG_DATA["es"] = {
    "months": ["enero", "febrero", "marzo", "abril", "mayo", "junio",
               "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "months_date": ["enero", "febrero", "marzo", "abril", "mayo", "junio",
                    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "date_fmt": "{day} de {month} de {year}",
    "month_year_fmt": "{month} de {year}",
    "seasons": {12: "Invierno", 1: "Invierno", 2: "Invierno", 3: "Primavera", 4: "Primavera", 5: "Primavera",
                6: "Verano", 7: "Verano", 8: "Verano", 9: "Otoño", 10: "Otoño", 11: "Otoño"},
    "defaults": {
        "title_tpl": "{memory} {date}",
        "desc_tpl": "{season_year}. Un momento de mi archivo fotográfico personal.",
        "keywords": "nostalgia, recuerdos, archivo fotográfico, vintage, retro",
        "memory_words": "Recuerdo, Nostalgia, Del archivo, Aquel día, Una foto de ayer, Tiempos pasados",
    },
}
LANG_DATA["pt"] = {
    "months": ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
               "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"],
    "months_date": ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
                    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"],
    "date_fmt": "{day} de {month} de {year}",
    "month_year_fmt": "{month} de {year}",
    # Brasil: as estações do hemisfério sul
    "seasons": {12: "Verão", 1: "Verão", 2: "Verão", 3: "Outono", 4: "Outono", 5: "Outono",
                6: "Inverno", 7: "Inverno", 8: "Inverno", 9: "Primavera", 10: "Primavera", 11: "Primavera"},
    "defaults": {
        "title_tpl": "{memory} {date}",
        "desc_tpl": "{season_year}. Um momento do meu acervo pessoal de fotos.",
        "keywords": "nostalgia, memórias, acervo de fotos, vintage, retrô",
        "memory_words": "Lembrança, Nostalgia, Do acervo, Aquele dia, Um registro do passado, Velhos tempos",
    },
}
LANG_DATA["de"] = {
    "months": ["Januar", "Februar", "März", "April", "Mai", "Juni",
               "Juli", "August", "September", "Oktober", "November", "Dezember"],
    "months_date": ["Januar", "Februar", "März", "April", "Mai", "Juni",
                    "Juli", "August", "September", "Oktober", "November", "Dezember"],
    "date_fmt": "{day}. {month} {year}",
    "seasons": {12: "Winter", 1: "Winter", 2: "Winter", 3: "Frühling", 4: "Frühling", 5: "Frühling",
                6: "Sommer", 7: "Sommer", 8: "Sommer", 9: "Herbst", 10: "Herbst", 11: "Herbst"},
    "defaults": {
        "title_tpl": "{memory} {date}",
        "desc_tpl": "{season_year}. Ein Moment aus meinem privaten Fotoarchiv.",
        "keywords": "Nostalgie, Erinnerungen, Fotoarchiv, Vintage, Retro",
        "memory_words": "Erinnerung, Nostalgie, Aus dem Archiv, Damals, Rückblick, Alte Zeiten",
    },
}
LANG_DATA["fr"] = {
    "months": ["janvier", "février", "mars", "avril", "mai", "juin",
               "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
    "months_date": ["janvier", "février", "mars", "avril", "mai", "juin",
                    "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
    "date_fmt": "{day} {month} {year}",
    "seasons": {12: "Hiver", 1: "Hiver", 2: "Hiver", 3: "Printemps", 4: "Printemps", 5: "Printemps",
                6: "Été", 7: "Été", 8: "Été", 9: "Automne", 10: "Automne", 11: "Automne"},
    "defaults": {
        "title_tpl": "{memory} {date}",
        "desc_tpl": "{season_year}. Un instant de mes archives photo personnelles.",
        "keywords": "nostalgie, souvenirs, archives photo, vintage, rétro",
        "memory_words": "Souvenir, Nostalgie, Des archives, Ce jour-là, Un cliché d'autrefois, Le bon vieux temps",
    },
}

TEXT_KEYS = ("title_tpl", "desc_tpl", "keywords", "memory_words")


def text_defaults(lang):
    return dict(LANG_DATA.get(lang, LANG_DATA["en"])["defaults"])


def load_text_settings(db, lang):
    """Шаблоны для выбранного языка (с запасом по умолчанию)."""
    defaults = text_defaults(lang)
    stored = db.get_settings({f"{key}_{lang}": defaults[key] for key in TEXT_KEYS})
    return {key: stored[f"{key}_{lang}"] for key in TEXT_KEYS}


def migrate_settings(db):
    """Один раз переносит прежние (без языка) шаблоны в английские и сбрасывает пустые значения."""
    if db.get_setting("lang_migrated", "") == "1":
        return
    old = db.get_settings({key: None for key in TEXT_KEYS})
    moved = {f"{key}_en": value for key, value in old.items() if value}
    if moved:
        db.set_settings(moved)
    db.set_setting("lang_migrated", "1")


class ExportError(Exception):
    pass


_HOURLY = (r"каждый\s+час|hourly|every\s+hour|cada\s+hora|a\s+cada\s+hora|stündlich|stuendlich|"
           r"toutes\s+les\s+heures|chaque\s+heure")
_EVERY = r"каждые?|every|cada|a\s+cada|alle|toutes\s+les"
_UNIT = r"мин\w*|min\w*|час\w*|ч|h\w*|hor\w*|heur\w*|stund\w*"
_INTERVAL_RE = re.compile(
    rf"^(?:({_HOURLY})|(?:{_EVERY})\s+(\d+)\s*({_UNIT}))"
    r"(?:\s+(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2}))?$"
)


def _interval_times(match):
    if match.group(1):
        step = 60
    else:
        amount = int(match.group(2))
        step = amount if match.group(3).startswith(("мин", "min")) else amount * 60
    if step < 10:
        raise ExportError(t("err.times_min_interval"))
    if match.group(4):
        start = int(match.group(4)) * 60 + int(match.group(5))
        stop = int(match.group(6)) * 60 + int(match.group(7))
    else:
        start, stop = 0, 23 * 60 + 59
    if not (0 <= start < 24 * 60 and 0 <= stop < 24 * 60) or stop < start:
        raise ExportError(t("err.times_range"))
    return [time(m // 60, m % 60) for m in range(start, stop + 1, step)]


def parse_times(text):
    """Список «09:00, 14:00» либо «каждый час», «каждые 30 мин», «каждый час 08:00-22:00»."""
    interval = _INTERVAL_RE.match(text.strip().lower())
    if interval:
        return _interval_times(interval)
    result = []
    for part in re.split(r"[,;\s]+", text.strip()):
        if not part:
            continue
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", part)
        if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
            raise ExportError(t("err.time_invalid", part=part))
        result.append(time(int(match.group(1)), int(match.group(2))))
    if not result:
        raise ExportError(t("err.times_empty"))
    return sorted(set(result))


def parse_date(text):
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ExportError(t("err.date_format"))


def load_timezone(name):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name.strip())
    except Exception:
        raise ExportError(t("err.tz_load", name=name))


def make_schedule(count, start_day, times, tz):
    """Возвращает список datetime в UTC: count слотов, начиная с start_day."""
    slots = []
    day = start_day
    while len(slots) < count:
        for t in times:
            if len(slots) >= count:
                break
            local = datetime.combine(day, t, tzinfo=tz)
            slots.append(local.astimezone(timezone.utc))
        day += timedelta(days=1)
    return slots


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render_template(template, context):
    if not template:
        return ""
    try:
        return template.format_map(_SafeDict(context)).strip()
    except (ValueError, IndexError, KeyError, AttributeError):
        return template.strip()


def read_taken(path):
    """Дата съёмки: (datetime, из_EXIF). Если EXIF нет, берётся дата изменения файла (False)."""
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            raw = None
            try:
                raw = exif.get_ifd(0x8769).get(36867)      # DateTimeOriginal
            except Exception:
                pass
            raw = raw or exif.get(36867) or exif.get(306)  # либо DateTime
        if raw:
            if isinstance(raw, bytes):
                raw = raw.decode("ascii", "ignore")
            return datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S"), True
    except Exception:
        pass
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime), False
    except OSError:
        return None, False


def parse_words(text, lang="en"):
    words = [w.strip() for w in (text or "").split(",") if w.strip()]
    return words or [w.strip() for w in text_defaults(lang)["memory_words"].split(",")]


def build_context(item, n, taken, words, lang="en"):
    data = LANG_DATA.get(lang, LANG_DATA["en"])
    context = {
        "folder": _clean_folder_name(item["path"]),
        "name": Path(item["filename"]).stem,
        "n": n,
        "memory": words[item["id"] % len(words)],     # слово подбирается по номеру фото: всегда одно и то же
        "date": "", "year": "", "month_year": "", "season_year": "", "time": "",
    }
    if taken:
        context.update(
            date=data.get("date_fmt", "{day} {month} {year}").format(
                day=taken.day, month=data["months_date"][taken.month - 1], year=taken.year),
            year=str(taken.year),
            month_year=data.get("month_year_fmt", "{month} {year}").format(
                month=data["months"][taken.month - 1], year=taken.year),
            season_year=f"{data['seasons'][taken.month]} {taken.year}",
            time=taken.strftime("%H:%M"),
        )
    return context


def item_texts(item, n, taken, title_tpl, desc_tpl, words, lang="en"):
    context = build_context(item, n, taken, words, lang)
    title = (item["title"] or render_template(title_tpl, context))
    title = re.sub(r"\s+", " ", title)[:TITLE_LIMIT].strip(" ,.-·")
    if not title:
        title = context["name"][:TITLE_LIMIT]
    description = (item["description"] or render_template(desc_tpl, context))[:DESCRIPTION_LIMIT].strip()
    return title, description, context["time"]


def preview_titles(db, cfg, count=6):
    """Примеры названий и описаний на ближайших фото (для проверки шаблонов)."""
    lang = cfg.get("content_lang", "en")
    words = parse_words(cfg.get("memory_words", ""), lang)
    rows = db.media_page("fresh", count, 0)
    result = []
    for n, row in enumerate(rows, start=1):
        taken, from_exif = read_taken(row["path"])
        title, description, _ = item_texts(row, n, taken, cfg["title_tpl"], cfg["desc_tpl"], words, lang)
        result.append({"file": row["filename"], "title": title, "description": description, "exif": from_exif})
    return result


def _clean_folder_name(path):
    name = Path(path).parent.name
    return re.sub(r"[_]+", " ", name).strip()


def prepare_image(source_path, dest_path, max_side):
    """Копия для Pinterest: JPEG, повёрнутый по EXIF, без метаданных (в т.ч. GPS)."""
    with Image.open(source_path) as source:
        icc = source.info.get("icc_profile")
        image = ImageOps.exif_transpose(source)
        if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        else:
            image = image.convert("RGB")
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)  # без увеличения
        save_kwargs = {"quality": 90, "optimize": True, "progressive": True}
        if icc:
            save_kwargs["icc_profile"] = icc
        image.save(dest_path, "JPEG", **save_kwargs)
        return image.size


def make_titles_unique(titles):
    """Pinterest отклоняет строки с одинаковыми названиями в одном файле: нумеруем повторы."""
    counts = Counter(t.casefold() for t in titles)
    taken = {t.casefold() for t in titles if counts[t.casefold()] == 1}
    seen = Counter()
    result = []
    for title in titles:
        key = title.casefold()
        if counts[key] == 1:
            result.append(title)
            continue
        while True:
            seen[key] += 1
            suffix = f" {seen[key]}"
            candidate = title[:TITLE_LIMIT - len(suffix)].rstrip() + suffix
            if candidate.casefold() not in taken:
                taken.add(candidate.casefold())
                result.append(candidate)
                break
    return result


def validate_settings(cfg):
    """Проверяет настройки до начала работы и возвращает разобранные значения."""
    base_url = cfg["base_url"].strip()
    if not re.match(r"^https?://", base_url):
        raise ExportError(t("err.base_url_missing"))
    if re.match(r"^https?://(www\.)?github\.com/", base_url, re.I):
        raise ExportError(t("err.base_url_github"))
    if not cfg["board"].strip():
        raise ExportError(t("err.board_missing"))
    link = cfg["link"].strip()
    if link and not re.match(r"^https?://", link):
        raise ExportError(t("err.link_invalid"))
    try:
        max_pins = int(cfg["max_pins"])
        max_side = int(cfg["max_side"])
    except ValueError:
        raise ExportError(t("err.numbers_invalid"))
    if not 1 <= max_pins <= 1000:
        raise ExportError(t("err.max_pins_range"))
    if not 600 <= max_side <= 6000:
        raise ExportError(t("err.max_side_range"))
    times = parse_times(cfg["times"])
    start_day = parse_date(cfg["start_date"])
    tz = load_timezone(cfg["tz"])
    first = datetime.combine(start_day, times[0], tzinfo=tz)
    if first <= datetime.now(timezone.utc) + timedelta(minutes=30):
        raise ExportError(t("err.first_slot_past"))
    lang = cfg.get("content_lang", "en")
    return {
        "base_url": base_url if base_url.endswith("/") else base_url + "/",
        "board": cfg["board"].strip(),
        "link": link,
        "title_tpl": cfg["title_tpl"],
        "desc_tpl": cfg["desc_tpl"],
        "keywords": cfg["keywords"].strip(),
        "words": parse_words(cfg.get("memory_words", ""), lang),
        "lang": lang,
        "times": times,
        "start_day": start_day,
        "tz": tz,
        "max_pins": max_pins,
        "max_side": max_side,
        "shuffle": str(cfg.get("shuffle", "1")) == "1",
    }


def create_export(db, out_root, cfg, progress=None):
    """Создаёт выгрузку и отмечает фото в базе. Возвращает словарь с итогами."""
    opts = validate_settings(cfg)
    items = list(db.ready_items())
    if not items:
        raise ExportError(t("err.no_ready"))
    if opts["shuffle"]:
        random.shuffle(items)
    items = items[:opts["max_pins"]]

    batch = datetime.now().strftime("batch_%Y%m%d_%H%M%S")
    batch_dir = Path(out_root) / batch
    images_dir = batch_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    prepared, errors, no_exif = [], [], 0
    for index, item in enumerate(items, start=1):
        if progress:
            progress(index, len(items), item["filename"])
        file_name = f"{item['id']}_{item['sha256'][:8]}.jpg"
        try:
            prepare_image(item["path"], images_dir / file_name, opts["max_side"])
        except Exception as exc:
            errors.append(f"{item['path']}: {exc}")
            (images_dir / file_name).unlink(missing_ok=True)
            continue
        taken, from_exif = read_taken(item["path"])
        if not from_exif:
            no_exif += 1
        title, description, taken_time = item_texts(
            item, len(prepared) + 1, taken, opts["title_tpl"], opts["desc_tpl"], opts["words"], opts["lang"])
        prepared.append({
            "id": item["id"],
            "file": file_name,
            "title": title,
            "description": description,
            "time": taken_time if from_exif else "",
        })

    if not prepared:
        raise ExportError(t("err.none_prepared", details="\n".join(errors[:5])))

    # Одинаковые названия (фото одного дня): сначала различаем по времени съёмки, остальное нумеруем.
    groups = {}
    for entry in prepared:
        groups.setdefault(entry["title"].casefold(), []).append(entry)
    for group in groups.values():
        times = [e["time"] for e in group]
        if len(group) > 1 and all(times) and len(set(times)) == len(times):
            for entry in group:
                suffix = f" {entry['time']}"
                entry["title"] = entry["title"][:TITLE_LIMIT - len(suffix)].rstrip() + suffix
    for entry, title in zip(prepared, make_titles_unique([e["title"] for e in prepared])):
        entry["title"] = title

    slots = make_schedule(len(prepared), opts["start_day"], opts["times"], opts["tz"])
    rows = []
    for entry, slot in zip(prepared, slots):
        rows.append({
            "Title": entry["title"],
            "Media URL": opts["base_url"] + entry["file"],
            "Pinterest board": opts["board"],
            "Thumbnail": "",
            "Description": entry["description"],
            "Link": opts["link"],
            "Publish date": slot.strftime("%Y-%m-%dT%H:%M:%S"),
            "Keywords": opts["keywords"],
        })

    csv_files = []
    for part, start in enumerate(range(0, len(rows), MAX_ROWS_PER_CSV), start=1):
        csv_path = batch_dir / f"pinterest_bulk_{part:02d}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(rows[start:start + MAX_ROWS_PER_CSV])
        csv_files.append(csv_path)

    db.mark_exported(
        [(e["id"], s.strftime("%Y-%m-%dT%H:%M:%SZ")) for e, s in zip(prepared, slots)],
        batch,
    )
    return {
        "batch": batch,
        "folder": batch_dir,
        "images": len(prepared),
        "csv_files": csv_files,
        "errors": errors,
        "no_exif": no_exif,
        "first": slots[0].astimezone(opts["tz"]),
        "last": slots[-1].astimezone(opts["tz"]),
    }
