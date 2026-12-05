"""Главное окно: архив, состояние, работа с фото, переход к выгрузке."""
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from publisher import i18n
from publisher.cleanup import delete_duplicates, duplicate_summary
from publisher.i18n import t
from publisher.scanner import scan_folder
from publisher.version import APP_NAME, APP_DISPLAY_VERSION
from .base import safe_grab_current, Button, Card, ScrollableFrame, Tooltip, apply_theme, fit_window, track_undo, logo_image, palette, px, set_ui_scale
from .dialogs import OnboardingDialog, RulesDialog
from .export_window import ExportWindow
from .gallery import Gallery, PhotoViewer
from .navigation import NavButton
from .modal import ModalCard
from .settings_window import SettingsWindow

TILES = [("total", "main.tile_total"), ("unique", "main.tile_unique"), ("ready", "main.tile_ready"),
         ("private", "main.tile_private"), ("exported", "main.tile_exported"), ("pinterest", "main.tile_pinterest")]


class MainWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.jobs = queue.Queue()
        self.folder = track_undo(tk.StringVar(value=db.get_setting("last_folder", "")))
        self.status = tk.StringVar()
        self.tile_vars = {key: tk.StringVar(value="0") for key, _ in TILES}
        self.extra = tk.StringVar()
        self.busy = False
        self.gallery = self.export = self.settings = self.rules = self.viewer = None
        self.modal = None
        self.modal_kind = None
        self.active = None
        self.visible = None
        self.gallery_dirty = False
        self.batches_dirty = False
        self.collapsed = db.get_setting("sidebar_collapsed", "0") == "1"
        self.fullscreen = False
        self._closing = False
        self._last_status = "home"
        self.root.title(f"{APP_NAME} {APP_DISPLAY_VERSION}")
        fit_window(self.root, 1240, 850)
        self.root.minsize(920, 560)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.navigate("home")
        self.status.trace_add("write", lambda *_: self.status_changed("home"))
        if sys.platform == "darwin":                     # «Настройки…» в меню программы и Command+,
            try:
                self.root.createcommand("tk::mac::ShowPreferences", self.open_settings)
            except tk.TclError:
                pass
            try:                                          # щелчок по значку в Dock возвращает свёрнутое окно
                self.root.createcommand("tk::mac::ReopenApplication", self.reopen_application)
            except tk.TclError:
                pass
        self._poll_job = self.root.after(100, self._poll)
        self._tour_job = None
        if db.get_setting("onboarding_done", "") != "1":
            self._tour_job = self.root.after(400, self._first_tour)

    def _first_tour(self):
        self._tour_job = None
        OnboardingDialog(self.root, self.db)

    # ------------------------------------------------------------ построение
    def build(self):
        self.outer = ttk.Frame(self.root)
        self.outer.pack(fill="both", expand=True)
        self.sidebar = ttk.Frame(self.outer, style="Sidebar.TFrame", padding=(8, 10))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.workspace = ttk.Frame(self.outer)
        self.workspace.pack(side="left", fill="both", expand=True)
        self.nav = {}
        self.nav_tips = []
        self._build_sidebar()
        self.home = ttk.Frame(self.workspace)
        self.scroll = ScrollableFrame(self.home, padding=20, responsive=True)
        self.scroll.pack(fill="both", expand=True)
        self.global_status = tk.StringVar()
        self.status_bar = ttk.Label(self.root, textvariable=self.global_status, style="Muted.TLabel", wraplength=1000, justify="left", padding=(12, 5))
        body = self.scroll.body

        header = ttk.Frame(body)
        header.pack(fill="x")
        titles = ttk.Frame(header)
        titles.pack(side="left")
        ttk.Label(titles, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(titles, text=t("main.subtitle"), style="Muted.TLabel").pack(anchor="w")

        card = Card(body, text="1 · " + t("main.archive"), padding=14)
        card.pack(fill="x", pady=(18, 8))
        row = ttk.Frame(card)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.folder).pack(side="left", fill="x", expand=True)
        Button(row, text=t("main.choose_folder"), command=self.choose_folder).pack(side="left", padx=8)
        self.scan_button = Button(row, text=t("main.scan"), style="Accent.TButton", command=self.start_scan)
        self.scan_button.pack(side="left")
        ttk.Label(card, text=t("main.archive_hint"), style="Muted.TLabel", wraplength=720).pack(anchor="w", pady=(8, 0))
        self.progress = ttk.Progressbar(card, mode="indeterminate")

        card = Card(body, text="2 · " + t("main.state"), padding=14)
        card.pack(fill="x", pady=8)
        tiles = ttk.Frame(card)
        tiles.pack(fill="x")
        for column, (key, label_key) in enumerate(TILES):
            tiles.columnconfigure(column % 3, weight=1, uniform="tile")
            tile = ttk.Frame(tiles, padding=(6, 4))
            tile.grid(row=column // 3, column=column % 3, sticky="ew")
            ttk.Label(tile, textvariable=self.tile_vars[key], style="Number.TLabel").pack(anchor="w")
            ttk.Label(tile, text=t(label_key), style="Muted.TLabel").pack(anchor="w")
        ttk.Label(card, textvariable=self.extra, style="Muted.TLabel").pack(anchor="w", pady=(8, 0))

        card = Card(body, text="3 · " + t("main.work"), padding=14)
        card.pack(fill="x", pady=8)
        ttk.Label(card, text=t("main.work_hint"), style="Muted.TLabel", wraplength=720).pack(anchor="w", pady=(0, 8))
        grid = ttk.Frame(card)
        grid.pack(fill="x")
        buttons = [
            ("main.open_gallery", "fresh", "Accent.TButton"),
            ("main.open_queue", "queue", None),
            ("main.open_exported", "exported", None),
            ("main.open_private", "private", None),
            ("main.open_duplicates", "duplicates", None),
        ]
        for index, (key, mode, style) in enumerate(buttons):
            kwargs = {"style": style} if style else {}
            Button(grid, text=t(key), command=lambda m=mode: self.open_gallery(m), **kwargs).grid(
                row=index // 3, column=index % 3, sticky="ew", padx=(0, 8), pady=4)
        for column in range(3):
            grid.columnconfigure(column, weight=1, uniform="actions")
        self.delete_button = Button(grid, text=t("main.delete_duplicates"), command=self.start_delete_duplicates)
        self.delete_button.grid(row=1, column=2, sticky="ew", padx=(0, 8), pady=4)

        card = Card(body, text="4 · " + t("main.publish"), padding=14)
        card.pack(fill="x", pady=8)
        ttk.Label(card, text=t("main.export_hint"), style="Muted.TLabel", wraplength=720).pack(anchor="w", pady=(0, 8))
        Button(card, text=t("main.export"), style="Accent.TButton", command=self.open_export).pack(
            anchor="w")

        ttk.Label(body, textvariable=self.status, style="Muted.TLabel", wraplength=720, justify="left").pack(
            anchor="w", pady=(10, 0))
        self.refresh_stats()
        self._update_sidebar()

    def _build_sidebar(self):
        self.brand = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        self.brand.pack(fill="x", pady=(0, 8))
        logo = logo_image(30)
        if logo is not None:
            label = ttk.Label(self.brand, image=logo, style="Sidebar.TLabel")
            label.image = logo
            label.pack(side="left")
        self.brand_name = ttk.Label(self.brand, text=APP_NAME, style="Sidebar.TLabel")
        self.brand_name.pack(side="left", padx=6)
        self.collapse_button = NavButton(self.sidebar, "collapse", t("main.collapse_menu"), self.toggle_sidebar)
        self.collapse_button.pack(fill="x", pady=(0, 12))
        self.collapse_tip = Tooltip(self.collapse_button, t("main.collapse_menu"))
        for key, label in (("home", "main.home"), ("gallery", "main.gallery"), ("new", "exp.tab_new"), ("batches", "exp.tab_list"), ("host", "exp.tab_host")):
            self._nav_button(key, label)
        self.bottom_nav = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        self.bottom_nav.pack(side="bottom", fill="x")
        ttk.Separator(self.bottom_nav).pack(fill="x", pady=(0, 6))
        self._nav_button("rules", "rules.title", bottom=True)
        self._nav_button("settings", "set.title", bottom=True)
        self.version_label = ttk.Label(self.bottom_nav, text=APP_DISPLAY_VERSION, style="Sidebar.TLabel")
        self.version_label.pack(anchor="w", padx=6, pady=(8, 0))

    def _nav_button(self, key, label, bottom=False):
        button = NavButton(self.bottom_nav if bottom else self.sidebar, key, t(label), lambda k=key: self.navigate(k))
        button.pack(fill="x", pady=2)
        self.nav[key] = button
        self.nav_tips.append(Tooltip(button, t(label)))

    def _update_sidebar(self):
        c = palette()
        style = ttk.Style(self.root)
        style.configure("Sidebar.TFrame", background=c["btn"])
        style.configure("Sidebar.TLabel", background=c["btn"], foreground=c["fg"])
        self.sidebar.configure(width=px(62 if self.collapsed else 222))
        self.brand_name.pack_forget()
        self.version_label.pack_forget()
        if not self.collapsed:
            self.brand_name.pack(side="left", padx=6)
            self.version_label.pack(anchor="w", padx=6, pady=(8, 0))
        self.collapse_button.key = "expand" if self.collapsed else "collapse"
        self.collapse_button.caption = t("main.expand_menu" if self.collapsed else "main.collapse_menu")
        self.collapse_tip.text = self.collapse_button.caption
        for tooltip in self.nav_tips + [self.collapse_tip]:
            tooltip.enabled = self.collapsed
            tooltip.hide()
        self.collapse_button.set_view(self.collapsed)
        for key, button in self.nav.items():
            button.set_view(self.collapsed, key == self.active or key == self.modal_kind)

    def toggle_sidebar(self):
        self.collapsed = not self.collapsed
        if self.viewer is None:
            self.db.set_setting("sidebar_collapsed", "1" if self.collapsed else "0")
        self._update_sidebar()

    def _show_panel(self, panel):
        if self.visible is not panel:
            if self.visible is not None:
                self.visible.pack_forget()
            self.visible = panel
            panel.pack(fill="both", expand=True)
        self.root.update_idletasks()

    def open_modal(self, key, section=None):
        # The photo viewer is modal too; even a native Mac preferences command
        # must not replace it while the photo is being edited.
        if self.viewer is not None:
            return
        if self.modal_kind == key:
            if section and self.settings:
                self.settings.show_section(section)
            return
        # Nested temporary dialogs keep their own grab. Do not replace their parent.
        grab = safe_grab_current(self.root)
        if grab is not None and (self.modal is None or grab != self.modal.frame):
            return
        self.close_modal()
        self.modal_kind = key
        if key == "settings":
            self.modal = ModalCard(self.root, t("set.title"), self.close_modal, width=960, height=620)
            self.settings = SettingsWindow(self.modal.body, self.db, self.on_language_changed, self.on_theme_changed, self.on_data_changed, shell=self)
            self.settings.window.pack(fill="both", expand=True)
            if section:
                self.settings.show_section(section)
        else:
            self.modal = ModalCard(self.root, t("rules.title"), self.close_modal, width=800, height=710)
            self.rules = RulesDialog(self.modal.body, embedded=True, on_close=self.close_modal, show_title=False)
            self.rules.window.pack(fill="both", expand=True)
        self._update_sidebar()
        self.modal.show()

    def close_modal(self):
        if self.modal is None:
            return
        if self.viewer is not None and self.modal_kind == "viewer":
            self.viewer.close()
            return
        modal = self.modal
        self.modal = self.modal_kind = None
        self.settings = self.rules = None
        modal.destroy()
        self._update_sidebar()

    def navigate(self, key, mode=None):
        if key in ("settings", "rules"):
            self.open_modal(key)
            return
        self.close_modal()
        self.active = key
        if key == "home":
            self.refresh_stats()
            panel = self.home
        elif key == "gallery":
            if self.gallery is None:
                self.gallery = Gallery(self.workspace, self.db, mode or "fresh", self.gallery_changed, shell=self)
                self._show_panel(self.gallery.window)
                self.gallery.load_page()
                self.gallery_dirty = False
            else:
                self._show_panel(self.gallery.window)
                if mode is not None and mode != self.gallery.current_filter():
                    self.gallery.select_filter(mode)
                    self.gallery_dirty = False
                elif self.gallery_dirty and not self.any_busy():
                    self.gallery.refresh_preserving_scroll()
                    self.gallery_dirty = False
            panel = self.gallery.window
        elif key in ("new", "batches", "host"):
            if self.export is None:
                self.export = ExportWindow(self.workspace, self.db, self.data_changed, shell=self)
                self.export.status.trace_add("write", lambda *_: self.status_changed("export"))
            ew = self.export
            ew.notebook.show({"new": ew.tab_new, "batches": ew.tab_list, "host": ew.tab_host}[key])
            if not self.any_busy():
                ew.refresh_summary()
                if key == "batches" and self.batches_dirty:
                    ew.refresh_batches()
                    self.batches_dirty = False
            panel = ew.window
        else:
            raise ValueError(key)
        self._update_sidebar()
        self._show_panel(panel)
        self.update_status_bar()
        # Avoid keyboard shortcuts reaching a hidden form or viewer.
        self.root.focus_set()

    def open_viewer(self, ids, index):
        if self.modal is not None or safe_grab_current(self.root) is not None or not self.allow_action():
            return
        # Keep the gallery mapped behind the card; don't resize its sidebar, scroll
        # area or thumbnail grid simply because a photo is being viewed.
        row = self.db.get_media(ids[index]) if ids and 0 <= index < len(ids) else None
        title = t("viewer.window_title", name=row["filename"] if row else "")
        self.modal_kind = "viewer"
        self.modal = ModalCard(self.root, title, self.close_modal, fraction=.94,
                               escape_handler=self._viewer_escape, title_style="ViewerTitle.TLabel")
        try:
            self.viewer = PhotoViewer(self.gallery, ids, index, shell=self)
            self.viewer.win.pack(fill="both", expand=True)
            self.modal.show()
            self.viewer.canvas.focus_set()
        except Exception:
            # Never strand the user behind an invisible or half-built overlay.
            if self.viewer is not None:
                self.viewer.close()
            else:
                card = self.modal
                self.modal = self.modal_kind = None
                card.destroy()
            raise

    def _viewer_escape(self, event):
        if self.viewer is None:
            return "break"
        if event is not None:
            return self.viewer.on_key(event)
        if self.fullscreen:
            self.exit_fullscreen()
        else:
            self.viewer.close()
        return "break"

    def viewer_closed(self, viewer):
        if self.viewer is not viewer:
            return
        self.exit_fullscreen()
        self.viewer = None
        card = self.modal
        self.modal = self.modal_kind = None
        if card is not None:
            card.destroy()
        self.gallery_dirty = False  # viewer_closed already refreshes the gallery
        if not self._closing:
            self.gallery.canvas.focus_set()
            self.update_status_bar()

    def toggle_fullscreen(self):
        if self.viewer is None or self.modal_kind != "viewer":
            return
        if self.fullscreen:
            self.exit_fullscreen()
        else:
            try:
                self.root.attributes("-fullscreen", True)
            except tk.TclError:
                return
            self.fullscreen = True
            self.modal.fullsize = True
            self.modal.resize()
            self.viewer.fullscreen_button.config(text=t("viewer.exit_fullscreen"))
        if self.viewer is not None and not self.viewer.closed:
            self.viewer.canvas.focus_set()

    def exit_fullscreen(self):
        if self.fullscreen:
            try:
                self.root.attributes("-fullscreen", False)
            except tk.TclError:
                pass
            self.fullscreen = False
            if self.modal_kind == "viewer" and self.modal is not None:
                self.modal.fullsize = False
                # When closing, skip the costly backdrop resize; the card is about to be destroyed.
                if self.viewer is not None and not self.viewer.closed:
                    self.modal.resize()
            if self.viewer is not None and not self.viewer.closed:
                self.viewer.fullscreen_button.config(text=t("viewer.fullscreen"))

    def any_busy(self):
        return self.busy or (self.export is not None and self.export.busy)

    def allow_action(self):
        if self.any_busy():
            messagebox.showinfo(APP_NAME, t("main.wait_job"), parent=self.root)
            return False
        return True

    def busy_changed(self):
        self.update_status_bar()

    def status_changed(self, source):
        self._last_status = source
        self.update_status_bar()

    def update_status_bar(self):
        source = self._last_status
        if self.busy:
            source = "home"
        elif self.export and self.export.busy:
            source = "export"
        text = self.export.status.get() if source == "export" and self.export else self.status.get()
        own_page = self.active in ("new", "batches", "host") if source == "export" else self.active == "home"
        if text and not own_page:
            self.global_status.set(text)
            if self.status_bar.winfo_manager() != "pack":
                self.status_bar.pack(side="bottom", fill="x", before=self.outer)
        else:
            self.status_bar.pack_forget()

    def gallery_changed(self):
        self.refresh_stats()
        if self.export and not self.export.busy:
            self.export.refresh_summary()

    def data_changed(self):
        self.refresh_stats()
        self.gallery_dirty = True
        self.batches_dirty = True
        if self.gallery is not None and self.active == "gallery" and self.viewer is None and not self.any_busy():
            self.gallery.refresh_preserving_scroll()
            self.gallery_dirty = False
        if self.export and not self.export.busy:
            self.export.refresh_summary()

    def _dispose_pages(self, save=True):
        self.close_modal()
        if self.gallery:
            self.gallery.close()
        if self.export:
            if save:
                self.export.close()
            else:
                self.export.closed = True
                self.export.window.after_cancel(self.export._poll_job)
                self.export.window.destroy()
        for tooltip in self.nav_tips + [self.collapse_tip]:
            tooltip.hide()
        self.status_bar.destroy()
        self.outer.destroy()
        self.visible = None
        self.gallery = self.export = self.settings = self.rules = None

    def rebuild(self, preserve=True, target=None):
        """Recreate localized widgets only while idle; preserve draft and navigation."""
        # Modal is independent of the page underneath. Preserve it across localization rebuilds.
        modal_kind = target if target in ("settings", "rules") else self.modal_kind if target is None and self.modal_kind in ("settings", "rules") else None
        modal_section = self.settings.section if self.settings is not None else None
        active = target if target and target not in ("settings", "rules") else self.active or "home"
        viewer_state = (list(self.viewer.ids), self.viewer.index) if self.viewer is not None and preserve and active == "gallery" and modal_kind is None else None
        viewer_fullscreen = self.fullscreen and viewer_state is not None
        gallery_page = self.gallery.page if self.gallery and preserve else 0
        mode = self.gallery.current_filter() if self.gallery and preserve else None
        scroll = self.gallery.canvas.yview()[0] if self.gallery and preserve else 0
        selected = self.export.selected_batch() if self.export and preserve else None
        draft = self.export.vars["start_date"].get() if self.export and preserve else None
        previous_date_language = self.export.date_language if self.export and preserve else None
        had_export = self.export is not None and preserve
        self._dispose_pages(save=preserve)
        self.build()
        if had_export:
            from .export_window import parse_ui_date, display_date, ExportError
            self.navigate("new")
            if draft is not None:
                try:
                    draft = display_date(parse_ui_date(draft, previous_date_language).isoformat(), i18n.get_language())
                except (ValueError, ExportError):
                    pass  # preserve invalid in-progress input
                self.export.vars["start_date"].set(draft)
            if selected and selected in self.export.tree.get_children():
                self.export.tree.selection_set(selected)
        if mode:
            self.navigate("gallery", mode)
            if gallery_page:
                self.gallery.page = gallery_page
                self.gallery.load_page()
            self.root.update_idletasks()
            self.gallery.canvas.yview_moveto(scroll)
        self.navigate(active)
        if viewer_state and self.gallery is not None:
            self.open_viewer(*viewer_state)
            if viewer_fullscreen:
                self.toggle_fullscreen()
        if modal_kind:
            self.open_modal(modal_kind, modal_section)

    def close(self):
        if not self.allow_action():
            return
        self._closing = True
        self.root.after_cancel(self._poll_job)
        if self._tour_job is not None:
            self.root.after_cancel(self._tour_job)
        self._dispose_pages()
        self.root.destroy()

    # --------------------------------------------------------------- данные
    def refresh_stats(self):
        stats = self.db.stats()
        for key, _ in TILES:
            self.tile_vars[key].set(f"{stats[key]:,}".replace(",", " "))
        self.extra.set(t("main.extra", dups=stats["duplicates"], selected=stats["selected"],
                         size=f"{stats['size_gb']:.2f}"))

    def refresh(self):
        self.refresh_stats()

    # ----------------------------------------------------------- фоновые задачи
    def post(self, function):
        self.jobs.put(function)

    def _poll(self):
        try:
            while True:
                self.jobs.get_nowait()()
        except queue.Empty:
            pass
        self._poll_job = self.root.after(100, self._poll)

    def set_busy(self, busy, text=""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.scan_button.config(state=state)
        self.delete_button.config(state=state)
        self.status.set(text)
        self.busy_changed()
        try:
            if busy:
                self.progress.pack(fill="x", pady=(10, 0))
                self.progress.start(12)
            else:
                self.progress.stop()
                self.progress.pack_forget()
        except tk.TclError:
            pass

    def choose_folder(self):
        chosen = filedialog.askdirectory(title=t("main.choose_title"))
        if chosen:
            self.folder.set(chosen)

    def start_scan(self):
        if not self.allow_action():
            return
        path = self.folder.get().strip()
        if not path or not Path(path).is_dir():
            messagebox.showwarning(t("main.no_folder_title"), t("main.no_folder"))
            return
        self.db.set_setting("last_folder", path)
        self.set_busy(True, t("main.scanning"))

        def work():
            try:
                result = scan_folder(
                    Path(path), self.db,
                    lambda count, current: count % 50 == 0 and self.post(
                        lambda: self.status.set(t("main.scan_progress", n=count, name=current))))
                self.post(lambda: self.scan_done(result))
            except Exception as exc:
                self.post(lambda err=str(exc): self.scan_error(err))

        threading.Thread(target=work, daemon=True).start()

    def scan_done(self, result):
        text = t("main.scan_done", checked=result["checked"], added=result["added"],
                 existing=result["existing"], dups=result["duplicates"])
        if result.get("removed"):
            text += " " + t("main.scan_removed", n=result["removed"])
        if result.get("kept_exported"):
            text += " " + t("main.scan_kept_exported", n=result["kept_exported"])
        self.set_busy(False, text)
        self.data_changed()
        if result.get("skipped_empty"):
            messagebox.showwarning(t("main.scan_empty_title"), t("main.scan_empty"))

    def scan_error(self, error):
        self.set_busy(False, t("main.scan_failed"))
        messagebox.showerror(t("main.scan_failed"), error)

    def start_delete_duplicates(self):
        if not self.allow_action():
            return
        count, size = duplicate_summary(self.db)
        if not count:
            messagebox.showinfo(t("main.no_dups_title"), t("main.no_dups"))
            return
        if not messagebox.askyesno(t("main.del_title"), t("main.del_text", n=count, size=f"{size / 1024 ** 3:.2f}"),
                                   icon="warning", default="no"):
            return
        self.set_busy(True, t("main.deleting"))

        def work():
            try:
                result = delete_duplicates(
                    self.db, progress=lambda i, n, p: i % 20 == 0 and self.post(
                        lambda: self.status.set(t("main.del_progress", i=i, n=n))))
                self.post(lambda: self.delete_done(result))
            except Exception as exc:
                self.post(lambda err=str(exc): self.delete_error(err))

        threading.Thread(target=work, daemon=True).start()

    def delete_done(self, result):
        text = t("main.del_done", deleted=result["deleted"], freed=f"{result['freed'] / 1024 ** 3:.2f}",
                 missing=result["already_missing"], skipped=len(result["skipped"]))
        self.set_busy(False, text)
        self.data_changed()
        if result["skipped"]:
            lines = [f"{path}\n   → {reason}" for path, reason in result["skipped"][:8]]
            if len(result["skipped"]) > 8:
                lines.append(t("main.del_more", n=len(result["skipped"]) - 8))
            messagebox.showwarning(t("main.del_skipped"), text + "\n\n" + "\n".join(lines))
        else:
            messagebox.showinfo(t("main.del_ready"), text)

    def delete_error(self, error):
        self.set_busy(False, "")
        self.refresh_stats()
        messagebox.showerror(t("main.del_error"), error)

    # ------------------------------------------------------------------ окна
    def reopen_application(self):
        """Щелчок по значку программы в Dock: вернуть главное окно и свёрнутые окна программы."""
        for child in self.root.winfo_children():
            try:
                if child.winfo_class() == "Toplevel" and child.state() == "iconic":
                    child.deiconify()
            except tk.TclError:
                pass
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass

    def open_gallery(self, mode="fresh"):
        self.navigate("gallery", mode)

    def open_export(self):
        self.navigate("new")

    def open_settings(self):
        self.navigate("settings")

    def on_language_changed(self):
        i18n.set_language(self.db.get_setting("ui_lang", "ru"))
        self.rebuild(target="settings")

    def on_scale_changed(self, value):
        # Reuse the localized rebuild path: explicit font tuples, Canvas images and px()
        # geometry must all be created again at the new scale, not just ttk styles.
        self.db.set_setting("ui_scale", value)
        set_ui_scale(value)
        apply_theme(self.root, self.db.get_setting("theme", "system"))
        self.rebuild(target="settings")

    def on_theme_changed(self, mode):
        apply_theme(self.root, mode)
        self._update_sidebar()
        if self.modal:
            self.modal.recolor()
        if self.viewer and self.viewer.row:
            self.viewer.canvas.configure(bg=palette()["viewer"])
            self.viewer.update_marks_ui()
        if self.gallery:
            self.gallery._metrics()
            self.gallery.drawn.clear()
            self.gallery.canvas.delete("all")
            if self.gallery.items:
                self.gallery.update_visible()
            else:
                self.gallery.refresh_preserving_scroll()
        if self.modal:
            self.modal.refresh_backdrop()

    def on_data_changed(self, imported=False):
        if imported:
            # The imported database replaces the settings too. Discard stale page controllers.
            from publisher.database import Database
            from publisher.exporter import migrate_settings
            from publisher import hosting
            self.db = Database(self.db.path)
            migrate_settings(self.db)
            hosting.migrate_legacy_github(self.db)
            self.folder.set(self.db.get_setting("last_folder", ""))
            i18n.set_language(self.db.get_setting("ui_lang", "ru"))
            set_ui_scale(self.db.get_setting("ui_scale", "100"))
            apply_theme(self.root, self.db.get_setting("theme", "system"))
            self.rebuild(preserve=False, target="settings")
        self.data_changed()
