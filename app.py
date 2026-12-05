"""BatchMouse — точка входа."""
import sys
import traceback


def detect_ui_language():
    """Язык интерфейса по языку системы (русский, английский, испанский, португальский, немецкий, французский);
    для остальных языков — английский."""
    import os
    import subprocess
    from publisher.i18n import language_from_apple_languages, language_from_tag
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 timeout=3).stdout
            if out.strip():
                return language_from_apple_languages(out)
        except Exception:
            pass
    try:
        import ctypes
        primary = {0x19: "ru", 0x09: "en", 0x0A: "es", 0x16: "pt", 0x07: "de", 0x0C: "fr"}
        lcid = ctypes.windll.kernel32.GetUserDefaultLCID()
        return primary.get(lcid & 0x3FF, "en")
    except Exception:
        pass
    import locale
    try:
        code = (locale.getlocale()[0] or os.environ.get("LANG", "") or "")
    except Exception:
        code = ""
    return language_from_tag(code)


def main():
    from publisher.paths import data_dir, log_file

    def report_error(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log_file(), "a", encoding="utf-8") as stream:
                stream.write(text + "\n")
        except Exception:
            pass
        try:
            from tkinter import messagebox
            messagebox.showerror("BatchMouse", f"{exc}\n\nLog: {log_file()}")
        except Exception:
            pass

    sys.excepthook = report_error

    import tkinter as tk
    from publisher import hosting, i18n
    from publisher.database import Database
    from publisher.exporter import migrate_settings
    from publisher.paths import resource_path
    from ui import base
    from ui.main_window import MainWindow

    data_dir().mkdir(parents=True, exist_ok=True)
    db = Database(data_dir() / "archive.sqlite3")
    migrate_settings(db)
    hosting.migrate_legacy_github(db)
    if not db.get_setting("ui_lang", ""):
        db.set_setting("ui_lang", detect_ui_language())
    i18n.set_language(db.get_setting("ui_lang", "ru"))

    # в Linux имя класса окна связывает его со значком в панели задач (StartupWMClass в .desktop)
    root = tk.Tk(className="BatchMouse") if sys.platform.startswith("linux") else tk.Tk()
    root.report_callback_exception = report_error
    base.set_ui_scale(db.get_setting("ui_scale", "100"))
    base.apply_theme(root, db.get_setting("theme", "system"))
    try:
        icon = resource_path("assets/app.ico")
        if sys.platform.startswith("win") and icon.is_file():
            root.iconbitmap(str(icon))
        else:
            from PIL import Image, ImageTk
            # несколько размеров: система сама берёт подходящий (на малых — упрощённый значок)
            if sys.platform == "darwin":
                # Dock берёт для значка одну картинку: ей должна быть крупная, иначе мелкая (16–24 px) растягивается
                frames = [resource_path("assets/app_512.png")]
            else:
                frames = [resource_path(f"assets/app_{n}.png") for n in (16, 24, 32, 48)] + [resource_path("assets/app.png")]
            root._icon_ref = [ImageTk.PhotoImage(Image.open(f)) for f in frames if f.is_file()]
            if root._icon_ref:
                root.iconphoto(True, *root._icon_ref)
    except Exception:
        pass
    base.install_clipboard_hotkeys(root)
    base.install_wheel(root)
    base.install_click_router(root)
    MainWindow(root, db)
    root.mainloop()


if __name__ == "__main__":
    main()
