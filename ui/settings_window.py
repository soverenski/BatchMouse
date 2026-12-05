"""Настройки программы (кнопка с шестерёнкой): язык интерфейса, тема, данные, о программе."""
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from publisher.i18n import LANGUAGES, t
from publisher.paths import data_dir, exports_dir
from publisher.version import APP_NAME, APP_DISPLAY_VERSION, APP_CREDIT, APP_REPO_URL, APP_DONATE_URL, APP_DONATE_USDT_TRC20
from .base import Button, Card, ScrollableFrame, UI_SCALE_OPTIONS, UI_ZOOM, fit_window, logo_image, open_path, open_url, px, reveal
from .dialogs import OnboardingDialog, RulesDialog
from .navigation import NavButton


class SettingsWindow:
    THEMES = ("system", "light", "dark")

    def __init__(self, parent, db, on_language, on_theme, on_data_change, *, shell=None):
        self.parent = parent
        self.shell = shell
        self.db = db
        self.on_language = on_language
        self.on_theme = on_theme
        self.on_data_change = on_data_change
        self.window = ttk.Frame(parent) if shell else tk.Toplevel(parent)
        self.dialog_parent = shell.root if shell else self.window
        if not shell:
            self.window.withdraw()
            self.window.title(t("set.title"))
            fit_window(self.window, 680, 760)
            self.window.minsize(560, 480)
        if shell:
            self.side = ttk.Frame(self.window, style="Sidebar.TFrame", padding=px(8))
            self.side.pack(side="left", fill="y")
            self.side.configure(width=px(190))
            self.side.pack_propagate(False)
            self.content = ttk.Frame(self.window)
            self.content.pack(side="left", fill="both", expand=True)
            self.sections = {}
            self.section_buttons = {}
            for key, label in (("general", "set.card_general"),
                               ("data", "set.card_data"), ("about", "set.card_about")):
                button = NavButton(self.side, key, t(label), lambda k=key: self.show_section(k))
                button.pack(fill="x", pady=2)
                self.section_buttons[key] = button
                # About lays out its own text and buttons against the available width.
                # The generic responsive frame preserves fixed wrap limits; here we
                # want wrapping to grow and shrink with the actual viewport instead.
                scroll = ScrollableFrame(self.content, padding=px(16), responsive=(key != "about"))
                self.sections[key] = scroll
            self._build(self.sections["general"].body)
            self.show_section("general")
        else:
            scroll = ScrollableFrame(self.window, padding=20)
            scroll.pack(fill="both", expand=True)
            self._build(scroll.body)
            reveal(self.window)

    def show_section(self, key):
        self.section = key
        for name, page in self.sections.items():
            if name == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
            self.section_buttons[name].set_view(False, name == key)

    def _build(self, body):
        if not self.shell:
            ttk.Label(body, text=t("set.title"), style="Title.TLabel").pack(anchor="w", pady=(0, 12))
        general = Card(body, text=t("set.card_general"), padding=14)
        general.pack(fill="x", pady=6)
        general.columnconfigure(1, weight=1)
        card = general
        ttk.Label(card, text=t("set.language")).grid(row=0, column=0, sticky="w", pady=6, padx=(0, 12))
        current = self.db.get_setting("ui_lang", "ru")
        self.lang_var = tk.StringVar(value=LANGUAGES.get(current, LANGUAGES["ru"]))
        combo = ttk.Combobox(card, textvariable=self.lang_var, values=list(LANGUAGES.values()),
                             state="readonly", width=24)
        combo.grid(row=0, column=1, sticky="w")
        combo.bind("<<ComboboxSelected>>", self.change_language)

        ttk.Label(card, text=t("set.theme")).grid(row=1, column=0, sticky="w", pady=6, padx=(0, 12))
        theme_names = {key: t(f"set.theme_{key}") for key in self.THEMES}
        self.theme_names = theme_names
        self.theme_var = tk.StringVar(value=theme_names.get(self.db.get_setting("theme", "system"), theme_names["system"]))
        combo = ttk.Combobox(card, textvariable=self.theme_var, values=list(theme_names.values()),
                             state="readonly", width=24)
        combo.grid(row=1, column=1, sticky="w")
        combo.bind("<<ComboboxSelected>>", self.change_theme)

        ttk.Label(card, text=t("set.ui_scale")).grid(row=2, column=0, sticky="w", pady=6, padx=(0, 12))
        current_scale = self.db.get_setting("ui_scale", "100")
        if current_scale not in UI_SCALE_OPTIONS:
            current_scale = "100"
        self.scale_var = tk.StringVar(value=current_scale + " %")
        self.scale_combo = ttk.Combobox(card, textvariable=self.scale_var,
                                        values=[v + " %" for v in UI_SCALE_OPTIONS], state="readonly", width=24)
        self.scale_combo.grid(row=2, column=1, sticky="w")
        self.scale_combo.bind("<<ComboboxSelected>>", self.change_scale)
        ttk.Label(card, text=t("set.ui_scale_hint"), style="Muted.TLabel", wraplength=px(540),
                  justify="left").grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 6))

        card = Card(self.sections["data"].body if self.shell else body, text=t("set.card_data"), padding=14)
        card.pack(fill="x", pady=6)
        ttk.Label(card, text=t("set.data_where"), style="Muted.TLabel").pack(anchor="w")
        ttk.Label(card, text=str(data_dir()), wraplength=px(480) if self.shell else 560).pack(anchor="w", pady=(2, 8))
        row = ttk.Frame(card)
        row.pack(fill="x")
        for key, command in (("set.open_data", lambda: open_path(data_dir())), ("set.import_old", self.import_old), ("set.relocate", self.relocate)):
            Button(row, text=t(key), command=command).pack(anchor="w", pady=3)
        ttk.Label(card, text=t("set.data_hint"), style="Muted.TLabel", wraplength=px(480) if self.shell else 560, justify="left").pack(
            anchor="w", pady=(8, 0))

        card = Card(self.sections["about"].body if self.shell else body, text=t("set.card_about"), padding=14)
        card.pack(fill="x", pady=6)
        head = ttk.Frame(card)
        head.pack(fill="x")
        logo = logo_image(72)
        if logo is not None:
            logo_label = ttk.Label(head, image=logo)
            logo_label.image = logo
            logo_label.pack(side="left", padx=(0, 14))
        info = ttk.Frame(head)
        info.pack(side="left", fill="x", expand=True)
        # Use all the available space beside the logo, not a fixed 370 px column.
        labels = []
        for text, style, pady in (
            (f"{APP_NAME} {APP_DISPLAY_VERSION}", "Heading.TLabel", (0, 0)),
            (APP_CREDIT, "Muted.TLabel", (0, 0)),
            (t("set.about_text"), "TLabel", (4, 4)),
            (t("set.license"), "Muted.TLabel", (0, 2)),
            (t("set.disclaimer"), "Muted.TLabel", (0, 0)),
        ):
            label = ttk.Label(info, text=text, style=style, anchor="w",
                              justify="left", wraplength=px(280))
            label.pack(fill="x", pady=pady)
            labels.append(label)

        def fit_text(event):
            if event.width <= 1:
                return
            width = max(1, event.width - px(4))
            for label in labels:
                if int(label.cget("wraplength")) != width:
                    label.configure(wraplength=width)

        info.bind("<Configure>", fit_text, add="+")

        # Equal-width actions form a single row across the card. Stack them if
        # translated labels / high DPI would otherwise make a button unreadable.
        row = ttk.Frame(card)
        row.pack(fill="x", pady=(px(12), 0))
        buttons = (
            Button(row, text=t("set.tour"), command=lambda: OnboardingDialog(self.dialog_parent, self.db)),
            Button(row, text=t("set.rules"), icon="rules",
                   command=(lambda: self.shell.navigate("rules")) if self.shell else lambda: RulesDialog(self.window)),
            Button(row, text=t("set.source"), command=lambda: open_url(APP_REPO_URL)),
        )
        gap = px(8)
        horizontal = None

        def arrange_actions(wide):
            nonlocal horizontal
            if horizontal == wide:
                return
            horizontal = wide
            for column in range(5):
                action = column % 2 == 0
                row.columnconfigure(column,
                                    weight=1 if (wide and action) or column == 0 else 0,
                                    minsize=gap if wide and not action else 0,
                                    uniform="about_actions" if wide and action else "")
            for index, button in enumerate(buttons):
                button.grid_forget()
                button.grid(row=0 if wide else index, column=index * 2 if wide else 0,
                            sticky="ew",
                            pady=(0, gap if not wide and index < 2 else 0))

        def fit_actions(event):
            if event.width > 1:
                # Never shrink below the longest translated caption.
                arrange_actions(event.width >= 3 * max(b.winfo_reqwidth() for b in buttons) + 2 * gap)

        arrange_actions(True)
        row.bind("<Configure>", fit_actions, add="+")

        # Поддержка автора — отдельный блок, не часть описания программы.
        support = Card(self.sections["about"].body if self.shell else body, text=t("set.card_support"), padding=14)
        support.pack(fill="x", pady=6)
        support_text = ttk.Label(support, text=t("set.support_text"), style="Muted.TLabel", anchor="w",
                                 justify="left", wraplength=px(480) if self.shell else 560)
        support_text.pack(fill="x")
        support.bind("<Configure>", lambda e: support_text.configure(wraplength=max(1, e.width - px(40))) if e.width > 1 else None, add="+")
        Button(support, text=t("set.support_btn"), command=lambda: open_url(APP_DONATE_URL)).pack(anchor="w", pady=(px(10), 0))

        ttk.Separator(support).pack(fill="x", pady=(px(12), px(8)))
        crypto_text = ttk.Label(support, text=t("set.support_crypto"), style="Muted.TLabel", anchor="w",
                                justify="left", wraplength=px(480) if self.shell else 560)
        crypto_text.pack(fill="x")
        support.bind("<Configure>", lambda e: crypto_text.configure(wraplength=max(1, e.width - px(40))) if e.width > 1 else None, add="+")
        # Без StringVar: локальная переменная удаляется сборщиком мусора, и поле оставалось пустым.
        address = ttk.Entry(support)
        address.insert(0, APP_DONATE_USDT_TRC20)
        address.configure(state="readonly")
        address.pack(fill="x", pady=(px(6), 0))
        address.bind("<FocusIn>", lambda e: address.selection_range(0, "end"), add="+")
        copied = ttk.Label(support, text="", style="Muted.TLabel")

        def copy_address():
            try:
                support.clipboard_clear()
                support.clipboard_append(APP_DONATE_USDT_TRC20)
                support.update_idletasks()
            except tk.TclError:
                return
            copied.configure(text=t("set.support_copied"))
            copy_button.config(text=t("set.support_copied"))

            def restore():
                try:
                    copied.configure(text="")
                    copy_button.config(text=t("set.support_copy"))
                except tk.TclError:
                    pass                                          # окно закрыто
            support.after(2500, restore)

        copy_row = ttk.Frame(support)
        copy_row.pack(fill="x", pady=(px(8), 0))
        copy_button = Button(copy_row, text=t("set.support_copy"), command=copy_address)
        copy_button.pack(side="left")

        if not self.shell:
            Button(body, text=t("common.close"), command=self.window.destroy).pack(anchor="e", pady=(14, 0))

    def change_language(self, _event=None):
        name = self.lang_var.get()
        code = next((c for c, n in LANGUAGES.items() if n == name), "ru")
        if code == self.db.get_setting("ui_lang", "ru"):
            return
        if self.shell and not self.shell.allow_action():
            self.lang_var.set(LANGUAGES[self.db.get_setting("ui_lang", "ru")])
            return
        self.db.set_setting("ui_lang", code)
        if not self.shell:
            self.window.destroy()
        self.on_language()

    def change_scale(self, _event=None):
        value = self.scale_var.get().split()[0]
        if value not in UI_SCALE_OPTIONS:
            return
        if self.shell:
            if int(value) / 100 == UI_ZOOM["value"]:
                return
            if not self.shell.allow_action():
                self.scale_var.set(f"{round(UI_ZOOM['value'] * 100)} %")
                return
            self.shell.on_scale_changed(value)
        else:
            self.db.set_setting("ui_scale", value)
            from .base import set_ui_scale, apply_theme
            set_ui_scale(value)
            apply_theme(self.parent.winfo_toplevel(), self.db.get_setting("theme", "system"))
            self.window.destroy()
            SettingsWindow(self.parent, self.db, self.on_language, self.on_theme, self.on_data_change)

    def change_theme(self, _event=None):
        name = self.theme_var.get()
        mode = next((k for k, v in self.theme_names.items() if v == name), "system")
        self.db.set_setting("theme", mode)
        self.on_theme(mode)

    def relocate(self):
        """Окно «Сменить путь к архиву»: указываем, где архив лежит теперь."""
        if self.shell and not self.shell.allow_action():
            return
        win = tk.Toplevel(self.dialog_parent)
        win.withdraw()
        win.title(t("set.relocate"))
        win.transient(self.dialog_parent)
        fit_window(win, 640, 430)
        body = ttk.Frame(win, padding=22)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=t("set.relocate"), style="Heading.TLabel").pack(anchor="w")
        ttk.Label(body, text=t("set.relocate_hint"), style="Muted.TLabel", wraplength=px(480) if self.shell else 560, justify="left").pack(
            anchor="w", pady=(4, 14))
        old_var, new_var = tk.StringVar(value=self.db.common_root()), tk.StringVar()
        ttk.Label(body, text=t("set.relocate_old")).pack(anchor="w")
        ttk.Entry(body, textvariable=old_var).pack(fill="x", pady=(2, 10))
        ttk.Label(body, text=t("set.relocate_new")).pack(anchor="w")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(2, 10))
        ttk.Entry(row, textvariable=new_var).pack(side="left", fill="x", expand=True)

        def pick():
            chosen = filedialog.askdirectory(title=t("set.relocate_pick"), parent=win)
            if chosen:
                new_var.set(chosen)

        Button(row, text=t("main.choose_folder"), command=pick).pack(side="left", padx=(8, 0))

        def apply():
            if self.shell and not self.shell.allow_action():
                return
            old_root, new_root = old_var.get().strip(), new_var.get().strip()
            if not old_root or not new_root:
                return
            try:
                count = self.db.relocate(old_root, new_root, dry_run=True)
                if not count:
                    messagebox.showwarning(t("set.relocate"), t("set.relocate_none"), parent=win)
                    return
                if not messagebox.askyesno(t("set.relocate"), t("set.relocate_confirm", n=count, old=old_root,
                                                                 new=new_root), parent=win):
                    return
                done = self.db.relocate(old_root, new_root)
            except Exception as exc:
                messagebox.showerror(t("set.relocate"), t("set.relocate_error", error=exc), parent=win)
                return
            messagebox.showinfo(t("set.relocate"), t("set.relocate_done", n=done), parent=win)
            win.destroy()
            self.on_data_change()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        Button(buttons, text=t("common.cancel"), command=win.destroy).pack(side="right", padx=(8, 0))
        Button(buttons, text=t("set.relocate_apply"), style="Accent.TButton", command=apply).pack(side="right")
        reveal(win, modal=bool(self.shell))

    def import_old(self):
        if self.shell and not self.shell.allow_action():
            return
        if self.shell and self.shell.export:
            self.shell.export.save_settings()
        chosen = filedialog.askdirectory(title=t("set.import_pick"), parent=self.dialog_parent)
        if not chosen:
            return
        base = Path(chosen)
        database = next((p for p in (base / "data" / "archive.sqlite3", base / "archive.sqlite3") if p.is_file()), None)
        if database is None:
            messagebox.showerror(t("set.import_title"), t("set.import_none"), parent=self.dialog_parent)
            return
        target = data_dir() / "archive.sqlite3"
        if database.resolve() == target.resolve():
            messagebox.showinfo(t("set.import_title"), t("set.import_same"), parent=self.dialog_parent)
            return
        if not messagebox.askyesno(t("set.import_title"), t("set.import_confirm", src=database), icon="warning",
                                   default="no", parent=self.dialog_parent):
            return
        data_dir().mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, target.with_name("archive.backup.sqlite3"))
        shutil.copy2(database, target)
        old_exports = database.parent.parent / "exports" if database.parent.name == "data" else base / "exports"
        if old_exports.is_dir():
            shutil.copytree(old_exports, exports_dir(), dirs_exist_ok=True)
        messagebox.showinfo(t("set.import_title"), t("set.import_done"), parent=self.dialog_parent)
        if not self.shell:
            self.window.destroy()
            self.on_data_change()
        else:
            self.on_data_change(imported=True)
