#!/bin/sh
# Первый запуск ставит и настраивает, следующие запускают в фоне.
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/lohvizor ]; then
  # python3 бывает старым (Ubuntu 22.04: 3.10), а рядом стоит python3.11 или новее
  PY=""
  for name in python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "$name" >/dev/null 2>&1; then PY="$name"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "Нужен Python 3.11 или новее: https://www.python.org/downloads/"
    echo "Python 3.11 or newer is required: https://www.python.org/downloads/"
    exit 1
  fi
  "$PY" install.py
fi
exec .venv/bin/python -m lohvizor launch "$@"
