"""Script para probar las mejores voces neuronales en español (Edge TTS) y guardar tu favorita."""
from __future__ import annotations

import re
from pathlib import Path

from rich.console import Console
from rich.table import Table

from taki.config import BASE_DIR
from taki.voz import VOCES_RECOMENDADAS, Voz

console = Console()

FRASE_PRUEBA = (
    "Hola, soy Taki. Todos los sistemas de tu computadora están listos. "
    "¿En qué te ayudo hoy?"
)


def guardar_voz_en_env(voice_id: str) -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        ejemplo = BASE_DIR / ".env.example"
        if ejemplo.exists():
            env_path.write_text(ejemplo.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            env_path.write_text(f"TTS_VOICE={voice_id}\n", encoding="utf-8")
            return

    contenido = env_path.read_text(encoding="utf-8")
    if re.search(r"^TTS_VOICE=.*$", contenido, flags=re.M):
        contenido = re.sub(r"^TTS_VOICE=.*$", f"TTS_VOICE={voice_id}", contenido, flags=re.M)
    else:
        contenido = contenido.rstrip() + f"\nTTS_VOICE={voice_id}\n"
    env_path.write_text(contenido, encoding="utf-8")


def main() -> None:
    tabla = Table(title="Voces recomendadas para Taki (Edge TTS — Gratis)")
    tabla.add_column("#", style="cyan", justify="right")
    tabla.add_column("ID de voz", style="yellow")
    tabla.add_column("Descripción", style="white")
    for k, (vid, desc) in VOCES_RECOMENDADAS.items():
        tabla.add_row(k, vid, desc)
    console.print(tabla)
    console.print("\nEscribe el número para escucharla, [bold]g <número>[/bold] para guardarla en .env, o [bold]q[/bold] para salir.\n")

    while True:
        try:
            opcion = input("Opción > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break
        if opcion in ("q", "salir", "exit"):
            break
        if opcion.startswith("g "):
            num = opcion[2:].strip()
            if num in VOCES_RECOMENDADAS:
                vid, desc = VOCES_RECOMENDADAS[num]
                guardar_voz_en_env(vid)
                console.print(f"[bold green]Guardada en .env:[/bold green] {vid} ({desc})\n")
            else:
                console.print("[red]Número no válido.[/red]")
            continue
        if opcion in VOCES_RECOMENDADAS:
            vid, desc = VOCES_RECOMENDADAS[opcion]
            console.print(f"[cyan]Reproduciendo:[/cyan] {desc}...")
            Voz(voice=vid, rate="+5%", pitch="-3Hz").hablar(FRASE_PRUEBA)
        else:
            console.print("[dim]Elige un número del 1 al 6, 'g 1' para guardar, o 'q' para salir.[/dim]")


if __name__ == "__main__":
    main()
