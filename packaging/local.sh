#!/bin/bash
# Локальная сборка и установка на этом компьютере: packaging/local.sh
# То же, что делает release.yml, но без GitHub: собрать, проверить, заменить в «Программах».
# Старая сборка не удаляется — уезжает в dist/old/ и остаётся на случай отката.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
APP="dist/Lot(h)vizor.app"
TARGET="/Applications/Lot(h)vizor.app"
PORT=8765
OLD="dist/old/Lohvizor-$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" "$TARGET/Contents/Info.plist" 2>/dev/null || echo нет).app"

[ "$(uname -s)" = Darwin ] || { echo "скрипт для macOS: на других системах смотри release.yml"; exit 1; }
[ -x .venv/bin/python ] || { echo "нет .venv: сделай make dev"; exit 1; }

# 1. сборка
.venv/bin/pip install -q "pyinstaller==6.22.3"
rm -rf build "$APP"
.venv/bin/pyinstaller --noconfirm packaging/lohvizor.spec
VERSION=$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" "$APP/Contents/Info.plist")
echo "собрано: $APP $VERSION"

# 2. проверки: подпись, запуск на чистом профиле, остановка
codesign --verify --deep --strict "$APP"
.venv/bin/python packaging/smoke.py "$APP/Contents/MacOS/Lohvizor"

# 3. замена. Сначала гасим установленную, иначе порт занят и копия идёт поверх живого
if [ -x "$TARGET/Contents/MacOS/Lohvizor" ]; then
  "$TARGET/Contents/MacOS/Lohvizor" stop --port "$PORT" 2>/dev/null || true
  for _ in $(seq 1 30); do lsof -ti "tcp:$PORT" >/dev/null || break; sleep 0.5; done
  mkdir -p dist/old
  rm -rf "${OLD:?}"
  mv "$TARGET" "$OLD"
  echo "старая сборка: $OLD"
fi

ditto "$APP" "$TARGET"
xattr -dr com.apple.quarantine "$TARGET" 2>/dev/null || true
open -a "$TARGET" --args start --port "$PORT"

# 4. проверка, что встала именно эта версия
for _ in $(seq 1 60); do
  LIVE=$(curl -sf "http://127.0.0.1:$PORT/api/state" | .venv/bin/python -c "import json,sys; print(json.load(sys.stdin)['version'])" 2>/dev/null || true)
  [ -n "$LIVE" ] && break
  sleep 1
done
if [ "$LIVE" != "$VERSION" ]; then
  echo "установилось не то: ожидал $VERSION, отвечает ${LIVE:-молчание}"
  echo "откат: $TARGET -> ${OLD}.app, затем mv ${OLD}.app \"$TARGET\""
  exit 1
fi
echo "готово: в «Программах» версия $LIVE"
