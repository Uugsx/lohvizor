#!/bin/sh
# Круглосуточная работа на своём Linux-сервере: ./server.sh
# Повторный запуск обновляет зависимости и перезапускает службу.
set -eu
cd "$(dirname "$0")"
DIR=$(pwd)
say() { case "${LC_ALL:-${LANG:-}}" in ru*|uk*|be*|kk*|ky*|uz*|tg*|hy*) echo "$1";; *) echo "$2";; esac; }
[ "$(uname -s)" = Linux ] && command -v systemctl >/dev/null || {
  say "Нужен Linux с systemd, например Ubuntu 24.04. На обычном компьютере запускай start.sh" \
    "Linux with systemd is required, for example Ubuntu 24.04. On a regular computer run start.sh"; exit 1; }
SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo

if command -v apt-get >/dev/null && ! python3 -c "import venv, ensurepip" 2>/dev/null; then
  $SUDO apt-get update -q
  $SUDO apt-get install -y -q python3 python3-venv
fi
python3 install.py --no-setup
# старая копия мешает мастеру: сообщения бота может читать только один процесс
if systemctl is-active -q lohvizor; then $SUDO systemctl stop lohvizor; fi
# до версии 1.5.0 программа называлась Lotvizor
if [ -f /etc/systemd/system/lotvizor.service ]; then
  $SUDO systemctl disable -q --now lotvizor
  $SUDO rm -f /etc/systemd/system/lotvizor.service
fi
[ "${1:-}" = "--no-setup" ] || .venv/bin/python -m lohvizor "$DIR/config.yaml" setup --server

$SUDO tee /etc/systemd/system/lohvizor.service >/dev/null <<UNIT
[Unit]
Description=Lot(h)vizor
Wants=network-online.target
After=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$DIR
ExecStart="$DIR/.venv/bin/python" -m lohvizor "$DIR/config.yaml" start --no-browser
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT
$SUDO systemctl daemon-reload
$SUDO systemctl enable -q lohvizor
$SUDO systemctl restart lohvizor

i=0
until .venv/bin/python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8765/api/state', timeout=5)" 2>/dev/null; do
  i=$((i + 1))
  [ $i -lt 30 ] || { say "Не запустилось. Причина: journalctl -u lohvizor -n 50" "Did not start. See: journalctl -u lohvizor -n 50"; exit 1; }
  sleep 1
done
echo
say "Готово: Lot(h)vizor работает круглосуточно и сам включится после перезагрузки сервера." \
  "Done: Lot(h)vizor runs around the clock and starts by itself after a reboot."
say "Дальше всё делается в Telegram: напиши боту /new iphone 13 128" \
  "Everything else happens in Telegram: send the bot /new iphone 13 128"
say "Журнал: journalctl -u lohvizor -f    Остановить: sudo systemctl disable --now lohvizor" \
  "Log: journalctl -u lohvizor -f    Stop: sudo systemctl disable --now lohvizor"
