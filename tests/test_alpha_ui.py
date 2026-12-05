"""Focused regression tests for Alpha 2 UI. Run on real Tk, e.g. xvfb-run -a python tests/test_alpha_ui.py."""
import gc
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import tkinter as tk
from tkinter import ttk
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from publisher import i18n
from publisher.database import Database
from publisher.exporter import migrate_settings
from publisher.scanner import scan_folder
from ui import base, main_window, dialogs, gallery


def widgets(widget):
    for w in widget.winfo_children():
        yield w
        yield from widgets(w)


def pump(root, seconds=.14):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        root.update()
        time.sleep(.005)


def main():
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        gallery.THUMB_CACHE = temp / 'thumbs'
        photos = temp / 'photos'
        photos.mkdir()
        Image.new('RGB', (320, 240), 'red').save(photos / 'photo.jpg')
        db = Database(temp / 'archive.sqlite3')
        migrate_settings(db)
        db.set_setting('ui_lang', 'ru')
        db.set_setting('onboarding_done', '1')
        db.set_setting('rules_ack', '1')
        scan_folder(photos, db)
        i18n.set_language('ru')
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        base.set_ui_scale('100')
        base.apply_theme(root, 'dark')
        app = main_window.MainWindow(root, db)
        root.geometry('1180x680+0+0')
        pump(root)
        assert not any(t.enabled for t in app.nav_tips)
        app.nav_tips[0].show()
        assert app.nav_tips[0].tip is None
        app.toggle_sidebar(); pump(root)
        assert all(t.enabled for t in app.nav_tips)
        app.nav_tips[0].show(); assert app.nav_tips[0].tip is not None
        app.toggle_sidebar(); pump(root)
        assert app.nav_tips[0].tip is None
        app.navigate('rules'); pump(root)
        card = next(w for w in widgets(app.rules.window) if isinstance(w, base.Card))
        assert card.winfo_width() < app.root.winfo_width() - 50, (card.winfo_width(), app.root.winfo_width())
        app.navigate('new'); pump(root)
        ew = app.export
        ew.show_examples(); pump(root)
        w = ew.examples_window
        assert w.winfo_viewable() and w.grab_current() == w
        assert len([c for c in widgets(w) if isinstance(c, base.Card)]) == 1
        ew.show_examples(); assert ew.examples_window is w
        next(c for c in widgets(w) if isinstance(c, base.Button)).invoke(); pump(root)
        assert ew.examples_window is None
        # More dropdown displays commands via the same readonly themed Combobox as language selection.
        app.navigate('batches'); pump(root)
        assert isinstance(ew.more_combo, ttk.Combobox) and str(ew.more_combo.cget('state')) == 'readonly'
        with patch('tkinter.messagebox.showinfo'):
            ew.more_var.set(i18n.t('exp.m_check'))
            ew.more_combo.event_generate('<<ComboboxSelected>>'); pump(root)
        assert ew.more_var.get() == i18n.t('exp.more')
        app.on_theme_changed('light'); pump(root)
        popdown = root.tk.call('ttk::combobox::PopdownWindow', str(ew.more_combo))
        listbox = str(popdown) + '.f.l'
        assert root.tk.call(listbox, 'cget', '-background') == base.palette()['field']
        app.on_theme_changed('dark'); pump(root)
        assert root.tk.call(listbox, 'cget', '-background') == base.palette()['field']
        app.navigate('new'); pump(root)
        app.export.vars['board'].set('Unsaved scale draft')
        app.export.vars['start_date'].set('31-02-2030')
        app.navigate('settings'); pump(root)
        assert tuple(app.settings.sections) == ('general', 'data', 'about')
        assert app.settings.scale_combo.winfo_viewable()
        before_sidebar = app.sidebar.winfo_width()
        before_icon = app.nav['home']._icon_ref.width()
        db.set_setting('theme', 'dark')
        app.settings.scale_combo.set('125 %')
        app.settings.scale_combo.event_generate('<<ComboboxSelected>>'); pump(root, .3)
        assert db.get_setting('ui_scale') == '125' and base.UI_ZOOM['value'] == 1.25
        assert app.modal_kind == 'settings' and app.settings.section == 'general'
        assert root.grab_current() == app.modal.frame and app.active == 'new'
        assert app.sidebar.winfo_width() > before_sidebar
        assert app.nav['home']._icon_ref.width() > before_icon
        assert app.export.vars['board'].get() == 'Unsaved scale draft'
        assert app.export.vars['start_date'].get() == '31-02-2030'
        app.busy = True
        with patch('tkinter.messagebox.showinfo'):
            app.settings.scale_var.set('110 %'); app.settings.change_scale()
        assert app.settings.scale_var.get() == '125 %' and db.get_setting('ui_scale') == '125'
        app.busy = False
        tour = dialogs.OnboardingDialog(root, db)
        pump(root)
        for _ in range(5):
            tour.next(); pump(root, .04)
            assert tour.icon.image.width() == tour.icon.image.height()
            assert abs(tour.icon.winfo_width() - tour.icon.master.winfo_width() + base.px(64)) <= 3
            gap = tour.text.winfo_y() - (tour.title.winfo_y() + tour.title.winfo_height())
            assert 0 <= gap <= base.px(18), gap
            assert tour.next_button.winfo_viewable()
        tour.finish(); pump(root)
        assert root.grab_current() == app.modal.frame
        assert base.font(10)[1] == round(10 * (1.3 if base.is_mac() else 1.0) * 1.25)
        app.close_modal(); app.navigate('gallery'); pump(root)
        app.gallery.preview(app.gallery.items[0]); pump(root, .4)
        assert app.viewer and app.viewer.row
        assert any(isinstance(c, base.ScrollableFrame) for c in widgets(app.viewer.win))
        app.viewer.close(); pump(root)
        app.navigate('settings'); pump(root)
        app.settings.scale_combo.set('110 %')
        app.settings.scale_combo.event_generate('<<ComboboxSelected>>'); pump(root, .3)
        assert base.UI_ZOOM['value'] == 1.1 and app.active == 'gallery' and app.modal_kind == 'settings'
        app.settings.scale_combo.set('100 %')
        app.settings.scale_combo.event_generate('<<ComboboxSelected>>'); pump(root, .3)
        assert base.UI_ZOOM['value'] == 1.0 and app.sidebar.winfo_width() == before_sidebar
        app.close_modal()
        app.navigate('new'); pump(root)
        app.export.show_examples(); pump(root)
        assert app.export.examples_window.winfo_viewable()
        next(c for c in widgets(app.export.examples_window) if isinstance(c, base.Button)).invoke()
        app.close(); gc.collect()
        assert not errors, errors
        print('ALPHA UI OK')

if __name__ == '__main__':
    main()
