"""Ejecuta los smoke tests de la interfaz Qt sin pantalla, cada uno con datos aislados.

python -B tests/run_smokes.py            # todos
python -B tests/run_smokes.py isla dj    # solo los que contienen esos nombres
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
ENTORNO = {
    "PYTHON_DOTENV_DISABLED": "1",  # Nunca leer las claves del usuario.
    "PYTHONPATH": str(ROOT),
    "QT_QPA_PLATFORM": "offscreen",
    # Render por software y sin sandbox: los contenedores de CI no ofrecen GPU ni espacios de usuario.
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "QTWEBENGINE_DISABLE_SANDBOX": "1",
    "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu --no-sandbox",
}


def ejecutar(prueba: Path, salida: Path, limite: float) -> tuple[str, bool, float]:
    nombre = prueba.stem
    carpeta = salida / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    orden = [sys.executable, "-B", str(prueba)]
    if "--output-dir" in prueba.read_text(encoding="utf-8"):
        orden += ["--output-dir", str(carpeta)]
    inicio = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="taki_smoke_") as datos, open(salida / f"{nombre}.log", "wb") as registro:
        try:
            codigo = subprocess.run(orden, cwd=ROOT, env={**os.environ, **ENTORNO, "TAKI_DATA_DIR": datos},
                                    stdout=registro, stderr=subprocess.STDOUT, timeout=limite).returncode
        except subprocess.TimeoutExpired:
            registro.write(f"\nSin terminar tras {limite:.0f} s\n".encode())
            codigo = -1
    return nombre, codigo == 0, time.monotonic() - inicio


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("filtros", nargs="*")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "work/smokes")
    args = parser.parse_args()
    pruebas = [p for p in sorted((ROOT / "tests").glob("frontend_*_smoke.py"))
               if not args.filtros or any(f in p.stem for f in args.filtros)]
    if not pruebas:
        parser.error("Ningún smoke test coincide.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as grupo:
        resultados = list(grupo.map(lambda p: ejecutar(p, args.output_dir, args.timeout), pruebas))
    for nombre, correcto, segundos in resultados:
        print(f"{'OK   ' if correcto else 'FALLO'} {nombre} ({segundos:.1f} s)")
        if not correcto:
            print((args.output_dir / f"{nombre}.log").read_text(encoding="utf-8", errors="replace")[-3000:])
    return 0 if all(correcto for _, correcto, _ in resultados) else 1


if __name__ == "__main__":
    raise SystemExit(main())
