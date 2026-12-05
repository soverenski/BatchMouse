# Releasing

1. Update `APP_VERSION` in `publisher/version.py`, and the same version in `installer.iss` and `app.manifest`
   (as `X.Y.Z.0`). Add an entry to `CHANGELOG.md`.
2. Run the tests (see [CONTRIBUTING.md](CONTRIBUTING.md)).
3. Commit, then tag and push: `git tag vX.Y.Z && git push origin main vX.Y.Z`.
4. The **Release** workflow builds Windows, macOS and Linux packages with PyInstaller, writes `SHA256SUMS.txt` and
   creates a draft GitHub release. Check the files, then publish the draft.
5. Optional on Windows: build the installer with Inno Setup 6 (`build_exe.bat`) and attach `BatchMouse-Setup.exe`.

Builds are not code-signed. To sign them later: Windows needs a code-signing certificate (`signtool`); macOS needs an
Apple Developer account for signing and notarization.

Every release must include `LICENSE`, `THIRD_PARTY_NOTICES.md`, `PRIVACY.md` and the `licenses/` folder; the workflow
does this. Keep the matching source available (the tag in this repository).
