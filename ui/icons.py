"""Local Lucide SVG-derived alpha masks; no SVG runtime or network dependency."""
from functools import lru_cache
from PIL import Image, ImageTk
from publisher.paths import resource_path

ALIASES = {"home":"house", "gallery":"images", "new":"file-plus", "batches":"layers", "host":"server",
           "rules":"triangle-alert", "collapse":"panel-left-close", "expand":"panel-left-open",
           "lock":"lock-keyhole", "cloud":"cloud-upload", "general":"sliders-horizontal",
           "appearance":"palette", "data":"database", "about":"info"}

@lru_cache(maxsize=64)
def _mask(name):
    with Image.open(resource_path(f"assets/lucide/{name}.png")) as source:
        return source.convert("L")

@lru_cache(maxsize=256)
def rgba_icon(name, size, color):
    size = max(1, int(size))
    mask = _mask(ALIASES.get(name, name)).resize((size,size), Image.Resampling.LANCZOS)
    image = Image.new("RGBA", (size,size), color)
    image.putalpha(mask)
    return image

def outline_image(name, size, fg):
    return ImageTk.PhotoImage(rgba_icon(name, size, fg))
