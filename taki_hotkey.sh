#!/usr/bin/env bash
# Invoca o calla a Taki al instante desde cualquier ventana (Linux GNOME Wayland / X11)
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT_FILE="$DIR/datos/puerto.txt"
PORT="8765"
if [ -f "$PORT_FILE" ]; then
  PORT="$(tr -d '[:space:]' < "$PORT_FILE")"
fi
KEY_FILE="$DIR/datos/acceso.txt"
[ -r "$KEY_FILE" ] || exit 0
# La clave va por la entrada estándar: como argumento la vería cualquier programa.
printf 'X-Taki-Isla-Token: %s\n' "$(tr -d '[:space:]' < "$KEY_FILE")" |
  curl -sS -m 2 -X POST -H @- "http://127.0.0.1:${PORT}/hotkey" >/dev/null 2>&1 || true
