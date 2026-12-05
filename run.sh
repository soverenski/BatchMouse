#!/bin/bash
# Запуск BatchMouse из исходников в Linux.
cd "$(dirname "$(readlink -f "$0")")"
PY="${PYTHON:-python3}"
if ! "$PY" -c "import tkinter" 2>/dev/null; then
  echo "В этом Python нет Tk. Установите пакет с Tk и запустите снова:"
  echo "  Debian/Ubuntu/Mint:  sudo apt install python3-tk python3-venv"
  echo "  Fedora:              sudo dnf install python3-tkinter"
  echo "  Arch/Manjaro:        sudo pacman -S tk"
  echo "  openSUSE:            sudo zypper install python3-tk"
  exit 1
fi
[ -d .venv ] || "$PY" -m venv .venv || { echo "Не удалось создать .venv (на Debian/Ubuntu: sudo apt install python3-venv)"; exit 1; }
source .venv/bin/activate
if [ ! -f .venv/deps_v1.flag ]; then
  python -m pip install --upgrade pip
  pip install -r requirements.txt && touch .venv/deps_v1.flag
fi
exec python app.py
