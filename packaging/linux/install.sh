#!/usr/bin/env bash
set -euo pipefail

# Instalador local para el paquete portable de Taki en Linux x64 (sin permisos root).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/taki/app"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${HOME}/.local/share/applications"
ICONS_DIR="${HOME}/.local/share/icons/hicolor/256x256/apps"

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -rf "${INSTALL_DIR}"
  rm -f "${BIN_DIR}/taki" "${APPS_DIR}/taki.desktop" "${ICONS_DIR}/taki.png"
  echo "Taki se ha desinstalado de tu carpeta de usuario."
  exit 0
fi

if [[ ! -x "${SCRIPT_DIR}/Taki" ]]; then
  echo "Error: ejecuta este script desde la carpeta descomprimida de Taki (donde está el binario ./Taki)." >&2
  exit 1
fi

mkdir -p "$(dirname "${INSTALL_DIR}")" "${BIN_DIR}" "${APPS_DIR}" "${ICONS_DIR}"
if [[ -d "${INSTALL_DIR}" && "${SCRIPT_DIR}" -ef "${INSTALL_DIR}" ]]; then
  # Se ejecutó la copia ya instalada: no hay nada que copiar, solo se reparan los accesos.
  echo "Taki ya está instalado aquí; se actualizarán solo los accesos directos."
else
  # Copiar primero a un lugar temporal: si falla, la instalación anterior queda intacta.
  STAGING_DIR="$(mktemp -d "${INSTALL_DIR}.nuevo.XXXXXX")"
  trap 'rm -rf "${STAGING_DIR}"' EXIT
  cp -a "${SCRIPT_DIR}" "${STAGING_DIR}/app"
  rm -rf "${INSTALL_DIR}"
  mv "${STAGING_DIR}/app" "${INSTALL_DIR}"
fi
chmod +x "${INSTALL_DIR}/Taki"

if [[ -f "${INSTALL_DIR}/_internal/taki.png" ]]; then
  cp "${INSTALL_DIR}/_internal/taki.png" "${ICONS_DIR}/taki.png"
elif [[ -f "${INSTALL_DIR}/taki.png" ]]; then
  cp "${INSTALL_DIR}/taki.png" "${ICONS_DIR}/taki.png"
fi

cat > "${BIN_DIR}/taki" <<EOF
#!/usr/bin/env bash
exec "${INSTALL_DIR}/Taki" "\$@"
EOF
chmod +x "${BIN_DIR}/taki"

cat > "${APPS_DIR}/taki.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Taki
Comment=Asistente personal de voz con Isla flotante, Notch y Escritorio 3D
Exec=${INSTALL_DIR}/Taki
Icon=taki
Terminal=false
Categories=Utility;AudioVideo;
StartupWMClass=Taki
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${APPS_DIR}" >/dev/null 2>&1 || true
fi

echo "Taki instalado correctamente en: ${INSTALL_DIR}"
echo "Puedes abrirlo desde tu menú de aplicaciones o ejecutando: taki"
echo "Para desinstalar: ${INSTALL_DIR}/install.sh --uninstall"
