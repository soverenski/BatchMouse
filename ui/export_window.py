"""Окно «Выгрузка в Pinterest»: три вкладки по порядку действий — Новая выгрузка, Мои выгрузки, Хранилище."""
import queue
import threading
import tkinter as tk
from datetime import date, datetime, timedelta, timezone
from tkinter import filedialog, messagebox, ttk

from publisher import batches, hosting, report
from publisher.exporter import (EXPORT_DEFAULTS, LANG_DATA, TEXT_KEYS, ExportError, create_export, detect_timezone,
                        load_text_settings, parse_date, preview_titles)
from publisher.hosting import HostingError
from publisher.i18n import LANGUAGE_NAMES, get_language, t
from publisher.paths import exports_dir
from .base import Button, Card, ScrollableFrame, fit_window, open_path, px, reveal, track_undo, warn_badge
from .dialogs import RulesDialog


_SIZE_CACHE = {}


def folder_size(path):
    """Размер файлов в папке в байтах; None, если папки нет. Результат помним, пока папка не менялась:
    подсчёт по тысячам файлов на каждое обновление списка заметно тормозит (особенно на Mac)."""
    import os
    import time
    from pathlib import Path
    path = Path(path)
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return None
    if not path.is_dir():
        return None
    cached = _SIZE_CACHE.get(str(path))
    if cached and cached[0] == mtime and time.monotonic() - cached[2] < 300:
        return cached[1]
    total = 0
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if entry.is_file():
                        total += entry.stat().st_size
                except OSError:
                    pass
    except OSError:
        return None
    _SIZE_CACHE[str(path)] = (mtime, total, time.monotonic())
    return total


def format_size(size):
    if size is None:
        return "—"
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.2f} " + t("unit.gb")
    return f"{size / 1024 ** 2:.1f} " + t("unit.mb")


def parse_ui_date(value, language):
    """Даты в русском поле можно вводить как ДД-ММ-ГГГГ или в прежнем ISO-формате."""
    if language == "ru":
        try:
            return datetime.strptime(value.strip(), "%d-%m-%Y").date()
        except ValueError:
            pass
    return parse_date(value)


def display_date(value, language):
    """Форматируем только дату для интерфейса, не меняя время или часовой пояс."""
    if language == "ru" and value:
        try:
            return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d-%m-%Y") + value[10:]
        except ValueError:
            pass
    return value


class ExportPages(ttk.Frame):
    """Persistent pages controlled by the main sidebar instead of a second tab bar."""
    def __init__(self, parent, shell):
        super().__init__(parent)
        self.shell = shell
        self.pages = []
        self.current = None

    def add(self, page, **_options):
        self.pages.append(page)
        if self.current is None:
            self.show(page)

    def show(self, page):
        if self.current is page:
            return
        if self.current is not None:
            self.current.pack_forget()
        self.current = page
        page.pack(fill="both", expand=True)

    def select(self, page):
        self.shell.navigate(("new", "batches", "host")[self.pages.index(page)])


class ExportWindow:
    def __init__(self, parent, db, on_change, *, shell=None):
        self.parent = parent
        self.shell = shell
        self.db = db
        self.on_change = on_change
        self.jobs = queue.Queue()
        self.busy = False
        self.closed = False
        self.action_buttons = []
        self.date_language = get_language()  # язык поля при открытии окна
        self.template_window = None
        self.examples_window = None
        hosting.migrate_legacy_github(db)
        self.window = ttk.Frame(parent) if shell else tk.Toplevel(parent)
        self.dialog_parent = self.window.winfo_toplevel() if shell else self.window
        if not shell:
            self.window.withdraw()
            self.window.title(t("exp.title"))
            fit_window(self.window, 1000, 900)
            self.window.minsize(760, 520)
            self.window.protocol("WM_DELETE_WINDOW", self.close)

        self.status = tk.StringVar()
        self.summary = tk.StringVar()
        self.sizes_text = tk.StringVar()
        self._init_variables()
        self._build()
        self.refresh_summary()
        self.refresh_batches()
        self._poll_job = self.window.after(100, self._poll)
        if not shell:
            reveal(self.window)

    # ------------------------------------------------------------------ данные
    def _init_variables(self):
        saved = self.db.get_settings({**EXPORT_DEFAULTS})
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        suggested = tomorrow
        last = self.db.last_scheduled()
        if last:
            try:
                from zoneinfo import ZoneInfo
                zone = ZoneInfo((saved["tz"] or detect_timezone()).strip())
                local_last = datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc).astimezone(zone)
                suggested = max(suggested, (local_last.date() + timedelta(days=1)).isoformat())
            except Exception:
                pass
        try:
            saved_day = parse_ui_date(saved["start_date"], "ru").isoformat()
        except ExportError:
            saved_day = ""
        saved["start_date"] = display_date(max(saved_day, suggested), self.date_language)
        if not saved["tz"]:
            saved["tz"] = detect_timezone()
        self.vars = {key: track_undo(tk.StringVar(value=saved[key]))
                     for key in ("board", "link", "start_date", "times", "tz", "max_pins", "max_side")}
        self.shuffle_var = tk.BooleanVar(value=saved["shuffle"] == "1")
        self.lang = saved["content_lang"] if saved["content_lang"] in LANG_DATA else "en"
        self.lang_var = tk.StringVar(value=LANGUAGE_NAMES[self.lang])
        self.text_vars = {key: track_undo(tk.StringVar()) for key in TEXT_KEYS}
        self._load_texts(self.lang)
        self.provider_key = hosting.current_provider(self.db)
        self.provider_var = tk.StringVar(value=t(f"host.{self.provider_key}.name"))
        self.host_vars = {}

    def _load_texts(self, lang):
        values = load_text_settings(self.db, lang)
        for key in TEXT_KEYS:
            self.text_vars[key].set(values[key])

    def _save_texts(self, lang):
        self.db.set_settings({f"{key}_{lang}": self.text_vars[key].get() for key in TEXT_KEYS})

    def collect_cfg(self):
        cfg = {key: var.get() for key, var in self.vars.items()}
        try:
            cfg["start_date"] = parse_ui_date(cfg["start_date"], self.date_language).isoformat()
        except ExportError:
            # Предпросмотр названий и сохранение остальных полей не требуют корректной даты.
            pass
        cfg["shuffle"] = "1" if self.shuffle_var.get() else "0"
        cfg["content_lang"] = self.lang
        for key in TEXT_KEYS:
            cfg[key] = self.text_vars[key].get()
        return cfg

    def save_settings(self):
        cfg = self.collect_cfg()
        settings = {k: v for k, v in cfg.items() if k not in TEXT_KEYS}
        try:
            settings["start_date"] = parse_date(settings["start_date"]).isoformat()
        except ExportError:
            # Не заменяем сохранённую корректную дату незавершённым или ошибочным вводом.
            settings.pop("start_date", None)
        self.db.set_settings(settings)
        self._save_texts(self.lang)
        self.save_host()

    def host_cfg(self):
        return {key: (str(var.get()) if not isinstance(var, tk.BooleanVar) else ("1" if var.get() else "0"))
                for key, var in self.host_vars.items()}

    def save_host(self):
        if self.host_vars:
            hosting.save_config(self.db, self.provider_key, self.host_cfg())
        self.db.set_setting("host_provider", self.provider_key)

    # ---------------------------------------------------------------- интерфейс
    def _build(self):
        if not self.shell:
            header = ttk.Frame(self.window, padding=(16, 12, 16, 0))
            header.pack(fill="x")
            ttk.Label(header, text=t("exp.title"), style="Title.TLabel").pack(side="left")
            Button(header, text=t("exp.rules"), icon="rules", command=lambda: RulesDialog(self.window)).pack(side="right")
        self.notebook = ExportPages(self.window, self.shell) if self.shell else ttk.Notebook(self.window)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=8)
        self.tab_new = ScrollableFrame(self.notebook, responsive=bool(self.shell))
        self.tab_list = ScrollableFrame(self.notebook, responsive=bool(self.shell))
        self.tab_host = ScrollableFrame(self.notebook, responsive=bool(self.shell))
        self.notebook.add(self.tab_new, text="  1 · " + t("exp.tab_new") + "  ")
        self.notebook.add(self.tab_list, text="  2 · " + t("exp.tab_list") + "  ")
        self.notebook.add(self.tab_host, text="  3 · " + t("exp.tab_host") + "  ")
        self._build_new(self.tab_new.body)
        self._build_list(self.tab_list.body)
        self._build_host(self.tab_host.body)

        footer = ttk.Frame(self.window, padding=(16, 0, 16, 10))
        footer.pack(fill="x")
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel", wraplength=900, justify="left").pack(
            side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=140)

    def _row(self, parent, row, label_key, var, warn=None, width=44):
        ttk.Label(parent, text=t(label_key), wraplength=px(250) if self.shell else 0).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
        ttk.Entry(parent, textvariable=var, width=min(width, 28) if self.shell else width).grid(row=row, column=1, sticky="ew", pady=4)
        if warn:
            warn_badge(parent, warn).grid(row=row, column=2, padx=(8, 0))

    def _build_new(self, body):
        if self.shell:
            ttk.Label(body, text=t("exp.tab_new"), style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        ttk.Label(body, textvariable=self.summary, style="Heading.TLabel", wraplength=860).pack(anchor="w")
        ttk.Label(body, text=t("exp.new_hint"), style="Muted.TLabel", wraplength=860).pack(anchor="w", pady=(2, 10))

        card = Card(body, text=t("exp.card_pinterest"), padding=12)
        card.pack(fill="x", pady=6)
        card.columnconfigure(1, weight=1)
        self._row(card, 0, "exp.board", self.vars["board"], warn="warn.board")
        self._row(card, 1, "exp.link", self.vars["link"])

        card = Card(body, text=t("exp.card_texts"), padding=12)
        card.pack(fill="x", pady=6)
        card.columnconfigure(1, weight=1)
        ttk.Label(card, text=t("exp.language")).grid(row=0, column=0, sticky="w", pady=4, padx=(0, 12))
        combo = ttk.Combobox(card, textvariable=self.lang_var, values=[LANGUAGE_NAMES[c] for c in LANG_DATA if c in LANGUAGE_NAMES],
                             state="readonly", width=20)
        combo.grid(row=0, column=1, sticky="w", pady=4)
        combo.bind("<<ComboboxSelected>>", self.on_text_language)
        self._row(card, 1, "exp.title_tpl", self.text_vars["title_tpl"])
        self._row(card, 2, "exp.memory_words", self.text_vars["memory_words"])
        self._row(card, 3, "exp.desc_tpl", self.text_vars["desc_tpl"])
        self._row(card, 4, "exp.keywords", self.text_vars["keywords"])
        text_actions = ttk.Frame(card)
        text_actions.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        Button(text_actions, text=t("exp.examples"), command=self.show_examples).pack(side="left")
        self.template_button = Button(text_actions, text=t("exp.template_help"), command=self.show_template_help)
        self.template_button.pack(side="left", padx=(8, 0))

        card = Card(body, text=t("exp.card_schedule"), padding=12)
        card.pack(fill="x", pady=6)
        card.columnconfigure(1, weight=1)
        self._row(card, 0, "exp.start_date", self.vars["start_date"], warn="warn.date")
        self._row(card, 1, "exp.times", self.vars["times"])
        self._row(card, 2, "exp.tz", self.vars["tz"])
        self._row(card, 3, "exp.max_pins", self.vars["max_pins"], warn="warn.limit200")
        ttk.Label(card, text=t("exp.times_hint"), style="Muted.TLabel", wraplength=820, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(card, text=t("exp.shuffle"), variable=self.shuffle_var).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

        card = Card(body, text=t("exp.card_images"), padding=12)
        card.pack(fill="x", pady=6)
        card.columnconfigure(1, weight=1)
        self._row(card, 0, "exp.max_side", self.vars["max_side"])
        self.host_summary = tk.StringVar()
        ttk.Label(card, textvariable=self.host_summary, style="Muted.TLabel", wraplength=820, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        Button(card, text=t("exp.change_host"), command=lambda: self.notebook.select(self.tab_host)).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.create_button = Button(body, text=t("exp.create"), style="Accent.TButton", command=self.start_export)
        self.create_button.pack(anchor="w", pady=(14, 4))
        self.action_buttons.append(self.create_button)
        ttk.Label(body, text=t("exp.create_hint"), style="Muted.TLabel", wraplength=820).pack(anchor="w")

    def _build_list(self, body):
        if self.shell:
            ttk.Label(body, text=t("exp.tab_list"), style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        ttk.Label(body, text=t("exp.list_hint"), style="Muted.TLabel", wraplength=860).pack(anchor="w")
        ttk.Label(body, textvariable=self.sizes_text, style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        columns = ("batch", "count", "size", "stage", "period")
        self.tree = ttk.Treeview(body, columns=columns, show="headings", height=8, selectmode="browse")
        for col, key, width in (("batch", "col.batch", 170), ("count", "col.photos", 60), ("size", "col.size", 90),
                                ("stage", "col.stage", 190), ("period", "col.period", 200)):
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="x")
        if self.shell:
            hbar = ttk.Scrollbar(body, orient="horizontal", command=self.tree.xview)
            hbar.pack(fill="x")
            self.tree.configure(xscrollcommand=hbar.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.update_next_step())

        self.stepper = ttk.Frame(body)
        self.stepper.pack(fill="x", pady=(12, 4))
        self.stage_labels = []
        for index, stage in enumerate(batches.STAGES):
            label = ttk.Label(self.stepper, text=f"{index + 1}. " + t(f"stage.{stage}"), style="Muted.TLabel")
            if self.shell:
                label.grid(row=index // 3, column=index % 3, sticky="w", padx=(0, 12), pady=2)
            else:
                label.pack(side="left", padx=(0, 14))
            self.stage_labels.append(label)

        self.next_button = Button(body, text=t("next.upload"), style="Accent.TButton", command=self.do_next_step)
        self.next_button.pack(anchor="w", pady=(6, 2))
        self.next_hint = tk.StringVar()
        ttk.Label(body, textvariable=self.next_hint, style="Muted.TLabel", wraplength=860, justify="left").pack(
            anchor="w")
        self.action_buttons.append(self.next_button)

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(12, 0))
        Button(row, text=t("exp.open_folder"), command=self.open_batch_folder).pack(side="left")
        Button(row, text=t("exp.import_report"), command=self.import_report).pack(side="left", padx=8)
        actions = (("exp.m_check", self.check_links), ("exp.m_accept", self.mark_accepted),
                   ("exp.m_clean", self.clean_hosting), ("exp.m_reset", self.reset_batch))
        labels = [t(key) for key, _ in actions]
        self.more_var = tk.StringVar(value=t("exp.more"))
        self.more_combo = ttk.Combobox(row, textvariable=self.more_var, values=labels, state="readonly",
                                       width=max(12, min(38, max(map(len, labels)))))
        def select_action(_event=None):
            label = self.more_var.get()
            self.more_var.set(t("exp.more"))
            for text, (_, callback) in zip(labels, actions):
                if label == text:
                    callback()
                    break
        self.more_combo.bind("<<ComboboxSelected>>", select_action)
        # This is a list of commands, not a persistent value. Do not execute commands
        # when scrolling through adjacent form controls with the mouse wheel.
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.more_combo.bind(sequence, lambda _event: "break")
        self.more_combo.pack(side="left")

    def _build_host(self, body):
        if self.shell:
            ttk.Label(body, text=t("exp.tab_host"), style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        ttk.Label(body, text=t("host.intro"), style="Muted.TLabel", wraplength=860).pack(anchor="w", pady=(0, 10))
        card = Card(body, text=t("host.card_provider"), padding=12)
        card.pack(fill="x", pady=6)
        card.columnconfigure(1, weight=1)
        ttk.Label(card, text=t("host.provider")).grid(row=0, column=0, sticky="w", padx=(0, 12))
        names = [t(f"host.{key}.name") for key in hosting.ORDER]
        combo = ttk.Combobox(card, textvariable=self.provider_var, values=names, state="readonly", width=30 if self.shell else 44)
        combo.grid(row=0, column=1, sticky="w")
        combo.bind("<<ComboboxSelected>>", self.on_provider_change)
        self.host_help = tk.StringVar()
        ttk.Label(card, textvariable=self.host_help, style="Muted.TLabel", wraplength=820, justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        self.host_card = Card(body, text=t("host.card_settings"), padding=12)
        self.host_card.pack(fill="x", pady=6)
        self.host_card.columnconfigure(1, weight=1)
        self.build_host_fields()

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        self.test_button = Button(row, text=t("host.test"), command=self.test_host)
        self.test_button.pack(side="left")
        Button(row, text=t("host.save"), style="Accent.TButton", command=self.save_host_clicked).pack(
            side="left", padx=8)
        self.action_buttons.append(self.test_button)
        self.public_url_text = tk.StringVar()
        ttk.Label(body, textvariable=self.public_url_text, style="Muted.TLabel", wraplength=860).pack(
            anchor="w", pady=(8, 0))
        self.update_host_summary()

    def build_host_fields(self):
        for child in self.host_card.winfo_children():
            child.destroy()
        provider = hosting.PROVIDERS[self.provider_key]
        stored = hosting.load_config(self.db, self.provider_key)
        self.host_vars = {}
        for row, field in enumerate(provider.fields):
            label = t(f"host.{self.provider_key}.{field.key}")
            if field.kind == "bool":
                var = tk.BooleanVar(value=str(stored.get(field.key, field.default)) == "1")
                ttk.Checkbutton(self.host_card, text=label, variable=var).grid(
                    row=row, column=0, columnspan=2, sticky="w", pady=4)
            else:
                var = track_undo(tk.StringVar(value=stored.get(field.key, field.default)))
                ttk.Label(self.host_card, text=label, wraplength=px(230) if self.shell else 0).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
                ttk.Entry(self.host_card, textvariable=var, width=28 if self.shell else 52,
                          show="•" if field.kind == "password" else "").grid(row=row, column=1, sticky="ew", pady=4)
            self.host_vars[field.key] = var
        self.host_help.set(t(f"host.{self.provider_key}.help"))

    def update_host_summary(self):
        try:
            url = hosting.PROVIDERS[self.provider_key].base_url(self.host_cfg())
        except HostingError:
            url = ""
        name = t(f"host.{self.provider_key}.name")
        text = t("exp.host_summary", name=name, url=url or t("exp.url_unknown"))
        self.host_summary.set(text)
        self.public_url_text.set(t("host.public_url", url=url or t("exp.url_unknown")))

    # --------------------------------------------------------------- события
    def close(self):
        self.closed = True
        self.window.after_cancel(self._poll_job)
        try:
            self.save_settings()
        except Exception:
            pass
        self.window.destroy()

    def on_text_language(self, _event=None):
        new_name = self.lang_var.get()
        new_lang = next((code for code, name in LANGUAGE_NAMES.items() if name == new_name and code in LANG_DATA), self.lang)
        if new_lang == self.lang:
            return
        self._save_texts(self.lang)
        self.lang = new_lang
        self._load_texts(new_lang)
        self.db.set_setting("content_lang", new_lang)

    def on_provider_change(self, _event=None):
        self.save_host()
        name = self.provider_var.get()
        self.provider_key = next((k for k in hosting.ORDER if t(f"host.{k}.name") == name), self.provider_key)
        self.db.set_setting("host_provider", self.provider_key)
        self.build_host_fields()
        self.update_host_summary()
        self.update_next_step()

    def save_host_clicked(self):
        self.save_host()
        self.update_host_summary()
        self.status.set(t("host.saved"))

    def refresh_summary(self):
        stats = self.db.stats()
        text = t("exp.summary", ready=stats["ready"], exported=stats["exported"], accepted=stats["pinterest"])
        last = self.db.last_scheduled()
        if last:
            text += " • " + t("exp.last_pin", date=display_date(last[:10], self.date_language))
        self.summary.set(text)

    def selected_batch(self):
        selection = self.tree.selection()
        if selection:
            return selection[0]
        children = self.tree.get_children()
        return children[0] if children else None

    def refresh_batches(self):
        keep = self.tree.selection()
        for item in self.tree.get_children():
            self.tree.delete(item)
        rows = list(self.db.batches())
        settings = self.db.all_settings()             # один запрос вместо двух на каждую выгрузку
        total = 0
        on_host = 0
        for row in rows:
            size = folder_size(exports_dir() / row["batch"] / "images")
            stage = batches.stage_of(self.db, row, settings)
            if size is not None:
                total += size
                if batches.host_state(self.db, row["batch"], settings) in ("uploaded", "verified"):
                    on_host += size
            first = display_date((row["first_at"] or "")[:10], self.date_language)
            last = display_date((row["last_at"] or "")[:10], self.date_language)
            period = f"{first} → {last}"
            self.tree.insert("", "end", iid=row["batch"], values=(
                row["batch"], row["cnt"], format_size(size) if size is not None else t("exp.folder_deleted"),
                t(f"stage.{stage}"), period))
        self.sizes_text.set(t("exp.sizes", total=format_size(total), host=format_size(on_host)))
        if keep and self.tree.exists(keep[0]):
            self.tree.selection_set(keep[0])
        self.update_next_step(rows, settings)

    def update_next_step(self, rows=None, settings=None):
        """rows/settings — свежий снимок из refresh_batches, чтобы не читать базу второй раз."""
        batch = self.selected_batch()
        if batch is None:
            self.next_button.config(text=t("next.none"), state="disabled")
            self.next_hint.set(t("next.none_hint"))
            for label in self.stage_labels:
                label.configure(style="Muted.TLabel")
            return
        row = next((r for r in (rows if rows is not None else self.db.batches()) if r["batch"] == batch), None)
        if row is None:
            return
        stage = batches.stage_of(self.db, row, settings)
        can_upload = hosting.PROVIDERS[self.provider_key].can_upload
        action = batches.next_action(stage, can_upload)
        self.next_button.config(text=t(f"next.{action}"), state="disabled" if action == "done" or self.busy else "normal")
        self.next_hint.set(t(f"next.{action}_hint"))
        current = batches.STAGES.index(stage)
        for index, label in enumerate(self.stage_labels):
            label.configure(style="Success.TLabel" if index < current else
                            ("Heading.TLabel" if index == current else "Muted.TLabel"))

    def set_busy(self, busy, text=""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in self.action_buttons:
            button.config(state=state)
        self.status.set(text)
        try:
            if busy:
                self.progress.pack(side="right")
                self.progress.start(12)
            else:
                self.progress.stop()
                self.progress.pack_forget()
        except tk.TclError:
            pass
        if not busy:
            self.update_next_step()
        if self.shell:
            self.shell.busy_changed()

    def run_job(self, work, done, busy_text):
        if self.shell and not self.shell.allow_action():
            return
        if self.busy:
            return

        def progress(text):
            self.jobs.put(("progress", text))

        def runner():
            try:
                result = work(progress)
            except (ExportError, HostingError, ValueError) as exc:
                self.jobs.put(("error", str(exc)))
            except Exception as exc:
                self.jobs.put(("error", t("err.unexpected", error=exc)))
            else:
                self.jobs.put(("done", (done, result)))

        self.set_busy(True, busy_text)
        threading.Thread(target=runner, daemon=True).start()

    def _poll(self):
        if self.closed:
            return
        try:
            while True:
                kind, payload = self.jobs.get_nowait()
                if kind == "progress":
                    self.status.set(payload)
                elif kind == "done":
                    callback, result = payload
                    self.set_busy(False)
                    callback(result)
                    if self.shell:
                        self.shell.data_changed()
                elif kind == "error":
                    self.set_busy(False, t("exp.failed"))
                    if self.shell:
                        self.shell.data_changed()
                    messagebox.showerror(t("exp.failed"), payload, parent=self.dialog_parent)
        except queue.Empty:
            pass
        self._poll_job = self.window.after(100, self._poll)

    # --------------------------------------------------------------- действия
    def ensure_rules_ack(self):
        if self.db.get_setting("rules_ack", "") == "1":
            return True
        dialog = RulesDialog(self.dialog_parent, require_ack=True, db=self.db)
        self.window.wait_window(dialog.window)
        return dialog.accepted

    def current_base_url(self):
        return hosting.PROVIDERS[self.provider_key].base_url(self.host_cfg())

    def show_template_help(self):
        """Переменные шаблонов в отдельной справке; буфер обмена принадлежит родительскому окну."""
        if self.template_window is not None and self.template_window.winfo_exists():
            self.template_window.lift()
            return
        win = tk.Toplevel(self.window)
        self.template_window = win
        win.withdraw()
        win.title(t("exp.template_help"))
        win.transient(self.dialog_parent)
        fit_window(win, 700, 600)

        def close_help(_event=None):
            self.template_window = None
            win.destroy()
            if not self.closed and self.window.winfo_exists():
                self.template_button.focus_set()
            return "break"

        win.protocol("WM_DELETE_WINDOW", close_help)
        win.bind("<Escape>", close_help)
        bottom = ttk.Frame(win, padding=(18, 6, 18, 12))
        bottom.pack(side="bottom", fill="x")
        feedback = tk.StringVar(master=win)
        ttk.Label(bottom, textvariable=feedback, style="Muted.TLabel").pack(side="left", fill="x", expand=True)
        Button(bottom, text=t("common.close"), command=close_help).pack(side="right")
        scroll = ScrollableFrame(win, padding=18)
        scroll.pack(fill="both", expand=True)
        body = scroll.body
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text=t("exp.template_help"), style="Heading.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Label(body, text=t("exp.template_intro"), style="Muted.TLabel", wraplength=px(570), justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(0, 10))

        def copy_variable(value):
            try:
                self.window.clipboard_clear()
                self.window.clipboard_append(value)
            except tk.TclError as exc:
                messagebox.showerror(t("exp.failed"), str(exc), parent=win)
                return
            feedback.set(t("exp.template_copied", value=value))

        rows = (
            ("{memory}", "exp.template_memory"),
            ("{date}", "exp.template_date"),
            ("{month_year}", "exp.template_month_year"),
            ("{season_year}", "exp.template_season_year"),
            ("{year}", "exp.template_year"),
            ("{time}", "exp.template_time"),
            ("{folder}", "exp.template_folder"),
            ("{name}", "exp.template_name"),
            ("{n}", "exp.template_n"),
        )
        for row, (value, label) in enumerate(rows, 2):
            ttk.Label(body, text=value).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
            ttk.Label(body, text=t(label), wraplength=px(250), justify="left").grid(
                row=row, column=1, sticky="w", padx=(0, 12), pady=4)
            Button(body, text=t("exp.template_copy"), command=lambda v=value: copy_variable(v)).grid(
                row=row, column=2, sticky="e", pady=3)
        ttk.Label(body, text=t("exp.template_date_hint"), style="Muted.TLabel", wraplength=px(570), justify="left").grid(
            row=len(rows) + 2, column=0, columnspan=3, sticky="w", pady=(12, 0))
        reveal(win, modal=True)
        win.focus_set()

    def show_examples(self):
        try:
            examples = preview_titles(self.db, {**self.collect_cfg()}, 6)
        except Exception as exc:
            messagebox.showerror(t("exp.examples_failed"), str(exc), parent=self.dialog_parent)
            return
        if not examples:
            messagebox.showinfo(t("exp.examples_none_title"), t("exp.examples_none"), parent=self.dialog_parent)
            return
        if self.examples_window is not None and self.examples_window.winfo_exists():
            self.examples_window.lift()
            return
        win = tk.Toplevel(self.dialog_parent)
        self.examples_window = win
        win.withdraw()
        win.title(t("exp.examples_title"))
        win.transient(self.dialog_parent)
        fit_window(win, 720, 670)
        win.minsize(480, 350)
        def close(_event=None):
            self.examples_window = None
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.destroy()
            self.window.focus_set()
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", close)
        bottom = ttk.Frame(win, padding=px(12))
        bottom.pack(side="bottom", fill="x")
        Button(bottom, text=t("common.close"), command=close).pack(side="right")
        scroll = ScrollableFrame(win, padding=px(18), responsive=True)
        scroll.pack(fill="both", expand=True)
        body = scroll.body
        ttk.Label(body, text=t("exp.examples_title"), style="Heading.TLabel", wraplength=px(580)).pack(anchor="w")
        if any(not item["exif"] for item in examples):
            ttk.Label(body, text=t("exp.examples_date_hint"), style="Muted.TLabel", wraplength=px(580),
                      justify="left").pack(anchor="w", pady=(px(6), px(10)))
        for index, item in enumerate(examples, 1):
            card = Card(body, text=str(index), padding=px(12))
            card.pack(fill="x", pady=(0, px(8)))
            ttk.Label(card, text=item["title"], style="Heading.TLabel", wraplength=px(580),
                      justify="left").pack(anchor="w")
            ttk.Label(card, text=item["description"], wraplength=px(580), justify="left").pack(anchor="w", pady=(px(5), 0))
            detail = item["file"] + (" • " + t("exp.examples_no_exif") if not item["exif"] else "")
            ttk.Label(card, text=detail, style="Muted.TLabel", wraplength=px(580), justify="left").pack(anchor="w", pady=(px(8), 0))
        reveal(win, modal=True)
        win.focus_set()

    def start_export(self):
        if self.shell and not self.shell.allow_action():
            return
        if self.busy:
            return
        try:
            start_day = parse_ui_date(self.vars["start_date"].get(), self.date_language)
        except ExportError as exc:
            messagebox.showerror(t("exp.failed"), str(exc), parent=self.dialog_parent)
            return
        if not self.ensure_rules_ack():
            return
        if self.db.stats()["ready"] == 0:
            self.offer_restore_missing()
        self.save_settings()
        cfg = self.collect_cfg()
        cfg["start_date"] = start_day.isoformat()
        self.vars["start_date"].set(display_date(cfg["start_date"], self.date_language))
        try:
            cfg["base_url"] = self.current_base_url()
            pins = int(cfg["max_pins"])
        except HostingError as exc:
            messagebox.showerror(t("exp.failed"), str(exc), parent=self.dialog_parent)
            return
        except ValueError:
            messagebox.showerror(t("exp.failed"), t("err.numbers_invalid"), parent=self.dialog_parent)
            return
        if pins > 200:
            messagebox.showinfo(t("warn.title"), t("exp.split_notice", pins=pins, files=-(-pins // 200)),
                                parent=self.dialog_parent)

        def work(progress):
            return create_export(self.db, exports_dir(), cfg,
                                 progress=lambda i, n, name: progress(t("exp.preparing", i=i, n=n, name=name)))

        self.run_job(work, self.export_done, t("exp.working"))

    def export_done(self, result):
        self.on_change()
        self.refresh_summary()
        self.refresh_batches()
        text = t("exp.done", n=result["images"], folder=result["folder"], files=len(result["csv_files"]),
                 first=display_date(f"{result['first']:%Y-%m-%d %H:%M}", self.date_language),
                 last=display_date(f"{result['last']:%Y-%m-%d %H:%M}", self.date_language))
        if result["errors"]:
            text += "\n" + t("exp.done_errors", n=len(result["errors"]))
        if result.get("no_exif"):
            text += "\n" + t("exp.done_no_exif", n=result["no_exif"])
        self.status.set(text)
        if not self.shell or (self.shell.active == "new" and self.shell.modal is None):
            self.notebook.select(self.tab_list)
        if result["batch"] in self.tree.get_children():
            self.tree.selection_set(result["batch"])
        self.update_next_step()

    def offer_restore_missing(self):
        missing = [r for r in self.db.batches() if not (exports_dir() / r["batch"]).is_dir()]
        if not missing:
            return 0
        total = sum(r["cnt"] for r in missing)
        names = "\n".join(f"• {r['batch']} — {r['cnt']}" for r in missing[:6])
        if not messagebox.askyesno(t("exp.missing_title"), t("exp.missing_text", names=names, total=total),
                                   icon="warning", default="no", parent=self.dialog_parent):
            return 0
        restored = sum(self.db.reset_batch(r["batch"]) for r in missing)
        self.on_change()
        self.refresh_summary()
        self.refresh_batches()
        return restored

    def batch_dir(self, batch):
        return exports_dir() / batch

    def do_next_step(self):
        if self.shell and not self.shell.allow_action():
            return
        batch = self.selected_batch()
        if batch is None or self.busy:
            return
        row = next((r for r in self.db.batches() if r["batch"] == batch), None)
        if row is None:
            return
        stage = batches.stage_of(self.db, row)
        action = batches.next_action(stage, hosting.PROVIDERS[self.provider_key].can_upload)
        if action == "upload":
            self.upload_batch(batch)
        elif action in ("check", "manual_check"):
            if action == "manual_check":
                open_path(self.batch_dir(batch) / "images")
                if not messagebox.askyesno(t("next.manual_check"), t("exp.manual_confirm"), parent=self.dialog_parent):
                    return
            self.check_links()
        elif action == "confirm_pinterest":
            self.mark_accepted()
        elif action == "clean":
            self.clean_hosting()

    def upload_batch(self, batch):
        if self.shell and not self.shell.allow_action():
            return
        self.save_host()
        provider = hosting.PROVIDERS[self.provider_key]
        cfg = self.host_cfg()
        folder = self.batch_dir(batch) / "images"
        if not folder.is_dir():
            messagebox.showerror(t("exp.failed"), t("exp.no_folder"), parent=self.dialog_parent)
            return
        try:
            expected = provider.base_url(cfg).lower()
        except HostingError as exc:
            messagebox.showerror(t("exp.failed"), str(exc), parent=self.dialog_parent)
            return
        urls = hosting.read_csv_urls(self.batch_dir(batch))
        if urls and expected and not urls[0].lower().startswith(expected):
            if not messagebox.askyesno(t("exp.mismatch_title"),
                                       t("exp.mismatch_text", have=urls[0].rsplit("/", 1)[0] + "/", want=expected),
                                       icon="warning", default="no", parent=self.dialog_parent):
                return
        count = len(list(folder.iterdir()))
        if not messagebox.askyesno(t("exp.upload_title"), t("exp.upload_text", n=count, name=t(
                f"host.{self.provider_key}.name")), parent=self.dialog_parent):
            return

        def work(progress):
            return provider.upload(cfg, folder, lambda i, n: progress(t("exp.uploading", i=i, n=n)))

        def done(result):
            batches.set_host_state(self.db, batch, "uploaded")
            self.refresh_batches()
            text = t("exp.uploaded", n=result["count"])
            if result.get("warnings"):
                messagebox.showwarning(t("warn.title"), text + "\n\n" + "\n".join(result["warnings"]),
                                       parent=self.dialog_parent)
            self.status.set(text)

        self.run_job(work, done, t("exp.uploading_start"))

    def check_links(self):
        if self.shell and not self.shell.allow_action():
            return
        batch = self.selected_batch()
        urls = hosting.read_csv_urls(self.batch_dir(batch)) if batch else []
        if not urls:
            messagebox.showinfo(t("exp.no_links_title"), t("exp.no_links"), parent=self.dialog_parent)
            return

        def work(progress):
            return hosting.check_urls(urls, lambda i, n: progress(t("exp.checking", i=i, n=n)))

        def done(result):
            ok, failed = result
            if not failed:
                batches.set_host_state(self.db, batch, "verified")
                self.refresh_batches()
                self.status.set(t("exp.links_ok", ok=ok, total=len(urls)))
            else:
                self.status.set(t("exp.links_bad", ok=ok, total=len(urls)))
                messagebox.showwarning(t("exp.links_bad_title"),
                                       t("exp.links_bad_text", ok=ok, total=len(urls), first=failed[0]),
                                       parent=self.dialog_parent)

        self.run_job(work, done, t("exp.checking_start"))

    def mark_accepted(self):
        if self.shell and not self.shell.allow_action():
            return
        batch = self.selected_batch()
        if batch is None:
            return
        if not messagebox.askyesno(t("exp.accept_title"), t("exp.accept_text"), parent=self.dialog_parent):
            return
        count = self.db.mark_batch_uploaded(batch)
        self.status.set(t("exp.accepted", n=count))
        self.on_change()
        self.refresh_summary()
        self.refresh_batches()

    def clean_hosting(self):
        if self.shell and not self.shell.allow_action():
            return
        batch = self.selected_batch()
        if batch is None or self.busy:
            return
        provider = hosting.PROVIDERS[self.provider_key]
        if not provider.can_upload:
            messagebox.showinfo(t("exp.clean_title"), t("host.err.manual_delete"), parent=self.dialog_parent)
            return
        self.save_host()
        row = next((r for r in self.db.batches() if r["batch"] == batch), None)
        last_at = (row["last_at"] if row else "") or ""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if last_at and last_at > now:
            question = t("exp.clean_early", batch=batch, last=display_date(last_at[:16].replace("T", " "), self.date_language))
            icon, default = "warning", "no"
        else:
            question = t("exp.clean_text", batch=batch)
            icon, default = "question", "yes"
        if not messagebox.askyesno(t("exp.clean_title"), question, icon=icon, default=default, parent=self.dialog_parent):
            return
        names = [f"{r['id']}_{r['sha256'][:8]}.jpg" for r in self.db.batch_items(batch)]
        cfg = self.host_cfg()

        def work(progress):
            return provider.delete(cfg, names)

        def done(result):
            batches.set_host_state(self.db, batch, "cleaned")
            self.refresh_batches()
            self.status.set(t("exp.cleaned", n=result["deleted"]))

        self.run_job(work, done, t("exp.cleaning"))

    def reset_batch(self):
        if self.shell and not self.shell.allow_action():
            return
        batch = self.selected_batch()
        if batch is None:
            messagebox.showinfo(t("exp.pick_title"), t("exp.pick_text"), parent=self.dialog_parent)
            return
        if not messagebox.askyesno(t("exp.reset_title"), t("exp.reset_text", batch=batch),
                                   icon="warning", default="no", parent=self.dialog_parent):
            return
        count = self.db.reset_batch(batch)
        self.status.set(t("exp.reset_done", n=count))
        self.on_change()
        self.refresh_summary()
        self.refresh_batches()

    def open_batch_folder(self):
        batch = self.selected_batch()
        folder = self.batch_dir(batch) if batch else exports_dir()
        if not folder.is_dir():
            exports_dir().mkdir(parents=True, exist_ok=True)
            folder = exports_dir()
        open_path(folder)

    def import_report(self):
        if self.shell and not self.shell.allow_action():
            return
        path = filedialog.askopenfilename(title=t("exp.report_pick"), parent=self.dialog_parent,
                                          filetypes=[("CSV", "*.csv"), ("*", "*.*")])
        if not path:
            return
        try:
            result = report.parse_report(self.db, path)
        except Exception as exc:
            messagebox.showerror(t("exp.report_failed"), str(exc), parent=self.dialog_parent)
            return
        ok, bad, unknown = len(result["ok"]), len(result["bad"]), result["unknown"]
        if not ok and not bad:
            messagebox.showwarning(t("exp.report_none_title"), t("exp.report_none"), parent=self.dialog_parent)
            return
        text = t("exp.report_summary", ok=ok, bad=bad)
        if unknown:
            text += " " + t("exp.report_unknown", n=unknown)
        restore = False
        if bad:
            reasons = "\n".join(f"• {reason} — {n}" for reason, n in result["reasons"].most_common(4))
            restore = messagebox.askyesno(t("exp.report_title"), t("exp.report_ask", text=text, reasons=reasons),
                                          parent=self.dialog_parent)
        report.apply_report(self.db, result, restore)
        self.status.set(text + (" " + t("exp.report_restored") if restore and bad else ""))
        self.on_change()
        self.refresh_summary()
        self.refresh_batches()

    def test_host(self):
        if self.shell and not self.shell.allow_action():
            return
        self.save_host()
        provider = hosting.PROVIDERS[self.provider_key]
        cfg = self.host_cfg()

        def work(progress):
            provider.test(cfg)
            return provider.key

        # Используем результат именно проверенного хранилища, даже если пользователь сменил выбор.
        self.run_job(work, lambda key: self.status.set(t(f"host.{key}.test_ok")), t("host.testing"))
