"""Sidebar buttons using Lucide icons and existing Mac-safe click handling."""
from .base import safe_focus_get, Button, font, palette, px, round_rect
from .icons import outline_image


class NavButton(Button):
    def __init__(self, parent, key, text, command):
        self.key, self.caption = key, text
        self.compact = False
        self.active = False
        self._icon_ref = None
        self._icon_cache_key = None
        super().__init__(parent, text=text, command=command)
        self.bind("<Return>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())
        self.bind("<FocusIn>", lambda _e: self.redraw())
        self.bind("<FocusOut>", lambda _e: self.redraw())
        super(Button, self).configure(takefocus=1)

    def _fit(self):
        # All buttons share the fixed sidebar width; only height is requested here.
        super(Button, self).configure(width=px(40), height=px(42))

    def set_view(self, compact, active=False):
        self.compact, self.active = compact, active
        self.redraw()

    def redraw(self):
        import tkinter as tk
        try:
            self.delete("all")
            c = palette()
            super(Button, self).configure(bg=c["btn"])
            w = max(px(40), int(self.winfo_width()))
            h = max(px(42), int(self.winfo_height()))
            fill = c["accent"] if self.active else c["btn_press"] if self._pressed else c["btn_hover"] if self._hover else c["btn"]
            fg = "#ffffff" if self.active else c["fg"]
            round_rect(self, 2, 2, w-2, h-2, px(8), fill=fill, outline="")
            if safe_focus_get(self) == self:
                self.create_rectangle(3, 3, w-3, h-3, outline=c["accent_text"] if not self.active else "white")
            size = px(24)
            cache_key = (self.key, size, fg)
            if self._icon_cache_key != cache_key:
                self._icon_ref = outline_image(self.key, size, fg)
                self._icon_cache_key = cache_key
            self.create_image(w/2 if self.compact else px(22), h/2, image=self._icon_ref)
            if not self.compact:
                self.create_text(px(42), h/2, text=self.caption, fill=fg, font=font(10, "bold" if self.active else "normal"), anchor="w", width=max(px(40),w-px(48)))
        except tk.TclError:
            pass
