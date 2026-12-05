<p align="center"><img src="assets/app_512.png" width="140" alt="BatchMouse logo"></p>

# BatchMouse

*by Egor Soverensky* · [Русская версия](README.ru.md)

A desktop tool for gradually publishing a large personal photo archive to Pinterest. It finds exact duplicates,
helps you pick photos, prepares a CSV with titles and a posting schedule, uploads the images to storage you choose,
and keeps track of every stage. Everything runs on your computer; your original photos are never modified.

> **Not affiliated with Pinterest.** BatchMouse is an independent project. Pinterest is a trademark of Pinterest, Inc.
> You are responsible for following Pinterest's rules; see the ⚠ button inside the app.

<!-- Add screenshots here, for example: ![Main window](docs/screenshots/main.png) -->

## Features

- Scan folders (including external drives), detect exact duplicates, find and remove deleted files on rescan.
- Gallery with a photo viewer, "For publishing" / "Private" marks, titles and descriptions.
- Export: metadata-free JPEG copies (no EXIF, no GPS) plus CSV files for Pinterest's bulk upload, with a schedule.
- Image storage: GitHub Pages, S3-compatible (Cloudflare R2, Backblaze B2, AWS S3, ...), WebDAV, FTP/FTPS, or manual.
- Stage tracking per export batch: created → on storage → links verified → accepted by Pinterest → storage cleaned.
- Windows and macOS (stable) and Linux (not tested on a real desktop, help wanted: see [Platform status](#platform-status)). Interface in Russian, English, Spanish, Portuguese (Brazil), German and French (the last four are beta translations: corrections are welcome). No telemetry, no accounts, no ads.

## Download

Get the latest build from the [Releases](https://github.com/soverenski/BatchMouse/releases) page:

| System | File | First launch |
|---|---|---|
| Windows 10/11 | `BatchMouse-windows.zip` (unzip and run `BatchMouse.exe`) | SmartScreen may warn because the build is not code-signed: *More info → Run anyway* |
| macOS 11+ | `BatchMouse-macos.zip` (unzip, move `BatchMouse.app` to Applications) | Right-click → *Open* the first time, or `xattr -dr com.apple.quarantine BatchMouse.app` |
| Linux | `BatchMouse-linux-<arch>.tar.gz` | **Not tested on a real desktop** (see below). Run `./BatchMouse/BatchMouse`; `install_linux.sh` adds a menu entry |

Verify downloads with `SHA256SUMS.txt` from the same release.

## Platform status

| System | Status |
|---|---|
| Windows 10/11 | **Stable.** Tested by the author. |
| macOS 11+ | **Stable.** Tested by the author on a MacBook (Apple Silicon). |
| Linux | **Not tested on a real desktop.** The port was checked only by automated tests (virtual X11 display) and unit tests. It may work, but expect rough edges. |

**Linux users, your help is welcome!** If you can run BatchMouse on Linux, please go through the short checklist in
[README_LINUX.md](README_LINUX.md) and share the result with a
[Linux test report](https://github.com/soverenski/BatchMouse/issues/new?template=linux_test_report.yml). Fixes by pull request are
very welcome too. Thank you!

## Run from source

Requires Python 3.10+ **with Tk** (python.org builds include it; Debian/Ubuntu: `sudo apt install python3-tk python3-venv`).

```bash
git clone https://github.com/soverenski/BatchMouse.git
cd BatchMouse
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Shortcuts: `run.bat` (Windows), `run.command` (macOS), `run.sh` (Linux). More details: [README_MAC.md](README_MAC.md),
[README_LINUX.md](README_LINUX.md) (also in Russian: [README_MAC.ru.md](README_MAC.ru.md), [README_LINUX.ru.md](README_LINUX.ru.md)).

## Build

```bash
pip install -r requirements.txt -r requirements-build.txt
pyinstaller BatchMouse.spec --noconfirm --clean          # Windows (or build_exe.bat; Inno Setup adds an installer)
pyinstaller BatchMouse-mac.spec --noconfirm --clean      # macOS  (or ./build_mac.sh)
pyinstaller BatchMouse-linux.spec --noconfirm --clean    # Linux  (or ./build_linux.sh)
```

Build on the system you are targeting. Release builds are produced by GitHub Actions, see [RELEASING.md](RELEASING.md).

## Where your data lives

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\BatchMouse` |
| macOS | `~/Library/Application Support/BatchMouse` |
| Linux | `~/.local/share/BatchMouse` |

It holds the database, thumbnail cache, exports and the log. Tokens and passwords go to the system's secure
storage where available. Details: [PRIVACY.md](PRIVACY.md).

## Privacy

BatchMouse has no telemetry and sends nothing to its author. Data leaves your computer only to the storage
services you configure and, when you upload the CSV yourself, to Pinterest. Images you upload to public hosting
(for example GitHub Pages) are public. Read [PRIVACY.md](PRIVACY.md).

## Support the project

BatchMouse is free and developed by one author. If it is useful to you, you can support its development:

- **Boosty:** <https://boosty.to/soverensky> (bank cards)
- **Crypto:** USDT or TRX, **TRON network (TRC-20) only**: `TKKSvDg3FV6LmXFaYEtvxTsVpHtCRSACjz`

Donations are optional and do not give any extra rights or features. A star, a bug report, a translation fix or a Linux
test report helps just as much.

## Contributing

Bug reports, translation fixes, Linux testing and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues:
[SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

BatchMouse is free software under the **GNU General Public License v3.0 or later** (see [LICENSE](LICENSE)). It
comes with no warranty. Third-party components and why the license is GPL: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The BatchMouse name and logo are the author's. You may redistribute the unmodified program with them; if you publish a
modified fork, please give it a different name and logo.
