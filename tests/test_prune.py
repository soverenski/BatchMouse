"""Повторное сканирование убирает из базы фото, которых уже нет на диске, но бережёт историю выгрузок."""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from publisher.database import Database
from publisher.scanner import scan_folder

tmp = Path(tempfile.mkdtemp())
archive = tmp / "Архив"
(archive / "2019").mkdir(parents=True)
(archive / "2020" / "sub").mkdir(parents=True)
other = tmp / "Другая"
other.mkdir()


def photo(path, content):
    path.write_bytes(content)


photo(archive / "a.jpg", b"AAAA")
photo(archive / "b.jpg", b"BBBB")
photo(archive / "2019" / "c.jpg", b"CCCC")
photo(archive / "2019" / "c_copy.jpg", b"CCCC")            # точный дубль c.jpg
photo(archive / "2020" / "sub" / "d.jpg", b"DDDD")
photo(archive / "2020" / "e.jpg", b"EEEE")
photo(other / "z.jpg", b"ZZZZ")

db = Database(tmp / "t.sqlite3")


def q(sql):
    with db.connect() as con:
        return con.execute(sql).fetchall()

r = scan_folder(archive, db)
scan_folder(other, db)
assert r["checked"] == 6 and r["added"] == 6 and r["removed"] == 0, r
assert db.stats()["total"] == 7

# отметки и выгрузка
with db.connect() as con:
    con.execute("UPDATE media SET export_batch='batch_1', pinterest_ok=1 WHERE filename='e.jpg'")
    con.execute("UPDATE media SET private=1 WHERE filename='c.jpg'")

# удалили файл, оригинал с дублем, целую папку и выгруженное фото
(archive / "b.jpg").unlink()
(archive / "2019" / "c.jpg").unlink()                       # оригинал, у которого остался дубль
shutil.rmtree(archive / "2020")                             # папка вместе с d.jpg и выгруженным e.jpg

r = scan_folder(archive, db)
assert r["removed"] == 2 + 1, r                             # b.jpg, c.jpg, d.jpg
assert r["kept_exported"] == 1, r                           # e.jpg остался как история выгрузки
assert not r["skipped_empty"]
names = sorted(x["filename"] for x in q("SELECT filename FROM media"))
assert names == ["a.jpg", "c_copy.jpg", "e.jpg", "z.jpg"], names

# дубль стал оригиналом и унаследовал «Личное»
row = q("SELECT duplicate_of, private FROM media WHERE filename='c_copy.jpg'")[0]
assert row["duplicate_of"] is None and row["private"] == 1, dict(row)

# другая папка не затронута; повторное сканирование ничего лишнего не убирает
assert scan_folder(archive, db)["removed"] == 0
assert any(x["filename"] == "z.jpg" for x in q("SELECT filename FROM media"))

# пустая папка (например, диск не смонтирован): записи не стираются, пользователь предупреждён
for f in list(archive.rglob("*.jpg")):
    f.unlink()
r = scan_folder(archive, db)
assert r["checked"] == 0 and r["removed"] == 0 and r["skipped_empty"], r
assert any(x["filename"] == "a.jpg" for x in q("SELECT filename FROM media"))
assert len(q("SELECT id FROM media")) == 4

# папки нет вообще (диск отключён): ничего не трогаем
shutil.rmtree(archive)
r = scan_folder(archive, db)
assert r["removed"] == 0 and not r["skipped_empty"], r
assert db.stats()["total"] == 4

print("PRUNE OK")
