"""Дымовой тест интерфейса без графики: создаёт окна и вызывает обработчики, чтобы поймать опечатки."""
import csv
import shutil
from datetime import date, timedelta
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import fake_tk
fake_tk.install()
fake_tk.install_font()

from PIL import Image
from publisher import hosting, i18n
from publisher.database import Database
from publisher.exporter import migrate_settings
from publisher.scanner import scan_folder
import publisher.paths as paths

tmp = Path(tempfile.mkdtemp())
paths.data_dir = lambda: tmp / "data"
paths.exports_dir = lambda: tmp / "exports"
import tkinter as tk
from ui import base, export_window, gallery, main_window, settings_window, dialogs
export_window.exports_dir = lambda: tmp / "exports"
(tmp / "photos").mkdir()
for i in range(6):
    Image.new("RGB", (1200, 800), (i * 30, 40, 90)).save(tmp / "photos" / f"p{i}.jpg")
shutil.copy(tmp / "photos" / "p0.jpg", tmp / "photos" / "dup.jpg")
(tmp / "data").mkdir()
db = Database(tmp / "data" / "archive.sqlite3")
migrate_settings(db)
scan_folder(tmp / "photos", db)

for lang in tuple(i18n.STRINGS):
    i18n.set_language(lang)
    root = tk.Tk()
    base.apply_theme(root, "dark")
    base.apply_theme(root, "light")
    app = main_window.MainWindow(root, db)
    app.refresh_stats()
    app.rebuild()
    for mode in ("fresh", "queue", "exported", "private", "duplicates", "all", "unselected", "awaiting", "uploaded"):
        g = gallery.Gallery(root, db, mode, app.refresh_stats)
        g.load_page()
        g.mark_page(True)
        g.mark_page_private()
        g.mark_page(False)
        g.next_page()
        g.prev_page()
        g.page_var.set("99")
        g.go_to_page()
        g.last_page()
        g.first_page()
        g._relayout()
        g.update_visible()
        g.close()
    g = gallery.Gallery(root, db, "fresh", lambda: None)
    g.load_page()
    rows = db.media_page("fresh", 5, 0)
    g.toggle_publish(g.items[0]["id"])
    g.toggle_private(g.items[0]["id"])
    g._click("pub")
    g.viewer_closed(g.items[0]["id"], 0)
    g.preview(rows[0])
    v = gallery.PhotoViewer(g, db.ids_for("fresh"), 0)
    v.show(0)
    v.step(1)
    v.zoom_full()
    v.zoom_fit()
    assert v.controls_window is None
    from types import SimpleNamespace
    v.win.tk = SimpleNamespace(call=lambda *args: "x11")
    v.controls_button.invoke()
    help_window = v.controls_window
    assert help_window is not None
    v.show_controls()
    assert v.controls_window is help_window
    # The dialog's close button runs the same callback as Escape and the window close action.
    close_button = next(w for frame in help_window.children for w in frame.children
                        if isinstance(w, base.Button))
    close_button.invoke()
    assert v.controls_window is None and not v.closed
    v.show_controls()
    assert v.controls_window is not help_window
    next(w for frame in v.controls_window.children for w in frame.children
         if isinstance(w, base.Button)).invoke()
    assert v.controls_window is None
    assert not hasattr(g, "invert_scroll") and not hasattr(g, "save_scroll_setting")
    v.on_motion(type('E', (), {'x': 5, 'y': 5})())
    v.on_press(type('E', (), {'x': 5, 'y': 5})())
    v.on_motion(type('E', (), {'x': 5, 'y': 5})())
    v.arrow_image(-1, True)
    v.arrow_image(1, False)
    v.draw_overlays()
    v.publish_var.set(True)
    v.publish_changed()
    v.private_var.set(True)
    v.private_changed()
    v.close()
    db.set_selected_many([r["id"] for r in db.media_page("fresh", 50, 0)], True)
    future = date.today() + timedelta(days=7)
    db.set_setting("start_date", future.isoformat())
    ew = export_window.ExportWindow(root, db, app.refresh_stats)
    displayed = future.strftime("%d-%m-%Y") if lang == "ru" else future.isoformat()
    assert ew.vars["start_date"].get() == displayed
    assert ew.collect_cfg()["start_date"] == future.isoformat()
    ew.vars["start_date"].set(future.isoformat())
    assert ew.collect_cfg()["start_date"] == future.isoformat()
    ew.vars["start_date"].set(displayed)
    ew.save_settings()
    assert db.get_setting("start_date") == future.isoformat()
    ew.vars["start_date"].set("31-02-2030")
    ew.save_settings()
    assert db.get_setting("start_date") == future.isoformat()
    ew.vars["start_date"].set(displayed)
    ew.vars["board"].set("Test")
    # Connection status must refer to the provider actually tested, not the current selection.
    # Replace network tests only; exercise the real button handler and its completion callback.
    from unittest.mock import patch
    real_run_job = ew.run_job
    for provider in hosting.ORDER:
        ew.provider_var.set(i18n.t(f"host.{provider}.name"))
        ew.on_provider_change()
        assert ew.provider_key == provider
        job = []
        ew.run_job = lambda work, done, busy_text: job.append((work, done, busy_text))
        with patch.object(hosting.PROVIDERS[provider], "test", return_value=None) as check:
            ew.test_button.invoke()
            work, done, busy_text = job.pop()
            assert busy_text == i18n.t("host.testing")
            result = work(lambda text: None)
            check.assert_called_once_with(ew.host_cfg())
            assert result == provider
            # A user can change the selected provider while the worker is running.
            other = "manual" if provider != "manual" else "github"
            ew.provider_var.set(i18n.t(f"host.{other}.name"))
            ew.on_provider_change()
            done(result)
            assert ew.status.get() == i18n.t(f"host.{provider}.test_ok")
        with patch.object(hosting.PROVIDERS[other], "test", side_effect=hosting.HostingError("test error")):
            ew.test_button.invoke()
            work, done, _ = job.pop()
            try:
                work(lambda text: None)
            except hosting.HostingError as exc:
                assert str(exc) == "test error"
            else:
                raise AssertionError("Failed connection test must not produce a success result")
    ew.run_job = real_run_job
    ew.provider_var.set(i18n.t("host.manual.name"))
    ew.on_provider_change()
    ew.host_vars["public_url"].set("https://x.example/pins/")
    ew.save_settings()
    ew.show_examples()
    # The template help has one copy action for each actual template variable.
    assert ew.template_window is None
    ew.template_button.invoke()
    help_window = ew.template_window
    assert help_window is not None
    ew.show_template_help()
    assert ew.template_window is help_window
    def descendants(widget):
        for child in widget.children:
            yield child
            yield from descendants(child)
    buttons = [w for w in descendants(help_window) if isinstance(w, base.Button)]
    copies = [w for w in buttons if w._text == i18n.t("exp.template_copy")]
    assert len(copies) == 9
    clipboard = []
    ew.window.clipboard_clear = clipboard.clear
    ew.window.clipboard_append = clipboard.append
    for button, key in zip(copies, ("memory", "date", "month_year", "season_year", "year", "time", "folder", "name", "n")):
        button.invoke()
        assert clipboard == ["{" + key + "}"]
    next(w for w in buttons if w._text == i18n.t("common.close")).invoke()
    assert ew.template_window is None and not ew.closed
    ew.show_template_help()
    assert ew.template_window is not help_window
    next(w for w in descendants(ew.template_window)
         if isinstance(w, base.Button) and w._text == i18n.t("common.close")).invoke()
    assert ew.template_window is None
    ew.on_text_language()
    ew.lang_var.set("Русский" if lang == "en" else "English")
    ew.on_text_language()
    ew.lang_var.set(i18n.LANGUAGE_NAMES[lang])
    ew.on_text_language()
    ew.refresh_summary()
    ew.refresh_batches()
    ew.update_next_step()
    sw = settings_window.SettingsWindow(root, db, lambda: None, lambda m: None, lambda: None)
    sw.change_theme()
    assert not hasattr(sw, "invert_var") and not hasattr(sw, "change_invert")
    dialogs.OnboardingDialog(root, db)
    d = dialogs.OnboardingDialog(root, db)
    for _ in range(7):
        d.next()
    dialogs.RulesDialog(root, require_ack=True, db=db).accept()
    print("ok", lang)

# настоящая выгрузка через бэкенд с ручным хранилищем
from publisher import exporter, batches
cfg = {**exporter.EXPORT_DEFAULTS, **exporter.load_text_settings(db, "ru"), "content_lang": "ru", "board": "B",
       "start_date": (date.today() + timedelta(days=1)).isoformat(), "tz": "Asia/Bangkok", "times": "каждый час 08:00-10:00",
       "base_url": "https://x.example/pins/"}
# Проверяем обе формы даты и нормализацию русскоязычного поля перед настоящей выгрузкой.
leap = date(2032, 2, 29)
assert export_window.parse_ui_date("29-02-2032", "ru") == leap
assert export_window.parse_ui_date("2032-02-29", "ru") == leap
for value, lang in (("29-02-2031", "ru"), ("31-04-2032", "ru"), ("29-02-2032", "en"), ("", "ru")):
    try:
        export_window.parse_ui_date(value, lang)
    except exporter.ExportError:
        pass
    else:
        raise AssertionError((value, lang))
assert export_window.display_date("2032-02-29 08:30", "ru") == "29-02-2032 08:30"
assert export_window.display_date("2032-02-29 08:30", "en") == "2032-02-29 08:30"
i18n.set_language("ru")
ew = export_window.ExportWindow(tk.Tk(), db, lambda: None)
start_day = date.today() + timedelta(days=1)
ew.vars["start_date"].set(start_day.strftime("%d-%m-%Y"))
cfg["start_date"] = ew.collect_cfg()["start_date"]
assert cfg["start_date"] == start_day.isoformat()
result = exporter.create_export(db, tmp / "exports", cfg)
with result["csv_files"][0].open(encoding="utf-8", newline="") as stream:
    rows = list(csv.DictReader(stream))
assert rows[0]["Publish date"] == start_day.isoformat() + "T01:00:00"
assert db.batches()[0]["first_at"] == start_day.isoformat() + "T01:00:00Z"
ew.export_done(result)
assert start_day.strftime("%d-%m-%Y") + " 08:00" in ew.status.get()
assert result["last"].strftime("%d-%m-%Y") in ew.summary.get()
print("export", result["images"], [p.name for p in result["csv_files"]])
print(db.batches()[0]["batch"], batches.stage_of(db, db.batches()[0]))
shutil.rmtree(tmp)
print("SMOKE OK")
