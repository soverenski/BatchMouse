"""Optional in-memory blur of this application's client area on Windows.

No desktop capture, no files, no third-party runtime dependencies. On other
platforms (or when the window cannot be rendered) the embedded modal retains
its original visible, input-blocked background.
"""
import os
import sys
from PIL import Image, ImageFilter


def capture_supported():
    return sys.platform == "win32"


MAC_DIM = True        # на macOS вместо размытия — простое затемнение фона (без снимка окна и системных вызовов)


def dim_supported():
    return MAC_DIM and sys.platform == "darwin"


def flat_dim(dark=False):
    """Однотонная тёмная подложка под карточкой. Не требует снимка окна, прав и сторонних библиотек."""
    return Image.new("RGB", (64, 64), "#100e15" if dark else "#302639")


def capture_client(root):
    if not capture_supported():
        return None
    try:
        if not root.winfo_viewable():
            return None
        return _capture_win32(root)
    except Exception:
        # A visual effect must never prevent opening a settings/rules card.
        return None


def _capture_win32(root):
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL("user32", use_last_error=True)
    gdi = c.WinDLL("gdi32", use_last_error=True)

    def api(lib, name, result, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
        return fn

    get_ancestor = api(user, "GetAncestor", w.HWND, w.HWND, w.UINT)
    owner = api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
    client_rect = api(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
    get_dc = api(user, "GetDC", w.HDC, w.HWND)
    release_dc = api(user, "ReleaseDC", c.c_int, w.HWND, w.HDC)
    print_window = api(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
    create_dc = api(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
    delete_dc = api(gdi, "DeleteDC", w.BOOL, w.HDC)
    select = api(gdi, "SelectObject", w.HANDLE, w.HDC, w.HANDLE)
    delete_object = api(gdi, "DeleteObject", w.BOOL, w.HANDLE)

    class BitmapHeader(c.Structure):
        _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG),
                    ("planes", w.WORD), ("bits", w.WORD), ("compression", w.DWORD),
                    ("image_size", w.DWORD), ("xppm", w.LONG), ("yppm", w.LONG),
                    ("used", w.DWORD), ("important", w.DWORD)]

    create_dib = api(gdi, "CreateDIBSection", w.HANDLE, w.HDC,
                     c.POINTER(BitmapHeader), w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD)
    flush = api(gdi, "GdiFlush", w.BOOL)
    hwnd = get_ancestor(root.winfo_id(), 2)  # GA_ROOT, the Tk wrapper HWND
    pid = w.DWORD()
    if not hwnd or not owner(hwnd, c.byref(pid)) or pid.value != os.getpid():
        return None
    rect = w.RECT()
    if not client_rect(hwnd, c.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0 or width * height > 24_000_000:
        return None
    # Reject a mismatching client area, rather than capture any non-client content.
    rw, rh = root.winfo_width(), root.winfo_height()
    if rw < 2 or rh < 2 or abs(width / height - rw / rh) > .035:
        return None
    dc = get_dc(hwnd)
    if not dc:
        return None
    mem = bitmap = old = None
    try:
        mem = create_dc(dc)
        if not mem:
            return None
        header = BitmapHeader(c.sizeof(BitmapHeader), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = c.c_void_p()
        bitmap = create_dib(dc, c.byref(header), 0, c.byref(bits), None, 0)
        if not bitmap or not bits.value:
            return None
        old = select(mem, bitmap)
        if not old or old == c.c_void_p(-1).value:
            old = None
            return None
        for flags in (3, 1):  # PW_CLIENTONLY | PW_RENDERFULLCONTENT, then client-only
            c.memset(bits, 0, width * height * 4)
            if not print_window(hwnd, mem, flags):
                continue
            flush()
            image = Image.frombytes("RGB", (width, height), c.string_at(bits, width * height * 4), "raw", "BGRX")
            # Some drivers/widgets return a blank client surface despite success.
            low, high = image.convert("L").getextrema()
            if high - low >= 12:
                return image
        return None
    finally:
        if old:
            select(mem, old)
        if bitmap:
            delete_object(bitmap)
        if mem:
            delete_dc(mem)
        release_dc(hwnd, dc)


def blurred_client(image, dark=False):
    """Blur once at a reduced working resolution and tint for contrast."""
    image = image.convert("RGB")
    image.thumbnail((1600, 1000), Image.Resampling.LANCZOS)
    image = image.filter(ImageFilter.GaussianBlur(5.5))
    tint = Image.new("RGB", image.size, "#100e15" if dark else "#302639")
    return Image.blend(image, tint, .42 if dark else .24)
