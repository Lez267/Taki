# Avisos y licencias de terceros (Third-Party Notices)

El código original y los recursos gráficos propios de **Taki** se distribuyen bajo la **Licencia Apache 2.0** (consulta [LICENSE](LICENSE) y [NOTICE](NOTICE)).

Los componentes y dependencias de terceros listados a continuación **conservan sus propias licencias y avisos de copyright**, que no son modificados por la licencia de Taki.

---

## 1. Archivos de terceros incluidos en el repositorio (`assets/`)

| Archivo | Proyecto | Licencia | Notas |
| :--- | :--- | :--- | :--- |
| `assets/three.module.min.js` | [Three.js](https://threejs.org/) | **MIT** | Conserva la cabecera original `Copyright 2010-2024 Three.js Authors`. |
| `assets/inter-latin-variable.woff2` | [Inter Font](https://rsms.me/inter/) | **SIL Open Font License 1.1 (OFL-1.1)** | Tipografía libre para uso personal y comercial. |
| `assets/gsap.min.js` | [GSAP 3.12.7](https://gsap.com/) | **GreenSock / Webflow Standard "No Charge" License** | **No es Apache 2.0 ni MIT.** Conserva su cabecera original. Sujeta a los términos vigentes de [gsap.com/standard-license](https://gsap.com/standard-license/). Si redistribuyes o adaptas Taki en un producto comercial de pago con múltiples clientes, revisa si necesitas una licencia comercial de GSAP o sustituir su uso. |

---

## 2. Dependencias de Python y tiempo de ejecución

Al instalar Taki desde código fuente o compilar un paquete distribuible, se instalan paquetes de terceros cuyos avisos completos se recopilan automáticamente en `THIRD_PARTY_NOTICES/` durante el empaquetado (`tools/build_windows.py` y `tools/build_linux.py`):

| Componente | Uso en Taki | Licencia habitual |
| :--- | :--- | :--- |
| **PySide6 / Qt 6 (QtWebEngine, QtWebChannel)** | Ventanas nativas de Escritorio, Isla y Notch | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** (distribuido en modo `onedir` con bibliotecas dinámicas separadas) |
| **faster-whisper** & **CTranslate2** | Reconocimiento de voz local (STT) | **MIT** |
| **[Silero VAD](https://github.com/snakers4/silero-vad)** (© 2020-present Silero Team) | Detector de voz incluido con faster-whisper; se distribuye en los instaladores | **MIT** ([texto](packaging/licenses/silero-vad.txt)) |
| **edge-tts** | Síntesis de voz gratuita (TTS) | **LGPL-3.0-only AND MIT** |
| **ONNX Runtime** | Motor de inferencia CPU | **MIT** |
| **google-genai** | Cliente oficial para Google Gemini API | **Apache-2.0** |
| **sounddevice** (PortAudio) | Captura y reproducción de audio | **MIT** |
| **numpy** | Procesamiento de audio y espectro | **BSD-3-Clause** |
| **Pillow** | Procesamiento de imágenes y capturas | **MIT-CMU** |
| **mss** | Captura de pantalla local | **MIT** |
| **PyYAML** | Lectura segura de archivos abiertos de letras | **MIT** |
| **keyring** | Almacenamiento seguro de claves API en el llavero del sistema | **MIT** |
| **discord.py** | Integración opcional de bot privado en Discord | **MIT** |
| **ddgs** | Búsqueda web opcional | **MIT** |
| **rich** | Interfaz de consola enriquecida | **MIT** |
| **psutil** | Estado del sistema (batería, procesos) | **BSD-3-Clause** |
| **pypdf** | Lectura local de documentos PDF | **BSD-3-Clause** |
| **python-dotenv** | Carga de configuración local `.env` | **BSD-3-Clause** |
| **google-api-python-client / google-auth** | Integración opcional con Google Calendar | **Apache-2.0** |

---

## 3. Servicios externos y privacidad

- **Google Gemini**, **Ollama**, **ElevenLabs**, **Discord**, **Telegram**, **Spotify**, **YouTube** y **Home Assistant** son servicios externos opcionales o independientes propiedad de sus respectivos titulares y se rigen por sus propios términos de servicio.
- Este repositorio **no incluye** claves API, tokens, credenciales, modelos de voz (`.onnx`, `.bin`), archivos de datos personales ni letras protegidas por derechos de autor. Los instaladores sí incluyen el detector de voz Silero VAD, que se toma de faster-whisper al compilar.
- Las interfaces, los seis diseños visuales (*Hoshi*, *Sora*, *Iro*, *Washi*, *Suisei*, *Kagami*), las animaciones cinéticas de letras y las transiciones de navegación están implementadas de forma original dentro de este proyecto.
