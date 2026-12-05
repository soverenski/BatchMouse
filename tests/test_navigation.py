"""Integration test of the single-window alpha. Run with a display, e.g.
    xvfb-run -a python tests/test_navigation.py
No real archive, network or platform credential store is used.
"""
import gc
import os
import sys
import tempfile
import threading
import time
import traceback
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import tkinter as tk
from PIL import Image


def main():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"NAVIGATION SKIPPED (no display): {exc}")
        return
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        import publisher.paths as paths
        paths.data_dir = lambda: tmp / "data"
        paths.exports_dir = lambda: tmp / "exports"
        from publisher import i18n, hosting
        from publisher.database import Database
        from publisher.exporter import migrate_settings
        from publisher.scanner import scan_folder
        from ui import base, gallery, export_window, main_window
        gallery.THUMB_CACHE = tmp / "thumbs"
        export_window.exports_dir = paths.exports_dir
        root.geometry("1240x800+0+0")
        base.apply_theme(root, "light")
        base.install_wheel(root)
        base.install_clipboard_hotkeys(root)
        base.install_click_router(root)
        errors = []
        def error(*args):
            errors.append(args)
            traceback.print_exception(*args)
        root.report_callback_exception = error
        db = Database(tmp / "data" / "archive.sqlite3")
        migrate_settings(db)
        db.set_setting("onboarding_done", "1")
        db.set_setting("rules_ack", "1")
        db.set_setting("ui_lang", "ru")
        i18n.set_language("ru")
        photos = tmp / "photos"
        photos.mkdir()
        for index in range(135):
            Image.new("RGB", (640, 480), (index, 60, 100)).save(photos / f"photo{index:03}.png")
        scan_folder(photos, db)
        app = main_window.MainWindow(root, db)
        root.geometry("1240x800+0+0")
        def pump(seconds=.15, until=None):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                root.update()
                if until and until():
                    return
                time.sleep(.01)
            if until:
                assert until(), "timeout"
        def all_widgets(widget):
            for child in widget.winfo_children():
                yield child
                yield from all_widgets(child)
        def main_only():
            assert not [w for w in all_widgets(root) if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
            assert app.visible.winfo_viewable()
        try:
            pump()
            for name in ("gallery", "new", "batches", "host", "settings", "rules", "home"):
                app.nav[name].invoke()
                pump()
                if name in ("settings", "rules"):
                    assert app.modal_kind == name and root.grab_current() == app.modal.frame
                    main_only()
                    app.close_modal()
                else:
                    assert app.active == name
                    main_only()
            # Persistent gallery object, page, filter, scroll and export draft.
            app.navigate("gallery")
            g = app.gallery
            assert len(g.items) == 120
            g.canvas.yview_moveto(.35)
            pump()
            first = g.canvas.yview()[0]
            app.navigate("new")
            ew = app.export
            ew.vars["board"].set("Unsaved draft")
            app.navigate("host")
            assert app.export is ew and ew.notebook.current is ew.tab_host
            app.navigate("batches")
            assert ew.notebook.current is ew.tab_list
            app.navigate("gallery")
            pump()
            assert app.gallery is g and abs(g.canvas.yview()[0] - first) < .01
            g.next_page(); pump()
            app.navigate("home"); app.navigate("gallery"); pump()
            assert g.page == 1
            app.open_gallery("all"); pump()
            assert g.current_filter() == "all"
            app.navigate("new"); assert ew.vars["board"].get() == "Unsaved draft"
            # Toggle persistence, opening/closing viewer with no child main window.
            original = app.collapsed
            app.toggle_sidebar(); assert app.collapsed != original
            assert db.get_setting("sidebar_collapsed") == ("1" if app.collapsed else "0")
            app.toggle_sidebar(); assert app.collapsed == original
            app.navigate("gallery"); g.preview(g.items[0]); pump(.5)
            v = app.viewer
            assert v is not None and v.row and app.collapsed == original and app.active == "gallery"
            assert app.modal_kind == "viewer" and root.grab_current() == app.modal.frame
            assert app.visible is g.window and g.window.winfo_viewable()
            main_only()
            v.canvas.focus_force(); pump()
            i = v.index
            v.canvas.event_generate("<KeyPress-Right>"); pump()
            assert v.index == i + 1
            fit = v.zoom
            if sys.platform.startswith("linux"):
                v.canvas.event_generate("<Button-4>", x=100, y=100); pump()
                assert v.zoom > fit
            v.title_var.set("Saved on navigation")
            item_id = v.row["id"]
            v.show_controls(); pump()
            assert v.controls_window.winfo_viewable()
            v.controls_window.event_generate("<Escape>"); pump()
            if v.controls_window is not None:  # window manager may not focus an unmapped virtual desktop
                button = next(w for w in all_widgets(v.controls_window) if isinstance(w, base.Button))
                button.invoke(); pump()
            assert v.controls_window is None and root.grab_current() == app.modal.frame
            v.toggle_publish()
            app.navigate("new"); pump()
            assert app.viewer is None and app.collapsed == original and db.get_media(item_id)["title"] == "Saved on navigation"
            # Worker completion on a different section, no navigation hijack and no concurrent destructive actions.
            release = threading.Event(); done = []
            def work(progress):
                progress("Test worker progress")
                assert release.wait(10)
                return 42
            ew.run_job(work, done.append, "Test worker")
            app.navigate("gallery"); pump()
            assert app.active == "gallery" and ew.busy and app.global_status.get()
            with patch("tkinter.messagebox.showinfo"):
                before = db.stats()["selected"]
                g.mark_page(True)
                assert db.stats()["selected"] == before
                app.close()
                assert root.winfo_exists()
            release.set(); pump(5, lambda: bool(done))
            assert done == [42] and not ew.busy and app.active == "gallery"
            # Actual export (manual storage, no HTTP), ISO CSV despite Russian UI.
            app.navigate("new")
            ew.provider_var.set(i18n.t("host.manual.name")); ew.on_provider_change()
            ew.host_vars["public_url"].set("https://example.invalid/photos/")
            ew.vars["board"].set("Alpha test")
            ew.vars["start_date"].set((date.today()+timedelta(days=3)).strftime("%d-%m-%Y"))
            ew.vars["times"].set("09:00")
            ew.vars["tz"].set("UTC")
            ew.vars["max_pins"].set("1")
            db.set_selected_many([item_id], True)
            ew.start_export()
            assert ew.busy
            app.navigate("settings")
            pump(12, lambda: not ew.busy)
            assert app.active == "new" and app.modal_kind == "settings"
            assert len(db.batches()) == 1
            files = list((tmp / "exports").rglob("*.csv")); assert files
            import csv
            with files[0].open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            assert rows[0]["Publish date"] == (date.today()+timedelta(days=3)).isoformat()+"T09:00:00"
            # Six languages, both themes, menu and embedded pages.
            for lang in i18n.STRINGS:
                app.navigate("settings")
                app.settings.lang_var.set(i18n.LANGUAGES[lang])
                app.settings.change_language()
                assert i18n.get_language() == lang
                for theme in ("light", "dark"):
                    app.on_theme_changed(theme)
                    for name in ("home", "gallery", "new", "batches", "host", "settings", "rules"):
                        app.navigate(name); pump(.06); main_only()
                        if name in ("settings", "rules"):
                            assert app.modal_kind == name
                            app.close_modal()
                print("navigation", lang, "OK", flush=True)
            assert not errors, errors
        finally:
            if root.winfo_exists():
                app.close()
            gc.collect()
    print("NAVIGATION OK")

if __name__ == "__main__":
    main()
