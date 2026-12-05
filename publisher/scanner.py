import hashlib
import os
from pathlib import Path

SUPPORTED = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".heic"
}

# Служебные папки и файлы, которые создают macOS и Windows на внешних дисках (в них нет ваших фото)
IGNORED_DIRS = {".trashes", ".spotlight-v100", ".fseventsd", ".temporaryitems", "__macosx",
                "$recycle.bin", "system volume information"}


def is_ignored_dir(name):
    return name.startswith(".") or name.lower() in IGNORED_DIRS


def is_ignored_file(name):
    """Скрытые файлы и «двойники» ._IMG.jpg, которые macOS кладёт рядом с каждым файлом на чужих дисках."""
    return name.startswith(".")


def sha256_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def iter_photos(folder):
    for current, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not is_ignored_dir(d))
        for name in sorted(files):
            if is_ignored_file(name):
                continue
            path = Path(current) / name
            if path.suffix.lower() in SUPPORTED:
                yield path


def definitely_missing(path, root):
    """True только если файла точно нет, а папка выше доступна и читается. Если диск отключён, нет прав или мы не
    уверены — False: лучше оставить запись, чем потерять данные об архиве из-за временной неполадки."""
    try:
        os.stat(path)
        return False
    except FileNotFoundError:
        pass
    except OSError:
        return False
    parent = os.path.dirname(path)
    root = os.path.normcase(str(root))
    while True:
        if os.path.isdir(parent):
            return os.access(parent, os.R_OK | os.X_OK)
        upper = os.path.dirname(parent)
        if upper == parent or len(os.path.normcase(parent)) <= len(root):
            return False
        parent = upper


def prune_missing(folder, db, seen):
    """Убрать из базы фото из этой папки, которых уже нет на диске. Записи об уже выгруженных фото остаются:
    это история выгрузок. Возвращает (сколько убрано, сколько выгруженных записей осталось без файла, сколько записей
    было в папке)."""
    root = os.path.normcase(str(Path(folder)))
    prefix = root.rstrip("/\\") + os.sep
    candidates, kept_exported, under = [], 0, 0
    for row in db.media_rows_for_prune():
        path = row["path"]
        if not os.path.normcase(path).startswith(prefix):
            continue
        under += 1
        if path in seen or not definitely_missing(path, folder):
            continue
        if row["export_batch"] is not None:
            kept_exported += 1
            continue
        candidates.append(row["id"])
    return candidates, kept_exported, under


def scan_folder(folder, db, progress=None):
    checked = added = existing = duplicates = 0
    seen = set()
    for path in iter_photos(folder):
        checked += 1
        seen.add(str(path))
        if progress:
            progress(checked, str(path))
        try:
            stat = path.stat()
            if db.has_path(path):
                existing += 1
                continue
            sha = sha256_file(path)
            match = db.find_hash(sha)
            duplicate_of = match["id"] if match else None
            db.add(path, stat.st_size, stat.st_mtime, sha, duplicate_of)
            added += 1
            if duplicate_of:
                duplicates += 1
        except (OSError, PermissionError):
            continue

    removed = kept_exported = 0
    skipped_empty = False
    if os.path.isdir(folder):
        candidates, kept_exported, under = prune_missing(folder, db, seen)
        if checked == 0 and under:
            skipped_empty = True      # в папке не нашли ни одного фото: возможно, диск не подключён — ничего не стираем
        else:
            removed = db.remove_missing_records(candidates)
    return {
        "checked": checked,
        "added": added,
        "existing": existing,
        "duplicates": duplicates,
        "removed": removed,
        "kept_exported": kept_exported,
        "skipped_empty": skipped_empty,
    }
