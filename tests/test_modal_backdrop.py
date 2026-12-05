"""Real Tk regression of optional in-memory modal blur (Windows capture mocked)."""
import gc
import sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ui import base, backdrop, modal


def main():
    root = tk.Tk()
    root.geometry('1000x700+0+0')
    base.apply_theme(root, 'light')
    ttk.Label(root, text='Background').pack()
    root.update()
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    image = Image.new('RGB', (1000, 700), '#ffffff')
    ImageDraw.Draw(image).rectangle((500, 0, 1000, 700), fill='#000000')
    blurred = backdrop.blurred_client(image)
    assert 0 < blurred.getpixel((499, 350))[0] < 200
    for dark in (False, True):
        base.apply_theme(root, 'dark' if dark else 'light')
        with patch.object(modal, 'capture_supported', return_value=True), patch.object(modal, 'capture_client', return_value=image) as capture:
            card = modal.ModalCard(root, 'Settings', lambda: card.destroy())
            card.show(); root.update()
            assert capture.call_count == 1 and card.snapshot is not None
            assert card.backdrop.winfo_viewable() and card.frame.winfo_viewable()
            assert card.backdrop_image.width() == root.winfo_width()
            assert root.grab_current() == card.frame
            # Keep the same grab through a palette change, including an already shown snapshot.
            card.refresh_backdrop(); root.update()
            assert capture.call_count == 2 and root.grab_current() == card.frame
            root.geometry('960x640+0+0'); root.update()
            assert card.backdrop_image.width() == 960 and card.backdrop_image.height() == 640
            card.destroy(); root.update()
            assert root.grab_current() is None and not card.backdrop.winfo_exists()
            root.geometry('1000x700+0+0'); root.update()
    # Unsupported or failed capture must still open an ordinary, modal card.
    with patch.object(modal, 'capture_supported', return_value=True), patch.object(modal, 'capture_client', return_value=None):
        card = modal.ModalCard(root, 'Rules', lambda: card.destroy())
        card.show(); root.update()
        assert card.snapshot is None and not card.backdrop.winfo_viewable()
        assert root.grab_current() == card.frame
        card.destroy()
    with patch.object(backdrop, 'capture_supported', return_value=False), patch.object(backdrop, '_capture_win32') as capture:
        assert backdrop.capture_client(root) is None
        capture.assert_not_called()
    assert not errors, errors
    root.destroy(); gc.collect()
    print('MODAL BACKDROP OK (Windows capture simulated)')

if __name__ == '__main__':
    main()
