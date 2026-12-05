#!/bin/bash
# Сборка BatchMouse.app (и установочного образа .dmg) на macOS.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c "import tkinter, sys; print('Python', sys.version.split()[0], 'Tk', tkinter.TkVersion)" || {
  echo "В этом Python нет Tk. Установите Python с python.org (3.11 или новее)."; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-build.txt
pyinstaller BatchMouse-mac.spec --noconfirm --clean
# Подпись «для себя» (ad-hoc): на Apple Silicon программа без подписи не запустится
codesign --force --deep --sign - dist/BatchMouse.app || echo "codesign не удался (не критично для запуска на этом Mac)"
echo
echo "Готово: dist/BatchMouse.app"
rm -f dist/BatchMouse.dmg
if hdiutil create -volname BatchMouse -srcfolder dist/BatchMouse.app -ov -format UDZO dist/BatchMouse.dmg >/dev/null; then
  echo "Образ для передачи: dist/BatchMouse.dmg"
fi
