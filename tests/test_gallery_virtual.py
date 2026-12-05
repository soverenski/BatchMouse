"""Проверка виртуализации галереи: на холсте рисуются только карточки возле видимой области."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import fake_tk
fake_tk.install()
fake_tk.install_font()

from publisher import i18n
from publisher.database import Database
import tkinter as tk
from ui import base, gallery

tmp = Path(tempfile.mkdtemp())
db = Database(tmp / "a.sqlite3")
with db.connect() as con:
    for i in range(1, 401):
        con.execute("INSERT INTO media(id,path,filename,extension,size_bytes,mtime,sha256) VALUES(?,?,?,?,?,?,?)",
                    (i, f"/nope/{i}.jpg", f"{i}.jpg", ".jpg", 1000, 0, f"{i:064x}"))
i18n.set_language("en")
root = tk.Tk()
base.apply_theme(root, "light")
g = gallery.Gallery(root, db, "fresh", lambda: None)
g.canvas.winfo_width = lambda: 1250
g.canvas.winfo_height = lambda: 700
g.load_page()
print("page items:", len(g.items), "cols:", g.cols, "drawn:", len(g.drawn), "total height:", g.total_height)
assert g.cols >= 4 and len(g.items) == 120 and 0 < len(g.drawn) < 40
first = set(g.drawn)
g.canvas.canvasy = lambda y: 5000
g.update_visible()
second = set(g.drawn)
print("after scroll: drawn", len(second), "overlap with first:", len(first & second))
assert second and not (first & second) and len(second) < 40
# геометрия: карточки не накладываются
xs = {g.origin(i)[0] for i in range(g.cols)}
assert len(xs) == g.cols
row_h = g.card_h + g.gap
assert g.origin(g.cols)[1] - g.origin(0)[1] == row_h
# отметка перерисовывает только одну карточку
before = len(g.drawn)
target = next(iter(g.drawn))
g.toggle_publish(target)
assert len(g.drawn) == before and g.items[g.index_of[target]]["selected"] == 1
import time
time.sleep(0.3)
g._poll_results()
print("failed thumbs (missing files):", len(g.failed))
print("VIRTUAL OK")
