#!/usr/bin/env sh
# Inicia o portal Atendas CS em http://127.0.0.1:8080 (macOS e Linux).
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then PY=python3; elif command -v python >/dev/null 2>&1; then PY=python; else
  echo "Python não encontrado. Instale o Python 3.8 ou mais novo: https://www.python.org/downloads/"; exit 1; fi
( sleep 3; (command -v open >/dev/null && open http://127.0.0.1:8080) || (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:8080) ) >/dev/null 2>&1 &
exec "$PY" servidor/app.py "$@"
