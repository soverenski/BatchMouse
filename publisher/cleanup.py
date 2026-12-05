"""Безвозвратное удаление точных дубликатов с диска и из базы.

Файл-дубликат удаляется только если выполнены ВСЕ условия:
  * оригинал существует и имеет тот же размер;
  * хэш SHA-256 дубликата и оригинала сейчас совпадает с хэшем в базе;
  * это не один и тот же файл.
Если что-то не сходится (например, диск отключён), файл не трогается.
"""
from pathlib import Path

from .i18n import t
from .scanner import sha256_file


def duplicate_summary(db):
    rows = db.duplicate_rows()
    return len(rows), sum(r["size_bytes"] for r in rows)


def delete_duplicates(db, progress=None):
    rows = db.duplicate_rows()
    deleted = already_missing = 0
    freed = 0
    skipped = []
    orig_ok = {}          # id оригинала -> True/False (проверен ли)
    to_remove = []

    for index, row in enumerate(rows, start=1):
        if progress:
            progress(index, len(rows), row["path"])
        dup, orig = Path(row["path"]), Path(row["orig_path"])
        entry = (row["id"], row["duplicate_of"], row["selected"], row["private"])
        try:
            if not orig.is_file():
                skipped.append((row["path"], t("clean.orig_missing")))
                continue
            if not dup.exists():
                if dup.parent.exists():
                    already_missing += 1
                    to_remove.append(entry)
                else:
                    skipped.append((row["path"], t("clean.folder_unavailable")))
                continue
            if dup.resolve() == orig.resolve():
                skipped.append((row["path"], t("clean.same_file")))
                continue
            if orig.stat().st_size != row["orig_size"] or dup.stat().st_size != row["size_bytes"]:
                skipped.append((row["path"], t("clean.size_changed")))
                continue
            if row["duplicate_of"] not in orig_ok:
                orig_ok[row["duplicate_of"]] = sha256_file(orig) == row["orig_sha"]
            if not orig_ok[row["duplicate_of"]]:
                skipped.append((row["path"], t("clean.orig_changed")))
                continue
            if sha256_file(dup) != row["sha256"]:
                skipped.append((row["path"], t("clean.dup_changed")))
                continue
            dup.unlink()
            deleted += 1
            freed += row["size_bytes"]
            to_remove.append(entry)
        except OSError as exc:
            skipped.append((row["path"], t("clean.access_error", error=exc)))

        if len(to_remove) >= 200:
            db.remove_duplicate_records(to_remove)
            to_remove = []

    if to_remove:
        db.remove_duplicate_records(to_remove)
    return {
        "deleted": deleted,
        "already_missing": already_missing,
        "freed": freed,
        "skipped": skipped,
    }
