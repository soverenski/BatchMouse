"""About card geometry in real Tk, with no real archive or network access.
Run: xvfb-run -a -s '-screen 0 1920x1080x24' python tests/test_about_layout.py
"""
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from publisher import i18n
from publisher.database import Database
from publisher.exporter import migrate_settings
from ui import base, main_window, settings_window


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = tk.Tk()
        root.geometry('1240x800+0+0')
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        db = Database(Path(tmp) / 'test.sqlite3')
        migrate_settings(db)
        db.set_setting('onboarding_done', '1')
        db.set_setting('rules_ack', '1')
        db.set_setting('ui_lang', 'ru')
        i18n.set_language('ru')
        base.set_ui_scale('100')
        base.apply_theme(root, 'dark')
        app = main_window.MainWindow(root, db)
        root.geometry('1240x800+0+0')
        def pump(seconds=.09):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                root.update()
                time.sleep(.005)
        def verify():
            panel = app.settings.sections['about']
            children = list(descendants(panel.body))
            label = next(w for w in children if isinstance(w, ttk.Label)
                         and w.cget('text') == i18n.t('set.about_text'))
            buttons = [w for w in children if isinstance(w, base.Button)]
            assert len(buttons) == 5          # три кнопки карточки «О программе» + кнопка поддержки
            buttons = buttons[:3]
            row = buttons[0].master
            wrap = int(label.cget('wraplength'))
            assert label.winfo_viewable() and label.winfo_height() >= label.winfo_reqheight(), (label.winfo_height(), label.winfo_reqheight())
            assert abs(wrap - (label.master.winfo_width()-base.px(4))) <= 2
            assert all(b.winfo_viewable() and b.winfo_width() >= b.winfo_reqwidth() for b in buttons), [(b._text,b.winfo_width(),b.winfo_reqwidth()) for b in buttons]
            assert max(b.winfo_width() for b in buttons) - min(b.winfo_width() for b in buttons) <= 1
            assert buttons[0].winfo_x() == 0
            wide = len(set(b.winfo_y() for b in buttons)) == 1
            if wide:
                assert buttons[-1].winfo_x()+buttons[-1].winfo_width() == row.winfo_width()
                for left, right in zip(buttons, buttons[1:]):
                    assert right.winfo_x() - left.winfo_x() - left.winfo_width() == base.px(8)
            else:
                assert all(b.winfo_x() == 0 and b.winfo_width() == row.winfo_width() for b in buttons)
                for upper, lower in zip(buttons, buttons[1:]):
                    assert lower.winfo_y()-upper.winfo_y()-upper.winfo_height() == base.px(8)
            assert all(b.winfo_x()+b.winfo_width() <= row.winfo_width() for b in buttons)
            return wrap, wide, label.winfo_height(), buttons
        try:
            app.open_modal('settings', 'about'); pump(.2)
            wrap, wide, height, buttons = verify()
            assert wide and wrap > base.px(370), (wrap, wide)
            print('RU 100%:', wrap, 'px wrap;', height, 'px text; three equal buttons', flush=True)
            # Verify all handlers without opening external links or nested dialogs.
            with patch.object(settings_window, 'open_url') as link, patch.object(settings_window, 'OnboardingDialog') as tour:
                buttons[0].invoke(); tour.assert_called_once_with(root, db)
                buttons[2].invoke(); link.assert_called_once_with(settings_window.APP_REPO_URL)
            buttons[1].invoke(); pump(); assert app.modal_kind == 'rules'
            app.close_modal()
            checked = 0
            for dpi in (tuple(map(int, sys.argv[1:])) or (96, 144)):
                root.tk.call('tk', 'scaling', dpi/72)
                for scale in ('100','110','125'):
                    base.set_ui_scale(scale)
                    for lang in i18n.STRINGS:
                        i18n.set_language(lang)
                        for theme in ('dark','light'):
                            base.apply_theme(root, theme)
                            root.geometry('1240x800+0+0'); pump(.05)
                            app.open_modal('settings', 'about'); pump()
                            large = verify()
                            root.geometry('920x560+0+0'); pump()
                            small = verify()
                            assert small[0] <= large[0]
                            root.geometry('1240x800+0+0'); pump()
                            assert verify()[:3] == large[:3]
                            app.close_modal(); checked += 1
                print(f'{dpi} DPI passed', flush=True)
            print(f'ABOUT LAYOUT OK: {checked} configurations, resize down/up each', flush=True)
            assert not errors, errors
        finally:
            app.close()


if __name__ == '__main__':
    main()
