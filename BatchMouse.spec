# -*- mode: python ; coding: utf-8 -*-
# Сборка: pyinstaller BatchMouse.spec --noconfirm --clean   (или build_exe.bat)
from PyInstaller.utils.hooks import collect_all, collect_data_files

import os

_version = {}
exec(open("publisher/version.py", encoding="utf-8").read(), _version)
_parts = [int(x) for x in _version["APP_VERSION"].split(".")] + [0, 0, 0, 0]
_numbers = ", ".join(str(x) for x in _parts[:4])
_dotted = ".".join(str(x) for x in _parts[:4])
os.makedirs("build", exist_ok=True)
with open("build/file_version_info.txt", "w", encoding="utf-8") as _stream:       # свойства exe: издатель, версия, права
    _stream.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({_numbers}), prodvers=({_numbers}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{_version["APP_AUTHOR"]}'),
      StringStruct('FileDescription', '{_version["APP_NAME"]}'),
      StringStruct('FileVersion', '{_dotted}'),
      StringStruct('InternalName', '{_version["APP_NAME"]}'),
      StringStruct('LegalCopyright', '{_version["APP_COPYRIGHT"]}'),
      StringStruct('OriginalFilename', '{_version["APP_NAME"]}.exe'),
      StringStruct('ProductName', '{_version["APP_NAME"]}'),
      StringStruct('ProductVersion', '{_dotted}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""")

datas = [("assets", "assets")]
import os
for _legal in ("LICENSE", "THIRD_PARTY_NOTICES.md", "PRIVACY.md"):      # лицензия и уведомления едут вместе с программой
    if os.path.isfile(_legal):
        datas.append((_legal, "legal"))
if os.path.isdir("licenses"):                                            # создаётся scripts/collect_licenses.py
    datas.append(("licenses", "licenses"))
binaries = []
hiddenimports = ["tzlocal", "zoneinfo"]

datas += collect_data_files("tzdata")          # часовые пояса
for package in ("pillow_heif",):               # поддержка HEIC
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
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BatchMouse",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/app.ico",
    version="build/file_version_info.txt",
    manifest="app.manifest",      # без DPI-режима: размеры как в cmd-версии, не мелкие на экране 150 %
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="BatchMouse")
