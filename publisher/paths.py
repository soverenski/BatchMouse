"""Где лежат программа и её данные (работает и из исходников, и из собранного .exe)."""
import os
import sys
from pathlib import Path

APP_DIR_NAME = "BatchMouse"
OLD_APP_DIR_NAMES = ("PinCrate", "Pacepost")      # прежние названия программы: их данные переносятся автоматически


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def app_dir():
    """Папка программы: рядом с .exe или корень проекта."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(relative):
    """Файлы, упакованные вместе с программой (иконка и т.п.)."""
    base = Path(getattr(sys, "_MEIPASS", app_dir()))
    return base / relative


def _user_data_root():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    root = Path(base) / APP_DIR_NAME
    try:
        if not root.exists():
            for old_name in OLD_APP_DIR_NAMES:
                old_root = Path(base) / old_name
                if old_root.is_dir():
                    old_root.rename(root)
                    break
    except OSError:
        pass
    return root


def data_dir():
    """Если рядом с программой есть папка data (прежние версии), используем её, иначе папку пользователя."""
    legacy = app_dir() / "data"
    if legacy.is_dir():
        return legacy
    return _user_data_root() / "data"


def exports_dir():
    legacy = app_dir() / "exports"
    if legacy.is_dir() or (app_dir() / "data").is_dir():
        return legacy
    return _user_data_root() / "exports"


def log_file():
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "app.log"
