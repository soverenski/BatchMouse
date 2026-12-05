"""Application-owned modal card with optional client-area blur."""
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from .base import safe_focus_get, safe_grab_current, Button, palette, px, THEME
from .backdrop import capture_supported, capture_client, blurred_client, dim_supported, flat_dim
from .navigation import NavButton


def is_descendant(widget, parent):
    while widget is not None:
        if widget is parent:
            return True
        widget = getattr(widget, "master", None)
    return False


class ModalCard:
    def __init__(self, root, title, close, *, width=920, height=640, fraction=None, escape_handler=None,
                 title_style="Title.TLabel"):
        self.root, self.close = root, close
        self.preferred = (width, height)
        self.fraction = fraction
        self.fullsize = False
        self.escape_handler = escape_handler
        self.previous_focus = safe_focus_get(root)
        self.backdrop = tk.Label(root, bd=0, highlightthickness=0, takefocus=0)
        self.snapshot = self.backdrop_image = self.backdrop_size = None
        self._capturing = False
        self.frame = tk.Frame(root, highlightthickness=1, bd=0)
        self.frame.configure(bg=palette()["bg"], highlightbackground=palette()["muted"], highlightcolor=palette()["muted"])
        self.inner = ttk.Frame(self.frame, padding=1)
        self.inner.pack(fill="both", expand=True)
        self.header = ttk.Frame(self.inner, padding=(px(16), px(8)))
        self.header.pack(fill="x")
        self.close_button = NavButton(self.header, "x", "", close)
        self.close_button.set_view(True)
        self.close_button.pack(side="right")
        # Allocate the close button first: a long filename must never push it out.
        self.title_label = ttk.Label(self.header, text=title, style=title_style)
        self.title_label.pack(side="left", fill="x", expand=True)
        ttk.Separator(self.inner).pack(fill="x")
        self.body = ttk.Frame(self.inner)
        self.body.pack(fill="both", expand=True)
        self._resize_binding = root.bind("<Configure>", self.resize, add="+")
        self._esc_binding = root.bind("<Escape>", self.escape, add="+")
        self._focus_binding = root.bind("<FocusIn>", self.guard_focus, add="+")

    def resize(self, event=None):
        if self._capturing or (event is not None and event.widget is not self.root):
            return
        rw, rh = self.root.winfo_width(), self.root.winfo_height()
        if self.fullsize:
            w, h = max(1, rw), max(1, rh)
        elif self.fraction is not None:
            w = max(1, min(round(rw * self.fraction), rw - px(32)))
            h = max(1, min(round(rh * self.fraction), rh - px(32)))
        else:
            w = max(1, min(px(self.preferred[0]), rw - px(32)))
            h = max(1, min(px(self.preferred[1]), rh - px(32)))
        try:
            self._layout_backdrop()
        except (tk.TclError, OSError, MemoryError, ValueError):
            self.backdrop.place_forget()
            self.backdrop.configure(image="")
            self.snapshot = self.backdrop_image = self.backdrop_size = None
        self.frame.place(relx=.5, rely=.5, anchor="center", width=w, height=h)
        self.frame.lift()

    def _layout_backdrop(self):
        if self.fullsize or self.snapshot is None:
            self.backdrop.place_forget()
            return
        size = (max(1, self.root.winfo_width()), max(1, self.root.winfo_height()))
        if size != self.backdrop_size:
            self.backdrop_image = ImageTk.PhotoImage(self.snapshot.resize(size, Image.Resampling.BILINEAR), master=self.root)
            self.backdrop.configure(image=self.backdrop_image)
            self.backdrop_size = size
        self.backdrop.place(x=0, y=0, relwidth=1, relheight=1)
        self.backdrop.lift()

    def refresh_backdrop(self):
        if not capture_supported():
            # macOS: размытие не поддерживается, вместо него затемнение фона.
            self.snapshot = flat_dim(THEME["resolved"] == "dark") if dim_supported() else None
            self.backdrop.place_forget()
            self.backdrop.configure(image="")
            self.backdrop_image = self.backdrop_size = None
            self.resize()
            return
        # Exclude both overlay widgets from the snapshot. The modal remains the grab owner.
        # No event-loop pumping: background actions cannot be triggered by this refresh.
        self._capturing = True
        try:
            # Lower instead of unmapping: keep the grab and focus (especially on macOS).
            self.frame.lower()
            self.backdrop.lower()
            self.root.update_idletasks()
            image = capture_client(self.root)
            self.snapshot = blurred_client(image, THEME["resolved"] == "dark") if image is not None else None
        except Exception:
            self.snapshot = None
        finally:
            self._capturing = False
        self.backdrop.place_forget()
        self.backdrop.configure(image="")
        self.backdrop_image = self.backdrop_size = None
        self.resize()

    def show(self):
        self.refresh_backdrop()
        self.root._embedded_modal_frame = self.frame
        self.root.update_idletasks()
        self.frame.grab_set()
        self.close_button.focus_set()
        self.configure_keyboard(self.frame)

    def configure_keyboard(self, parent):
        # Give custom buttons keyboard navigation, and keep Tab traversal in the card.
        for widget in parent.winfo_children():
            if isinstance(widget, Button) and not isinstance(widget, NavButton):
                tk.Canvas.configure(widget, takefocus=1)
                widget.bind("<Return>", lambda e, b=widget: b.invoke())
                widget.bind("<space>", lambda e, b=widget: b.invoke())
            widget.bind("<Tab>", self.tab, add="+")
            widget.bind("<Shift-Tab>", self.tab, add="+")
            try:
                widget.bind("<ISO_Left_Tab>", self.tab, add="+")
            except tk.TclError:
                pass
            self.configure_keyboard(widget)

    def tab(self, event):
        backwards = bool(event.state & 1) or event.keysym == "ISO_Left_Tab"
        current = event.widget
        for _ in range(1000):
            nxt = current.tk_focusPrev() if backwards else current.tk_focusNext()
            if nxt is None or nxt is event.widget:
                return "break"
            if is_descendant(nxt, self.frame):
                nxt.focus_set()
                return "break"
            current = nxt
        return "break"

    def escape(self, _event=None):
        # A combobox or a nested native dialog owns its own grab and Esc.
        if safe_grab_current(self.root) == self.frame:
            if self.escape_handler is not None:
                return self.escape_handler(_event)
            self.close()
            return "break"
        return None

    def guard_focus(self, event):
        if safe_grab_current(self.root) == self.frame and not is_descendant(event.widget, self.frame):
            self.close_button.focus_set()

    def recolor(self):
        self.frame.configure(bg=palette()["bg"], highlightbackground=palette()["muted"], highlightcolor=palette()["muted"])

    def destroy(self):
        for seq, binding in (("<Configure>", self._resize_binding), ("<Escape>", self._esc_binding), ("<FocusIn>", self._focus_binding)):
            if binding:
                self.root.unbind(seq, binding)
        if safe_grab_current(self.root) == self.frame:
            self.frame.grab_release()
        self.root._embedded_modal_frame = None
        self.frame.destroy()
        self.backdrop.destroy()
        self.snapshot = self.backdrop_image = self.backdrop_size = None
        if self.previous_focus is not None:
            try:
                if self.previous_focus.winfo_viewable():
                    self.previous_focus.focus_set()
            except tk.TclError:
                pass
