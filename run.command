#!/bin/bash
# Запуск BatchMouse из исходников на macOS: двойной щелчок по этому файлу.
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if ! "$PY" -c "import tkinter" 2>/dev/null; then
  echo "В этом Python нет Tk. Установите Python с python.org (версия 3.11 или новее) и запустите снова."
  read -n 1 -s -r -p "Нажмите любую клавишу..."
  exit 1
fi
[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
if [ ! -f .venv/deps_v1.flag ]; then
  python -m pip install --upgrade pip
  pip install -r requirements.txt && touch .venv/deps_v1.flag
fi
python app.py
