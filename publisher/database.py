import sqlite3
from pathlib import Path
from contextlib import contextmanager

FILTER_SQL = {
    "all": "",
    "duplicates": "WHERE duplicate_of IS NOT NULL",
    "selected": "WHERE selected=1",
    "unselected": "WHERE selected=0 AND private=0 AND duplicate_of IS NULL AND export_batch IS NULL",
    "exported": "WHERE export_batch IS NOT NULL",
    "queue": "WHERE selected=1 AND private=0 AND duplicate_of IS NULL AND export_batch IS NULL",
    "fresh": "WHERE duplicate_of IS NULL AND export_batch IS NULL AND private=0",
    "private": "WHERE private=1",
    "awaiting": "WHERE export_batch IS NOT NULL AND pinterest_ok=0",
    "uploaded": "WHERE pinterest_ok=1",
}

READY_SQL = "selected=1 AND private=0 AND duplicate_of IS NULL AND export_batch IS NULL"

# Колонки, добавленные после v0.2/v0.3. Старая база обновляется автоматически,
# существующие данные не затрагиваются.
EXTRA_COLUMNS = {
    "selected": "INTEGER NOT NULL DEFAULT 0",
    "title": "TEXT NOT NULL DEFAULT ''",
    "description": "TEXT NOT NULL DEFAULT ''",
    "export_batch": "TEXT",
    "scheduled_at": "TEXT",
    "pinterest_ok": "INTEGER NOT NULL DEFAULT 0",
    "private": "INTEGER NOT NULL DEFAULT 0",
}


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA synchronous=NORMAL")     # на Mac каждое полное сохранение на диск заметно медленнее, чем в Windows
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _init(self):
        with self.connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    filename TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    sha256 TEXT NOT NULL,
                    duplicate_of INTEGER,
                    indexed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    selected INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(duplicate_of) REFERENCES media(id)
                )
            """)
            columns = {row["name"] for row in con.execute("PRAGMA table_info(media)")}
            for name, definition in EXTRA_COLUMNS.items():
                if name not in columns:
                    con.execute(f"ALTER TABLE media ADD COLUMN {name} {definition}")
            con.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_media_sha256 ON media(sha256)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_media_selected ON media(selected)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_media_batch ON media(export_batch)")

    # ---------- сканирование ----------
    def has_path(self, path):
        with self.connect() as con:
            return con.execute(
                "SELECT 1 FROM media WHERE path=?", (str(path),)
            ).fetchone() is not None

    def find_hash(self, sha):
        with self.connect() as con:
            return con.execute(
                "SELECT id FROM media WHERE sha256=? ORDER BY id LIMIT 1", (sha,)
            ).fetchone()

    def add(self, path, size, mtime, sha, duplicate_of=None):
        with self.connect() as con:
            con.execute("""
                INSERT OR IGNORE INTO media
                (path, filename, extension, size_bytes, mtime, sha256, duplicate_of)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (str(path), path.name, path.suffix.lower(), size, mtime, sha, duplicate_of))

    def media_rows_for_prune(self):
        with self.connect() as con:
            return con.execute("SELECT id, path, export_batch FROM media").fetchall()

    def remove_missing_records(self, ids):
        """Убрать записи о файлах, которых уже нет. Если удалённый файл был «оригиналом» для оставшихся дубликатов,
        оригиналом становится один из дубликатов (вместе с пометками «Личное» / «Для публикации»)."""
        ids = list(dict.fromkeys(ids))
        if not ids:
            return 0
        removed = set(ids)
        with self.connect() as con:
            rows = {}
            for start in range(0, len(ids), 900):
                chunk = ids[start:start + 900]
                rows.update({r["id"]: r for r in con.execute(
                    f"SELECT id, selected, private FROM media WHERE id IN ({','.join('?' * len(chunk))})", chunk)})
            for old_id in ids:
                children = [r["id"] for r in con.execute(
                    "SELECT id FROM media WHERE duplicate_of=? ORDER BY id", (old_id,)) if r["id"] not in removed]
                if not children:
                    continue
                new_id = children[0]
                con.execute("UPDATE media SET duplicate_of=NULL WHERE id=?", (new_id,))
                for other in children[1:]:
                    con.execute("UPDATE media SET duplicate_of=? WHERE id=?", (new_id, other))
                old = rows.get(old_id)
                if old is not None and old["private"]:
                    con.execute("UPDATE media SET private=1, selected=0 WHERE id=? AND export_batch IS NULL", (new_id,))
                elif old is not None and old["selected"]:
                    con.execute("UPDATE media SET selected=1 WHERE id=? AND private=0", (new_id,))
            for start in range(0, len(ids), 900):
                chunk = ids[start:start + 900]
                con.execute(f"DELETE FROM media WHERE id IN ({','.join('?' * len(chunk))})", chunk)
        return len(ids)

    # ---------- статистика и списки ----------
    def stats(self):
        with self.connect() as con:
            row = con.execute(f"""
                SELECT COUNT(*) total,
                       SUM(CASE WHEN duplicate_of IS NULL THEN 1 ELSE 0 END) unique_count,
                       SUM(CASE WHEN duplicate_of IS NOT NULL THEN 1 ELSE 0 END) duplicates,
                       SUM(CASE WHEN selected=1 THEN 1 ELSE 0 END) selected_count,
                       SUM(CASE WHEN {READY_SQL} THEN 1 ELSE 0 END) ready_count,
                       SUM(CASE WHEN export_batch IS NOT NULL THEN 1 ELSE 0 END) exported_count,
                       SUM(CASE WHEN pinterest_ok=1 THEN 1 ELSE 0 END) pinterest_count,
                       SUM(CASE WHEN private=1 THEN 1 ELSE 0 END) private_count,
                       COALESCE(SUM(size_bytes),0) bytes
                FROM media
            """).fetchone()
        return {
            "total": row["total"],
            "unique": row["unique_count"] or 0,
            "duplicates": row["duplicates"] or 0,
            "selected": row["selected_count"] or 0,
            "ready": row["ready_count"] or 0,
            "exported": row["exported_count"] or 0,
            "pinterest": row["pinterest_count"] or 0,
            "private": row["private_count"] or 0,
            "size_gb": row["bytes"] / (1024 ** 3),
        }

    def latest(self, limit=300):
        with self.connect() as con:
            return con.execute(
                """SELECT path, extension, size_bytes/1048576.0 size_mb, duplicate_of,
                          export_batch, pinterest_ok, private
                   FROM media ORDER BY id DESC LIMIT ?""", (limit,)
            ).fetchall()

    def count_media(self, mode="all"):
        where = FILTER_SQL[mode]
        with self.connect() as con:
            return con.execute(f"SELECT COUNT(*) FROM media {where}").fetchone()[0]

    def media_page(self, mode="all", limit=60, offset=0):
        where = FILTER_SQL[mode]
        with self.connect() as con:
            return con.execute(f"""
                SELECT id, path, filename, extension,
                       size_bytes/1048576.0 size_mb, duplicate_of, selected,
                       title, description, export_batch, pinterest_ok, scheduled_at, private
                FROM media {where}
                ORDER BY id
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()

    def ids_for(self, mode):
        """Номера всех фото фильтра по порядку (для листания в окне просмотра)."""
        with self.connect() as con:
            return [r[0] for r in con.execute(f"SELECT id FROM media {FILTER_SQL[mode]} ORDER BY id")]

    def get_media(self, item_id):
        with self.connect() as con:
            return con.execute("""
                SELECT id, path, filename, extension, size_bytes/1048576.0 size_mb, duplicate_of, selected,
                       title, description, export_batch, pinterest_ok, scheduled_at, private
                FROM media WHERE id=?
            """, (item_id,)).fetchone()

    # ---------- отметки и тексты ----------
    def set_selected(self, item_id, selected):
        self.set_selected_many([item_id], selected)

    def set_selected_many(self, item_ids, selected):
        """«Для публикации» и «Личное» взаимоисключающие: отметка публикации снимает «Личное»."""
        value = 1 if selected else 0
        with self.connect() as con:
            con.executemany(
                "UPDATE media SET selected=?, private=CASE WHEN ?=1 THEN 0 ELSE private END WHERE id=?",
                [(value, value, i) for i in item_ids]
            )

    def set_private_many(self, item_ids, private):
        """Личное: фото не показывается в основном списке и никогда не попадает в выгрузку."""
        value = 1 if private else 0
        with self.connect() as con:
            con.executemany(
                "UPDATE media SET private=?, selected=CASE WHEN ?=1 THEN 0 ELSE selected END "
                "WHERE id=? AND export_batch IS NULL",
                [(value, value, i) for i in item_ids]
            )

    def set_meta(self, item_id, title, description):
        with self.connect() as con:
            con.execute(
                "UPDATE media SET title=?, description=? WHERE id=?",
                (title, description, item_id)
            )

    # ---------- удаление дубликатов ----------
    def duplicate_rows(self):
        """Дубликаты вместе с данными оригинала (на который они указывают)."""
        with self.connect() as con:
            return con.execute("""
                SELECT d.id, d.path, d.size_bytes, d.sha256, d.selected, d.private, d.duplicate_of,
                       o.path AS orig_path, o.size_bytes AS orig_size, o.sha256 AS orig_sha
                FROM media d JOIN media o ON o.id = d.duplicate_of
                WHERE d.duplicate_of IS NOT NULL AND d.export_batch IS NULL
                ORDER BY d.id
            """).fetchall()

    def remove_duplicate_records(self, entries):
        """entries: список (id дубликата, id оригинала, был ли отмечен, было ли личным).
        Отметки переходят к оригиналу; «Личное» важнее «Для публикации»."""
        with self.connect() as con:
            for dup_id, orig_id, was_selected, was_private in entries:
                if was_private:
                    con.execute(
                        "UPDATE media SET private=1, selected=0 WHERE id=? AND export_batch IS NULL", (orig_id,))
                elif was_selected:
                    con.execute("UPDATE media SET selected=1 WHERE id=? AND private=0", (orig_id,))
                con.execute("DELETE FROM media WHERE id=? AND duplicate_of IS NOT NULL", (dup_id,))

    # ---------- выгрузка ----------
    def ready_items(self, limit=None):
        """Отмеченные, не дубликаты и ещё не выгруженные."""
        sql = f"""SELECT id, path, filename, sha256, title, description
                  FROM media WHERE {READY_SQL} ORDER BY id"""
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (limit,)
        with self.connect() as con:
            return con.execute(sql, params).fetchall()

    def mark_exported(self, entries, batch):
        """entries: список (id, scheduled_at_iso_utc)."""
        with self.connect() as con:
            con.executemany(
                "UPDATE media SET export_batch=?, scheduled_at=?, pinterest_ok=0 WHERE id=?",
                [(batch, when, item_id) for item_id, when in entries]
            )

    def batches(self):
        with self.connect() as con:
            return con.execute("""
                SELECT export_batch batch, COUNT(*) cnt, SUM(pinterest_ok) ok_cnt,
                       MIN(scheduled_at) first_at, MAX(scheduled_at) last_at
                FROM media WHERE export_batch IS NOT NULL
                GROUP BY export_batch ORDER BY export_batch DESC
            """).fetchall()

    def reset_batch(self, batch):
        """Вернуть фото из выгрузки обратно в очередь (отметка «Для публикации» сохраняется)."""
        with self.connect() as con:
            cur = con.execute(
                "UPDATE media SET export_batch=NULL, scheduled_at=NULL, pinterest_ok=0 WHERE export_batch=?",
                (batch,)
            )
            return cur.rowcount

    def last_scheduled(self):
        with self.connect() as con:
            return con.execute(
                "SELECT MAX(scheduled_at) FROM media WHERE export_batch IS NOT NULL"
            ).fetchone()[0]

    def batch_items(self, batch):
        with self.connect() as con:
            return con.execute(
                "SELECT id, sha256 FROM media WHERE export_batch=?", (batch,)
            ).fetchall()

    # ---------- статус «принято Pinterest» ----------
    def mark_batch_uploaded(self, batch):
        with self.connect() as con:
            return con.execute(
                "UPDATE media SET pinterest_ok=1 WHERE export_batch=?", (batch,)
            ).rowcount

    def set_pinterest_ok(self, item_ids, value):
        with self.connect() as con:
            con.executemany(
                "UPDATE media SET pinterest_ok=? WHERE id=? AND export_batch IS NOT NULL",
                [(1 if value else 0, i) for i in item_ids]
            )

    def reset_items(self, item_ids):
        """Вернуть отдельные фото в очередь (снять отметку «выгружено»)."""
        with self.connect() as con:
            con.executemany(
                "UPDATE media SET export_batch=NULL, scheduled_at=NULL, pinterest_ok=0 WHERE id=?",
                [(i,) for i in item_ids]
            )

    def sha_prefixes(self, item_ids):
        ids = list(item_ids)
        result = {}
        with self.connect() as con:
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                marks = ",".join("?" * len(chunk))
                for row in con.execute(f"SELECT id, sha256 FROM media WHERE id IN ({marks})", chunk):
                    result[row["id"]] = row["sha256"]
        return result

    # ---------- смена пути к архиву ----------
    @staticmethod
    def _is_windows_path(value):
        return "\\" in value or (len(value) > 1 and value[1] == ":")

    def common_root(self):
        """Общая папка всех фото в базе: подсказка для смены пути (пусто, если фото нет)."""
        from pathlib import PurePosixPath, PureWindowsPath
        import os
        with self.connect() as con:
            paths = [row[0] for row in con.execute("SELECT path FROM media")]
        if not paths:
            return ""
        style = PureWindowsPath if self._is_windows_path(paths[0]) else PurePosixPath
        parts = os.path.commonprefix([style(p).parts[:-1] for p in paths])
        return str(style(*parts)) if parts else ""

    def relocate(self, old_root, new_root, dry_run=False):
        """Заменяет начало путей old_root на new_root (диск сменил букву, архив перенесли на другой компьютер или Mac).
        Файлы не трогаются. Возвращает число подходящих записей; при dry_run ничего не меняет."""
        from pathlib import Path, PurePosixPath, PureWindowsPath
        old_style = PureWindowsPath if self._is_windows_path(old_root) else PurePosixPath
        old, new = old_style(old_root), Path(new_root)
        with self.connect() as con:
            rows = con.execute("SELECT id, path FROM media").fetchall()
            updates = []
            for row in rows:
                try:
                    relative = old_style(row["path"]).relative_to(old)
                except ValueError:
                    continue
                updates.append((str(new.joinpath(*relative.parts)), row["id"]))
            if dry_run or not updates:
                return len(updates)
            moved = {item_id for _, item_id in updates}
            taken = {row["path"] for row in rows if row["id"] not in moved}
            if any(path in taken for path, _ in updates):
                raise ValueError("Некоторые новые пути уже заняты другими записями.")
            con.executemany("UPDATE media SET path=? WHERE id=?", updates)
        return len(updates)

    # ---------- настройки ----------
    def get_settings(self, defaults):
        with self.connect() as con:
            stored = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}
        return {key: stored.get(key, default) for key, default in defaults.items()}

    def all_settings(self):
        """Все настройки одним запросом (для списков, где иначе пришлось бы открывать базу на каждую строку)."""
        with self.connect() as con:
            return {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}

    def get_setting(self, key, default=""):
        return self.get_settings({key: default})[key]

    def set_setting(self, key, value):
        self.set_settings({key: value})

    def set_settings(self, values):
        """Пишем только то, что изменилось: лишняя запись на диск — это лишняя задержка (особенно на Mac)."""
        with self.connect() as con:
            stored = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}
            changed = [(k, str(v)) for k, v in values.items() if stored.get(k) != str(v)]
            if changed:
                con.executemany(
                    "INSERT INTO settings(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    changed
                )
