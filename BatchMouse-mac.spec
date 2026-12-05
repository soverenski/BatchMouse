# -*- mode: python ; coding: utf-8 -*-
# Сборка приложения для macOS: pyinstaller BatchMouse-mac.spec --noconfirm --clean   (или ./build_mac.sh)
from PyInstaller.utils.hooks import collect_all, collect_data_files

_version = {}
exec(open("publisher/version.py", encoding="utf-8").read(), _version)
VERSION = _version["APP_VERSION"]
AUTHOR = _version["APP_AUTHOR"]

datas = [("assets", "assets")]
import os
for _legal in ("LICENSE", "THIRD_PARTY_NOTICES.md", "PRIVACY.md"):      # лицензия и уведомления едут вместе с программой
    if os.path.isfile(_legal):
        datas.append((_legal, "legal"))
if os.path.isdir("licenses"):                                            # создаётся scripts/collect_licenses.py
    datas.append(("licenses", "licenses"))
binaries = []
hiddenimports = ["tzlocal", "zoneinfo"]

datas += collect_data_files("tzdata")
for package in ("pillow_heif",):               # поддержка HEIC (фото с iPhone)
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception:
        pass

a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "unittest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BatchMouse", debug=False, strip=False, upx=False,
          console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="BatchMouse")
app = BUNDLE(
    coll,
    name="BatchMouse.app",
    icon="assets/app.icns",
    bundle_identifier="app.batchmouse.mac",
    version=VERSION,
    info_plist={
        "CFBundleName": "BatchMouse",
        "CFBundleDisplayName": "BatchMouse",
        "CFBundleShortVersionString": VERSION,
        "NSHumanReadableCopyright": "Copyright 2026 " + AUTHOR,
        "NSHighResolutionCapable": True,          # чёткое изображение на экранах Retina
        "LSMinimumSystemVersion": "11.0",
        "NSDesktopFolderUsageDescription": "BatchMouse читает папки с вашими фотографиями.",
        "NSDocumentsFolderUsageDescription": "BatchMouse читает папки с вашими фотографиями.",
        "NSDownloadsFolderUsageDescription": "BatchMouse читает папки с вашими фотографиями.",
        "NSRemovableVolumesUsageDescription": "BatchMouse читает фотографии с внешних дисков.",
    },
)
