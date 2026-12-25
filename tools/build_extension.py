"""Empaqueta la extensión Taki YT en un .zip listo para firmar gratis en addons.mozilla.org (AMO) o subir a Chrome."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import zipfile

BASE_DIR = Path(__file__).resolve().parent.parent
EXT_DIR = BASE_DIR / "extension" / "taki-yt"
DIST_DIR = BASE_DIR / "extension" / "dist"
REQUIRED_FILES = (
    "manifest.json",
    "content.js",
    "media-bridge.js",
    "popup.html",
    "popup.css",
    "popup.js",
    "icon.svg",
)


def build_extension_zip(out_dir: Path = DIST_DIR) -> Path:
    manifest_path = EXT_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"No se encontró {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = str(manifest.get("version", "1.0.0")).strip() or "1.0.0"

    gecko = manifest.get("browser_specific_settings", {}).get("gecko", {})
    if not gecko.get("id"):
        raise ValueError("Falta browser_specific_settings.gecko.id en manifest.json")
    for rel in REQUIRED_FILES:
        if not (EXT_DIR / rel).is_file():
            raise FileNotFoundError(f"Falta archivo de la extensión: {rel}")

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"taki-yt-{version}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in REQUIRED_FILES:
            zf.write(EXT_DIR / rel, arcname=rel)
    return zip_path


def main() -> int:
    zip_path = build_extension_zip()
    print(f"Paquete listo para AMO / Chrome: {zip_path}")
    print("\nPara firmarla GRATIS y hacerla permanente (1 clic) en Firefox:")
    print("  1. Abre: https://addons.mozilla.org/developers/addon/submit/distribution")
    print("  2. Elige «Por tu cuenta» (On your own / Self-distributed) y sube:")
    print(f"     {zip_path}")
    print("  3. Descarga el archivo .xpi firmado y guárdalo en:")
    print(f"     {DIST_DIR}/")
    print("  4. Al hacer clic en «Abrir para Firefox» en Taki, se instalará en 1 clic de forma permanente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
