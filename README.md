<div align="center">

<img src="packaging/windows/artwork/taki.png" alt="Taki emblem" width="112" height="112" />

# Taki

**Asistente personal de voz en español para Linux y Windows *(Beta pública)***  
*Un solo motor · Isla flotante · Notch compacto · Panorama · Escritorio 3D*

<p>
  <a href="https://github.com/Lez267/Taki/releases/latest">
    <img src="https://img.shields.io/github/v/release/Lez267/Taki?display_name=tag&style=for-the-badge&color=6d28d9&label=versi%C3%B3n" alt="Última versión" />
  </a>
  <a href="https://github.com/Lez267/Taki/releases">
    <img src="https://img.shields.io/github/downloads/Lez267/Taki/total?style=for-the-badge&color=0ea5e9&label=descargas" alt="Descargas totales" />
  </a>
  <a href="https://github.com/Lez267/Taki/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/Lez267/Taki/ci.yml?style=for-the-badge&label=CI" alt="Estado de pruebas CI" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/Licencia-Apache%202.0-10b981?style=for-the-badge" alt="Licencia Apache 2.0" />
  </a>
  <img src="https://img.shields.io/badge/Plataformas-Linux%20%7C%20Windows-1e293b?style=for-the-badge" alt="Linux y Windows" />
</p>

<br />

<p>
  <a href="https://github.com/Lez267/Taki/releases/latest">
    <img src="https://img.shields.io/badge/Descargar%20para%20Windows-(.exe%20x64)-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Descargar Taki para Windows" />
  </a>
  &nbsp;
  <a href="https://github.com/Lez267/Taki/releases/latest">
    <img src="https://img.shields.io/badge/Descargar%20para%20Linux-(.tar.gz%20x64)-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Descargar Taki para Linux" />
  </a>
  &nbsp;
  <a href="https://github.com/Lez267/Taki/releases">
    <img src="https://img.shields.io/badge/Ver%20Releases%20y%20SHA256-334155?style=for-the-badge&logo=github&logoColor=white" alt="Todos los Releases" />
  </a>
</p>

<p>
  <a href="#descarga-e-instalación">Instalación</a> ·
  <a href="#los-6-diseños-visuales">Diseños</a> ·
  <a href="#características-principales">Características</a> ·
  <a href="#privacidad-y-permisos">Privacidad</a> ·
  <a href="#documentación">Documentación</a>
</p>

</div>

---

## ¿Qué es Taki?

**Taki** es un asistente personal de escritorio enfocado en fluidez visual, voz natural en español y control total sobre tus datos. Comparte **un único motor** entre cuatro vistas sincronizadas en tiempo real:

- **Isla flotante:** compacta cuando no estorba, expandible para música, letras, clima, agenda, notas, DJ y ajustes.
- **Notch compacto:** barra superior minimalista con controles multimedia, letras sincronizadas centradas y herramientas rápidas.
- **Panorama:** modo reloj ambiental con fecha, música y letras integradas.
- **Escritorio 3D:** vista completa con escena interactiva, emblema animado, conversación y panel de configuración.

---

## Los 6 diseños visuales

Todos los diseños están implementados de forma original, soportan **modo oscuro y claro**, color de acento personalizable e intensidad ajustable, sincronizados al instante entre Isla, Notch y Escritorio:

| Diseño | Inspiración | Acabado |
| :--- | :--- | :--- |
| **Hoshi** *(星 · estrella)* | Tema principal de Taki | Oscuro limpio y sobrio, centrado en la legibilidad. |
| **Sora** *(空 · cielo)* | Cristal translúcido | Vidrio satinado ligero con brillos suaves. |
| **Iro** *(色 · color)* | Superficies tonales | Paleta adaptativa armonizada con el color elegido. |
| **Washi** *(和紙 · papel)* | Papel y tinta | Estética artesanal de trazo cálido y textura editorial. |
| **Suisei** *(彗星 · cometa)* | Órbita nocturna | Atmósfera cósmica profunda con halo y anillos luminosos. |
| **Kagami** *(鏡 · cristal)* | Óptica refractiva | Lente de cristal líquido con reflejo especular dinámico. |

---

## Características principales

### Voz e Inteligencia Artificial flexible
- **Configuración visual integrada (sin editar archivos a mano):** conecta tu API Key gratuita de **Google Gemini** ([Google AI Studio](https://aistudio.google.com/apikey)) directamente desde **Ajustes › Inteligencia artificial** (en Escritorio o Notch), o usa **Ollama** en local 100% offline.
- **Voces gratuitas listas desde el primer minuto:** usa **Edge TTS** sin necesidad de API key (`es-MX-JorgeNeural`, `es-ES-AlvaroNeural`, etc.), además de soporte opcional para **ElevenLabs** con tu propia cuenta.
- **Oído local rápido:** transcripción local con **faster-whisper**, detección de palabra de activación (*«Taki, ...»*), calibración de ruido y atenuación temporal de música (*audio ducking*).

### Música, letras cinéticas y DJ personal
- **Letras sincronizadas originales:** modo cinético (entrada suave con resaltado progresivo por palabra o línea y división rítmica inteligente en versos largos), modo resaltado estable o texto sencillo.
- **Reproductor real:** carátula, progreso en tiempo real, controles multimedia y espectro de audio reactivo.
- **DJ personal opcional:** comentarios breves sobre lo que escuchas, apagado por defecto y respetando *No molestar*.
- **Extensión opcional para YouTube (`extension/taki-yt`):** puente de Media Session para sincronizar controles *Anterior/Siguiente* y progreso de reproducción con Taki en el navegador, con interruptor opcional para pulsar el botón *Saltar* automáticamente (incluida también en Releases).

### Productividad y extensiones opcionales
- **Agenda, recordatorios, notas, temporizadores y clima** integrados en la propia interfaz.
- **Control del sistema:** volumen, apertura de apps y sitios, visión de pantalla bajo petición y consulta de estado del equipo.
- **Conexiones opcionales con guía paso a paso:** Discord (DM privado por texto y notas de voz), Telegram, Google Calendar y Home Assistant.

---

## Descarga e instalación

### Opción A · Ejecutables compilados (sin instalar Python)

Los paquetes de **Windows x64** y **Linux x64** se compilan y verifican automáticamente mediante GitHub Actions (`.github/workflows/release.yml`) en cada nueva versión publicada en [**Releases**](https://github.com/Lez267/Taki/releases/latest):

- **Windows 10/11 (x64):** descarga `TakiSetup-<version>.exe` y sigue el instalador (instalación por usuario, sin permisos de administrador).
- **Linux (x64):** descarga `Taki-Linux-x64-<version>.tar.gz`, descomprímelo y ejecuta `./Taki` (o `./install.sh` para añadir el acceso directo a tu menú de aplicaciones sin usar `sudo`).

> **Estado de plataformas (Beta):** el desarrollo diario y las pruebas reales de audio/interfaz se realizan en **Linux**.

| Área | Linux (x64) | Windows (x64) |
| :--- | :---: | :---: |
| Interfaz Isla, Notch, Panorama y Escritorio 3D | ✅ Probado en equipo real | 🧪 Carga de Qt y recursos en CI (`--smoke-test`); falta prueba visual real |
| 6 diseños visuales (*Hoshi–Kagami*) y letras cinéticas | ✅ Probado en equipo real | 🧪 Pendiente de prueba visual real |
| Audio, micrófono, wake-word y reproductor multimedia | ✅ Probado en PipeWire / PulseAudio | 🧪 Pendiente de prueba en hardware real |
| Paquete / instalador compilado en GitHub Actions | ✅ `.tar.gz` portable + `install.sh` | ✅ `TakiSetup.exe` (instalación silenciosa en CI) |

### Opción B · Ejecutar desde código fuente (2 minutos)

Requiere **Python 3.12+** (probado en Linux con Python 3.12–3.14).

```bash
git clone https://github.com/Lez267/Taki.git
cd Taki
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-desktop.txt
```

Arranca **Taki** (en el primer inicio te guiará paso a paso para elegir tu nombre, saludo, diseño y voz):

```bash
# Linux — abre la Isla; el Escritorio se muestra desde la bandeja
./start_isla.sh

# Modo demo (sin micrófono ni API key, ideal para probar los 6 diseños)
./start_isla.sh --demo

# Solo consola (voz continua, pulsar ENTER o modo texto)
./start.sh
./start.sh --pulsar
./start.sh --texto
```

En Windows desde código fuente usa `start_isla.bat`, `start_taki.bat` o `python -m taki.escritorio --demo --view ambos`.

---

## Privacidad y permisos

- **Tus claves son solo tuyas:** las claves API configuradas en la app se guardan exclusivamente en el llavero seguro de tu sistema operativo (`keyring`). Este repositorio no contiene claves, tokens, perfiles ni modelos entrenados.
- **Tres niveles de permisos:**
  - **Consulta:** solo lectura e información, sin acciones sobre el equipo.
  - **Supervisado *(predeterminado)*:** acciones cotidianas habilitadas; las herramientas sensibles piden aprobación local en pantalla.
  - **Amplio:** herramientas del usuario habilitadas sin confirmación individual (nunca eleva privilegios).
- Consulta [SECURITY.md](SECURITY.md) para más detalles.

---

## Desarrollo y pruebas

```bash
# Pruebas de Python
.venv/bin/python -B -m unittest discover -s tests -p "test_*.py"

# Pruebas de interfaz en JavaScript
node --test tests/test_isla_widgets.cjs tests/test_letras_kinetic.mjs tests/test_text_transition.mjs \
  tests/test_lyrics_race.cjs tests/test_lyrics_clock.cjs

# Smoke tests de las ventanas Qt (sin pantalla ni claves)
.venv/bin/python -B tests/run_smokes.py
```

Para crear un nuevo **Release** automático con ejecutables de Windows y Linux:

```bash
git tag v0.1.0
git push origin v0.1.0
```

También puedes lanzarlo manualmente desde **Actions › Release (Windows & Linux) › Run workflow**.

---

## Documentación

- [Arquitectura, capas y fronteras de seguridad](docs/ARQUITECTURA.md)
- [Guía de la Isla y vistas](docs/ISLA.md)
- [Guía del Notch](docs/NOTCH.md)
- [Panorama, clima y agenda](docs/PANORAMA.md)
- [Voces (Edge TTS y ElevenLabs)](docs/VOZ.md)
- [DJ personal](docs/DJ.md)
- [Empaquetado e instalador de Windows](docs/WINDOWS.md)
- [Cómo contribuir](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

---

## Licencia y avisos

**Taki** se distribuye bajo la **[Licencia Apache 2.0](LICENSE)** (`Copyright 2026 Lezama`).  
Los componentes y bibliotecas de terceros incluidos o utilizados conservan sus propias licencias; consulta [NOTICE](NOTICE) y [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) para el detalle completo.
