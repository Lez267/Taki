# Contribuir a Taki

¡Gracias por tu interés en mejorar **Taki**! Toda ayuda —reportes de errores, ideas, traducciones, mejoras de accesibilidad o código— es bienvenida.

## Entorno de desarrollo local

Requiere **Python 3.12+** y **Node.js 20+** (para comprobar los módulos de interfaz).

```bash
git clone https://github.com/Lez267/Taki.git
cd Taki
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-desktop.txt
```

Para abrir la demostración sin micrófono ni claves API:

```bash
./start_isla.sh --demo
# o en Windows:
start_isla.bat --demo
```

## Pruebas antes de abrir un Pull Request

Ejecuta todas las comprobaciones locales:

```bash
# 1. Suite completa de Python
.venv/bin/python -B -m unittest discover -s tests -p "test_*.py"

# 2. Sintaxis y pruebas de interfaz JavaScript
node --test tests/test_isla_widgets.cjs tests/test_letras_kinetic.mjs tests/test_text_transition.mjs \
  tests/test_lyrics_race.cjs tests/test_lyrics_clock.cjs

# 3. Smoke tests de las ventanas Qt (sin pantalla ni claves)
.venv/bin/python -B tests/run_smokes.py
```

## Reglas clave del repositorio

1. **Nunca subas secretos ni datos personales:** `.env`, claves API, tokens, `datos/` o modelos `.onnx`/`.bin` están excluidos a propósito.
2. **Código y recursos originales:** no copies ni adaptes código protegido ni assets visuales de terceros sin licencia compatible. Si propones una dependencia nueva, explica por qué hace falta y su licencia.
3. **Empaquetado limpio:** si agregas un archivo público en `assets/`, inclúyelo también en `PUBLIC_ASSETS` dentro de `tools/build_windows.py` (compartido con `tools/build_linux.py`).
4. **Accesibilidad:** respeta `prefers-reduced-motion`, foco de teclado y contraste legible en modo oscuro y claro.
5. **Licencia de contribuciones:** al enviar un Pull Request, aceptas que tu contribución se distribuya bajo la **Licencia Apache 2.0** del proyecto (consulta [LICENSE](LICENSE)).

## Flujo de Pull Request

1. Haz fork del repositorio y crea una rama descriptiva (`feat/...` o `fix/...`).
2. Realiza cambios enfocados y prueba que todas las suites pasen en verde.
3. Abre un Pull Request describiendo qué cambia y cómo lo verificaste.
