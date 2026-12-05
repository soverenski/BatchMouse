"""Проверки кросс-платформенных мест: клавиши, колёсико, служебные файлы, связка ключей Mac, смена пути архива."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import fake_tk
fake_tk.install()
fake_tk.install_font()

import tkinter as tk
from types import SimpleNamespace
from ui import base
from publisher import secrets_store
from publisher.database import Database
from publisher.scanner import scan_folder

real_platform, real_name = sys.platform, os.name


def set_platform(value):
    sys.platform = value


# ---------- горячие клавиши: русская раскладка на Mac и Windows ----------
captured = {}
fake_tk.Widget.bound = captured
root = tk.Tk()
base.install_clipboard_hotkeys(root)           # Windows/Linux: Control
handler = captured[base.shortcut_sequence()]
entry = tk.Entry(root)
events = []
entry.event_generate = lambda name: events.append(name)
codes = base.keycodes()
russian_v = SimpleNamespace(widget=entry, keysym="Cyrillic_em", keycode=codes["v"], state=0x4, char="м")
assert handler(russian_v) == "break" and events == ["<<Paste>>"], events
latin_v = SimpleNamespace(widget=entry, keysym="v", keycode=codes["v"], state=0x4, char="v")
events.clear()
assert handler(latin_v) is None and not events            # латиницу обрабатывает сам Tk (иначе вставка дважды)

set_platform("darwin")
captured.clear()
base.install_clipboard_hotkeys(root)
assert base.shortcut_sequence() == "<Command-KeyPress>" and "<Command-KeyPress>" in captured
handler = captured["<Command-KeyPress>"]
events.clear()
mac_russian_c = SimpleNamespace(widget=entry, keysym="Cyrillic_es", keycode=(0x441 << 16) | 8, state=0x8, char="с")
assert handler(mac_russian_c) == "break" and events == ["<<Copy>>"], events
assert base.key_code(mac_russian_c) == 8 and base.keycodes()["l"] == 37
assert base.font(10)[1] == 13 and base.font_scale() == 1.3      # шрифт крупнее на Mac
# колёсико Mac: мелкие значения трекпада превращаются в небольшие смещения
assert abs(base.wheel_notches(SimpleNamespace(delta=2)) - 0.5) < 1e-9
set_platform(real_platform)
assert base.wheel_notches(SimpleNamespace(delta=120)) == 1.0 and base.font(10)[1] == 10

# прокрутка: событие над зарегистрированным холстом даёт пиксели нужного знака
canvas = tk.Canvas(root)
canvas.master = None
base.register_scroll_canvas(canvas)
recorded = []
base.smooth_scroll = lambda cv, pixels: recorded.append(pixels)
captured.clear()
base.install_wheel(root)
wheel = captured["<MouseWheel>"]
over = SimpleNamespace(widget=SimpleNamespace(winfo_containing=lambda x, y: canvas), x_root=1, y_root=1, delta=-120)
wheel(over)
assert recorded and recorded[-1] > 0                       # колесо вниз — содержимое вниз
set_platform("darwin")
wheel(SimpleNamespace(widget=over.widget, x_root=1, y_root=1, delta=3))
assert recorded[-1] < 0 and abs(recorded[-1]) < 110        # на Mac одно событие трекпада — малое смещение
set_platform(real_platform)

# ---------- сканер пропускает служебные файлы macOS ----------
tmp = Path(tempfile.mkdtemp())
from PIL import Image
(tmp / "photos" / "2020").mkdir(parents=True)
(tmp / "photos" / ".Trashes").mkdir()
(tmp / "photos" / "__MACOSX").mkdir()
Image.new("RGB", (20, 20), (1, 2, 3)).save(tmp / "photos" / "2020" / "ok.jpg")
Image.new("RGB", (20, 20), (9, 9, 9)).save(tmp / "photos" / ".Trashes" / "trash.jpg")
Image.new("RGB", (20, 20), (8, 8, 8)).save(tmp / "photos" / "__MACOSX" / "x.jpg")
(tmp / "photos" / "2020" / "._ok.jpg").write_bytes(b"\x00\x05\x16\x07")
(tmp / "photos" / ".DS_Store").write_bytes(b"x")
db = Database(tmp / "a.sqlite3")
result = scan_folder(tmp / "photos", db)
assert result["checked"] == 1 and result["added"] == 1, result

# ---------- связка ключей Mac (имитация команды security) ----------
import subprocess
store = {}


def fake_run(cmd, **kwargs):
    if cmd[1] == "add-generic-password":
        store[cmd[cmd.index("-a") + 1]] = cmd[cmd.index("-w") + 1]
        return SimpleNamespace(stdout="", returncode=0)
    if cmd[1] == "find-generic-password":
        account = cmd[cmd.index("-a") + 1]
        if account not in store:
            raise subprocess.CalledProcessError(44, cmd)
        return SimpleNamespace(stdout=store[account] + "\n", returncode=0)
    raise AssertionError(cmd)


secrets_store.subprocess.run = fake_run
set_platform("darwin")
saved = secrets_store.protect("tok-123", slot="host_github_token")
assert saved == "keychain:host_github_token" and secrets_store.unprotect(saved) == "tok-123"
secrets_store.protect("tok-456", slot="host_github_token")               # то же имя обновляет запись, а не плодит новые
assert len(store) == 1 and secrets_store.unprotect(saved) == "tok-456"
assert secrets_store.unprotect("keychain:missing") == ""                    # на другом Mac токена нет — просто пусто
set_platform(real_platform)

# ---------- Linux: libsecret (secret-tool), тема, эмодзи ----------
import shutil
from publisher import i18n
lstore = {}


def fake_secret_tool(cmd, **kwargs):
    assert cmd[0] == "secret-tool"
    account = cmd[cmd.index("account") + 1]
    if cmd[1] == "store":
        assert "input" in kwargs and kwargs["input"] not in cmd           # пароль идёт через stdin, а не в аргументах
        lstore[account] = kwargs["input"]
        return SimpleNamespace(stdout="", returncode=0)
    if cmd[1] == "lookup":
        return SimpleNamespace(stdout=lstore.get(account, ""), returncode=0)
    raise AssertionError(cmd)


secrets_store.subprocess.run = fake_secret_tool
real_which = shutil.which
set_platform("linux")
secrets_store.shutil.which = lambda name: "/usr/bin/secret-tool"
saved = secrets_store.protect("tok-lin", slot="host_github_token")
assert saved == "libsecret:host_github_token" and secrets_store.unprotect(saved) == "tok-lin", saved
assert secrets_store.unprotect("libsecret:missing") == ""
secrets_store.shutil.which = lambda name: None                     # secret-tool не установлен: запасной вариант
assert secrets_store.protect("abc").startswith("plain:") and secrets_store.unprotect(secrets_store.protect("abc")) == "abc"
secrets_store.shutil.which = real_which

theme_answers = {"color-scheme": "'prefer-dark'", "gtk-theme": "'Adwaita'"}
base.subprocess.run = lambda cmd, **kw: SimpleNamespace(stdout=theme_answers[cmd[-1]] + "\n")
assert base.detect_system_theme() == "dark"
theme_answers.update({"color-scheme": "'default'", "gtk-theme": "'Yaru-dark'"})
assert base.detect_system_theme() == "dark"
theme_answers.update({"color-scheme": "'default'", "gtk-theme": "'Adwaita'"})
assert base.detect_system_theme() == "light"
base.subprocess.run = lambda cmd, **kw: (_ for _ in ()).throw(FileNotFoundError("gsettings"))
assert base.detect_system_theme() == "light"                         # нет gsettings — светлая тема

os.environ.pop("BATCHMOUSE_EMOJI", None)
assert i18n.glyphs("\U0001F512 Личное") == "\u25A0 Личное" and i18n.glyphs("\U0001F4F7") == ""
assert i18n.glyphs("\u26A0\ufe0f") == "\u26A0" and i18n.glyphs("Обычный текст ✓") == "Обычный текст ✓"
os.environ["BATCHMOUSE_EMOJI"] = "1"
assert i18n.glyphs("\U0001F512 Личное") == "\U0001F512 Личное"
del os.environ["BATCHMOUSE_EMOJI"]
set_platform("darwin")
assert i18n.glyphs("\U0001F512 Личное") == "\U0001F512 Личное"       # на Mac и Windows эмодзи остаются
set_platform(real_platform)
assert base._KEYCODES["linux"]["v"] == 55 and base._KEYCODES["linux"]["l"] == 46

# ---------- смена пути архива: Windows -> Mac ----------
with db.connect() as con:
    con.execute("DELETE FROM media")
    for i, name in enumerate(["F:\\Фоточки\\Archive\\2019\\a.jpg", "F:\\Фоточки\\Archive\\2020\\b.jpg"], start=1):
        con.execute("INSERT INTO media(id,path,filename,extension,size_bytes,mtime,sha256) VALUES(?,?,?,?,?,?,?)",
                    (i, name, name.split("\\")[-1], ".jpg", 1, 0, f"{i:064x}"))
assert db.common_root() == "F:\\Фоточки\\Archive"
assert db.relocate("F:\\Фоточки\\Archive", "/Volumes/Photos/Archive", dry_run=True) == 2
assert db.relocate("F:\\Фоточки\\Archive", "/Volumes/Photos/Archive") == 2
paths = sorted(r["path"] for r in db.media_page("all", 10, 0))
assert paths == ["/Volumes/Photos/Archive/2019/a.jpg", "/Volumes/Photos/Archive/2020/b.jpg"], paths
assert db.relocate("F:\\Other", "/x") == 0
assert db.common_root() == "/Volumes/Photos/Archive"
assert base._KEYCODES["win"]["v"] == 86 and base._KEYCODES["mac"]["v"] == 9
print("PLATFORM OK")


# ---- кнопка: щелчок засчитывается, даже если между нажатием и отпусканием пришло событие «курсор ушёл» (Mac) ----
from ui import base as _b

calls = []
btn = _b.Button.__new__(_b.Button)
btn._text, btn._command, btn._enabled = "Тест", lambda: calls.append(1), True
btn._hover = btn._pressed = False
btn._done_at = 0.0
btn.redraw = lambda: None
btn.winfo_pointerx = lambda: 105
btn.winfo_pointery = lambda: 55
btn.winfo_rootx = lambda: 100
btn.winfo_rooty = lambda: 50
btn.winfo_width = lambda: 80
btn.winfo_height = lambda: 30
ev = lambda **kw: SimpleNamespace(x=kw.get("x", 5), y=kw.get("y", 5), state=kw.get("state", 0), mode=None)
btn._on_enter(ev())
btn._on_press(ev())
btn._on_leave(ev())                      # лишнее «курсор ушёл» посреди щелчка
btn._on_release(ev())
assert calls == [1], calls
btn.winfo_pointerx = lambda: 400         # отпустили вне кнопки — не срабатывает
btn._on_press(ev()); btn._on_release(ev())
assert calls == [1], calls
btn.winfo_pointerx = lambda: 105
btn._on_release(ev())                    # отпускание без нажатия — не срабатывает
assert calls == [1], calls
print("BUTTON OK")


# ---- Mac: действие кнопки выполняется сразу при нажатии, один раз; запасной путь не даёт двойного срабатывания ----
_orig_is_mac = _b.is_mac
_b.is_mac = lambda: True
calls.clear()
btn._enabled = True
btn.after = lambda ms, fn: None
btn._on_press(SimpleNamespace(x=5, y=5, state=0, mode=None, serial=7, time=1000))
assert calls == [1], calls                         # сработала сразу, без отпускания
btn._on_release(ev())
assert calls == [1], calls                         # отпускание ничего не добавляет
btn.winfo_pointerxy = lambda: (105, 55)
root_stub = SimpleNamespace(winfo_pointerxy=lambda: (105, 55), winfo_containing=lambda x, y: btn)
_b.route_click(root_stub, SimpleNamespace(x=5, y=5, state=0, mode=None, serial=7, time=1000))
assert calls == [1], calls                         # то же самое событие повторно не обрабатывается
btn._done_at = 0.0                                 # прошло достаточно времени после прошлого действия
_b.route_click(root_stub, SimpleNamespace(x=5, y=5, state=0, mode=None, serial=8, time=2000))
assert calls == [1, 1], calls                      # нажатие, не дошедшее до кнопки, подхвачено по положению курсора
# повторное нажатие сразу после выполненного действия (накопилось, пока открывалось окно) игнорируется
btn._on_press(SimpleNamespace(x=5, y=5, state=0, mode=None, serial=9, time=3000))
assert calls == [1, 1], calls
btn._done_at = 0.0
_b.is_mac = _orig_is_mac
print("MAC BUTTON OK")


# ---- Dock: клик по значку возвращает свёрнутые окна; повторное открытие окна не плодит копии ----
from ui import main_window as _mw


class Win:
    def __init__(self, cls="Toplevel", state="iconic"):
        self.cls, self._state, self.log = cls, state, []

    def winfo_class(self):
        return self.cls

    def state(self):
        return self._state

    def deiconify(self):
        self._state = "normal"; self.log.append("deiconify")

    def lift(self):
        self.log.append("lift")

    def focus_force(self):
        self.log.append("focus")

    def winfo_exists(self):
        return True


mini = Win(); hidden = Win(state="withdrawn"); frame = Win("Frame", "normal")
rootw = Win("Tk", "iconic"); rootw.winfo_children = lambda: [mini, hidden, frame]
mw = _mw.MainWindow.__new__(_mw.MainWindow)
mw.root = rootw
mw.reopen_application()
assert mini._state == "normal" and hidden._state == "withdrawn" and frame.log == []
assert rootw._state == "normal" and "lift" in rootw.log and "focus" in rootw.log

# The previous _open_single check is replaced by test_navigation.py (persistent embedded pages).
print("REOPEN OK")


# ---- Mac: страховка на случай, когда Tk не доставил нажатие вообще ----
_b.is_mac = lambda: True
import time as _time


class FakeRoot:
    def __init__(self, widget):
        self.queue, self.widget, self.focus, self.grab = [], widget, object(), None

    def bind_all(self, *a, **k):
        pass

    def after(self, ms, fn):
        self.queue.append(fn)

    def focus_displayof(self):
        return self.focus

    def winfo_pointerxy(self):
        return (105, 55)

    def winfo_containing(self, x, y):
        return self.widget

    def grab_current(self):
        return self.grab


calls.clear()
btn._enabled = True
btn._done_at = 0.0
btn.after = lambda ms, fn: None
btn.winfo_rootx = lambda: 100
btn.winfo_rooty = lambda: 50
fr = FakeRoot(btn)
counter = {"n": 0}
watcher = _b.MacClickWatcher(fr, counter=lambda: counter["n"])
_b._PRESS["any_at"] = _b._PRESS["button_at"] = 0.0

def step():
    pending, fr.queue = fr.queue, []
    for fn in pending:
        fn()

step()                                    # ничего не нажимали
assert calls == []
counter["n"] += 1                         # система зафиксировала нажатие, а Tk о нём не сообщил
step(); step()
assert calls == [1], calls                # кнопка нажата самой страховкой

calls.clear(); btn._done_at = 0.0
counter["n"] += 1
step()
_b._PRESS["any_at"] = _time.monotonic()   # на этот раз Tk доставил нажатие сам
step()
assert calls == [], calls

counter["n"] += 1
fr.focus = None                            # щелчок пришёл в другую программу
_b._PRESS["any_at"] = 0.0
step(); step()
assert calls == [], calls
fr.focus = object()

counter["n"] += 1
fr.grab = SimpleNamespace(winfo_toplevel=lambda: ".dialog")     # открыто модальное окно
btn.winfo_toplevel = lambda: "."
step(); step()
assert calls == [], calls
_b.is_mac = _orig_is_mac
print("WATCHER OK")


# ---- страховка: вкладки, список, холст (стрелки просмотра), поля ввода ----
_b.is_mac = lambda: True
log = []


class Stub:
    def __init__(self, cls, **extra):
        self.cls = cls
        self.__dict__.update(extra)

    def winfo_class(self):
        return self.cls

    def winfo_rootx(self):
        return 100

    def winfo_rooty(self):
        return 50

    def event_generate(self, name, **kw):
        log.append((name, kw.get("x"), kw.get("y")))

    def focus_set(self):
        log.append("focus")

    def bind(self, seq):
        return "script" if getattr(self, "has_bind", False) else ""


w = _b.MacClickWatcher(FakeRoot(None), counter=lambda: 0)

# вкладка блокнота: ярлычок номер 1 под курсором — выбираем его
nb = Stub("TNotebook", index=lambda spec: 1 if spec == "@55,5" else (_ for _ in ()).throw(ValueError()),
          tab=lambda i, o: "normal", select=lambda i: log.append(("select", i)))
assert w._activate(nb, 155, 55) and ("select", 1) in log
# мимо ярлычка — ничего не делаем
assert not w._activate(nb, 400, 400)

# список: строка под курсором выбирается
tree = Stub("Treeview", identify_row=lambda y: "b1" if y == 5 else "", selection_set=lambda r: log.append(("sel", r)),
            focus=lambda r: log.append(("foc", r)))
log.clear()
assert w._activate(tree, 120, 55) and ("sel", "b1") in log
assert not w._activate(tree, 120, 500)

# холст (стрелка просмотра): движение, нажатие и отпускание в точке щелчка
log.clear()
cv = Stub("Canvas")
assert w._activate(cv, 130, 60)
assert [e[0] for e in log] == ["<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"] and log[1][1:] == (30, 10), log

# флажок и отключённая кнопка
log.clear()
chk = Stub("TCheckbutton", invoke=lambda: log.append("invoke"), instate=lambda s: False)
assert w._activate(chk, 110, 60) and log == ["invoke"]
off = Stub("TButton", invoke=lambda: log.append("bad"), instate=lambda s: True)
assert not w._activate(off, 110, 60) and "bad" not in log

# поле ввода получает фокус; подпись без обработчика щелчка игнорируется
log.clear()
assert w._activate(Stub("TEntry"), 110, 60) and log == ["focus"]
assert not w._activate(Stub("TLabel"), 110, 60)
assert w._activate(Stub("TLabel", has_bind=True), 110, 60)
_b.is_mac = _orig_is_mac
print("WATCHER TARGETS OK")


# ---- просмотр фото: широкая зона стрелок; двойной щелчок у края листает, а не приближает ----
from ui import gallery as _g
steps, zooms = [], []
pv = _g.PhotoViewer.__new__(_g.PhotoViewer)
pv.index, pv.ids, pv.drag = 5, list(range(10)), None
pv.last_nav, pv.zoom, pv.fit_zoom, pv.image = 0.0, 1.0, 1.0, object()
pv.canvas_size = lambda: (1000, 700)
pv.step = lambda d: steps.append(d)
pv.zoom_to = lambda *a: zooms.append(a)
pv.zoom_fit = lambda: zooms.append("fit")
assert pv.edge_side(10) == -1 and pv.edge_side(990) == 1 and pv.edge_side(500) == 0
assert pv.edge_side(155) == -1 and pv.edge_side(845) == 1       # зона шире прежних 90 px (здесь 160 px)
pv.on_double(SimpleNamespace(x=120, y=300))
pv.on_double(SimpleNamespace(x=900, y=300))
assert steps == [-1, 1] and zooms == [], (steps, zooms)
pv.index = 0                                                     # слева листать некуда: всё равно не приближаем
pv.on_double(SimpleNamespace(x=20, y=300))
assert steps == [-1, 1] and zooms == []
pv.on_double(SimpleNamespace(x=500, y=300))                      # в середине двойной щелчок по-прежнему приближает
assert len(zooms) == 1
print("VIEWER ZONES OK")

# ---- После удаления инверсии сохраняется штатное направление зума и трекпада ----
assert not hasattr(base, "SCROLL_STATE")
pv = _g.PhotoViewer.__new__(_g.PhotoViewer)
pv.zoom = 1.0
pv.canvas = object()
zoom_events = []
pv.zoom_to = lambda *args: zoom_events.append(args)
for platform, delta in (("win32", 120), ("darwin", 4), ("linux", 120)):
    set_platform(platform)
    pv.on_wheel(SimpleNamespace(delta=delta, x=30, y=40))
    pv.on_wheel(SimpleNamespace(delta=-delta, x=30, y=40))
    assert zoom_events[-2][0] == pv.ZOOM_STEP
    assert zoom_events[-1][0] == 1 / pv.ZOOM_STEP
set_platform(real_platform)
original_deltas = _g.touchpad_deltas
try:
    for delta, expected in ((60, pv.ZOOM_STEP), (-60, 1 / pv.ZOOM_STEP)):
        _g.touchpad_deltas = lambda *args: (0, delta)
        assert pv.on_touchpad(SimpleNamespace(x=30, y=40)) == "break"
        assert zoom_events[-1][0] == expected
finally:
    _g.touchpad_deltas = original_deltas
print("VIEWER SCROLL DIRECTION OK")

# ---- Tk/X11: Button-4/5 увеличивают/уменьшают фото около курсора ----
zoom_events.clear()
assert pv.on_x11_wheel(SimpleNamespace(x=30, y=40), 1) == "break"
assert pv.on_x11_wheel(SimpleNamespace(x=30, y=40), -1) == "break"
assert zoom_events == [(pv.ZOOM_STEP, 30, 40), (1 / pv.ZOOM_STEP, 30, 40)]
print("VIEWER X11 WHEEL OK")
