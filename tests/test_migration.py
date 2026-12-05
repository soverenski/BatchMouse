"""Данные прежних версий (папки PinCrate и Pacepost) переходят в папку BatchMouse, существующие данные не затираются."""
import importlib
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run(existing):
    base = tempfile.mkdtemp()
    os.environ["XDG_DATA_HOME"] = base
    os.environ.pop("LOCALAPPDATA", None)
    for name in existing:
        os.makedirs(f"{base}/{name}/data")
        Path(f"{base}/{name}/data/marker").write_text(name)
    import publisher.paths as paths
    importlib.reload(paths)
    root = paths.data_dir()
    marker = root / "marker"
    return (marker.read_text() if marker.exists() else None), sorted(os.listdir(base))


assert run(["PinCrate"]) == ("PinCrate", ["BatchMouse"])
assert run(["Pacepost"]) == ("Pacepost", ["BatchMouse"])
assert run(["Pacepost", "PinCrate"]) == ("PinCrate", ["BatchMouse", "Pacepost"])     # более новая папка важнее
assert run(["BatchMouse", "PinCrate"]) == ("BatchMouse", ["BatchMouse", "PinCrate"])   # уже есть свои данные: не трогаем
assert run([]) == (None, [])
print("MIGRATION OK")
