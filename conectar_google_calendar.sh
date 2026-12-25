#!/usr/bin/env bash
# Conecta tu cuenta de Google Calendar una sola vez (abre el navegador para autorizar)
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
.venv/bin/python -c "from taki.config import cargar_config; from taki.calendario import GoogleCalendarClient; print(GoogleCalendarClient(cargar_config()).autenticar_interactivo())"
