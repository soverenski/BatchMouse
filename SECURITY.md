# Security policy

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Use GitHub's private reporting: open the repository's
**Security** tab → **Report a vulnerability**. Include the version, your system, and steps to reproduce.
You will get a reply as soon as the maintainer can; this is a personal project, so response times can vary.

## Supported versions

Only the latest release receives fixes.

## What matters most here

- Handling of access tokens and passwords for image storage.
- Network requests made by the program (GitHub, S3, WebDAV, FTP, link checks).
- Reading files from the folders you scan.

## Known limitations

- Where the system has no secure storage (for example Linux without `secret-tool`), saved tokens are only encoded in
  the local database, **not encrypted**. Keep the data folder private.
- Release builds are not code-signed or notarized, so Windows SmartScreen and macOS Gatekeeper show warnings.
  Verify downloads with `SHA256SUMS.txt`.
- Images uploaded to public hosting are public.

Never paste tokens or passwords into issues. Before attaching `app.log`, check it for personal file paths.
