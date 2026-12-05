"""Лёгкая подмена tkinter для проверки кода интерфейса без графики (ловит опечатки и неверные вызовы)."""
import sys
import types
from unittest import mock


class Var:
    def __init__(self, master=None, value=None, name=None):
        self._v = value
        self._cb = []

    def get(self):
        return self._v if self._v is not None else ""

    def set(self, v):
        self._v = v
        for cb in self._cb:
            cb()

    def trace_add(self, mode, cb):
        self._cb.append(lambda *a: cb(*a))

    def __str__(self):
        return f"var{id(self)}"


class BoolVar(Var):
    def get(self):
        return bool(self._v)


class Widget:
    def __init__(self, master=None, **kw):
        self.master = master
        self.kw = dict(kw)
        self.children = []
        self._bindings = {}
        if master is not None and hasattr(master, "children"):
            master.children.append(self)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def method(*a, **k):
            if name in ("winfo_children",):
                return list(self.children)
            if name in ("winfo_width", "winfo_height"):
                return 800
            if name in ("winfo_rootx", "winfo_rooty"):
                return 100
            if name in ("canvasy", "canvasx"):
                return 0
            if name == "yview" and not a:
                return (0.0, 1.0)
            if name == "winfo_fpixels":
                return 96.0
            if name == "gettags":
                return ("id1", "t_thumb")
            if name in ("winfo_screenwidth",):
                return 1920
            if name in ("winfo_screenheight",):
                return 1080
            if name in ("winfo_exists", "winfo_ismapped"):
                return True
            if name == "winfo_manager":
                return "pack"
            if name == "cget":
                return self.kw.get(a[0], "")
            if name == "get":
                return ""
            if name in ("curselection", "selection", "get_children"):
                return ()
            if name == "after":
                return "id"
            if name == "bbox":
                return (0, 0, 10, 10)
            if name == "destroy":
                if self.master is not None and self in getattr(self.master, "children", []):
                    self.master.children.remove(self)
                self.children = []
            return mock.MagicMock()
        return method

    def __setitem__(self, key, value):
        self.kw[key] = value

    def __getitem__(self, key):
        return self.kw.get(key, "")

    def configure(self, **kw):
        self.kw.update(kw)

    config = configure

    def bind(self, *a, **k):
        pass

    bound = None

    def bind_all(self, sequence=None, func=None, add=None):
        if isinstance(Widget.bound, dict):
            Widget.bound[sequence] = func


def install():
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    mb = types.ModuleType("tkinter.messagebox")
    fd = types.ModuleType("tkinter.filedialog")
    for mod in (tk, ttk):
        for name in ("Frame", "Label", "Button", "Entry", "Canvas", "Text", "Toplevel", "Tk", "Checkbutton",
                     "Combobox", "Treeview", "Scrollbar", "Notebook", "LabelFrame", "Progressbar", "Menu",
                     "Menubutton", "Separator", "Radiobutton", "Listbox", "Scale", "Spinbox", "Style",
                     "PanedWindow", "Sizegrip"):
            setattr(mod, name, type(name, (Widget,), {}))
    class Style(Widget):
        def configure(self, *a, **k):
            return None

        def lookup(self, *a, **k):
            return "#fafafa"
    ttk.Style = Style
    tk.StringVar, tk.BooleanVar, tk.IntVar = Var, BoolVar, Var
    tk.TclError = type("TclError", (Exception,), {})
    tk.END = "end"
    mb.askyesno = lambda *a, **k: True
    mb.askokcancel = lambda *a, **k: True
    mb.showinfo = mb.showwarning = mb.showerror = lambda *a, **k: "ok"
    fd.askdirectory = lambda *a, **k: ""
    fd.askopenfilename = lambda *a, **k: ""
    tk.ttk, tk.messagebox, tk.filedialog = ttk, mb, fd
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": mb, "tkinter.filedialog": fd})
    # PIL.ImageTk требует tkinter — подменяем
    imagetk = types.ModuleType("PIL.ImageTk")
    class _Photo:
        def __init__(self, image=None, *a, **k):
            self._size = getattr(image, "size", (10, 10))

        def width(self):
            return self._size[0]

        def height(self):
            return self._size[1]
    imagetk.PhotoImage = _Photo
    sys.modules["PIL.ImageTk"] = imagetk
    import PIL
    PIL.ImageTk = imagetk


def install_font():
    font = types.ModuleType("tkinter.font")

    class F:
        def actual(self, key=None):
            return "Segoe UI"
    font.nametofont = lambda name: F()

    class Font:
        def __init__(self, *a, **k):
            pass

        def measure(self, text):
            return len(text) * 7
    font.Font = Font
    sys.modules["tkinter.font"] = font
    sys.modules["tkinter"].font = font
