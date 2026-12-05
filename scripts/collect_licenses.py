"""Collects license and notice files of the installed third-party packages into ./licenses
so that they can be shipped inside release builds. Run it in the build environment before PyInstaller."""
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

PACKAGES = ["Pillow", "pillow-heif", "tzdata", "tzlocal", "pyinstaller"]
NAME = re.compile(r"(^|/)(licen[cs]es?|copying|notice|authors)([._-][^/]*)?$", re.I)


def main():
    target = Path("licenses")
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir()
    index, problems = [], []
    for package in PACKAGES:
        try:
            dist = metadata.distribution(package)
        except metadata.PackageNotFoundError:
            problems.append(f"{package}: not installed")
            continue
        info = dist.metadata
        license_name = info.get("License-Expression") or info.get("License") or ""
        license_name = license_name.splitlines()[0][:120] if license_name else ""
        index.append(f"{info['Name']} {info['Version']}: {license_name or 'see files'}")
        copied = 0
        for file in dist.files or []:
            text = str(file).replace("\\", "/")
            if "dist-info" not in text and "egg-info" not in text:
                continue
            if not (NAME.search(text) or "/licenses/" in text.lower()):
                continue
            source = Path(dist.locate_file(file))
            if source.is_file():
                destination = target / info["Name"] / Path(text).name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                copied += 1
        if not copied:
            problems.append(f"{package}: no license files found in the package metadata")
    (target / "INDEX.txt").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"licenses/: {len(index)} packages")
    for line in problems:
        print("warning:", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
