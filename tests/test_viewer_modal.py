"""Real Tk regression for the in-app photo viewer. No network or real archive.
Run with a display (Xvfb is enough; a window manager additionally tests native fullscreen).
"""
import gc
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from publisher import i18n
from publisher.database import Database
from publisher.exporter import migrate_settings
from publisher.scanner import scan_folder
from ui import base, gallery, main_window, modal


def pump(root, seconds=.12):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        time.sleep(.005)


def descendants(w):
    for child in w.winfo_children():
        yield child
        yield from descendants(child)


def main():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f'VIEWER MODAL SKIPPED (no display): {exc}')
        return
    errors = []
    def error(*args):
        errors.append(args)
        traceback.print_exception(*args)
    root.report_callback_exception = error
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        gallery.THUMB_CACHE = temp / 'thumbs'
        photos = temp / 'photos'; photos.mkdir()
        for i in range(36):
            name = f'{i:02d}_' + ('very-long-photo-filename-' * 6 if i == 1 else 'photo') + '.jpg'
            Image.new('RGB', (900, 650), (i * 5, 90, 150)).save(photos / name)
        db = Database(temp / 'archive.sqlite3'); migrate_settings(db)
        db.set_setting('onboarding_done', '1'); db.set_setting('rules_ack', '1')
        db.set_setting('ui_lang', 'ru'); i18n.set_language('ru')
        scan_folder(photos, db)
        base.set_ui_scale('100'); base.apply_theme(root, 'dark')
        base.install_wheel(root); base.install_click_router(root); base.install_clipboard_hotkeys(root)
        app = main_window.MainWindow(root, db)
        root.geometry('1240x800+20+20'); pump(root)
        try:
            app.open_gallery('all'); pump(root)
            g = app.gallery
            g.scroll_to(g.items[5]['id']); pump(root)
            fraction = g.canvas.yview()[0]
            original_width = g.canvas.winfo_width()
            orig_sidebar = app.collapsed
            row = g.items[5]
            source = Path(row['path']).read_bytes()
            # Simulate the Win32 capture already checked by the user on Windows.
            with patch.object(modal, 'capture_supported', return_value=True), patch.object(modal, 'capture_client', side_effect=lambda r: Image.new('RGB', (r.winfo_width(), r.winfo_height()), '#444444')) as capture:
                g.preview(row); pump(root, .35)
                v = app.viewer; card = app.modal
                assert v.row['id'] == row['id']
                assert app.active == 'gallery' and app.visible is g.window and g.window.winfo_viewable()
                assert app.collapsed == orig_sidebar and g.canvas.winfo_width() == original_width
                assert abs(g.canvas.yview()[0] - fraction) < .005
                assert app.modal_kind == 'viewer' and root.grab_current() is card.frame
                assert card.frame.winfo_width() >= .90 * root.winfo_width()
                assert card.frame.winfo_height() >= .90 * root.winfo_height()
                assert card.backdrop.winfo_viewable() and capture.call_count == 1
                assert not base.modal_allows_pointer(root, g.canvas)
                assert base.modal_allows_pointer(root, v.canvas)
                assert not [w for w in descendants(root) if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
                assert card.close_button.winfo_viewable() and v.fullscreen_button.winfo_viewable()
                assert card.title_label.cget("style") == "ViewerTitle.TLabel"
                # Block even the native Mac preferences command while a photo is open.
                app.open_settings(); assert app.modal is card
                v.title_var.set('Saved through the cross'); v.desc_text.insert('1.0', 'Saved description')
                v.canvas.focus_force(); pump(root)
                before = v.zoom
                if sys.platform.startswith('linux'):
                    v.canvas.event_generate('<Button-4>', x=100, y=100); pump(root)
                    assert v.zoom > before
                v.show_controls(); pump(root)
                assert root.grab_current() is v.controls_window
                v.controls_window.event_generate('<Escape>'); pump(root)
                if v.controls_window is not None:
                    next(w for w in descendants(v.controls_window) if isinstance(w, base.Button)).invoke(); pump(root)
                assert v.controls_window is None and root.grab_current() is card.frame
                card.close_button.invoke(); pump(root)
                assert app.viewer is None and app.modal is None and root.grab_current() is None
                assert app.gallery is g and app.active == 'gallery' and app.visible is g.window
                assert abs(g.canvas.yview()[0] - fraction) < .005
                assert db.get_media(row['id'])['title'] == 'Saved through the cross'
                assert db.get_media(row['id'])['description'] == 'Saved description'
                assert Path(row['path']).read_bytes() == source
                assert card.snapshot is None and not card.frame.winfo_exists()
                # Fullscreen keeps the same viewer and controls. Esc restores the modal,
                # and X from fullscreen closes it completely.
                g.preview(row); pump(root, .35)
                v = app.viewer; card = app.modal; item_id = v.row['id']
                v.fullscreen_button.invoke(); pump(root, .35)
                assert app.fullscreen and card.fullsize and root.grab_current() is card.frame
                assert card.frame.winfo_width() == root.winfo_width()
                assert card.frame.winfo_height() == root.winfo_height()
                assert not card.backdrop.winfo_viewable()
                assert card.close_button.winfo_viewable() and v.row['id'] == item_id
                v.canvas.focus_force(); pump(root)
                v.canvas.event_generate('<Escape>'); pump(root, .4)
                assert not app.fullscreen and not card.fullsize and app.viewer is v
                assert card.backdrop.winfo_viewable() and card.frame.winfo_width() < root.winfo_width()
                v.canvas.event_generate('<KeyPress-F11>'); pump(root, .35)
                assert app.fullscreen and card.fullsize
                card.close_button.invoke(); pump(root, .4)
                assert not app.fullscreen and app.viewer is None and app.modal is None
                assert root.grab_current() is None and not bool(root.attributes('-fullscreen'))
                assert app.gallery is g and app.active == 'gallery' and g.current_filter() == 'all'
            # Narrow window, long name, high user scale, actual localized controls.
            with patch.object(modal, 'capture_supported', return_value=False):
                for scale, dpi in (('100', 96), ('125', 96), ('125', 144)):
                    root.tk.call('tk', 'scaling', dpi / 72)
                    app.on_scale_changed(scale); pump(root)
                    app.close_modal(); root.geometry('920x560+20+20'); pump(root)
                    g = app.gallery
                    for lang in i18n.STRINGS:
                        i18n.set_language(lang); app.rebuild(); pump(root)
                        app.close_modal(); app.open_gallery('all'); pump(root)
                        g = app.gallery
                        row = next(r for r in g.items if 'very-long' in r['filename'])
                        g.preview(row); pump(root, .25)
                        v = app.viewer; card = app.modal
                        assert v.row['id'] == row['id']
                        for w in (v.fullscreen_button, card.close_button):
                            assert w.winfo_viewable() and w.winfo_width() >= w.winfo_reqwidth(), (lang,scale,w.winfo_width(),w.winfo_reqwidth())
                        assert v.canvas.winfo_width() >= 200, (lang,scale,v.canvas.winfo_width())
                        assert v.canvas.winfo_height() >= 150
                        assert v.edge_side(v.canvas.winfo_width() // 2) == 0
                        assert root.grab_current() is card.frame
                        # Escape inside a text field returns focus to the image; next Esc closes.
                        v.desc_text.focus_force(); pump(root)
                        v.desc_text.event_generate('<Escape>'); pump(root)
                        assert app.viewer is v and root.focus_get() is v.canvas
                        v.canvas.event_generate('<Escape>'); pump(root)
                        assert app.viewer is None and root.grab_current() is None
                    print('viewer', scale, dpi, 'all languages OK', flush=True)
                # Close immediately, before asynchronous initial photo loading.
                g.preview(g.items[0]); app.modal.close_button.invoke(); pump(root, .2)
                assert app.viewer is None and root.grab_current() is None
            assert not errors, errors
        finally:
            if root.winfo_exists():
                app.close()
            gc.collect()
    print('VIEWER MODAL OK')


if __name__ == '__main__':
    main()
