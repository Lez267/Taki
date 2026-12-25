#!/usr/bin/env bash
# Registra el atajo global Ctrl + Alt + Espacio en GNOME (Wayland / X11) sin borrar tus atajos existentes.
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="$DIR/taki_hotkey.sh"
chmod +x "$CMD"

SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
SLOT="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/taki-hotkey/"
KEY_SCHEMA="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$SLOT"

ACTUAL="$(gsettings get "$SCHEMA" custom-keybindings)"
NUEVO="$(python3 - "$ACTUAL" "$SLOT" <<'PY'
import ast, sys
raw, slot = sys.argv[1], sys.argv[2]
raw = raw.replace("@as ", "").strip()
lst = ast.literal_eval(raw) if raw and raw != "[]" else []
if slot not in lst:
    lst.append(slot)
print(repr(lst))
PY
)"
gsettings set "$SCHEMA" custom-keybindings "$NUEVO"

gsettings set "$KEY_SCHEMA" name "Taki (Hablar / Callar)"
gsettings set "$KEY_SCHEMA" command "$CMD"
gsettings set "$KEY_SCHEMA" binding "<Primary><Alt>space"

echo "Listo: atajo global Ctrl + Alt + Espacio registrado en GNOME."
echo "Si Taki está hablando lo calla; si está esperando lo activa para escucharte al instante."
