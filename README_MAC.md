# BatchMouse on macOS

*Русская версия: [README_MAC.ru.md](README_MAC.ru.md)*

The macOS build is **stable**: it is tested by the author on a MacBook with Apple Silicon. This page covers running from
source, building the app and the macOS-specific notes.

## 1. Requirements

- macOS 11 or newer.
- **Python 3.11+ from python.org** (it includes Tk 8.6). Apple's system Python and Pythons without Tk will not work.
  Check in Terminal: `python3 -c "import tkinter; print(tkinter.TkVersion)"` should print `8.6`.
  (With Homebrew Python: `brew install python-tk`.)

## 2. Run from source

Open Terminal, go to the program folder and run:

```
cd ~/Downloads/BatchMouse
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Easier: double-click `run.command`. If macOS refuses to open it, run `chmod +x run.command` once or open it with
right-click → *Open*.

## 3. Build BatchMouse.app

```
./build_mac.sh
```

The result is `dist/BatchMouse.app` (and `dist/BatchMouse.dmg` for sharing). Build on a Mac; the result fits the processor
it was built on (Apple Silicon). An ad-hoc signature is applied automatically. If macOS says the app cannot be opened
(common for downloaded copies), open it with right-click → *Open*, or run
`xattr -dr com.apple.quarantine dist/BatchMouse.app`. Distribution without warnings needs signing and notarization
(a paid Apple Developer account); the builds are not signed.

## 4. macOS permissions

On the first scan macOS asks for access to folders (Desktop, Documents, Removable Volumes). Allow it. If no prompt
appears and an external drive cannot be read: System Settings → Privacy & Security → Files and Folders (or Full Disk
Access) → enable BatchMouse / Terminal.

## 5. Where your data lives

`~/Library/Application Support/BatchMouse`: the database, thumbnails, exports (`exports`) and the log `data/app.log`.
If a `data` folder sits next to the program when running from source, the program uses it (as in the Windows version).

## 6. Moving an archive from Windows

1. Copy `data/archive.sqlite3` (and optionally the `exports` folder) to the data folder from section 5.
2. Open ⚙ Settings → **Change archive path**: for example `F:\Photos\Archive` becomes `/Volumes/<drive>/Photos/Archive`.
   The program replaces the beginning of the paths in the database; your files are not touched.
3. Storage tokens and passwords are not transferred (they are protected separately on each computer); enter them again.

## 7. macOS notes

- Modal windows (Settings, photo viewer) dim the background. The blurred background used on Windows is not available on macOS.
- Tk 8.6 on a Mac trackpad sometimes does not report a tap that happens without any cursor movement. BatchMouse watches
  the left mouse button itself and performs the click at the cursor position in that case, including taps on items of
  drop-down lists. With `BATCHMOUSE_DEBUG_KEYS=1` such events appear in the log as lines starting with `watcher`.
- Tokens are stored in the Keychain (macOS may ask for access once).
- Interface fonts are enlarged automatically on macOS.

## 8. If something does not work

- Error log: `~/Library/Application Support/BatchMouse/data/app.log`.
- If some keyboard shortcuts do not work, run `BATCHMOUSE_DEBUG_KEYS=1 python app.py` and press the problem key: the key
  codes are written to `app.log`. Attach those lines to an issue.
- If a button still needs more than one click, run `BATCHMOUSE_DEBUG_KEYS=1 python app.py`, click the button once and
  attach the last lines of `app.log` (they show the enter / press / leave / release events).
- Please include a screenshot and your macOS version when you [open an issue](https://github.com/soverenski/BatchMouse/issues/new/choose).
