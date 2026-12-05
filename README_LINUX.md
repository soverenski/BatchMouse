# BatchMouse on Linux

*Русская версия: [README_LINUX.ru.md](README_LINUX.ru.md)*

> ## ⚠ The Linux version has not been tested on a real desktop
>
> The Linux port was checked only with automated tests on a virtual X11 display and with unit tests. **It has never been
> run by its author on a real Linux desktop.** It may work well, or it may have rough edges (fonts, scaling, window
> behavior, secret storage, Wayland quirks).
>
> **Help is very welcome.** If you use Linux and can try BatchMouse, please follow the checklist in section 8 and tell us
> what you found with the [Linux test report](https://github.com/soverenski/BatchMouse/issues/new?template=linux_test_report.yml).
> Even a short "works on Fedora 40 / GNOME / Wayland" is useful. Pull requests with fixes are welcome too.
>
> The Windows and macOS builds are stable and tested.

It should run on any distribution with a graphical shell (X11, or Wayland through XWayland).

## 1. Requirements

- Python 3.10+ **with Tk 8.6**:
  - Debian / Ubuntu / Mint: `sudo apt install python3-tk python3-venv`
  - Fedora: `sudo dnf install python3-tkinter`
  - Arch / Manjaro: `sudo pacman -S tk`
  - openSUSE: `sudo zypper install python3-tk`
- To keep tokens in the desktop secret store: `secret-tool` (Debian/Ubuntu: `sudo apt install libsecret-tools`; Fedora:
  `libsecret`). It works with GNOME Keyring and KeePassXC; KDE's kwallet works through the Secret Service. Without
  `secret-tool`, tokens are kept in the database unencrypted (base64 encoding only).
- Check Tk: `python3 -c "import tkinter; print(tkinter.TkVersion)"` should print `8.6`.

## 2. Run from source

```
cd ~/Downloads/BatchMouse
chmod +x run.sh build_linux.sh install_linux.sh
./run.sh
```

The first run creates a `.venv` folder and installs dependencies (an internet connection is needed).

## 3. Build a standalone program

```
./build_linux.sh
```

The result is `dist/BatchMouse/BatchMouse` and the archive `dist/BatchMouse-linux-<architecture>.tar.gz`. The build suits
the same architecture (x86_64 or aarch64) and systems with the same or a newer glibc than yours.

## 4. Application menu entry

```
./install_linux.sh              # add (launches the built program from dist, or run.sh if there is none)
./install_linux.sh --uninstall  # remove
```

No administrator rights are needed: the launcher is created in `~/.local/share/applications`.

## 5. Where your data lives

`~/.local/share/BatchMouse` (or `$XDG_DATA_HOME/BatchMouse`): the database, thumbnails, exports (`exports`) and the log
`data/app.log`. If a `data` folder sits next to the program when running from source, it is used (as in the Windows version).

## 6. Moving an archive from Windows or Mac

1. Copy `data/archive.sqlite3` (and optionally the `exports` folder) to the data folder from section 5.
2. ⚙ Settings → **Change archive path**: for example `F:\Photos\Archive` becomes `/home/<you>/Photos/Archive`
   (or `/media/<you>/<drive>/...` for an external drive). Your photo files are not changed.
3. Storage tokens and passwords are not transferred; enter them again.

## 7. Linux notes

- Color emoji in windows are replaced by plain symbols by default: with Xft, color fonts in Tk 8.6 can crash the program
  with an X error. If everything works for you, bring the emoji back with `BATCHMOUSE_EMOJI=1 ./run.sh`.
- The dark theme follows GNOME-like settings (`gsettings`). In other shells choose the theme manually in ⚙ Settings.
- "Open folder" and the export folder use `xdg-open`, so a default file manager is needed.

## 8. Test checklist

Please try as many items as you can and report the results:

1. Launch, look of the windows, font and button sizes (on 150-200 % display scaling the interface may look small).
2. The welcome window (six pages) opens without errors.
3. Clipboard in input fields: Ctrl+V, Ctrl+C, Ctrl+A, Ctrl+Z (also with a non-Latin keyboard layout).
4. Photo viewer: ← →, Space ("For publishing"), the L key ("Private"), wheel zoom, Esc.
5. Gallery: smooth scrolling with the wheel and a touchpad.
6. Scanning a folder and an external drive; HEIC photos.
7. Creating an export, "Open folder", link check.
8. Saving a storage token (GitHub, etc.) and restarting: the token is still there.
9. Icon in the taskbar and in the application menu.
10. Drop-down lists in Settings (language, theme): choosing an item with a single click.

## 9. If something does not work

- Error log: `~/.local/share/BatchMouse/data/app.log`.
- If keyboard shortcuts do not work: `BATCHMOUSE_DEBUG_KEYS=1 ./run.sh`, press the problem key and attach the log lines.
- Please include your distribution, desktop shell (GNOME/KDE/...), X11 or Wayland, and the Tk version
  (`python3 -c "import tkinter; print(tkinter.Tcl().eval('info patchlevel'))"`).
