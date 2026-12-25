"""Entrada única para desarrollo y el ejecutable de Windows."""
import multiprocessing,os,sys
from pathlib import Path


def configurar_stdio_empaquetado(datos_dir: Path, argv: list[str]) -> None:
    """Inicializa stdin/stdout/stderr cuando el ejecutable GUI no tiene consola adjunta."""
    datos_dir.mkdir(parents=True, exist_ok=True)
    nombre_log = 'taki-engine.log' if '--engine' in argv else 'taki.log'
    if sys.stdout is None or sys.stderr is None:
        try:
            log = open(datos_dir / nombre_log, 'a', encoding='utf-8', buffering=1)
        except OSError:
            log = open(os.devnull, 'w', encoding='utf-8')
        if sys.stdout is None:
            sys.stdout = log
        if sys.stderr is None:
            sys.stderr = log
    for flujo in (sys.stdout, sys.stderr):
        # Salidas heredadas del proceso padre: nunca fallar por un acento ni retener el último error.
        if hasattr(flujo, 'reconfigure'):
            flujo.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    if sys.stdin is None:
        sys.stdin = open(os.devnull, 'r', encoding='utf-8')


def main():
    multiprocessing.freeze_support()
    if '--engine' in sys.argv:
        sys.argv.remove('--engine')
        from taki.app import main as run
        return run()
    from taki.escritorio import main as run
    return run()

if __name__=='__main__':
    if getattr(sys,'frozen',False):
        from taki.rutas import DATOS_DIR
        configurar_stdio_empaquetado(DATOS_DIR, sys.argv)
    raise SystemExit(main())
