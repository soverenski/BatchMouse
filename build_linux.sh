#!/bin/bash
# Сборка BatchMouse для Linux: папка dist/BatchMouse и архив dist/BatchMouse-linux-<архитектура>.tar.gz
set -e
cd "$(dirname "$(readlink -f "$0")")"
PY="${PYTHON:-python3}"
"$PY" -c "import tkinter, sys; print('Python', sys.version.split()[0], 'Tk', tkinter.TkVersion)" || {
  echo "В этом Python нет Tk (Debian/Ubuntu: sudo apt install python3-tk python3-venv)."; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-build.txt
pyinstaller BatchMouse-linux.spec --noconfirm --clean
ARCH="$(uname -m)"
tar -C dist -czf "dist/BatchMouse-linux-$ARCH.tar.gz" BatchMouse
echo
echo "Готово: dist/BatchMouse/BatchMouse"
echo "Архив для передачи: dist/BatchMouse-linux-$ARCH.tar.gz (собранная программа работает на той же архитектуре"
echo "и на системе с такой же или более новой версией glibc, как у вас)"
