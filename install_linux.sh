#!/bin/bash
# Добавляет BatchMouse в меню приложений текущего пользователя (без sudo). Удалить: ./install_linux.sh --uninstall
set -e
HERE="$(dirname "$(readlink -f "$0")")"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
ICONS="$ICON_ROOT/256x256/apps"
DESKTOP="$APPS/batchmouse.desktop"
# ярлыки под прежними названиями (PinCrate, Pacepost) убираем, чтобы в меню не было двойников
for OLD in pincrate pacepost; do
  rm -f "$APPS/$OLD.desktop" "$ICONS/$OLD.png"
  for n in 16 24 32 48; do rm -f "$ICON_ROOT/${n}x${n}/apps/$OLD.png"; done
done
if [ "$1" = "--uninstall" ]; then
  rm -f "$DESKTOP" "$ICONS/batchmouse.png"
  for n in 16 24 32 48; do rm -f "$ICON_ROOT/${n}x${n}/apps/batchmouse.png"; done
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  echo "Ярлык удалён (данные программы в ~/.local/share/BatchMouse не тронуты)."
  exit 0
fi
if [ -x "$HERE/dist/BatchMouse/BatchMouse" ]; then
  EXEC="$HERE/dist/BatchMouse/BatchMouse"
else
  EXEC="$HERE/run.sh"
fi
mkdir -p "$APPS" "$ICONS"
cp "$HERE/assets/app.png" "$ICONS/batchmouse.png"
for n in 16 24 32 48; do
  mkdir -p "$ICON_ROOT/${n}x${n}/apps" && cp "$HERE/assets/app_${n}.png" "$ICON_ROOT/${n}x${n}/apps/batchmouse.png"
done
cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=BatchMouse
Comment=Photo archive publisher for Pinterest
Exec="$EXEC"
Icon=batchmouse
Terminal=false
Categories=Graphics;Photography;
StartupWMClass=BatchMouse
DESK
chmod +x "$DESKTOP"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
echo "Готово: BatchMouse появится в меню приложений. Запуск: $EXEC"
