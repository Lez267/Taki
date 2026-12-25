#!/usr/bin/env bash
# Invoca o calla a Taki al instante desde cualquier ventana (Linux GNOME Wayland / X11)
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT_FILE="$DIR/datos/puerto.txt"
PORT="8765"
if [ -f "$PORT_FILE" ]; then
  PORT="$(tr -d '[:space:]' < "$PORT_FILE")"
fi
curl -sS -m 2 -X POST "http://127.0.0.1:${PORT}/hotkey" >/dev/null 2>&1 || true
