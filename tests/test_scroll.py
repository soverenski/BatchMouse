"""Плавная прокрутка: мелкие события сенсорной панели должны накапливаться, а не теряться."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import fake_tk
fake_tk.install()
fake_tk.install_font()
from ui import base


class Canvas:
    def __init__(self, total=5000.0, view=700.0):
        self.total, self.view, self.top = total, view, 0.0
        self.jobs = []

    def cget(self, name):
        return f"0 0 1000 {int(self.total)}"

    def yview(self):
        return self.top / self.total, (self.top + self.view) / self.total

    def yview_moveto(self, fraction):
        self.top = round(fraction * self.total)       # как Tk при yscrollincrement=1: целые пиксели

    def after(self, ms, fn):
        self.jobs.append(fn)
        return "job"

    def run(self):
        while self.jobs:
            self.jobs.pop(0)()


def reset(canvas):
    base._SMOOTH.pop(str(canvas), None)


# много мелких событий (< 1 пикселя каждое) всё равно приводят к прокрутке
canvas = Canvas()
for _ in range(40):
    base.smooth_scroll(canvas, 0.5)
    canvas.run()
assert canvas.top == 20, canvas.top
reset(canvas)

# крупный щелчок колеса плавно доезжает до цели
canvas = Canvas()
base.smooth_scroll(canvas, 110)
canvas.run()
assert canvas.top == 110, canvas.top
base.smooth_scroll(canvas, -300)                       # вверх упирается в начало
canvas.run()
assert canvas.top == 0
# вниз упирается в конец
reset(canvas)
canvas = Canvas(total=1000.0, view=700.0)
base.smooth_scroll(canvas, 5000)
canvas.run()
assert canvas.top == 300, canvas.top
print("SCROLL OK")


# ---- выбор области прокрутки: листать можно с любой точки окна ----
class W:
    def __init__(self, path, master=None, top=None, viewable=True, box=(0, 0, 0, 0)):
        self.path, self.master, self._top, self._viewable, self.box = path, master, top, viewable, box

    def __str__(self):
        return self.path

    def winfo_toplevel(self):
        return self._top if self._top is not None else self

    def winfo_viewable(self):
        return self._viewable

    def winfo_rootx(self):
        return self.box[0]

    def winfo_rooty(self):
        return self.box[1]

    def winfo_width(self):
        return self.box[2]

    def winfo_height(self):
        return self.box[3]


base.SCROLL_CANVASES.clear()
window = W(".main")
canvas = W(".main.c", master=window, top=window, box=(0, 0, 800, 600))
frame = W(".main.c.f", master=canvas, top=window)
label = W(".main.c.f.l", master=frame, top=window)
side = W(".main.side", master=window, top=window)                # подпись вне области прокрутки
base.SCROLL_CANVASES.add(canvas)

assert base.find_scroll_canvas(label, 100, 100) is canvas       # над содержимым
assert base.find_scroll_canvas(canvas, 100, 100) is canvas      # над самим полотном
assert base.find_scroll_canvas(side, 900, 100) is canvas        # вне полотна, но в окне — всё равно листаем
assert base.find_scroll_canvas(None, 0, 0) is None              # курсор вне программы

other = W(".dlg")                                                # другое окно: чужие полотна не трогаем
assert base.find_scroll_canvas(W(".dlg.x", master=other, top=other), 5, 5) is None

hidden = W(".main.tab2", master=window, top=window, viewable=False, box=(0, 0, 900, 900))
base.SCROLL_CANVASES.add(hidden)                                 # скрытая вкладка не перехватывает прокрутку
assert base.find_scroll_canvas(side, 900, 100) is canvas

base.SCROLL_CANVASES.clear()
print("TARGET OK")
