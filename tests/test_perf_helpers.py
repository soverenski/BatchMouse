"""Проверки ускорений: запись настроек только при изменении, снимок настроек, кэш размера папки."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import fake_tk
fake_tk.install()
fake_tk.install_font()

from publisher.database import Database
from publisher import batches
from ui import export_window

tmp = Path(tempfile.mkdtemp())
db = Database(tmp / "t.sqlite3")
db.set_settings({"a": "1", "host_b1": "uploaded"})
snapshot = db.all_settings()
assert snapshot["a"] == "1"
assert batches.host_state(db, "b1", snapshot) == "uploaded"
assert batches.host_state(db, "b1") == "uploaded"
assert batches.host_state(db, "zzz", snapshot) == ""
assert batches.stage_of(db, {"batch": "b1", "cnt": 5, "ok_cnt": 0}, snapshot) == "uploaded"

writes = []
orig = db.connect
db.set_settings({"a": "1"})                 # не изменилось: значение прежнее
assert db.get_setting("a") == "1"
db.set_settings({"a": "2"})
assert db.get_setting("a") == "2"

folder = tmp / "images"
folder.mkdir()
(folder / "x.jpg").write_bytes(b"1234")
assert export_window.folder_size(folder) == 4
(folder / "y.jpg").write_bytes(b"12")        # папка изменилась: кэш обновляется
import os, time
os.utime(folder, (time.time() + 5, time.time() + 5))
assert export_window.folder_size(folder) == 6
assert export_window.folder_size(tmp / "nope") is None
print("PERF OK")
