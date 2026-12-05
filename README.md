 <p align="center">
  <img src="assets/app_512.png" width="140" alt="BatchMouse logo">
</p>

<h1 align="center">BatchMouse</h1>

<p align="center">
  <strong>A smarter way to organize and prepare your photo archive for Pinterest.</strong>
</p>

<p align="center">
  <em>by Egor Soverensky</em>
  ·
  <a href="README.ru.md">Русская версия</a>
</p>

<p align="center">
  A desktop application for managing large personal photo archives and gradually publishing them to Pinterest.
  Find duplicates, organize your collection, prepare images and metadata, and keep track of every publishing stage.
</p>

<p align="center">
  <strong>Windows · macOS · Linux</strong>
</p>

---

## Explore BatchMouse

<p align="center"><img src="docs/screenshots/home-1.jpg" width="100%" alt="BatchMouse home screen"></p>

<table>
  <tr>
    <td><img src="docs/screenshots/gallery-1.jpg" alt="Photo gallery"><br><sub>Gallery: mark photos for publishing</sub></td>
    <td><img src="docs/screenshots/full-screen.jpg" alt="Photo viewer"><br><sub>Viewer: titles, descriptions, private marks</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/new-export.jpg" alt="New export"><br><sub>Export: titles, schedule, board</sub></td>
    <td><img src="docs/screenshots/storage-1.jpg" alt="Storage"><br><sub>Storage: free hosting on GitHub Pages</sub></td>
  </tr>
</table>


## What is BatchMouse?

BatchMouse helps you turn a large collection of photographs into an organized publishing workflow.

Instead of manually sorting thousands of files, preparing images one by one, and keeping track of uploads, you can manage the entire process from one desktop application.

Your archive stays on your computer. Your original photographs are never modified.

> **Independent project.** BatchMouse is not affiliated with Pinterest. Pinterest is a trademark of Pinterest, Inc. You are responsible for following Pinterest's rules; see the ⚠ button inside the application.

## Features

- **Archive scanning** — scan folders and external drives, detect exact duplicates, and identify deleted files when rescanning.
- **Photo gallery** — browse your collection, view images, assign publishing or private marks, and manage titles and descriptions.
- **Publishing preparation** — export metadata-free JPEG copies (without EXIF or GPS data) and CSV files for Pinterest bulk upload, including a posting schedule.
- **Flexible image storage** — use GitHub Pages, S3-compatible services (Cloudflare R2, Backblaze B2, AWS S3), WebDAV, FTP/FTPS, or manual upload.
- **Publishing workflow tracking** — track each export batch through its stages: created → on storage → links verified → accepted by Pinterest → storage cleaned.
- **Multilingual interface** — Russian, English, Spanish, Brazilian Portuguese, German and French. The last four are beta translations; corrections are welcome.

No telemetry. No accounts. No ads.

## Download

Get the latest version from [**GitHub Releases**](https://github.com/soverenski/BatchMouse/releases).

| System        | Download                         | First launch                                                                                                                                     |
| ------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Windows 10/11 | `BatchMouse-windows.zip`         | Extract and run `BatchMouse.exe`. SmartScreen may warn because the build is not code-signed: select *More info → Run anyway*.                    |
| macOS 11+     | `BatchMouse-macos.zip`           | Extract and move `BatchMouse.app` to Applications. Right-click → *Open* on first launch, or run `xattr -dr com.apple.quarantine BatchMouse.app`. |
| Linux         | `BatchMouse-linux-<arch>.tar.gz` | Not tested on a real desktop. Run `./BatchMouse/BatchMouse`; `install_linux.sh` adds a menu entry.                                               |

Verify downloads using `SHA256SUMS.txt` included in the same release.

## Platform status

| Platform      | Status                                                                                                                                   |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Windows 10/11 | **Stable.** Tested by the author.                                                                                                        |
| macOS 11+     | **Stable.** Tested by the author on a MacBook with Apple Silicon.                                                                        |
| Linux         | **Experimental.** Checked only through automated tests using a virtual X11 display and unit tests. Real desktop testing is still needed. |

**Linux users, your help is welcome!**

If you can run BatchMouse on Linux, please complete the checklist in [README_LINUX.md](README_LINUX.md) and share your results using the [Linux test report](https://github.com/soverenski/BatchMouse/issues/new?template=linux_test_report.yml).

Contributions and pull requests are very welcome. Thank you!

## Run from source

Requires Python 3.10+ **with Tk**. Python.org builds include Tk; on Debian/Ubuntu install it with:

```bash
sudo apt install python3-tk python3-venv
```

Clone the repository and install dependencies:

```bash
git clone https://github.com/soverenski/BatchMouse.git
cd BatchMouse
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

On Windows, activate the environment with:

```bash
.venv\Scripts\activate
```

Convenient launch scripts are also included:

- Windows: `run.bat`
- macOS: `run.command`
- Linux: `run.sh`

Additional platform guides:

- [macOS guide](README_MAC.md)
- [Linux guide](README_LINUX.md)
- [macOS guide in Russian](README_MAC.ru.md)
- [Linux guide in Russian](README_LINUX.ru.md)

## Build

Install the build dependencies:

```bash
pip install -r requirements.txt -r requirements-build.txt
```

Build for your target platform:

```bash
pyinstaller BatchMouse.spec --noconfirm --clean
pyinstaller BatchMouse-mac.spec --noconfirm --clean
pyinstaller BatchMouse-linux.spec --noconfirm --clean
```

Alternatively, use the provided build scripts:

- Windows: `build_exe.bat`
- macOS: `build_mac.sh`
- Linux: `build_linux.sh`

Build on the system you are targeting. Release builds are produced using GitHub Actions. See [RELEASING.md](RELEASING.md).

## Where your data lives

BatchMouse stores its database, thumbnail cache, exports and logs locally.

| Platform | Data directory                             |
| -------- | ------------------------------------------ |
| Windows  | `%LOCALAPPDATA%\BatchMouse`                |
| macOS    | `~/Library/Application Support/BatchMouse` |
| Linux    | `~/.local/share/BatchMouse`                |

Tokens and passwords are stored using the system's secure storage where available.

For more information, see [PRIVACY.md](PRIVACY.md).

## Privacy

BatchMouse has no telemetry and sends no data to its author.

Information leaves your computer only when you:

- Connect to a storage service you have configured.
- Upload the prepared CSV yourself to Pinterest.

**Important:** Images uploaded to public hosting services, such as GitHub Pages, are publicly accessible.

Read the full [Privacy Policy](PRIVACY.md).

## Support the project

BatchMouse is free software developed independently by one author.

If you find it useful, you can support its development:

- **Boosty:** [https://boosty.to/soverensky](https://boosty.to/soverensky) (bank cards)
- **Crypto:** USDT or TRX — **TRON network (TRC-20) only**:

  `TKKSvDg3FV6LmXFaYEtvxTsVpHtCRSACjz`

Donations are entirely optional and do not provide additional rights or features.

A GitHub star, a bug report, a translation improvement or a Linux test report is equally appreciated.

## Contributing

Contributions are welcome!

You can help with:

- Bug reports and suggestions.
- Translation corrections.
- Linux testing.
- Code improvements and pull requests.

See [CONTRIBUTING.md](CONTRIBUTING.md).

For security-related issues, see [SECURITY.md](SECURITY.md).

For the project history, see [CHANGELOG.md](CHANGELOG.md).

## License

BatchMouse is free software distributed under the **GNU General Public License v3.0 or later**.

See [LICENSE](LICENSE).

The software comes with no warranty. Information about third-party components and licensing is available in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The BatchMouse name and logo are the author's. You may redistribute the unmodified program with them; if you publish a modified fork, please give it a different name and logo.
