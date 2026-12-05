"""Onboarding on X11: test six languages, three scales and simulated 96/144 DPI.
Run on a 1366x768 Xvfb display.
"""
import sys, tkinter as tk
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from publisher import i18n
from ui import base, dialogs
if not sys.platform.startswith('linux'):
    print('ONBOARDING LAYOUT SKIPPED (X11 DPI simulation)')
    sys.exit(0)
root=tk.Tk(); root.geometry('1240x700+0+0'); root.update()
for system_scaling in (96/72, 144/72):
    root.tk.call('tk','scaling',system_scaling)
    for zoom in ('100','110','125'):
        base.set_ui_scale(zoom); base.apply_theme(root,'dark')
        for lang in i18n.STRINGS:
            i18n.set_language(lang)
            tour=dialogs.OnboardingDialog(root); root.update()
            for i in range(6):
                tour.page=i; tour.show(); root.update()
                bottom=tour.text.winfo_rooty()+tour.text.winfo_height()
                gap=tour.text.winfo_rooty()-tour.title.winfo_rooty()-tour.title.winfo_height()
                assert tour.text.winfo_height() >= tour.text.winfo_reqheight(), (system_scaling,zoom,lang,i,'text',tour.text.winfo_height(),tour.text.winfo_reqheight())
                assert tour.next_button.winfo_viewable() and tour.next_button.winfo_height()>10,(system_scaling,zoom,lang,i,'button')
                assert bottom < tour.dots.winfo_rooty(),(system_scaling,zoom,lang,i,'overlap',bottom,tour.dots.winfo_rooty())
                if i:
                    assert gap <= base.px(18),(system_scaling,zoom,lang,i,'gap',gap)
            tour.finish(); root.update()
        print('tour',system_scaling,zoom,'all languages OK',flush=True)
root.destroy()
