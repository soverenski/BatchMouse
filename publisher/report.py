"""Разбор отчёта об ошибках, который Pinterest отдаёт после массовой загрузки CSV."""
import csv
import re
from collections import Counter

from .i18n import t

ID_RE = re.compile(r"/(\d+)_([0-9a-f]{8})\.jpg", re.I)


def parse_report(db, path):
    """Возвращает {'ok': [id], 'bad': [(id, текст ошибки)], 'unknown': n, 'reasons': Counter}."""
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        error_key = next((f for f in fields if "error" in f.lower() or "ошиб" in f.lower()), None)
        url_key = next((f for f in fields if f.strip().lower() == "media url"), None)
        if not url_key:
            raise ValueError(t("report.no_column"))
        parsed = []
        for row in reader:
            match = ID_RE.search(row.get(url_key) or "")
            error = (row.get(error_key) or "").strip() if error_key else ""
            parsed.append((int(match.group(1)) if match else None, match.group(2).lower() if match else None, error))

    known = db.sha_prefixes({i for i, _, _ in parsed if i is not None})
    result = {"ok": [], "bad": [], "unknown": 0, "reasons": Counter()}
    for item_id, prefix, error in parsed:
        if item_id is None or item_id not in known or not known[item_id].startswith(prefix):
            result["unknown"] += 1
        elif error:
            result["bad"].append((item_id, error))
            result["reasons"][error] += 1
        else:
            result["ok"].append(item_id)
    return result


def apply_report(db, result, restore_failed):
    db.set_pinterest_ok(result["ok"], True)
    if restore_failed and result["bad"]:
        db.reset_items([i for i, _ in result["bad"]])
