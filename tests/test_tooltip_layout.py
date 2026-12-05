"""Tooltip regression: geometry on all platforms; real Tk when a display is available."""
import sys
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk, font as tkfont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ui import base, modal


def main():
    pos = base.tooltip_position
    bounds = (104, 54, 896, 646)
    assert pos((860, 100, 20, 20), (300, 60), bounds, True) == (554, 80)
    assert pos((860, 625, 20, 20), (300, 60), bounds, True) == (554, 586)
    assert pos((108, 100, 20, 20), (300, 60), bounds, True) == (134, 80)
    assert pos((860, 625, 20, 20), (300, 60), bounds) == (554, 559)
    assert pos((-240, -100, 20, 20), (100, 40), (-500, -300, 0, 0), True) == (-346, -110)
    try:
        root = tk.Tk()
    except tk.TclError:
        print('TOOLTIP GEOMETRY OK; graphical checks skipped (no display)')
        return
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    root.geometry('800x550+100+50')
    try:
        for scale, dpi in (('100', 96), ('125', 144)):
            root.tk.call('tk', 'scaling', dpi / 72)
            base.set_ui_scale(scale)
            base.apply_theme(root, 'dark')
            badge = ttk.Label(root, text='⚠')
            badge.place(relx=1, rely=1, x=-10, y=-10, anchor='se')
            root.update()
            text = 'Название доски. Если доски с таким названием нет, Pinterest создаст новую.'
            for embedded in (False, True):
                # On X11 exercise both actual rendering paths, including Mac's label path.
                with patch.object(base, 'is_mac', return_value=embedded):
                    tip = base.Tooltip(badge, text, prefer_left=True)
                    tip.show(); root.update()
                    popup = tip.tip
                    assert popup is not None and popup.winfo_viewable()
                    assert isinstance(popup, tk.Label if embedded else tk.Toplevel)
                    x, y = popup.winfo_rootx(), popup.winfo_rooty()
                    assert root.winfo_rootx() <= x and root.winfo_rooty() <= y
                    assert x + popup.winfo_width() < badge.winfo_rootx(), (x, popup.winfo_width(), badge.winfo_rootx())
                    assert y + popup.winfo_height() <= root.winfo_rooty() + root.winfo_height()
                    tip.hide(); root.update()
                    assert tip.tip is None and not popup.winfo_exists()
            badge.destroy(); root.update()
            card = modal.ModalCard(root, 'Просмотр: IMG_9258.HEIC', lambda: card.destroy(), title_style='ViewerTitle.TLabel')
            assert card.title_label.cget('style') == 'ViewerTitle.TLabel'
            style = ttk.Style(root)
            viewer_size = tkfont.Font(root=root, font=style.lookup('ViewerTitle.TLabel', 'font')).actual('size')
            normal_size = tkfont.Font(root=root, font=style.lookup('Title.TLabel', 'font')).actual('size')
            assert viewer_size == base.font(16, 'bold')[1] and normal_size == base.font(24, 'bold')[1]
            card.destroy()
            card = modal.ModalCard(root, 'Настройки', lambda: card.destroy())
            assert card.title_label.cget('style') == 'Title.TLabel'
            card.destroy()
        assert not errors, errors
    finally:
        root.destroy()
    print('TOOLTIP LAYOUT AND VIEWER TITLE OK (real Tk, both rendering paths)')


if __name__ == '__main__':
    main()
