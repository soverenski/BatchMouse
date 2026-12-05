"""Галерея фотоархива и большое окно просмотра."""
import hashlib
import queue
import re
import sys
import time
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageOps, ImageTk

try:  # нужен для HEIC-фото
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:
    pass

from publisher.i18n import t
from .icons import outline_image
from .modal import is_descendant
from publisher.paths import data_dir
from .base import (safe_grab_current, Button, ScrollableFrame, UI_ZOOM, UNDO_STACKS, Tooltip, command_mask, fit_window, font, key_code,
                   keycodes, make_canvas, make_text, palette, px, register_scroll_canvas, reveal, round_rect,
                   rounded_card_photo, touchpad_deltas, track_undo, wheel_notches)

PAGE_SIZE = 120
THUMB_SIZE = (180, 135)
THUMB_WORKERS = 4
THUMB_CACHE = data_dir() / "thumbnails"

try:
    import tkinter.font as tkfont
except Exception:   # pragma: no cover
    tkfont = None


def rounded_pil(image, radius, scale=3):
    """Скругляет углы картинки (с гладкими краями) и возвращает RGBA."""
    image = image.convert("RGBA")
    mask = Image.new("L", (image.width * scale, image.height * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=radius * scale, fill=255)
    image.putalpha(mask.resize(image.size, Image.Resampling.LANCZOS))
    return image


def load_rounded_thumbnail(path):
    """Миниатюра из кэша (или создаётся) со скруглёнными углами; None, если файл не открылся."""
    cache_path = create_or_get_thumbnail(path)
    if not cache_path:
        return None
    try:
        with Image.open(cache_path) as source:
            return rounded_pil(source.copy(), px(12))
    except Exception:
        return None


def short_date(value):
    """'2026-11-15T08:00:00Z' -> '15.11'"""
    try:
        return f"{value[8:10]}.{value[5:7]}"
    except Exception:
        return ""


def thumbnail_cache_path(source_path):
    """Имя файла кэша меняется, если исходный файл изменился."""
    path = Path(source_path)
    stat = path.stat()
    identity = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{THUMB_SIZE[0]}x{THUMB_SIZE[1]}"
    key = hashlib.sha256(identity.encode("utf-8", errors="replace")).hexdigest()
    return THUMB_CACHE / f"{key}.jpg"


def create_or_get_thumbnail(source_path):
    """Создаёт маленький JPEG в кэше; оригиналы не изменяются."""
    try:
        cache_path = thumbnail_cache_path(source_path)
        if cache_path.is_file():
            return cache_path
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = cache_path.with_suffix(f".{threading.get_ident()}.tmp.jpg")
        with Image.open(source_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
            image.save(temporary_path, "JPEG", quality=86, optimize=True)
        try:
            temporary_path.replace(cache_path)
        except OSError:
            if not cache_path.exists():
                raise
            temporary_path.unlink(missing_ok=True)
        return cache_path
    except Exception:
        return None


def compute_view(iw, ih, cw, ch, zoom, cx, cy):
    """Какая часть изображения видна в окне при данном масштабе.
    Возвращает (cx, cy, box, позиция, размер): box — область исходника, позиция/размер — куда её рисовать."""
    vw, vh = cw / zoom, ch / zoom
    cx = iw / 2 if vw >= iw else min(max(cx, vw / 2), iw - vw / 2)
    cy = ih / 2 if vh >= ih else min(max(cy, vh / 2), ih - vh / 2)
    x0, y0 = cx - vw / 2, cy - vh / 2
    rx0, ry0 = max(0.0, x0), max(0.0, y0)
    rx1, ry1 = min(float(iw), x0 + vw), min(float(ih), y0 + vh)
    size = (max(1, round((rx1 - rx0) * zoom)), max(1, round((ry1 - ry0) * zoom)))
    position = (round((rx0 - x0) * zoom), round((ry0 - y0) * zoom))
    return cx, cy, (rx0, ry0, rx1, ry1), position, size


def zoom_about(zoom, cx, cy, new_zoom, px, py, cw, ch):
    """Новый центр так, чтобы точка под курсором (px, py) осталась на месте."""
    ix = cx + (px - cw / 2) / zoom
    iy = cy + (py - ch / 2) / zoom
    return ix - (px - cw / 2) / new_zoom, iy - (py - ch / 2) / new_zoom


class PhotoViewer:
    """Большое окно просмотра: листание, масштаб, отметки и правка названия прямо в нём."""
    ZOOM_STEP = 1.25
    MAX_ZOOM = 8.0

    def __init__(self, gallery, ids, index, *, shell=None):
        self.gallery = gallery
        self.shell = shell
        self.db = gallery.db
        self.ids = list(ids)
        self.index = index
        self.row = None
        self.image = None
        self.photo = None
        self.zoom = self.fit_zoom = 1.0
        self.cx = self.cy = 0.0
        self.drag = None
        self.cache = {}
        self.closed = False
        self.last_nav = 0.0
        self.hover_zone = 0
        self.arrow_cache = {}
        self.status_images = {}
        self.loaded_title = self.loaded_desc = ""
        self.controls_window = None
        self.loader = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prefetch")

        self.win = ttk.Frame(shell.modal.body) if shell else tk.Toplevel(gallery.window)
        if not shell:
            self.win.withdraw()
            fit_window(self.win, 1400, 900)
            self.win.minsize(900, 560)
            self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.publish_var = tk.BooleanVar()
        self.private_var = tk.BooleanVar()
        self.position = tk.StringVar()
        self.filename_text = tk.StringVar()
        self.path_info = tk.StringVar()
        self.zoom_text = tk.StringVar()
        self.banner_text = tk.StringVar()
        self.title_var = track_undo(tk.StringVar())
        self._build()
        if shell:
            self._key_binding = shell.root.bind("<Key>", self._embedded_key, add="+")
        else:
            self.win.bind("<Key>", self.on_key)
            reveal(self.win)
            self.win.focus_force()
        self._show_job = self.win.after(60, self._initial_show)

    def _initial_show(self):
        self._show_job = None
        self.show(self.index)

    def _embedded_key(self, event):
        card = self.shell.modal
        if (self.closed or self.shell.viewer is not self or card is None
                or safe_grab_current(self.shell.root) != card.frame
                or not is_descendant(event.widget, card.frame)):
            return None
        # Buttons already consume these keys (including the header's close action).
        # Don't also toggle a photo's publication mark when activating a button.
        if isinstance(event.widget, Button) and event.keysym in ("space", "Return", "KP_Enter"):
            return None
        return self.on_key(event)

    # ---------- интерфейс ----------
    def _build(self):
        """Слева фото на всё свободное место, справа панель с отметками, названием и описанием."""
        colors = palette()
        self.win.columnconfigure(0, weight=1)
        self.win.columnconfigure(1, weight=0, minsize=px(380))
        self.win.rowconfigure(0, weight=1)

        left = ttk.Frame(self.win)
        left.grid(row=0, column=0, sticky="nsew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(left, bg=colors["viewer"], highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Frame(left, padding=(10, 6))
        bar.grid(row=1, column=0, sticky="ew")
        self.fit_button = Button(bar, text=t("viewer.fit"), command=self.zoom_fit, takefocus=False)
        self.fit_button.pack(side="left")
        Tooltip(self.fit_button, t("viewer.fit_tip"))
        self.full_button = Button(bar, text="100 %", command=self.zoom_full, takefocus=False)
        self.full_button.pack(side="left", padx=6)
        Tooltip(self.full_button, t("viewer.full_tip"))
        ttk.Label(bar, textvariable=self.zoom_text, style="Muted.TLabel").pack(side="left", padx=10)

        if self.shell:
            side_scroll = ScrollableFrame(self.win, padding=px(14), responsive=True)
            side_scroll.configure(width=px(380))
            side_scroll.pack_propagate(False)
            side_scroll.grid(row=0, column=1, sticky="nsew")
            side = side_scroll.body

            def fit_side(event):
                # Keep a usable photo area at small window sizes or high system DPI.
                width = min(px(380), max(1, round(event.width * .55)))
                if int(side_scroll.cget("width")) != width:
                    side_scroll.configure(width=width)
                    self.win.columnconfigure(1, minsize=width)
            self.win.bind("<Configure>", fit_side, add="+")
        else:
            side = ttk.Frame(self.win, padding=(18, 16, 18, 14), width=px(380))
            side.grid(row=0, column=1, sticky="nsew")
        side.columnconfigure(0, weight=1)
        wrap = px(340)
        # «Назад / Вперёд» стоят в самом верху панели: ниже текст бывает в одну или несколько строк (длинные имена и пути),
        # и всё, что ниже, сдвигается, а эти кнопки остаются строго на одном месте
        nav = ttk.Frame(side)
        nav.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        nav.columnconfigure(0, weight=1, uniform="nav")
        nav.columnconfigure(1, weight=1, uniform="nav")
        self.prev_button = Button(nav, text=t("common.prev"), command=lambda: self.step(-1), takefocus=False)
        self.prev_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.next_button = Button(nav, text=t("common.next"), command=lambda: self.step(1), takefocus=False)
        self.next_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        row = 1
        ttk.Label(side, textvariable=self.position, style="Muted.TLabel").grid(row=row, column=0, sticky="w")
        row += 1
        ttk.Label(side, textvariable=self.filename_text, style="Heading.TLabel", wraplength=wrap,
                  justify="left").grid(row=row, column=0, sticky="w", pady=(2, 0))
        row += 1
        ttk.Label(side, textvariable=self.path_info, style="Muted.TLabel", wraplength=wrap,
                  justify="left").grid(row=row, column=0, sticky="w", pady=(2, 12))
        row += 1
        self.banner = tk.Label(side, textvariable=self.banner_text, anchor="w", padx=px(12), pady=px(8),
                               font=font(10, "bold"))
        self.banner.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        row += 1
        self.publish_button = Button(side, text="", style="Mark.TButton", command=self.toggle_publish,
                                         takefocus=False)
        self.publish_button.grid(row=row, column=0, sticky="ew", pady=(0, 6))
        row += 1
        self.private_button = Button(side, text="", style="Mark.TButton", command=self.toggle_private,
                                         takefocus=False)
        self.private_button.grid(row=row, column=0, sticky="ew")
        Tooltip(self.publish_button, t("viewer.publish_tip"))
        Tooltip(self.private_button, t("viewer.private_tip"))
        row += 1
        ttk.Separator(side).grid(row=row, column=0, sticky="ew", pady=14)
        row += 1
        ttk.Label(side, text=t("viewer.title_label"), wraplength=wrap, justify="left").grid(
            row=row, column=0, sticky="w")
        row += 1
        ttk.Entry(side, textvariable=self.title_var).grid(row=row, column=0, sticky="ew", pady=(2, 10))
        row += 1
        ttk.Label(side, text=t("viewer.desc_label"), wraplength=wrap, justify="left").grid(
            row=row, column=0, sticky="w")
        row += 1
        self.desc_text = make_text(side, height=5, width=30, undo=True, maxundo=-1)
        self.desc_text.grid(row=row, column=0, sticky="nsew", pady=(2, 10))
        side.rowconfigure(row, weight=1)
        row += 1
        self.controls_button = Button(side, text=t("viewer.controls"), command=self.show_controls, takefocus=False)
        self.controls_button.grid(row=row, column=0, sticky="w")

        if self.shell:
            actions = ttk.Frame(side)
            actions.grid(row=row + 1, column=0, sticky="ew", pady=(8, 0))
            Button(actions, text=t("viewer.back_gallery"), command=self.close).pack(side="left")
            header = self.shell.modal.header
            self.fullscreen_button = Button(header, text=t("viewer.fullscreen"), command=self.shell.toggle_fullscreen)
            self.fullscreen_button.pack(side="right", padx=(px(8), px(8)), before=self.shell.modal.title_label)
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        if sys.platform.startswith("linux"):  # Tk/X11: обычное колесо приходит как Button-4/5
            self.canvas.bind("<Button-4>", lambda event: self.on_x11_wheel(event, 1))
            self.canvas.bind("<Button-5>", lambda event: self.on_x11_wheel(event, -1))
        try:
            self.canvas.bind("<TouchpadScroll>", self.on_touchpad)     # Tk 8.7/9: сенсорная панель
        except tk.TclError:
            pass
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        self.canvas.bind("<Motion>", self.on_motion)

    def show_controls(self):
        """Справка по управлению открывается только по кнопке, не занимает место рядом с фото."""
        if self.controls_window is not None and self.controls_window.winfo_exists():
            self.controls_window.lift()
            return
        win = tk.Toplevel(self.win)
        self.controls_window = win
        win.withdraw()
        win.title(t("viewer.controls"))
        win.transient(self.shell.root if self.shell else self.win)
        fit_window(win, 620, 430)

        def close_controls(_event=None):
            self.controls_window = None
            win.destroy()  # Tk освобождает захват при уничтожении окна
            if not self.closed and self.win.winfo_exists():
                self.canvas.focus_set()
            return "break"

        win.protocol("WM_DELETE_WINDOW", close_controls)
        win.bind("<Escape>", close_controls)
        bottom = ttk.Frame(win, padding=(18, 6, 18, 12))
        bottom.pack(side="bottom", fill="x")
        Button(bottom, text=t("common.close"), command=close_controls).pack(side="right")
        scroll = ScrollableFrame(win, padding=18)
        scroll.pack(fill="both", expand=True)
        body = scroll.body
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text=t("viewer.controls"), style="Heading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        wheel_keys = t("viewer.control_wheel")
        rows = (
            (t("viewer.control_browse"), "← →"),
            (t("viewer.publish"), t("viewer.control_space")),
            (t("viewer.private"), t("viewer.control_private_key")),
            (t("viewer.control_zoom"), wheel_keys),
            (t("viewer.fit"), "0"),
            (t("viewer.control_actual"), "1"),
            (t("viewer.control_double"), t("viewer.control_double_key")),
            (t("viewer.control_pan"), t("viewer.control_drag")),
            (t("viewer.control_close"), "Esc"),
        )
        if self.shell:
            rows = rows[:-1] + ((t("viewer.fullscreen"), "F11"), rows[-1])
        for row, (action, keys) in enumerate(rows, 1):
            ttk.Label(body, text=action, wraplength=px(245), justify="left").grid(
                row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            ttk.Label(body, text=keys, style="Muted.TLabel", wraplength=px(245), justify="left").grid(
                row=row, column=1, sticky="w", pady=5)
        reveal(win, modal=True)
        win.focus_set()

    # ---------- показ фото ----------
    def _load(self, path):
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((8000, 8000), Image.Resampling.LANCZOS)   # защита памяти для огромных снимков
        return image

    def _prefetch(self, item_id):
        try:
            row = self.db.get_media(item_id)
            if row and item_id not in self.cache and not self.closed:
                self.cache[item_id] = self._load(row["path"])
        except Exception:
            pass

    def show(self, index):
        if self.closed:
            return
        self.save_meta()
        if not self.ids:
            self.close()
            return
        index = max(0, min(index, len(self.ids) - 1))
        row = self.db.get_media(self.ids[index])
        if row is None:                       # фото убрали из базы — пропускаем
            self.ids.pop(index)
            self.show(index)
            return
        self.index, self.row = index, row
        self.publish_var.set(bool(row["selected"]))
        self.private_var.set(bool(row["private"]))
        self.prev_button.config(state="normal" if index > 0 else "disabled")
        self.next_button.config(state="normal" if index < len(self.ids) - 1 else "disabled")
        self.update_info()
        self.update_marks_ui()
        if self.shell:
            self.shell.modal.title_label.configure(text=t("viewer.window_title", name=row["filename"]))
        else:
            self.win.title(t("viewer.window_title", name=row['filename']))
        stack = UNDO_STACKS.get(str(self.title_var))
        if stack:
            stack.applying = True
        self.title_var.set(row["title"] or "")
        if stack:
            stack.applying = False
            stack.reset()
        self.desc_text.delete("1.0", "end")
        self.desc_text.insert("1.0", row["description"] or "")
        self.desc_text.edit_reset()
        self.loaded_title, self.loaded_desc = row["title"] or "", row["description"] or ""

        item_id = row["id"]
        image = self.cache.get(item_id)
        if image is None:
            self.zoom_text.set(t("common.loading"))
            self.win.update_idletasks()
            try:
                image = self._load(row["path"])
                self.cache[item_id] = image
            except Exception as exc:
                self.image = None
                self.canvas.delete("img", "msg")
                cw, ch = self.canvas_size()
                self.canvas.create_text(cw // 2, ch // 2, fill="#ffcc66", font=font(12), width=cw - px(120),
                                        justify="center", text=t("viewer.open_failed", error=exc), tags=("msg",))
                self.path_info.set(str(row["path"]))
                self.draw_overlays()
                return
        self.image = image
        self.path_info.set(t("viewer.path_info", path=row['path'], size=f"{row['size_mb']:.2f}", w=image.size[0], h=image.size[1]))
        self.zoom_fit()

        wanted = {self.ids[i] for i in (index - 1, index, index + 1) if 0 <= i < len(self.ids)}
        for key in list(self.cache):
            if key not in wanted:
                self.cache.pop(key, None)
        for i in (index + 1, index - 1):
            if 0 <= i < len(self.ids) and self.ids[i] not in self.cache:
                try:
                    self.loader.submit(self._prefetch, self.ids[i])
                except RuntimeError:
                    pass

    def update_info(self):
        self.position.set(t("viewer.position", n=self.index + 1, total=len(self.ids)))
        self.filename_text.set(self.row["filename"])

    def state_info(self):
        """(текст, цвет фона, цвет текста, показывать ли на фото) для текущего состояния фото."""
        row, colors = self.row, palette()
        if row["export_batch"]:
            if row["pinterest_ok"]:
                return t("badge.pinterest"), colors["success"], "#ffffff", True
            return t("badge.waiting"), colors["warning"], "#ffffff", True
        if row["private"]:
            return t("badge.private"), colors["badge_private"], "#ffffff", True
        if row["selected"]:
            return t("badge.publish"), colors["success"], "#ffffff", True
        if row["duplicate_of"]:
            return t("status.duplicate"), colors["btn"], colors["muted"], False
        return t("viewer.state_none"), colors["btn"], colors["muted"], False

    def status_icon(self):
        if self.row["export_batch"]:
            return "check" if self.row["pinterest_ok"] else "clock"
        if self.row["private"]:
            return "lock"
        if self.row["selected"]:
            return "check"
        return None

    def status_image(self, name, fg):
        key = (name, px(16), fg)
        if key not in self.status_images:
            self.status_images[key] = outline_image(*key)
        return self.status_images[key]

    def update_marks_ui(self):
        """Кнопки отметок, плашка состояния и значок на фото всегда показывают актуальное состояние."""
        row = self.row
        exported = bool(row["export_batch"])
        publish, private = self.publish_var.get(), self.private_var.get()
        state = "disabled" if exported else "normal"
        self.publish_button.config(text=t("viewer.publish"), icon="check" if publish else "square",
                                   style="MarkOn.TButton" if publish else "Mark.TButton", state=state)
        self.private_button.config(text=t("viewer.private"), icon="lock" if private else "square",
                                   style="PrivateOn.TButton" if private else "Mark.TButton", state=state)
        text, bg, fg, _ = self.state_info()
        self.banner_text.set(text)
        name = self.status_icon()
        self.banner.config(bg=bg, fg=fg, image=self.status_image(name, fg) if name else "", compound="left")
        self.draw_overlays()

    def draw_overlays(self):
        """Стрелки листания по краям фото и плашка состояния в левом верхнем углу."""
        canvas = self.canvas
        canvas.delete("ov")
        if not self.row:
            return
        cw, ch = self.canvas_size()
        text, bg, fg, show = self.state_info()
        if show:
            item = canvas.create_text(px(48), px(22), anchor="nw", text=text, fill=fg, font=font(11, "bold"),
                                      tags=("ov",))
            box = canvas.bbox(item)
            if box:
                rect = canvas.create_rectangle(box[0] - px(32), box[1] - px(6), box[2] + px(10), box[3] + px(6),
                                               fill=bg, outline="", tags=("ov",))
                canvas.tag_lower(rect, item)
                canvas.create_image(px(32), (box[1]+box[3])/2, image=self.status_image(self.status_icon(), fg), tags=("ov",))
        for visible, x, direction in ((self.index > 0, px(54), -1), (self.index < len(self.ids) - 1, cw - px(54), 1)):
            if visible:
                hover = self.hover_zone == direction
                canvas.create_image(x, ch // 2, image=self.arrow_image(direction, hover), tags=("ov",))

    def arrow_image(self, direction, hover):
        """Полупрозрачный круг с тонкой стрелкой: рисуется со сглаживанием, поэтому края ровные."""
        key = (direction, hover)
        if key not in self.arrow_cache:
            size, scale = px(60), 4
            big = size * scale
            image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.ellipse((0, 0, big - 1, big - 1), fill=(0, 0, 0, 105 if hover else 60))
            cx = cy = big / 2
            half_w, half_h = big * 0.10, big * 0.20
            points = [(cx - direction * half_w, cy - half_h), (cx + direction * half_w, cy),
                      (cx - direction * half_w, cy + half_h)]
            width = max(2, int(big * 0.04))
            colour = (255, 255, 255, 235 if hover else 190)
            draw.line(points, fill=colour, width=width, joint="curve")
            for x, y in (points[0], points[2]):
                draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=colour)
            self.arrow_cache[key] = ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))
        return self.arrow_cache[key]

    def step(self, delta):
        target = self.index + delta
        if 0 <= target < len(self.ids):
            self.last_nav = time.monotonic()
            self.show(target)

    # ---------- масштаб ----------
    def canvas_size(self):
        return max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())

    def zoom_fit(self):
        if not self.image:
            return
        cw, ch = self.canvas_size()
        iw, ih = self.image.size
        self.fit_zoom = min(cw / iw, ch / ih, 1.0)
        self.zoom = self.fit_zoom
        self.cx, self.cy = iw / 2, ih / 2
        self.render()

    def zoom_full(self):
        cw, ch = self.canvas_size()
        self.zoom_to(1.0, cw / 2, ch / 2)

    def zoom_to(self, target, px, py):
        if not self.image:
            return
        cw, ch = self.canvas_size()
        new = max(self.fit_zoom, min(target, max(self.MAX_ZOOM, self.fit_zoom)))
        if abs(new - self.zoom) < 1e-9:
            return
        self.cx, self.cy = zoom_about(self.zoom, self.cx, self.cy, new, px, py, cw, ch)
        self.zoom = new
        self.render()

    def on_resize(self, _event):
        if self.image:
            at_fit = abs(self.zoom - self.fit_zoom) < 1e-9
            cw, ch = self.canvas_size()
            iw, ih = self.image.size
            self.fit_zoom = min(cw / iw, ch / ih, 1.0)
            if at_fit:
                self.zoom = self.fit_zoom
            self.zoom = max(self.zoom, self.fit_zoom)
            self.render()

    def on_wheel(self, event):
        notches = wheel_notches(event)
        factor = self.ZOOM_STEP ** max(0.25, abs(notches))
        self.zoom_to(self.zoom * (factor if notches > 0 else 1 / factor), event.x, event.y)

    def on_x11_wheel(self, event, direction):
        """Один шаг колеса X11, с масштабированием вокруг курсора."""
        self.zoom_to(self.zoom * self.ZOOM_STEP ** direction, event.x, event.y)
        return "break"  # не передавать событие глобальному обработчику прокрутки

    def on_touchpad(self, event):
        deltas = touchpad_deltas(self.canvas, event)
        if deltas is None or deltas[1] == 0:
            return "break"
        notches = deltas[1] / 60.0                       # плавное изменение масштаба по пальцам на панели
        self.zoom_to(self.zoom * self.ZOOM_STEP ** notches, event.x, event.y)
        return "break"

    def edge_side(self, x):
        """-1 у левого края, +1 у правого, 0 в остальных местах.
        Зона широкая, но не больше трети холста, чтобы даже в узком окне оставалось место для перемещения фото."""
        cw, _ = self.canvas_size()
        zone = min(max(1, cw // 3), max(px(150), min(px(260), int(cw * 0.16))))
        if x < zone:
            return -1
        if x > cw - zone:
            return 1
        return 0

    def nav_zone(self, x):
        """-1 или +1, если у этого края есть куда листать (стрелки видны только там), иначе 0."""
        side = self.edge_side(x)
        if side == -1 and self.index > 0:
            return -1
        if side == 1 and self.index < len(self.ids) - 1:
            return 1
        return 0

    def on_motion(self, event):
        zone = self.nav_zone(event.x)
        self.canvas.config(cursor="hand2" if zone else ("fleur" if self.zoom > self.fit_zoom + 1e-9 else ""))
        if zone != self.hover_zone:                       # стрелка слегка проявляется при наведении
            self.hover_zone = zone
            self.draw_overlays()

    def on_press(self, event):
        self.canvas.focus_set()
        zone = self.nav_zone(event.x)
        if zone:
            self.drag = None
            self.step(zone)
            return
        self.drag = (event.x, event.y, self.cx, self.cy)

    def on_drag(self, event):
        if self.drag and self.image and self.zoom > self.fit_zoom + 1e-9:
            sx, sy, cx, cy = self.drag
            self.cx = cx - (event.x - sx) / self.zoom
            self.cy = cy - (event.y - sy) / self.zoom
            self.render()

    def on_double(self, event):
        # Второй щелчок подряд в той же точке Tk присылает как двойной щелчок, и обычный обработчик нажатия тогда не
        # вызывается. У края это всегда листание: двойной щелчок по стрелке не должен приближать фото.
        if self.edge_side(event.x):
            zone = self.nav_zone(event.x)
            if zone:
                self.drag = None
                self.step(zone)
            return
        if time.monotonic() - self.last_nav < 0.5:      # быстрые клики по стрелкам не должны приближать фото
            return
        if self.zoom > self.fit_zoom * 1.01:
            self.zoom_fit()
        else:
            self.zoom_to(1.0 if self.fit_zoom < 1.0 else 2.0, event.x, event.y)

    def render(self):
        if not self.image:
            return
        cw, ch = self.canvas_size()
        iw, ih = self.image.size
        self.cx, self.cy, box, position, size = compute_view(iw, ih, cw, ch, self.zoom, self.cx, self.cy)
        resample = Image.Resampling.BILINEAR if self.zoom < 1 else Image.Resampling.BICUBIC
        tile = self.image.resize(size, resample, box=box, reducing_gap=2.0)
        self.photo = ImageTk.PhotoImage(tile)
        self.canvas.delete("img", "msg")
        self.canvas.create_image(position[0], position[1], anchor="nw", image=self.photo, tags=("img",))
        self.canvas.tag_lower("img")
        self.draw_overlays()
        self.zoom_text.set(t("viewer.zoom", percent=round(self.zoom * 100)))
        self.fit_button.config(state="disabled" if abs(self.zoom - self.fit_zoom) < 1e-9 else "normal")
        self.full_button.config(state="disabled" if abs(self.zoom - 1.0) < 1e-9 else "normal")
        self.canvas.config(cursor="fleur" if self.zoom > self.fit_zoom + 1e-9 else "")

    # ---------- отметки ----------
    def toggle_publish(self):
        if not self.row or self.row["export_batch"]:
            return
        self.publish_var.set(not self.publish_var.get())
        self.publish_changed()

    def toggle_private(self):
        if not self.row or self.row["export_batch"]:
            return
        self.private_var.set(not self.private_var.get())
        self.private_changed()

    def publish_changed(self):
        value = self.publish_var.get()
        self.db.set_selected(self.row["id"], value)
        if value:
            self.private_var.set(False)
        self.after_mark(value)

    def private_changed(self):
        value = self.private_var.get()
        self.db.set_private_many([self.row["id"]], value)
        if value:
            self.publish_var.set(False)
        self.after_mark(value)

    def after_mark(self, turned_on):
        """Отметка сохраняется, плашка обновляется, фото остаётся на месте."""
        self.gallery.on_change()
        self.row = self.db.get_media(self.row["id"])
        self.update_marks_ui()

    def save_meta(self):
        if not self.row:
            return
        title = self.title_var.get().strip()[:100]
        description = self.desc_text.get("1.0", "end").strip()[:500]
        if title != self.loaded_title.strip() or description != self.loaded_desc.strip():
            self.db.set_meta(self.row["id"], title, description)
            self.loaded_title, self.loaded_desc = title, description

    # ---------- клавиши ----------
    def on_key(self, event):
        if event.keysym == "F11" and self.shell:
            self.shell.toggle_fullscreen()
            return "break"
        if isinstance(event.widget, (tk.Entry, ttk.Entry, tk.Text)):
            if event.keysym == "Escape":
                self.canvas.focus_set()
                return "break"
            return None
        if event.state & command_mask():      # Ctrl (на Mac Command) + что-то — не наши клавиши
            return None
        key = event.keysym
        cw, ch = self.canvas_size()
        if key in ("Right", "Next"):
            self.step(1)
        elif key in ("Left", "Prior"):
            self.step(-1)
        elif key == "space":
            self.toggle_publish()
        elif key_code(event) == keycodes()["l"]:         # L или Д — в любой раскладке
            self.toggle_private()
        elif key in ("plus", "equal", "KP_Add"):
            self.zoom_to(self.zoom * self.ZOOM_STEP, cw / 2, ch / 2)
        elif key in ("minus", "KP_Subtract"):
            self.zoom_to(self.zoom / self.ZOOM_STEP, cw / 2, ch / 2)
        elif key in ("0", "KP_0"):
            self.zoom_fit()
        elif key in ("1", "KP_1"):
            self.zoom_full()
        elif key == "Escape":
            if self.shell and self.shell.fullscreen:
                self.shell.exit_fullscreen()
            else:
                self.close()
        else:
            return None
        return "break"

    def close(self):
        if self.closed:
            return
        self.save_meta()
        self.closed = True
        if self._show_job is not None:
            self.win.after_cancel(self._show_job)
        if self.shell and self._key_binding:
            self.shell.root.unbind("<Key>", self._key_binding)
        last_id = self.row["id"] if self.row else None
        last_index = self.index
        self.loader.shutdown(wait=False, cancel_futures=True)
        self.cache.clear()
        if self.controls_window is not None:
            self.controls_window.destroy()
            self.controls_window = None
        self.win.destroy()
        self.gallery.viewer_closed(last_id, last_index)
        if self.shell:
            self.shell.viewer_closed(self)


class Gallery:
    """Галерея: карточки рисуются прямо на холсте и только те, что видны на экране, поэтому прокрутка плавная."""

    def __init__(self, parent, db, initial_filter, on_change, *, shell=None):
        self.parent = parent
        self.shell = shell
        self.db = db
        self.on_change = on_change
        self.FILTERS = {
            t("filter.fresh"): "fresh",
            t("filter.unselected"): "unselected",
            t("filter.queue"): "queue",
            t("filter.private"): "private",
            t("filter.exported"): "exported",
            t("filter.awaiting"): "awaiting",
            t("filter.uploaded"): "uploaded",
            t("filter.duplicates"): "duplicates",
            t("filter.all"): "all",
        }
        self.window = ttk.Frame(parent) if shell else tk.Toplevel(parent)
        if not shell:
            self.window.withdraw()
            self.window.title(t("gallery.title"))
            fit_window(self.window, 1250, 820)
            self.window.minsize(760, 480)
            self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.page = self._saved_page(initial_filter)
        self.items = []
        self.index_of = {}
        self.drawn = {}
        self.thumbs = {}
        self.failed = set()
        self.pending = {}
        self.results = queue.Queue()
        self.generation = 0
        self.closed = False
        self.cols = 1
        self.left = 0
        self.width = 0
        self.total_height = 0
        self._update_job = None
        self._relayout_job = None
        self.executor = ThreadPoolExecutor(max_workers=THUMB_WORKERS, thread_name_prefix="thumb")
        self.filter_var = tk.StringVar(value=next(
            (label for label, key in self.FILTERS.items() if key == initial_filter), t("filter.fresh")))
        self.info = tk.StringVar()
        self.pages = 1
        self.page_var = tk.StringVar(value="1")
        self._metrics()
        self._build()
        self._load_job = None
        if not shell:
            reveal(self.window)
            self._load_job = self.window.after(30, self._initial_load)
        self._poll_job = self.window.after(30, self._poll_results)

    def _initial_load(self):
        self._load_job = None
        self.load_page()

    # ---------- размеры и ресурсы ----------
    def _metrics(self):
        colors = palette()
        self.pad = px(10)
        self.thumb_w, self.thumb_h = (round(v * UI_ZOOM["value"]) for v in THUMB_SIZE)
        self.card_w = self.thumb_w + 2 * self.pad
        self.gap = px(16)
        self.shadow = px(6)
        self.pill_h = px(30)
        self.name_y = self.pad + self.thumb_h + px(10)
        self.meta_y = self.name_y + px(21)
        self.pill1_y = self.meta_y + px(25)
        self.pill2_y = self.pill1_y + self.pill_h + px(6)
        self.card_h = self.pill2_y + self.pill_h + self.pad
        self.card_bg = rounded_card_photo(self.card_w, self.card_h, px(16), colors["field"], colors["border"],
                                          self.shadow)
        self.placeholder = ImageTk.PhotoImage(rounded_pil(Image.new("RGBA", THUMB_SIZE, colors["btn"]), px(12)))
        self.mark_images = {}
        self.f_name, self.f_meta, self.f_pill = font(10, "bold"), font(9), font(10, "bold")
        try:
            self.measure_font = tkfont.Font(font=self.f_name)
            self.pill_font = tkfont.Font(font=self.f_pill)
        except Exception:
            self.measure_font = None
            self.pill_font = None

    def fit_text(self, text, width):
        if self.measure_font is None:
            return text if len(text) < 22 else text[:20] + "…"
        if self.measure_font.measure(text) <= width:
            return text
        while text and self.measure_font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    # ---------- интерфейс ----------
    def _build(self):
        if self.shell:
            ttk.Label(self.window, text=t("gallery.title"), style="Title.TLabel").pack(anchor="w", padx=16, pady=(10, 0))
        top = ttk.Frame(self.window, padding=(16, 14, 16, 2))
        top.pack(fill="x")
        ttk.Label(top, text=t("gallery.filter")).pack(side="left")
        combo = ttk.Combobox(top, textvariable=self.filter_var, values=list(self.FILTERS.keys()),
                             state="readonly", width=38 if self.shell else 44)
        combo.pack(side="left", padx=10)
        combo.bind("<<ComboboxSelected>>", self.change_filter)
        ttk.Label(top, textvariable=self.info, style="Muted.TLabel").pack(side="right")

        tools = ttk.Frame(self.window, padding=(16, 8, 16, 8))
        tools.pack(fill="x")
        Button(tools, text=t("gallery.page_publish"), command=lambda: self.mark_page(True)).pack(side="left")
        Button(tools, text=t("gallery.page_private"), command=self.mark_page_private).pack(side="left", padx=8)
        Button(tools, text=t("gallery.page_clear"), command=lambda: self.mark_page(False)).pack(side="left")

        bottom = ttk.Frame(self.window, padding=(16, 8, 16, 12))
        bottom.pack(side="bottom", fill="x")
        self.first_button = Button(bottom, text=t("gallery.first"), command=self.first_page)
        self.first_button.pack(side="left")
        self.prev_button = Button(bottom, text=t("common.prev"), command=self.prev_page)
        self.prev_button.pack(side="left", padx=6)
        ttk.Label(bottom, text=t("gallery.page_word")).pack(side="left", padx=(10, 6))
        self.page_entry = ttk.Entry(bottom, textvariable=self.page_var, width=6, justify="center")
        self.page_entry.pack(side="left")
        self.page_entry.bind("<Return>", self.go_to_page)
        self.pages_label = ttk.Label(bottom, text="")
        self.pages_label.pack(side="left", padx=(8, 10))
        self.next_button = Button(bottom, text=t("common.next"), command=self.next_page)
        self.next_button.pack(side="left", padx=6)
        self.last_button = Button(bottom, text=t("gallery.last"), command=self.last_page)
        self.last_button.pack(side="left")
        if self.shell:
            hint = ttk.Label(self.window, text=t("gallery.hint"), style="Muted.TLabel", wraplength=px(650))
            hint.pack(side="bottom", anchor="w", padx=16)
        else:
            ttk.Label(bottom, text=t("gallery.hint"), style="Muted.TLabel").pack(side="right")

        container = ttk.Frame(self.window)
        container.pack(fill="both", expand=True, padx=(16, 4))
        self.scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.canvas_yview)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas = make_canvas(container)
        self.canvas.configure(yscrollcommand=self._on_yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        register_scroll_canvas(self.canvas, increment=1)
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.tag_bind("t_thumb", "<Button-1>", lambda _e: self._click("thumb"))
        self.canvas.tag_bind("t_pub", "<Button-1>", lambda _e: self._click("pub"))
        self.canvas.tag_bind("t_priv", "<Button-1>", lambda _e: self._click("priv"))
        for tag in ("t_thumb", "t_pub", "t_priv"):
            self.canvas.tag_bind(tag, "<Enter>", lambda _e: self.canvas.config(cursor="hand2"))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e: self.canvas.config(cursor=""))

    def canvas_yview(self, *args):
        self.canvas.yview(*args)

    def canvas_size(self):
        return max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())

    def close(self):
        self.closed = True
        for job in (self._load_job, self._poll_job, self._update_job, self._relayout_job):
            if job is not None:
                try:
                    self.window.after_cancel(job)
                except tk.TclError:
                    pass
        self.generation += 1
        for future in self.pending.values():
            future.cancel()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()

    # ---------- страницы и фильтры ----------
    def current_filter(self):
        return self.FILTERS[self.filter_var.get()]

    def _saved_page(self, mode):
        try:
            return max(0, int(self.db.get_settings({f"gpage_{mode}": "0"})[f"gpage_{mode}"]))
        except ValueError:
            return 0

    def change_filter(self, _event=None):
        self.page = self._saved_page(self.current_filter())   # возвращаемся на страницу, где остановились
        self.load_page()

    def select_filter(self, mode):
        if mode != self.current_filter():
            self.filter_var.set(next(label for label, key in self.FILTERS.items() if key == mode))
            self.change_filter()

    def refresh_preserving_scroll(self):
        fraction = self.canvas.yview()[0]
        self.load_page()
        self.canvas.yview_moveto(fraction)
        self.schedule_update()

    def first_page(self):
        if self.page > 0:
            self.page = 0
            self.load_page()

    def last_page(self):
        if self.page < self.pages - 1:
            self.page = self.pages - 1
            self.load_page()

    def go_to_page(self, _event=None):
        """Переход на страницу, номер которой введён в поле (Enter)."""
        try:
            number = int(self.page_var.get())
        except ValueError:
            number = self.page + 1
        number = max(1, min(number, self.pages))
        if number - 1 != self.page:
            self.page = number - 1
            self.load_page()
        else:
            self.page_var.set(str(self.page + 1))

    def prev_page(self):
        if self.page > 0:
            self.page -= 1
            self.load_page()

    def next_page(self):
        self.page += 1
        self.load_page()

    def load_page(self, focus_id=None):
        if self.closed:
            return
        self.generation += 1
        for future in self.pending.values():
            future.cancel()
        self.pending.clear()
        self.canvas.delete("all")
        self.drawn.clear()

        mode = self.current_filter()
        total = self.db.count_media(mode)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page = min(self.page, pages - 1)
        self.db.set_settings({f"gpage_{mode}": str(self.page)})
        rows = self.db.media_page(mode, PAGE_SIZE, self.page * PAGE_SIZE)
        self.items = [dict(row) for row in rows]
        self.index_of = {item["id"]: index for index, item in enumerate(self.items)}
        self.info.set(t("gallery.found", n=total))
        self.pages = pages
        self.page_var.set(str(self.page + 1))
        self.pages_label.config(text=t("gallery.page_of", total=pages))
        for button, enabled in ((self.first_button, self.page > 0), (self.prev_button, self.page > 0),
                                (self.next_button, self.page + 1 < pages), (self.last_button, self.page + 1 < pages)):
            button.config(state="normal" if enabled else "disabled")
        self.layout()
        self.canvas.yview_moveto(0)
        if not self.items:
            cw, ch = self.canvas_size()
            self.canvas.create_text(cw // 2, px(80), text=t("gallery.empty"), fill=palette()["muted"],
                                    font=font(12))
            return
        if focus_id in self.index_of:
            self.scroll_to(focus_id)
        self.update_visible()

    # ---------- раскладка и видимые карточки ----------
    def layout(self):
        cw, ch = self.canvas_size()
        self.width = cw
        self.cols = max(1, (cw - self.gap) // (self.card_w + self.gap))
        self.left = max(self.gap, (cw - self.cols * (self.card_w + self.gap) + self.gap) // 2)
        rows = -(-len(self.items) // self.cols) if self.items else 0
        self.total_height = self.gap + rows * (self.card_h + self.gap)
        self.canvas.configure(scrollregion=(0, 0, cw, max(self.total_height, ch)))

    def origin(self, index):
        row, col = divmod(index, self.cols)
        return self.left + col * (self.card_w + self.gap), self.gap + row * (self.card_h + self.gap)

    def scroll_to(self, item_id):
        index = self.index_of[item_id]
        y = self.origin(index)[1] - self.gap
        _, ch = self.canvas_size()
        if self.total_height > ch:
            self.canvas.yview_moveto(max(0.0, min(1.0, y / self.total_height)))

    def _on_yview(self, first, last):
        self.scrollbar.set(first, last)
        self.schedule_update()

    def schedule_update(self):
        if self._update_job is None and not self.closed:
            self._update_job = self.window.after(15, self._run_update)

    def _run_update(self):
        self._update_job = None
        if not self.closed:
            self.update_visible()

    def _on_configure(self, event):
        if self._relayout_job is None and not self.closed:
            self._relayout_job = self.window.after(60, self._relayout)

    def _relayout(self):
        self._relayout_job = None
        if self.closed:
            return
        cw, _ = self.canvas_size()
        if abs(cw - self.width) < 4 or not self.items:
            self.schedule_update()
            return
        self.canvas.delete("all")
        self.drawn.clear()
        self.layout()
        self.update_visible()

    def update_visible(self):
        if self.closed or not self.items:
            return
        _, ch = self.canvas_size()
        top = self.canvas.canvasy(0)
        row_h = self.card_h + self.gap
        first = max(0, int((top - self.gap) // row_h) - 1)
        last = int((top + ch) // row_h) + 1
        low, high = first * self.cols, min(len(self.items), (last + 1) * self.cols)
        wanted = {self.items[i]["id"]: i for i in range(low, high)}
        for item_id in list(self.drawn):
            if item_id not in wanted:
                self.canvas.delete(f"id{item_id}")
                del self.drawn[item_id]
                future = self.pending.pop(item_id, None)
                if future is not None:
                    future.cancel()
        for item_id, index in wanted.items():
            if item_id not in self.drawn:
                self.draw_card(index)

    # ---------- рисование карточки ----------
    def mark_image(self, name, color, size=16):
        key = (name, px(size), color)
        if key not in self.mark_images:
            self.mark_images[key] = outline_image(*key)
        return self.mark_images[key]

    def badge_info(self, item):
        colors = palette()
        if item["export_batch"]:
            when = short_date(item["scheduled_at"] or "")
            if item["pinterest_ok"]:
                return t("badge.pinterest") + (f" · {when}" if when else ""), colors["success"]
            return t("badge.waiting") + (f" · {when}" if when else ""), colors["warning"]
        if item["private"]:
            return t("badge.private"), colors["badge_private"]
        if item["selected"]:
            return t("badge.publish"), colors["success"]
        return None

    def draw_card(self, index):
        item = self.items[index]
        item_id = item["id"]
        x, y = self.origin(index)
        canvas, colors, tag = self.canvas, palette(), f"id{item_id}"
        self.drawn[item_id] = True
        canvas.create_image(x - self.shadow, y - self.shadow, anchor="nw", image=self.card_bg, tags=(tag,))

        tx, ty = x + self.pad, y + self.pad
        photo = self.thumbs.get(item_id)
        if photo is None:
            canvas.create_image(tx, ty, anchor="nw", image=self.placeholder, tags=(tag, f"th{item_id}", "t_thumb"))
            if item_id not in self.failed:
                self.request_thumb(item)
        else:
            canvas.create_image(tx + (self.thumb_w - photo.width()) // 2, ty + (self.thumb_h - photo.height()) // 2,
                                anchor="nw", image=photo, tags=(tag, f"th{item_id}", "t_thumb"))

        badge = self.badge_info(item)
        if badge:
            label = canvas.create_text(tx + px(34), ty + px(12), anchor="nw", text=badge[0], fill="#ffffff",
                                       font=font(9, "bold"), tags=(tag,))
            box = canvas.bbox(label)
            if box:
                rect = round_rect(canvas, box[0] - px(28), box[1] - px(4), box[2] + px(8), box[3] + px(4), px(10),
                                  fill=badge[1], outline="", tags=(tag,))
                canvas.tag_lower(rect, label)
                name = ("check" if item["pinterest_ok"] else "clock") if item["export_batch"] else ("lock" if item["private"] else "check")
                canvas.create_image(tx+px(21), (box[1]+box[3])/2, image=self.mark_image(name, "#ffffff", 14), tags=(tag,))

        canvas.create_text(x + self.pad, y + self.name_y, anchor="nw",
                           text=self.fit_text(item["filename"], self.thumb_w), fill=colors["fg"], font=self.f_name,
                           tags=(tag,))
        if item["export_batch"]:
            status = t("gallery.s_exported")
        else:
            status = t("gallery.s_duplicate") if item["duplicate_of"] else t("gallery.s_unique")
        canvas.create_text(x + self.pad, y + self.meta_y, anchor="nw",
                           text=f"{status} • " + t("gallery.size", size=f"{item['size_mb']:.1f}"),
                           fill=colors["muted"], font=self.f_meta, tags=(tag,))
        locked = bool(item["export_batch"])
        self._pill(x, y + self.pill1_y, t("check.publish"), "check", bool(item["selected"]), colors["success"],
                   locked, tag, "t_pub")
        self._pill(x, y + self.pill2_y, t("check.private"), "lock", bool(item["private"]), colors["badge_private"],
                   locked, tag, "t_priv")

    def _pill(self, x, y, label, mark, on, on_color, locked, tag, kind):
        canvas, colors = self.canvas, palette()
        x1, x2 = x + self.pad, x + self.card_w - self.pad
        y2 = y + self.pill_h
        if locked:
            fill, text_color = colors["btn_disabled"], colors["muted"]
        elif on:
            fill, text_color = on_color, "#ffffff"
        else:
            fill, text_color = colors["btn"], colors["fg"]
        tags = (tag,) if locked else (tag, kind)
        round_rect(canvas, x1, y, x2, y2, self.pill_h // 2, fill=fill, outline="", tags=tags)
        if on:
            width = self.pill_font.measure(label) if self.pill_font else len(label)*px(7)
            start = (x1+x2-width-px(22))/2
            canvas.create_image(start+px(8), (y+y2)/2, image=self.mark_image(mark, text_color), tags=tags)
            canvas.create_text(start+px(22), (y+y2)/2, text=label, anchor="w", fill=text_color, font=self.f_pill, tags=tags)
        else:
            canvas.create_text((x1 + x2) // 2, (y + y2) // 2, text=label, fill=text_color, font=self.f_pill, tags=tags)

    def redraw(self, item_id):
        if item_id in self.drawn:
            self.canvas.delete(f"id{item_id}")
            del self.drawn[item_id]
            self.draw_card(self.index_of[item_id])

    # ---------- миниатюры ----------
    def request_thumb(self, item):
        item_id = item["id"]
        if item_id in self.pending:
            return
        try:
            self.pending[item_id] = self.executor.submit(self._thumb_job, item_id, item["path"], self.generation)
        except RuntimeError:
            pass

    def _thumb_job(self, item_id, path, generation):
        self.results.put((generation, item_id, load_rounded_thumbnail(path)))

    def _poll_results(self):
        if self.closed:
            return
        try:
            for _ in range(8):
                generation, item_id, pil = self.results.get_nowait()
                self.pending.pop(item_id, None)
                if generation != self.generation:
                    continue
                if pil is None:
                    self.failed.add(item_id)
                    continue
                photo = ImageTk.PhotoImage(pil)
                self.thumbs[item_id] = photo
                if len(self.thumbs) > 450:
                    for key in [k for k in self.thumbs if k not in self.drawn][:120]:
                        del self.thumbs[key]
                if item_id in self.drawn and item_id in self.index_of:
                    x, y = self.origin(self.index_of[item_id])
                    self.canvas.itemconfigure(f"th{item_id}", image=photo)
                    self.canvas.coords(f"th{item_id}", x + self.pad + (self.thumb_w - photo.width()) // 2,
                                       y + self.pad + (self.thumb_h - photo.height()) // 2)
        except queue.Empty:
            pass
        self._poll_job = self.window.after(30, self._poll_results)

    # ---------- клики и отметки ----------
    def _click(self, kind):
        tags = self.canvas.gettags("current")
        item_id = next((int(tag[2:]) for tag in tags if re.fullmatch(r"id\d+", tag)), None)
        if item_id is None or item_id not in self.index_of:
            return
        item = self.items[self.index_of[item_id]]
        if kind == "thumb":
            self.preview(item)
        elif kind == "pub":
            self.toggle_publish(item_id)
        elif kind == "priv":
            self.toggle_private(item_id)

    def toggle_publish(self, item_id):
        if self.shell and not self.shell.allow_action():
            return
        item = self.items[self.index_of[item_id]]
        if item["export_batch"]:
            return
        value = not item["selected"]
        self.db.set_selected(item_id, value)
        item["selected"] = 1 if value else 0
        if value:
            item["private"] = 0                      # «Для публикации» и «Личное» исключают друг друга
        self.redraw(item_id)
        self.on_change()

    def toggle_private(self, item_id):
        if self.shell and not self.shell.allow_action():
            return
        item = self.items[self.index_of[item_id]]
        if item["export_batch"]:
            return
        value = not item["private"]
        self.db.set_private_many([item_id], value)
        item["private"] = 1 if value else 0
        if value:
            item["selected"] = 0
        self.redraw(item_id)
        self.on_change()

    def mark_page(self, value):
        if self.shell and not self.shell.allow_action():
            return
        targets = [item for item in self.items if not item["export_batch"]]
        if not targets:
            return
        ids = [item["id"] for item in targets]
        self.db.set_selected_many(ids, value)
        for item in targets:
            item["selected"] = 1 if value else 0
            if value:
                item["private"] = 0
            elif item["private"]:
                self.db.set_private_many([item["id"]], False)       # «Снять отметки» снимает и «Личное»
                item["private"] = 0
            self.redraw(item["id"])
        self.on_change()

    def mark_page_private(self):
        if self.shell and not self.shell.allow_action():
            return
        targets = [item for item in self.items if not item["export_batch"]]
        if not targets:
            return
        self.db.set_private_many([item["id"] for item in targets], True)
        for item in targets:
            item["private"], item["selected"] = 1, 0
            self.redraw(item["id"])
        self.on_change()

    def preview(self, row):
        """Открывает большое окно просмотра: листать можно весь текущий фильтр, а не только страницу."""
        ids = self.db.ids_for(self.current_filter())
        try:
            index = ids.index(row["id"])
        except ValueError:
            ids, index = [row["id"]], 0
        if self.shell:
            self.shell.open_viewer(ids, index)
        else:
            PhotoViewer(self, ids, index)

    def viewer_closed(self, last_id, last_index):
        """После просмотра обновляем список и открываем страницу, на которой остановились."""
        if self.closed:
            return
        ids = self.db.ids_for(self.current_filter())
        if last_id in ids:
            position = ids.index(last_id)
        else:
            position = min(last_index, max(0, len(ids) - 1))
        previous_page = self.page
        fraction = self.canvas.yview()[0]
        self.page = position // PAGE_SIZE
        self.load_page(focus_id=last_id)
        if self.shell and self.page == previous_page and last_id in self.index_of:
            self.canvas.yview_moveto(fraction)
            _, y = self.origin(self.index_of[last_id])
            top = self.canvas.canvasy(0)
            if y + self.card_h < top or y > top + self.canvas_size()[1]:
                self.scroll_to(last_id)
            self.schedule_update()
        self.on_change()
