"""Общие части интерфейса: тема оформления, прокрутка, горячие клавиши, всплывающие подсказки."""
import os
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

try:
    import tkinter.font as tkfont
except Exception:          # pragma: no cover
    tkfont = None

from publisher.i18n import t
from publisher.paths import resource_path



class _ForeignGrab(str):
    """Tcl-путь окна, которого нет среди Python-виджетов (например, popdown у Combobox на macOS)."""
    _root = None

    def winfo_toplevel(self):
        try:
            return str(self._root.tk.call("winfo", "toplevel", str(self)))
        except Exception:
            return str(self)


def safe_grab_current(widget):
    """grab_current() без KeyError: tkinter падает, если захват держит служебное окно Combobox ('popdown')."""
    try:
        return widget.grab_current()
    except KeyError:
        try:
            path = str(widget.tk.call("grab", "current", widget._w))
        except Exception:
            return None
        if not path:
            return None
        g = _ForeignGrab(path)
        g._root = widget
        return g


def safe_focus_get(widget):
    try:
        return widget.focus_get()
    except KeyError:
        return None


def safe_focus_displayof(widget):
    try:
        return widget.focus_displayof()
    except KeyError:
        return widget


def safe_containing(widget, x, y):
    try:
        return widget.winfo_containing(x, y)
    except KeyError:
        return None


def is_mac():
    return sys.platform == "darwin"


_KEYCODES = {
    "win": {"a": 65, "c": 67, "v": 86, "x": 88, "z": 90, "y": 89, "l": 76},
    "mac": {"a": 0, "c": 8, "v": 9, "x": 7, "z": 6, "y": 16, "l": 37},
    "linux": {"a": 38, "c": 54, "v": 55, "x": 53, "z": 52, "y": 29, "l": 46},
}


def keycodes():
    """Физические коды клавиш: одинаковы в любой раскладке (поэтому работают и в русской)."""
    return _KEYCODES["mac" if is_mac() else ("win" if os.name == "nt" else "linux")]


def key_code(event):
    """На macOS Tk кладёт символ в старшие биты кода клавиши, оставляем только сам код."""
    return event.keycode & 0xFFFF if is_mac() else event.keycode


def command_mask():
    """Маска клавиши быстрых команд: Command на Mac, Ctrl на остальных системах."""
    return 0x8 if is_mac() else 0x4


def shortcut_sequence():
    return "<Command-KeyPress>" if is_mac() else "<Control-KeyPress>"


def font_scale():
    """Размеры шрифтов подобраны под Windows (96 dpi); на Mac пункт = пиксель, поэтому шрифт крупнее."""
    return (1.3 if is_mac() else 1.0) * UI_ZOOM["value"]


def wheel_notches(event):
    """Число «щелчков» колеса (больше нуля — вверх). Windows даёт ±120 за щелчок, Mac — мелкие значения трекпада."""
    return event.delta / 4.0 if is_mac() else event.delta / 120.0


def debug_wheel(event, notches=None, note=""):
    """BATCHMOUSE_DEBUG_KEYS=1 записывает в журнал события колеса и сенсорной панели (помогает найти причину сбоя)."""
    if os.environ.get("BATCHMOUSE_DEBUG_KEYS"):
        try:
            from publisher.paths import log_file
            with open(log_file(), "a", encoding="utf-8") as stream:
                stream.write(f"wheel: type={getattr(event, 'type', None)} delta={getattr(event, 'delta', None)} "
                             f"state={getattr(event, 'state', None)} override={notches} {note}\n")
        except Exception:
            pass


def debug_text(text):
    if os.environ.get("BATCHMOUSE_DEBUG_KEYS"):
        try:
            from publisher.paths import log_file
            with open(log_file(), "a", encoding="utf-8") as stream:
                stream.write(text + "\n")
        except Exception:
            pass


def debug_key(event, label=""):
    """Для настройки на новой системе: BATCHMOUSE_DEBUG_KEYS=1 пишет нажатия в журнал."""
    if os.environ.get("BATCHMOUSE_DEBUG_KEYS"):
        try:
            from publisher.paths import log_file
            with open(log_file(), "a", encoding="utf-8") as stream:
                stream.write(f"key {label}: keysym={event.keysym} keycode={event.keycode} "
                             f"code={key_code(event)} state={event.state} char={event.char!r}\n")
        except Exception:
            pass

SCROLL_CANVASES = set()
UNDO_STACKS = {}
THEME = {"mode": "light", "resolved": "light"}
_themed = {"canvas": [], "text": []}

SCALE = {"value": 1.0}
UI_SCALE_OPTIONS = ("100", "110", "125")
UI_ZOOM = {"value": 1.0}


def set_ui_scale(value):
    """Separate user preference from the existing system DPI / Mac font adjustments."""
    value = str(value)
    UI_ZOOM["value"] = int(value) / 100 if value in UI_SCALE_OPTIONS else 1.0


PALETTES = {
    # Палитра строится от фирменного фиолетового #976BAC (accent). accent_text — его более тёмный/светлый вариант
    # для текста на фоне окна, чтобы подписи оставались читаемыми.
    "light": {"bg": "#f8f6fa", "field": "#ffffff", "fg": "#241f2b", "muted": "#6b6376", "border": "#ddd6e4",
              "accent": "#976BAC", "accent_hover": "#835A98", "accent_press": "#6F4B83", "accent_text": "#7B4F91",
              "btn": "#eeeaf2", "btn_hover": "#e3ddea", "btn_press": "#d7cfe1", "btn_disabled": "#f3f0f6",
              "success": "#1e7e34", "warning": "#b86e00", "danger": "#c62828", "viewer": "#1e1b22",
              "badge_private": "#5b5463"},
    "dark": {"bg": "#1c1a21", "field": "#27242e", "fg": "#efecf4", "muted": "#a59eb0", "border": "#3e3947",
             "accent": "#976BAC", "accent_hover": "#8A5FA0", "accent_press": "#744E88", "accent_text": "#C9A8DA",
             "btn": "#322e3a", "btn_hover": "#3c3745", "btn_press": "#47414f", "btn_disabled": "#26232c",
             "success": "#4cc26a", "warning": "#e6a23c", "danger": "#ff6b6b", "viewer": "#110f14",
             "badge_private": "#6e6678"},
}


_check_state = {"n": 0, "images": []}


def _check_image(size, fill, border, mark=None, scale=4):
    """Квадратик флажка с зелёной галочкой (рисуется крупно и уменьшается — получается гладко)."""
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((scale, scale, big - scale - 1, big - scale - 1), radius=int(big * 0.2),
                           fill=fill, outline=border, width=max(2, int(scale * 1.6)))
    if mark:
        width = max(2, int(big * 0.13))
        points = [(big * 0.25, big * 0.53), (big * 0.43, big * 0.70), (big * 0.76, big * 0.31)]
        draw.line(points, fill=mark, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=mark)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _install_checkbutton(style, c):
    """Заменяет «крестик» стандартного флажка на зелёную галочку."""
    _check_state["n"] += 1
    size = px(20)
    off = _check_image(size, c["field"], c["muted"])
    off_hover = _check_image(size, c["field"], c["accent"])
    on = _check_image(size, c["success"], c["success"], "#ffffff")
    off_disabled = _check_image(size, c["btn_disabled"], c["border"])
    on_disabled = _check_image(size, c["muted"], c["muted"], "#ffffff")
    _check_state["images"] = [off, off_hover, on, off_disabled, on_disabled]      # чтобы картинки не удалялись
    name = f"Check{_check_state['n']}.indicator"
    style.element_create(name, "image", str(off),
                         ("disabled", "selected", str(on_disabled)), ("disabled", str(off_disabled)),
                         ("selected", str(on)), ("active", str(off_hover)), padding=(0, 0, px(8), 0))
    style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        (name, {"side": "left", "sticky": ""}),
        ("Checkbutton.focus", {"side": "left", "sticky": "w",
                               "children": [("Checkbutton.label", {"sticky": "nswe"})]})]})])


def round_rect(canvas, x1, y1, x2, y2, radius, **options):
    """Скруглённый прямоугольник на canvas (для значков и кнопок внутри галереи)."""
    points = [x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius, x2, y2 - radius, x2, y2,
              x2 - radius, y2, x1 + radius, y2, x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1]
    return canvas.create_polygon(points, smooth=True, **options)


def px(value):
    """Размер в пикселях с учётом масштаба экрана (на случай, если программа DPI-aware)."""
    return int(round(value * SCALE["value"]))


_LOGO_CACHE = {}


def logo_image(size):
    """Логотип BatchMouse для окон (size — сторона в пикселях до учёта масштаба экрана). None, если файла нет."""
    pixels = max(16, px(size))
    if pixels not in _LOGO_CACHE:
        try:
            source = Image.open(resource_path("assets/app.png")).convert("RGBA")
            _LOGO_CACHE[pixels] = ImageTk.PhotoImage(source.resize((pixels, pixels), Image.Resampling.LANCZOS))
        except Exception:
            _LOGO_CACHE[pixels] = None
    return _LOGO_CACHE[pixels]


def detect_system_theme():
    if is_mac():
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True,
                                 text=True, timeout=3)
            return "dark" if out.stdout.strip().lower() == "dark" else "light"
        except Exception:
            return "light"
    if os.name == "nt":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if value else "dark"
        except Exception:
            pass
    if sys.platform.startswith("linux"):
        return _detect_linux_theme()
    return "light"


def _detect_linux_theme():
    """GNOME/Cinnamon/MATE и родственные: смотрим настройку gsettings. Если её нет — светлая тема."""
    for key in ("color-scheme", "gtk-theme"):
        try:
            out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", key], capture_output=True,
                                 text=True, timeout=3).stdout.strip().strip("'").lower()
        except Exception:
            return "light"
        if key == "color-scheme" and out == "prefer-dark":
            return "dark"
        if key == "gtk-theme" and "dark" in out:
            return "dark"
    return "light"


def palette():
    return PALETTES[THEME["resolved"]]


def font(size=10, weight="normal"):
    family = "Segoe UI"
    if tkfont is not None:
        try:
            family = tkfont.nametofont("TkDefaultFont").actual("family")
        except Exception:
            pass
    return (family, max(1, round(size * font_scale())), weight)


def _set_default_fonts(size=10):
    if tkfont is None:
        return
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                 "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
        try:
            named = tkfont.nametofont(name)
            size_scaled = max(1, round(size * font_scale()))
            if os.name == "nt":
                named.configure(family="Segoe UI", size=size_scaled)
            else:
                named.configure(size=size_scaled)
        except Exception:
            pass


def apply_theme(root, mode="system"):
    """Лёгкая плоская тема на встроенных элементах ttk (быстро и без картинок). mode: light | dark | system."""
    resolved = detect_system_theme() if mode == "system" else ("dark" if mode == "dark" else "light")
    THEME.update(mode=mode, resolved=resolved)
    try:
        SCALE["value"] = max(1.0, float(root.winfo_fpixels("1i")) / 96.0) * UI_ZOOM["value"]
    except Exception:
        SCALE["value"] = UI_ZOOM["value"]
    c = palette()
    _set_default_fonts(10)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    base, bold = font(10), font(10, "bold")

    style.configure(".", background=c["bg"], foreground=c["fg"], bordercolor=c["border"], lightcolor=c["bg"],
                    darkcolor=c["bg"], troughcolor=c["field"], focuscolor=c["bg"], selectbackground=c["accent"],
                    selectforeground="#ffffff", insertcolor=c["fg"], font=base)
    style.configure("TFrame", background=c["bg"])
    style.configure("TLabel", background=c["bg"], foreground=c["fg"])

    for name, normal, hover, press, text, face in (
            ("TButton", c["btn"], c["btn_hover"], c["btn_press"], c["fg"], base),
            ("Accent.TButton", c["accent"], c["accent_hover"], c["accent_press"], "#ffffff", bold)):
        style.configure(name, padding=(px(16), px(8)), background=normal, foreground=text, bordercolor=normal,
                        lightcolor=normal, darkcolor=normal, focuscolor=normal, relief="flat", anchor="center",
                        font=face)
        style.map(name,
                  background=[("disabled", c["btn_disabled"]), ("pressed", press), ("active", hover)],
                  bordercolor=[("disabled", c["btn_disabled"]), ("pressed", press), ("active", hover)],
                  lightcolor=[("disabled", c["btn_disabled"]), ("pressed", press), ("active", hover)],
                  darkcolor=[("disabled", c["btn_disabled"]), ("pressed", press), ("active", hover)],
                  foreground=[("disabled", c["muted"])])
    mark_pad = (px(14), px(11))
    style.configure("Mark.TButton", padding=mark_pad, anchor="w", font=bold)
    for name, color in (("MarkOn.TButton", c["success"]), ("PrivateOn.TButton", c["badge_private"])):
        style.configure(name, padding=mark_pad, anchor="w", font=bold, background=color, foreground="#ffffff",
                        bordercolor=color, lightcolor=color, darkcolor=color)
        style.map(name, background=[("disabled", c["btn_disabled"]), ("active", color)],
                  bordercolor=[("disabled", c["btn_disabled"]), ("active", color)],
                  lightcolor=[("disabled", c["btn_disabled"]), ("active", color)],
                  darkcolor=[("disabled", c["btn_disabled"]), ("active", color)],
                  foreground=[("disabled", c["muted"])])
    style.configure("Icon.TButton", padding=(px(11), px(6)), font=font(13))
    style.configure("TMenubutton", padding=(px(14), px(8)), background=c["btn"], foreground=c["fg"],
                    bordercolor=c["btn"], arrowcolor=c["fg"], relief="flat")
    style.map("TMenubutton", background=[("active", c["btn_hover"])])

    style.configure("TEntry", fieldbackground=c["field"], foreground=c["fg"], bordercolor=c["border"],
                    lightcolor=c["border"], darkcolor=c["border"], padding=(px(8), px(6)), insertcolor=c["fg"])
    style.map("TEntry", bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["accent"])],
              darkcolor=[("focus", c["accent"])], fieldbackground=[("readonly", c["field"])],
              foreground=[("readonly", c["fg"])])
    style.configure("TCombobox", fieldbackground=c["field"], foreground=c["fg"], background=c["field"],
                    bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"], arrowcolor=c["fg"],
                    padding=(px(8), px(6)), selectbackground=c["field"], selectforeground=c["fg"])
    style.map("TCombobox", fieldbackground=[("readonly", c["field"])], bordercolor=[("focus", c["accent"])],
              lightcolor=[("focus", c["accent"])], darkcolor=[("focus", c["accent"])],
              background=[("active", c["btn_hover"])])
    root.option_add("*TCombobox*Listbox.background", c["field"])
    root.option_add("*TCombobox*Listbox.foreground", c["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    # Tk retains a created combobox popdown across theme changes. Option defaults
    # affect future popdowns only, so refresh existing listboxes without creating new ones.
    try:
        pending = [str(root)]
        while pending:
            parent = pending.pop()
            for child in root.tk.splitlist(root.tk.call("winfo", "children", parent)):
                if child.endswith(".popdown.f.l") and root.tk.call("winfo", "class", child) == "Listbox":
                    root.tk.call(child, "configure", "-background", c["field"], "-foreground", c["fg"],
                                 "-selectbackground", c["accent"], "-selectforeground", "#ffffff")
                pending.append(child)
    except (tk.TclError, AttributeError, TypeError):
        pass
    root.option_add("*Menu.background", c["field"])
    root.option_add("*Menu.foreground", c["fg"])
    root.option_add("*Menu.activeBackground", c["accent"])
    root.option_add("*Menu.activeForeground", "#ffffff")

    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=c["bg"], foreground=c["fg"], indicatorbackground=c["field"],
                        indicatorforeground=c["fg"], bordercolor=c["border"], lightcolor=c["field"],
                        darkcolor=c["field"], focuscolor=c["bg"], padding=px(4), indicatormargin=px(4))
        style.map(name, background=[("active", c["bg"])], foreground=[("disabled", c["muted"])])
    try:
        _install_checkbutton(style, c)
    except Exception:
        pass            # останется стандартный флажок

    style.configure("TLabelframe", background=c["bg"], bordercolor=c["border"], lightcolor=c["border"],
                    darkcolor=c["border"], relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=c["bg"], foreground=c["fg"], font=bold)

    style.configure("TNotebook", background=c["bg"], bordercolor=c["border"], lightcolor=c["bg"],
                    darkcolor=c["bg"], tabmargins=(0, px(4), 0, 0))
    style.configure("TNotebook.Tab", background=c["btn"], foreground=c["muted"], padding=(px(18), px(9)),
                    bordercolor=c["border"], lightcolor=c["btn"], darkcolor=c["btn"], font=bold)
    style.map("TNotebook.Tab", background=[("selected", c["bg"]), ("active", c["btn_hover"])],
              foreground=[("selected", c["accent_text"])], lightcolor=[("selected", c["bg"])],
              darkcolor=[("selected", c["bg"])])

    style.configure("Treeview", background=c["field"], fieldbackground=c["field"], foreground=c["fg"],
                    bordercolor=c["border"], lightcolor=c["field"], darkcolor=c["field"], rowheight=px(32))
    style.configure("Treeview.Heading", background=c["btn"], foreground=c["fg"], relief="flat", font=bold,
                    padding=(px(8), px(6)), bordercolor=c["border"], lightcolor=c["btn"], darkcolor=c["btn"])
    style.map("Treeview", background=[("selected", c["accent"])], foreground=[("selected", "#ffffff")])
    style.map("Treeview.Heading", background=[("active", c["btn_hover"])])

    style.configure("TScrollbar", background=c["btn_press"], troughcolor=c["bg"], bordercolor=c["bg"],
                    lightcolor=c["btn_press"], darkcolor=c["btn_press"], arrowcolor=c["fg"], relief="flat",
                    arrowsize=px(14), gripcount=0)
    style.map("TScrollbar", background=[("active", c["muted"])], lightcolor=[("active", c["muted"])],
              darkcolor=[("active", c["muted"])])
    style.configure("TProgressbar", troughcolor=c["btn"], background=c["accent"], bordercolor=c["btn"],
                    lightcolor=c["accent"], darkcolor=c["accent"])
    style.configure("TSeparator", background=c["border"])

    style.configure("Title.TLabel", font=font(24, "bold"))
    style.configure("ViewerTitle.TLabel", font=font(16, "bold"))
    style.configure("Heading.TLabel", font=font(12, "bold"))
    style.configure("Number.TLabel", font=font(26, "bold"))
    style.configure("Muted.TLabel", foreground=c["muted"])
    style.configure("Success.TLabel", foreground=c["success"])
    style.configure("Warn.TLabel", foreground=c["warning"], font=font(12, "bold"))
    style.configure("Danger.TLabel", foreground=c["danger"])

    try:
        root.configure(background=c["bg"])
        root.option_add("*Toplevel.background", c["bg"])
    except Exception:
        pass
    for widget in list(_themed["canvas"]):
        try:
            widget.configure(bg=c["bg"])
        except Exception:
            _themed["canvas"].remove(widget)
    for widget in list(_themed["text"]):
        try:
            _style_text(widget)
        except Exception:
            _themed["text"].remove(widget)
    for button in list(_buttons):
        try:
            button.configure(bg=c["bg"])
            button.redraw()
        except Exception:
            _buttons.remove(button)


def _style_text(widget):
    colors = palette()
    widget.configure(bg=colors["field"], fg=colors["fg"], insertbackground=colors["fg"],
                     highlightbackground=colors["border"], highlightcolor=colors["accent"], font=font(10))


def make_canvas(parent, **options):
    canvas = tk.Canvas(parent, highlightthickness=0, bd=0, bg=palette()["bg"], **options)
    _themed["canvas"].append(canvas)
    canvas.bind("<Destroy>", lambda e: _themed["canvas"].remove(e.widget) if e.widget in _themed["canvas"] else None, add="+")
    return canvas


def make_text(parent, **options):
    widget = tk.Text(parent, wrap="word", relief="flat", highlightthickness=1, bd=0, padx=8, pady=6, **options)
    _style_text(widget)
    _themed["text"].append(widget)
    widget.bind("<Destroy>", lambda e: _themed["text"].remove(e.widget) if e.widget in _themed["text"] else None, add="+")
    return widget


def reveal(window, modal=False):
    """Показывает окно, когда оно уже собрано: без мерцания и «достройки» на глазах."""
    try:
        window.update_idletasks()
        window.deiconify()
        window.lift()
        if modal:
            window.wait_visibility()
            previous = safe_grab_current(window)
            window.grab_set()
            top = window.master.winfo_toplevel() if window.master is not None else None
            embedded = vars(top).get("_embedded_modal_frame") if top is not None else None
            if previous is not None and previous is embedded:
                def restore(event):
                    if event.widget is window:
                        try:
                            if previous.winfo_exists() and previous.winfo_viewable():
                                previous.grab_set()
                                previous.focus_set()
                        except tk.TclError:
                            pass
                window.bind("<Destroy>", restore, add="+")
    except tk.TclError:
        pass


_buttons = []
_measure_fonts = {}

BUTTON_STYLES = {
    "TButton": {"kind": "neutral", "padx": 16, "pady": 8, "bold": False, "size": 10, "anchor": "center"},
    "Icon.TButton": {"kind": "neutral", "padx": 12, "pady": 6, "bold": False, "size": 13, "anchor": "center"},
    "Accent.TButton": {"kind": "accent", "padx": 18, "pady": 8, "bold": True, "size": 10, "anchor": "center"},
    "Mark.TButton": {"kind": "neutral", "padx": 14, "pady": 11, "bold": True, "size": 10, "anchor": "w"},
    "MarkOn.TButton": {"kind": "success", "padx": 14, "pady": 11, "bold": True, "size": 10, "anchor": "w"},
    "PrivateOn.TButton": {"kind": "private", "padx": 14, "pady": 11, "bold": True, "size": 10, "anchor": "w"},
}


class Button(tk.Canvas):
    """Кнопка со скруглёнными углами (рисуется на холсте: быстро и без картинок-элементов темы)."""

    def __init__(self, parent, text="", command=None, style="TButton", state="normal", icon=None, **options):
        options.pop("takefocus", None)
        options.pop("width", None)
        super().__init__(parent, highlightthickness=0, bd=0, bg=palette()["bg"], cursor="hand2", **options)
        self._text, self._command = text, command
        self._icon = icon
        self._button_icon_key = None
        self._button_icon_ref = None
        self._style = style if style in BUTTON_STYLES else "TButton"
        self._enabled = state != "disabled"
        self._hover = self._pressed = False
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<Configure>", self._on_configure, add="+")
        self._last_size = None
        self._done_at = 0.0
        self._unpress_job = None
        self.bind("<Destroy>", self._dispose_button, add="+")
        _buttons.append(self)
        self._fit()

    def _dispose_button(self, event):
        if event.widget is not self:
            return
        if self in _buttons:
            _buttons.remove(self)
        if self._unpress_job is not None:
            try:
                self.after_cancel(self._unpress_job)
            except tk.TclError:
                pass
            self._unpress_job = None

    # --- совместимость с ttk.Button ---
    def config(self, cnf=None, **options):
        if "icon" in options:
            self._icon = options.pop("icon")
        if "text" in options:
            self._text = options.pop("text")
        if "command" in options:
            self._command = options.pop("command")
        if "style" in options:
            style = options.pop("style")
            self._style = style if style in BUTTON_STYLES else "TButton"
        if "state" in options:
            self._enabled = options.pop("state") != "disabled"
            try:
                super().configure(cursor="hand2" if self._enabled else "arrow")
            except tk.TclError:
                pass
        options.pop("takefocus", None)
        if options:
            super().configure(**options)
        self._fit()
        self.redraw()

    configure = config

    def invoke(self):
        if self._enabled and self._command:
            self._command()

    # --- внутреннее ---
    def _look(self):
        return BUTTON_STYLES[self._style]

    def _fit(self):
        look = self._look()
        face = font(look["size"], "bold" if look["bold"] else "normal")
        text_w, line_h = len(self._text) * 8, 20
        if tkfont is not None:
            try:
                measure = _measure_fonts.get(face)
                if measure is None:
                    measure = _measure_fonts[face] = tkfont.Font(font=face)
                text_w, line_h = measure.measure(self._text), measure.metrics("linespace")
            except Exception:
                pass
        try:
            super().configure(width=text_w + 2 * px(look["padx"]) + (px(24) if self._icon else 0), height=max(line_h, px(16) if self._icon else 0) + 2 * px(look["pady"]))
        except tk.TclError:
            pass

    def redraw(self):
        try:
            self.delete("all")
            colors, look = palette(), self._look()
            w = max(int(self.winfo_width()), int(self.cget("width")))
            h = max(int(self.winfo_height()), int(self.cget("height")))
            kind = look["kind"]
            if not self._enabled:
                fill, text_color = colors["btn_disabled"], colors["muted"]
            elif kind == "accent":
                fill = colors["accent_press"] if self._pressed else colors["accent_hover"] if self._hover else colors["accent"]
                text_color = "#ffffff"
            elif kind in ("success", "private"):
                fill = colors["success"] if kind == "success" else colors["badge_private"]
                text_color = "#ffffff"
            else:
                fill = colors["btn_press"] if self._pressed else colors["btn_hover"] if self._hover else colors["btn"]
                text_color = colors["fg"]
            round_rect(self, 1, 1, w - 1, h - 1, min(h // 2, px(14)), fill=fill, outline="")
            face = font(look["size"], "bold" if look["bold"] else "normal")
            if self._icon:
                from .icons import outline_image
                size = px(16)
                key = (self._icon, size, text_color)
                if self._button_icon_key != key:
                    self._button_icon_ref = outline_image(*key)
                    self._button_icon_key = key
                if look["anchor"] == "w":
                    start = px(look["padx"])
                else:
                    measure = _measure_fonts.get(face)
                    text_w = measure.measure(self._text) if measure else len(self._text) * px(7)
                    start = (w - text_w - size - px(6)) // 2
                self.create_image(start + size / 2, h // 2, image=self._button_icon_ref)
                self.create_text(start + size + px(6), h // 2, text=self._text, fill=text_color, font=face, anchor="w")
            elif look["anchor"] == "w":
                self.create_text(px(look["padx"]), h // 2, text=self._text, fill=text_color, font=face, anchor="w")
            else:
                self.create_text(w // 2, h // 2, text=self._text, fill=text_color, font=face, anchor="center")
        except tk.TclError:
            pass

    def _log(self, what, event):
        debug_text(f"button {self._text!r}: {what} x={getattr(event, 'x', None)} y={getattr(event, 'y', None)} "
                   f"state={getattr(event, 'state', None)} mode={getattr(event, 'mode', None)} "
                   f"pressed={self._pressed} enabled={self._enabled}")

    def _inside(self, event):
        """Курсор над кнопкой? Берём настоящее положение указателя: координаты в событии на Mac при щелчке по
        сенсорной панели бывают неточными."""
        try:
            x = self.winfo_pointerx() - self.winfo_rootx()
            y = self.winfo_pointery() - self.winfo_rooty()
        except Exception:
            x, y = event.x, event.y
        return -2 <= x <= self.winfo_width() + 2 and -2 <= y <= self.winfo_height() + 2

    def _on_configure(self, event):
        size = (event.width, event.height)          # перерисовываем только при реальном изменении размера
        if size != self._last_size:
            self._last_size = size
            self.redraw()

    def _on_enter(self, event):
        self._log("enter", event)
        changed = not self._hover
        self._hover = True
        if not (getattr(event, "state", 0) or 0) & 0x0100 and self._pressed:   # кнопка мыши не зажата
            self._pressed, changed = False, True
        if changed:
            self.redraw()

    def _on_leave(self, event):
        # Нажатие не отменяем: на Mac событие «курсор ушёл» иногда приходит прямо между нажатием и отпусканием.
        self._log("leave", event)
        if self._hover:
            self._hover = False
            self.redraw()

    def _on_press(self, event):
        self._log("press", event)
        _PRESS["key"] = (getattr(event, "serial", None), getattr(event, "time", None))
        _PRESS["button_at"] = time.monotonic()
        if not self._enabled:
            return
        if is_mac() and time.monotonic() - self._done_at < 0.15:
            return          # повторный щелчок, пришедший, пока выполнялось действие (окно открывалось), — не нужен
        self._pressed = self._hover = True
        self.redraw()
        if is_mac():
            # На Mac щелчок по сенсорной панели без малейшего движения не давал отпускания в кнопке, поэтому
            # действие выполняется сразу при нажатии, как это и ощущается на панели.
            try:
                self._unpress_job = self.after(140, self._unpress)
            except tk.TclError:
                pass
            try:
                self.invoke()
            finally:
                self._done_at = time.monotonic()

    def _unpress(self):
        self._unpress_job = None
        self._pressed = False
        self.redraw()

    def _on_release(self, event):
        self._log("release", event)
        was_pressed, self._pressed = self._pressed, False
        self.redraw()
        if is_mac():
            return                                   # действие уже выполнено при нажатии
        if was_pressed and self._enabled and self._inside(event):
            self.invoke()


_PRESS = {"key": None}


def modal_allows_pointer(root, widget):
    """Fallback pointer routing must not bypass the application's embedded grab."""
    frame = vars(root).get("_embedded_modal_frame")
    if frame is None:
        return True
    # Native nested dialogs use their own grab; combobox popdowns are children of the combo.
    try:
        grab = safe_grab_current(root)
        if grab is not None and grab is not frame:
            frame = grab
    except (AttributeError, tk.TclError):
        pass
    node = widget
    while node is not None:
        if node is frame:
            return True
        node = getattr(node, "master", None)
    return False


def route_click(root, event):
    """Запасной путь для Mac: если нажатие не дошло до самой кнопки (событие ушло другому элементу), находим кнопку
    по положению курсора и нажимаем её. Нажатие, которое кнопка уже обработала сама, повторно не выполняется."""
    if (getattr(event, "serial", None), getattr(event, "time", None)) == _PRESS["key"]:
        return
    try:
        x, y = root.winfo_pointerxy()
        widget = safe_containing(root, x, y)
    except Exception:
        return
    if isinstance(widget, Button) and modal_allows_pointer(root, widget):
        widget._on_press(event)


_INVOKE_CLASSES = {"TButton", "Button", "TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton"}


class MacClickWatcher:
    """Страховка для Mac: Tk 8.6 на тачпаде иногда вообще не доставляет нажатие, если курсор не двигался (в журнале
    видны лишь «вошёл/вышел» без нажатия). Поэтому мы сами следим за счётчиком нажатий левой кнопки в системе
    (CoreGraphics). Если нажатие произошло, а Tk за короткое время не сообщил о нём ни одному элементу, находим элемент
    под курсором и выполняем щелчок сами. Если Tk всё доставил — ничего не делаем, двойных срабатываний нет."""

    POLL_MS = 25
    WAIT_MS = 70

    def __init__(self, root, counter=None):
        self.root = root
        self.counter = counter or self._system_counter()
        self.enabled = self.counter is not None
        if not self.enabled:
            return
        self.last_count = self.counter()
        self.prev_tick = time.monotonic()
        root.bind_all("<ButtonPress-1>", self._seen, add="+")
        root.after(self.POLL_MS, self.tick)

    @staticmethod
    def _system_counter():
        try:
            import ctypes
            lib = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
            function = lib.CGEventSourceCounterForEventType
            function.restype = ctypes.c_uint32
            function.argtypes = [ctypes.c_int32, ctypes.c_int32]
            function(0, 1)                                    # 0 — состояние сеанса, 1 — нажатие левой кнопки
            return lambda: function(0, 1)
        except Exception:
            return None

    def _seen(self, _event):
        _PRESS["any_at"] = time.monotonic()                   # Tk доставил нажатие хоть кому-то

    def tick(self):
        try:
            count = self.counter()
            if count != self.last_count:
                self.last_count = count
                since = self.prev_tick - 0.03
                self.root.after(self.WAIT_MS, lambda: self.check(since))
            self.prev_tick = time.monotonic()
            self.root.after(self.POLL_MS, self.tick)
        except tk.TclError:
            pass                                              # окно закрыто

    def check(self, since):
        if _PRESS.get("any_at", 0.0) >= since or _PRESS.get("button_at", 0.0) >= since:
            return                                            # Tk справился сам
        try:
            if safe_focus_displayof(self.root) is None:
                return                                        # щелчок, скорее всего, пришёл в другую программу
            x, y = self.root.winfo_pointerxy()
            if self._activate_popdown(x, y):
                return                                        # выбран пункт выпадающего списка
            widget = safe_containing(self.root, x, y)
            if widget is None or not modal_allows_pointer(self.root, widget):
                return
            grab = safe_grab_current(self.root)
            if grab is not None and str(grab.winfo_toplevel()) != str(widget.winfo_toplevel()):
                return                                        # открыто модальное окно: остальные кнопки заблокированы
        except (tk.TclError, KeyError):
            return
        if self._activate(widget, x, y):
            debug_text(f"watcher: нажатие не дошло до Tk, выполнено по положению курсора ({x},{y}) widget={widget}")

    def _activate_popdown(self, x, y):
        """Тап по пункту выпадающего списка (Combobox): Tk на тачпаде Mac не присылает ни нажатие, ни движение,
        поэтому пункт не выбирается, пока мышь не сдвинули. Выбираем пункт под курсором сами."""
        try:
            call = self.root.tk.call
            path = str(call("winfo", "containing", x, y))
            if not path.endswith(".popdown.f.l"):
                return False
            rx, ry = x - int(call("winfo", "rootx", path)), y - int(call("winfo", "rooty", path))
            index = int(call(path, "index", f"@{rx},{ry}"))
            call(path, "selection", "clear", 0, "end")
            call(path, "selection", "set", index)
            call(path, "activate", index)
            call("ttk::combobox::LBSelected", path)
            debug_text(f"watcher: тап по списку выполнен, пункт {index}")
            return True
        except (tk.TclError, ValueError, AttributeError):
            return False

    def _activate(self, widget, x, y):
        """Выполнить потерянный щелчок так, как его выполнил бы сам Tk. Возвращает True, если что-то сделано."""
        if isinstance(widget, Button):
            widget._on_press(SimpleEvent(x=x - widget.winfo_rootx(), y=y - widget.winfo_rooty()))
            return True
        try:
            kind = widget.winfo_class()
            rx, ry = x - widget.winfo_rootx(), y - widget.winfo_rooty()
            if kind == "TNotebook":                                   # ярлычки вкладок
                index = widget.index(f"@{rx},{ry}")
                if widget.tab(index, "state") == "disabled":
                    return False
                widget.select(index)
                return True
            if kind == "Treeview":                                    # строки списка (например, список выгрузок)
                row = widget.identify_row(ry)
                if row:
                    widget.selection_set(row)
                    widget.focus(row)
                    widget.focus_set()
                    return True
                return False
            if kind in _INVOKE_CLASSES and hasattr(widget, "invoke"):
                disabled = widget.instate(["disabled"]) if hasattr(widget, "instate") else str(widget.cget("state")) == "disabled"
                if disabled:
                    return False
                widget.invoke()
                return True
            if kind in ("TEntry", "Entry", "TCombobox", "Text", "Spinbox", "TSpinbox"):
                widget.focus_set()
                if kind == "TCombobox":
                    widget.event_generate("<ButtonPress-1>", x=rx, y=ry)
                    widget.event_generate("<ButtonRelease-1>", x=rx, y=ry)
                return True
            if kind == "Canvas":                                      # просмотр фото (стрелки), карточки галереи
                widget.event_generate("<Motion>", x=rx, y=ry)        # чтобы Tk определил, какой элемент под курсором
                widget.event_generate("<ButtonPress-1>", x=rx, y=ry)
                widget.event_generate("<ButtonRelease-1>", x=rx, y=ry)
                return True
            if kind in ("Label", "TLabel", "Frame", "TFrame") and (widget.bind("<Button-1>") or widget.bind("<ButtonPress-1>")):
                widget.event_generate("<ButtonPress-1>", x=rx, y=ry)
                widget.event_generate("<ButtonRelease-1>", x=rx, y=ry)
                return True
        except (tk.TclError, AttributeError, ValueError):
            pass
        return False


class SimpleEvent:
    def __init__(self, x=0, y=0):
        self.x, self.y, self.state, self.mode, self.serial, self.time = x, y, 0, None, None, None


def install_combobox_tap_fix(root):
    """Тап по пункту списка Combobox: стандартный Tk выбирает пункт только после движения мыши (Motion),
    поэтому тап без движения подтверждает старое значение. Выбираем пункт под курсором при отпускании кнопки."""
    try:
        root.tk.eval("""
bind ComboboxListbox <ButtonRelease-1> {
    if {%x >= 0 && %y >= 0 && %x < [winfo width %W] && %y < [winfo height %W]} {
        %W selection clear 0 end
        %W selection set @%x,%y
        %W activate @%x,%y
    }
    ttk::combobox::LBSelected %W
}""")
    except tk.TclError:
        pass


def install_click_router(root):
    if is_mac():
        install_combobox_tap_fix(root)
        root.bind_all("<ButtonPress-1>", lambda event: route_click(root, event), add="+")
        root._click_watcher = MacClickWatcher(root)


def open_path(path):
    try:
        if os.name == "nt":
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def open_url(url):
    try:
        webbrowser.open(url)
    except Exception:
        pass


def tooltip_position(anchor, size, bounds, prefer_left=False, gap=6):
    """Position a measured tooltip inside its owner window, without covering its anchor if possible."""
    ax, ay, aw, ah = anchor
    width, height = size
    left, top, right, bottom = bounds
    if prefer_left and ax - gap - width >= left:
        x, y = ax - gap - width, ay + (ah - height) // 2
    elif prefer_left and ax + aw + gap + width <= right:
        x, y = ax + aw + gap, ay + (ah - height) // 2
    else:
        x, y = ax + 12, ay + ah + gap
        if x + width > right:
            x = ax - gap - width if ax - gap - width >= left else right - width
        if y + height > bottom:
            y = ay - gap - height
    return (max(left, min(x, right - width)), max(top, min(y, bottom - height)))


class Tooltip:
    """Всплывающая подсказка при наведении, с учётом границ окна."""

    def __init__(self, widget, text, *, prefer_left=False):
        self.widget, self.text, self.tip = widget, text, None
        self.prefer_left = prefer_left
        self.enabled = True
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def show(self, _event=None):
        if not self.enabled or self.tip or not self.text:
            return
        top = self.widget.winfo_toplevel()
        tx, ty = top.winfo_rootx(), top.winfo_rooty()
        margin, gap = px(4), px(6)
        bounds = (tx + margin, ty + margin, tx + top.winfo_width() - margin,
                  ty + top.winfo_height() - margin)
        # Keep the popup within the owning client area, including maximized windows.
        # This also avoids assumptions about the primary monitor's origin or DPI.
        wrap = max(1, min(px(360), bounds[2] - bounds[0] - 2 * px(10) - 2))
        embedded = is_mac()
        # A native popup on Mac may steal focus. Preserve the existing in-window label.
        if not embedded:
            self.tip = tk.Toplevel(self.widget)
            self.tip.withdraw()
            self.tip.wm_overrideredirect(True)
        label = tk.Label(top if embedded else self.tip, text=self.text, justify="left", wraplength=wrap,
                         bg="#2b2b2b", fg="#ffffff", padx=px(10), pady=px(6), relief="flat", font=font(9))
        if embedded:
            self.tip = label
        else:
            label.pack()
        label.update_idletasks()
        if self.tip is None:
            return
        anchor = (self.widget.winfo_rootx(), self.widget.winfo_rooty(),
                  self.widget.winfo_width(), self.widget.winfo_height())
        x, y = tooltip_position(anchor, (label.winfo_reqwidth(), label.winfo_reqheight()), bounds,
                                prefer_left=self.prefer_left, gap=gap)
        if embedded:
            label.place(x=x - tx, y=y - ty)
            label.lift()
        else:
            self.tip.wm_geometry(f"+{x}+{y}")
            self.tip.deiconify()

    def hide(self, _event=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


def warn_badge(parent, message_key, title_key="warn.title", **values):
    """Маленький значок «!» с подсказкой; по щелчку открывает полный текст."""
    from tkinter import messagebox
    label = ttk.Label(parent, text="⚠", style="Warn.TLabel", cursor="hand2")
    text = t(message_key, **values)
    Tooltip(label, text, prefer_left=True)
    label.bind("<Button-1>", lambda _e: messagebox.showinfo(t(title_key), text, parent=parent.winfo_toplevel()))
    return label


class Card(ttk.LabelFrame):
    """Карточка-раздел (рамка с заголовком). Содержимое добавляется как обычно."""

    def __init__(self, parent, text="", padding=14, **options):
        pad = px(padding) if isinstance(padding, (int, float)) else padding
        super().__init__(parent, text=text, padding=pad, **options)


class ScrollableFrame(ttk.Frame):
    """Контейнер с вертикальной прокруткой (полоса справа + колёсико)."""

    def __init__(self, parent, padding=16, *, responsive=False):
        super().__init__(parent)
        self.responsive = responsive
        self._wrap_limits = {}
        self.hbar = None
        if responsive:
            self.hbar = ttk.Scrollbar(self, orient="horizontal")
        self.canvas = make_canvas(self)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        if self.hbar is not None:
            self.hbar.configure(command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=self.hbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas, padding=padding)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self._width = 0
        self._job = None
        self._region_job = None
        self.body.bind("<Configure>", self._schedule_region)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        register_scroll_canvas(self.canvas)
        self.bind("<Destroy>", self._cancel_layout, add="+")

    def _cancel_layout(self, event):
        if event.widget is not self:
            return
        for job in (self._job, self._region_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._job = self._region_job = None

    def _schedule_region(self, _event=None):
        """Пересчёт области прокрутки объединяем: при показе вкладки событий Configure приходят пачкой."""
        if self._region_job is None:
            self._region_job = self.after(15, self._update_region)

    def _update_region(self):
        self._region_job = None
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            if self.responsive and self._width:
                self._fit_body()
        except tk.TclError:
            pass

    def _on_canvas_configure(self, event):
        """Подгоняем ширину содержимого не на каждый пиксель растягивания окна, а один раз после паузы."""
        self._width = event.width
        if self._job is None:
            self._job = self.after(20, self._apply_width)

    def _apply_width(self):
        self._job = None
        try:
            if self.responsive:
                self._fit_body()
            else:
                self.canvas.itemconfigure(self._window, width=self._width)
        except tk.TclError:
            pass

    def _fit_body(self):
        if self._width <= 1:
            return
        def adapt(widget):
            for child in widget.winfo_children():
                if isinstance(child, ttk.Label):
                    try:
                        wrap = int(child.cget("wraplength") or 0)
                    except (TypeError, ValueError):
                        wrap = 0
                    limit = self._wrap_limits.setdefault(str(child), wrap)
                    if limit >= 300:
                        target = min(limit, max(px(240), self._width - px(110)))
                        if wrap != target:
                            child.configure(wraplength=target)
                adapt(child)
        adapt(self.body)
        requested = self.body.winfo_reqwidth()
        content = max(self._width, requested)
        # In a very narrow window keep all controls reachable instead of clipping them.
        if content > self._width + 2:
            if not self.hbar.winfo_manager():
                self.hbar.pack(side="bottom", fill="x", before=self.canvas)
        elif self.hbar.winfo_manager():
            self.hbar.pack_forget()
            self.canvas.xview_moveto(0)
        self.canvas.itemconfigure(self._window, width=content)


def fit_window(window, width, height, top_margin=10):
    """Окно не выше экрана (запас под панель задач): удобно при масштабе Windows 125–150 %."""
    screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
    width = min(round(width * UI_ZOOM["value"]), screen_w - 60)
    height = min(round(height * UI_ZOOM["value"]), screen_h - (210 if is_mac() else 150))
    top = max(top_margin, 40) if is_mac() else top_margin           # на Mac сверху строка меню
    window.geometry(f"{width}x{height}+{max(0, (screen_w - width) // 2)}+{top}")


_SMOOTH = {}


def smooth_scroll(canvas, pixels):
    """Плавная прокрутка: накапливаем расстояние и проезжаем его за несколько кадров.
    Остаток меньше пикселя не теряется, а копится до следующего события (так работает сенсорная панель ноутбука)."""
    state = _SMOOTH.setdefault(str(canvas), {"left": 0.0, "job": None})
    state["left"] += pixels
    if state["job"] is None and abs(state["left"]) >= 1.0:
        _smooth_tick(canvas, state)


def _smooth_tick(canvas, state):
    state["job"] = None
    left = state["left"]
    if abs(left) < 1.0:
        return
    step = int(left * 0.3)
    if step == 0:
        step = 1 if left > 0 else -1
    state["left"] -= step
    try:
        region = str(canvas.cget("scrollregion")).split()
        total = float(region[3]) - float(region[1]) if len(region) == 4 else 0.0
        top, bottom = canvas.yview()
        if total <= 0:
            state["left"] = 0.0
            return
        current = round(top * total)
        limit = max(0.0, total - (bottom - top) * total)
        target = min(max(current + step, 0), limit)
        if abs(target - current) < 0.5:                 # дошли до края
            state["left"] = 0.0
            return
        canvas.yview_moveto(target / total)
        state["job"] = canvas.after(12, lambda: _smooth_tick(canvas, state))
    except (tk.TclError, ValueError):
        state["left"] = 0.0


def _self_scrolling_types():
    kinds = []
    for module, name in ((ttk, "Treeview"), (tk, "Text"), (tk, "Listbox"), (ttk, "Scrollbar"), (tk, "Scrollbar")):
        kind = getattr(module, name, None)
        if isinstance(kind, type):
            kinds.append(kind)
    return tuple(kinds)


def find_scroll_canvas(widget, x_root, y_root):
    """Какую область прокручивать. Сначала ту, над которой курсор. Если курсор над чем-то, что не входит в область
    прокрутки (поле между вкладками, рамка, подпись у края), берём прокручиваемую область этого же окна, чтобы листать
    можно было с любой точки окна. Списки, текстовые поля и полосы прокрутки прокручиваются сами."""
    if widget is None:
        return None
    if isinstance(widget, _self_scrolling_types()):
        return None
    node = widget
    while node is not None:
        if node in SCROLL_CANVASES:
            return node
        node = getattr(node, "master", None)
    try:
        top = str(widget.winfo_toplevel())
    except (AttributeError, tk.TclError):
        return None
    best, best_area = None, -1
    for canvas in list(SCROLL_CANVASES):
        try:
            if str(canvas.winfo_toplevel()) != top or not canvas.winfo_viewable():
                continue
            left, upper = canvas.winfo_rootx(), canvas.winfo_rooty()
            width, height = canvas.winfo_width(), canvas.winfo_height()
        except (AttributeError, tk.TclError):
            continue
        if left <= x_root < left + width and upper <= y_root < upper + height:
            return canvas
        if width * height > best_area:
            best, best_area = canvas, width * height
    return best


def touchpad_deltas(root, event):
    """Tk 8.7/9: сенсорная панель присылает событие TouchpadScroll, а не MouseWheel. Возвращает (dx, dy) в пикселях
    (dy > 0 — содержимое едет вниз, то есть листаем вверх) или None, если расшифровать не удалось."""
    try:
        parts = root.tk.splitlist(root.tk.call("tk::PreciseScrollDeltas", event.delta))
        return float(parts[0]), float(parts[1])
    except Exception:
        return None


def install_wheel(root):
    """Колёсико мыши и сенсорная панель прокручивают область, над которой стоит курсор (а если курсор над границей
    или подписью — прокручиваемую область этого окна)."""
    if os.environ.get("BATCHMOUSE_DEBUG_KEYS"):
        try:
            debug_text(f"tk patchlevel={root.tk.call('info', 'patchlevel')} platform={sys.platform}")
        except Exception:
            pass

    def under_pointer(event):
        try:
            x, y = root.winfo_pointerxy()           # настоящее положение курсора: координаты в событии бывают неточными
        except Exception:
            x, y = getattr(event, "x_root", 0), getattr(event, "y_root", 0)
        try:
            return safe_containing(event.widget, x, y), x, y
        except (KeyError, AttributeError, tk.TclError):
            return None, x, y                        # курсор вне окон программы

    def handler(event, notches=None):
        widget, x, y = under_pointer(event)
        if not modal_allows_pointer(root, widget):
            return "break"
        canvas = find_scroll_canvas(widget, x, y)
        debug_wheel(event, notches, f"widget={widget} canvas={canvas}")
        if canvas is None:
            return None
        value = wheel_notches(event) if notches is None else notches
        smooth_scroll(canvas, -value * px(110))
        return "break"

    def touchpad(event):
        widget, x, y = under_pointer(event)
        if not modal_allows_pointer(root, widget):
            return "break"
        canvas = find_scroll_canvas(widget, x, y)
        deltas = touchpad_deltas(root, event)
        debug_wheel(event, None, f"touchpad deltas={deltas} widget={widget} canvas={canvas}")
        if canvas is None or deltas is None:
            return None
        pixels = -deltas[1]
        smooth_scroll(canvas, pixels)
        return "break"

    root.bind_all("<MouseWheel>", handler)
    try:
        root.bind_all("<TouchpadScroll>", touchpad)
    except tk.TclError:                          # Tk 8.6 такого события не знает: там сенсорная панель шлёт MouseWheel
        pass
    if sys.platform.startswith("linux"):       # в Linux колёсико приходит как кнопки 4 и 5
        root.bind_all("<Button-4>", lambda e: handler(e, 1.0))
        root.bind_all("<Button-5>", lambda e: handler(e, -1.0))


def register_scroll_canvas(canvas, increment=1):
    canvas.configure(yscrollincrement=increment)
    SCROLL_CANVASES.add(canvas)
    def dispose(event):
        SCROLL_CANVASES.discard(event.widget)
        state = _SMOOTH.pop(str(event.widget), None)
        if state and state["job"] is not None:
            try:
                canvas.after_cancel(state["job"])
            except tk.TclError:
                pass
    canvas.bind("<Destroy>", dispose, add="+")


class UndoStack:
    """История значений текстового поля для Ctrl+Z / Ctrl+Y. Быстрый набор склеивается в один шаг."""

    def __init__(self, var):
        self.var = var
        self.values = [var.get()]
        self.index = 0
        self.last_time = 0.0
        self.applying = False
        var.trace_add("write", self._changed)

    def _changed(self, *_):
        if self.applying:
            return
        value = self.var.get()
        if value == self.values[self.index]:
            return
        now = time.monotonic()
        self.values = self.values[:self.index + 1]
        if now - self.last_time < 0.8 and len(self.values) > 1:
            self.values[-1] = value
        else:
            self.values.append(value)
        self.index = len(self.values) - 1
        self.last_time = now

    def _apply(self, widget):
        self.applying = True
        try:
            self.var.set(self.values[self.index])
        finally:
            self.applying = False
        try:
            widget.icursor("end")
        except tk.TclError:
            pass
        self.last_time = 0.0

    def reset(self):
        self.values = [self.var.get()]
        self.index = 0
        self.last_time = 0.0

    def undo(self, widget):
        if self.index > 0:
            self.index -= 1
            self._apply(widget)

    def redo(self, widget):
        if self.index < len(self.values) - 1:
            self.index += 1
            self._apply(widget)


def track_undo(var):
    """Включает Ctrl+Z / Ctrl+Y для поля ввода, связанного с этой переменной."""
    UNDO_STACKS[str(var)] = UndoStack(var)
    return var


def install_clipboard_hotkeys(root):
    """Копировать/вставить/вырезать/выделить всё/отменить работают в любой раскладке (Ctrl; на Mac — Command)."""
    latin = {"c", "v", "x", "z", "y"}

    def handler(event):
        debug_key(event, "shortcut")
        widget = event.widget
        if not isinstance(widget, (tk.Entry, ttk.Entry, ttk.Combobox, tk.Text)):
            return None
        codes = keycodes()
        code = key_code(event)
        clipboard = {codes["c"]: "<<Copy>>", codes["v"]: "<<Paste>>", codes["x"]: "<<Cut>>"}
        is_text = isinstance(widget, tk.Text)
        readonly = False
        if not is_text:
            try:
                readonly = str(widget.cget("state")) in ("readonly", "disabled")
            except tk.TclError:
                pass
        is_latin = event.keysym.lower() in latin
        if code == codes["a"] and not readonly:              # выделить всё
            try:
                if is_text:
                    widget.tag_add("sel", "1.0", "end-1c")
                    widget.mark_set("insert", "end-1c")
                else:
                    widget.select_range(0, "end")
                    widget.icursor("end")
            except tk.TclError:
                pass
            return "break"
        if code in (codes["z"], codes["y"]) and not readonly:
            redo = code == codes["y"] or bool(event.state & 0x1)
            if is_text:
                if is_latin:
                    return None                               # Tk сам обработает латиницу
                try:
                    widget.edit_redo() if redo else widget.edit_undo()
                except tk.TclError:
                    pass
                return "break"
            stack = UNDO_STACKS.get(str(widget.cget("textvariable")))
            if stack:
                stack.redo(widget) if redo else stack.undo(widget)
            return "break"
        virtual = clipboard.get(code)
        if virtual and not is_latin:                          # латиницу уже обработал сам Tk
            widget.event_generate(virtual)
            return "break"
        return None

    root.bind_all(shortcut_sequence(), handler)


def rounded_card_photo(width, height, radius, fill, outline=None, shadow=0, shadow_alpha=46, scale=3):
    """Готовая картинка карточки нужного размера: скруглённые углы, рамка и мягкая тень вокруг."""
    full_w, full_h = width + 2 * shadow, height + 2 * shadow
    layer = Image.new("RGBA", (full_w * scale, full_h * scale), (0, 0, 0, 0))
    box = (shadow * scale, shadow * scale, (shadow + width) * scale - 1, (shadow + height) * scale - 1)
    if shadow:
        glow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        offset = max(1, shadow // 2) * scale
        ImageDraw.Draw(glow).rounded_rectangle((box[0], box[1] + offset, box[2], box[3] + offset),
                                               radius=radius * scale, fill=(0, 0, 0, shadow_alpha))
        layer = Image.alpha_composite(layer, glow.filter(ImageFilter.GaussianBlur(max(1.0, shadow * scale / 2.2))))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius * scale, fill=fill, outline=outline,
                                            width=scale if outline else 0)
    return ImageTk.PhotoImage(layer.resize((full_w, full_h), Image.Resampling.LANCZOS))
