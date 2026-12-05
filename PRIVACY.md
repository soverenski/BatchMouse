# BatchMouse privacy policy

*Applies to BatchMouse, a desktop program by Egor Soverensky. Last updated: 29 November 2026.* · [Русская версия](PRIVACY.ru.md)

**In short:** BatchMouse runs on your computer. It has no accounts, no telemetry, no analytics, no advertising and no
update checks. The author receives no data from the program. Data leaves your computer only to the services *you*
configure, as described below.

## What BatchMouse stores on your computer

In the data folder (Windows `%LOCALAPPDATA%\BatchMouse`, macOS `~/Library/Application Support/BatchMouse`, Linux
`~/.local/share/BatchMouse`):

- a database with the list of scanned photos (file paths, sizes, hashes), your marks, titles, descriptions, settings
  and export history;
- a cache of thumbnails and the exported copies (JPEG without EXIF or GPS metadata) with CSV files;
- a log file with errors. It can contain file paths and error messages. If you enable debug logging
  (`BATCHMOUSE_DEBUG_KEYS=1`) it also records interface events (clicks, scrolling), but never photo contents.

Your original photos are only read, never modified or uploaded. Exports are separate copies.

## Passwords and tokens

Access tokens and passwords you enter for image storage are kept in the system's secure storage when available:
Windows DPAPI, the macOS Keychain, or the Linux Secret Service (through `secret-tool`). **If none is available
(for example Linux without `secret-tool`), they are stored in the local database only encoded, not encrypted.**
Keep your data folder private in that case.

## What leaves your computer

BatchMouse makes network requests only to services you set up:

- **GitHub** (`api.github.com`, and the `<name>.github.io` site) if you choose GitHub Pages: your token and the
  exported images are sent to your repository. Repositories and Pages sites can be public.
- **S3-compatible storage, WebDAV or FTP/FTPS servers** whose addresses and credentials you enter: the exported
  images and the credentials needed to log in are sent to that server.
- **Link checks**: BatchMouse may request the public addresses of your uploaded images to confirm they are reachable.
- **Pinterest**: BatchMouse does not connect to Pinterest. You upload the generated CSV yourself, and Pinterest handles
  it under its own terms and privacy policy.
- Links in the program (for example to Pinterest help pages) open in your web browser.

**Images you upload to public hosting become publicly accessible** to anyone with the link and may be indexed.
Do not upload photos you want to keep private.

## Sharing, selling and retention

The author does not collect, share or sell your data, because the program never sends it to the author. Data stays
until you delete it: remove the data folder (and, if used, entries named *BatchMouse*, or *PinCrate* / *Pacepost* from earlier versions, in your system keychain), and delete
uploaded images from your storage service.

## Children

BatchMouse is not directed at children and collects no personal data.

## Third-party services

GitHub, Pinterest and any storage provider you use have their own privacy policies; you accept those directly
when you use them.

## Changes and contact

If this policy changes, the new text appears in this file and in [CHANGELOG.md](CHANGELOG.md). Questions: open an issue
at <https://github.com/soverenski/BatchMouse/issues>.
