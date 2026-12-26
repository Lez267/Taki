# Taki para Windows

El instalador instala una sola aplicación por usuario: escritorio, isla y un motor compartido. La bandeja permite mostrar vistas, cambiar el modo de escucha y salir. Ocultar/minimizar mantiene la escucha elegida; **Salir** cierra el motor propio. No se necesita instalar Python en el equipo de destino.

## Estado de esta entrega

La receta, el instalador en español, el arte original y la automatización están preparados. Las pruebas portables del límite de empaquetado se ejecutan en Linux. **No se ha compilado ni ejecutado un instalador Windows en este entorno Linux.** Un `.exe` solo existe después de una ejecución correcta en Windows del flujo descrito aquí. El workflow carga un artefacto; no publica una versión.

Objetivo: Windows 10 x64 versión 1809 o posterior y Windows 11, CPython 3.12 x64 para compilar. Validar en una máquina limpia de Windows 11 y en la versión mínima antes de declarar soporte probado. La prueba automática comprueba el arranque y los recursos congelados sin micrófono, claves ni descarga de modelos; no reemplaza probar permisos de audio, hotkey, bandeja, restauración y TTS reales en Windows.

## Compilar en Windows x64

Usar un checkout limpio y un entorno virtual dedicado. Los requisitos de la aplicación conservan sus rangos existentes; `requirements-build.txt` fija la versión de PyInstaller pero **no es un lock completo** de dependencias. Revisar el inventario y guardar las versiones efectivas con cada release.

```powershell
py -3.12 -m venv .venv-build
.venv-build\Scripts\Activate.ps1
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -p test_windows_packaging.py -v
# Instalar Inno Setup 6 desde su distribución oficial antes de continuar.
python tools/build_windows.py --version 0.1.0
# Si ISCC no está en la ubicación estándar:
python tools/build_windows.py --version 0.1.0 --iscc 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
```

Salida: `build/windows/installer/TakiSetup-0.1.0.exe`. El directorio `build/windows/dist/Taki` también es una distribución portable completa; copiarlo entero, incluyendo `_internal`, nunca solo `Taki.exe`.

El builder exige Windows x64/Python 3.12, comprueba dependencias e Inno Setup, crea una fuente limpia, ejecuta PyInstaller **onedir**, audita el resultado, ejecuta `Taki.exe --smoke-test` y recién entonces compila Inno Setup. Si una fase falla, no anuncia éxito. QtWebEngine conserva su ejecutable auxiliar, DLL, locales y recursos mediante los hooks oficiales de PyInstaller. Se incluyen las bibliotecas CPU de audio e inferencia (PortAudio/sounddevice, CTranslate2, PyAV/FFmpeg, ONNX Runtime y tokenizers); no se incluyen modelos del usuario ni se exige CUDA.

[PyInstaller: spec y onedir](https://pyinstaller.org/en/stable/spec-files.html). [Inno Setup: instalación sin elevación](https://jrsoftware.org/inno-setup/documentation/topic_setup_privilegesrequired.htm).

## Instalación y actualización

- Binarios: `%LOCALAPPDATA%\Programs\Taki`.
- Datos, historial y preferencias: `%LOCALAPPDATA%\Taki`, separados de los binarios.
- La clave de ElevenLabs se conserva en el almacén de credenciales del sistema mediante keyring; no viaja en el instalador.
- El asistente permite elegir **Escritorio**, **Isla**, **Ambos** o **En segundo plano**. El acceso directo pasa `--initial-view`, que se aplica solo si todavía no existe la configuración del escritorio. Después se respeta la vista guardada por la aplicación. El instalador recuerda su selección para actualizaciones; no escribe las preferencias de la aplicación.
- Acceso en el escritorio e inicio con Windows son opciones desmarcadas por defecto en una instalación nueva. Inno conserva las selecciones anteriores al actualizar. El inicio automático abre la bandeja con `--background` y respeta la configuración de escucha guardada.
- El desinstalador elimina los binarios y accesos que instaló. Conserva datos y modelos personales. Salir de Taki antes de actualizar; el instalador puede solicitar cerrar la aplicación si hay archivos en uso.

El `AppId` es estable para que las actualizaciones reconozcan la instalación previa. El arte y nombre del producto corresponden exclusivamente a Taki. No se incorpora un gato, astronauta ni material visual de referencia ajeno.

## Primera ejecución y voces

No se empaquetan pesos de Whisper. El único modelo incluido es el detector de voz Silero VAD (MIT, 1,2 MB), que faster-whisper necesita para transcribir; la compilación falla si falta. Al activar reconocimiento de voz por primera vez, faster-whisper necesita conexión para descargar el modelo seleccionado desde su proveedor; después usa caché local. Su tamaño depende del modelo. La caché predeterminada pertenece al perfil del usuario y no al directorio de instalación. La prueba `--smoke-test` no descarga modelos.

Edge TTS necesita conexión. ElevenLabs es opcional: requiere clave propia, acceso a sus voces y créditos; una prueba explícita puede consumirlos. Ollama, si se elige como proveedor, debe instalarse/configurarse aparte con un modelo local. No se incluyen cuentas, créditos, secretos ni credenciales de Google; el inicio de sesión Google sigue pospuesto.

## Seguridad del paquete y licencias

`tools/build_windows.py` selecciona archivos `.py` de `taki`, el entry point y una **lista explícita** de recursos públicos de `assets`; nunca copia el checkout entero. Los enlaces simbólicos no se admiten. Un asset nuevo no entra sin revisión de la lista. `.env`, `datos`, credenciales, archivos privados y pesos no forman parte de la fuente de compilación. La auditoría posterior también rechaza rutas privadas, nombres conocidos de credenciales y extensiones de pesos que pudieran introducir hooks. Construir en un entorno limpio sin claves personales; la auditoría de nombres es una defensa adicional, no un detector de secretos de cualquier formato.

`build/windows/source-manifest.json` permite revisar qué archivos del proyecto se incluyeron. `THIRD_PARTY_NOTICES/inventory.json` registra todas las distribuciones y conserva los textos de licencia encontrados en sus metadatos. Revisar también los avisos de bibliotecas nativas y de JS y completar obligaciones de redistribución antes de publicar. No hay un dictamen legal automático. Consultar [packaging/windows/THIRD_PARTY_NOTICES.md](../packaging/windows/THIRD_PARTY_NOTICES.md).

Esta receta no firma binarios. Para una distribución pública hace falta definir la identidad y la firma de código con el certificado del propietario; no se solicita ni almacena una clave de firma en este repositorio. Verificar hash y firma de un release final por el canal de distribución que se establezca.

## CI y comprobaciones manuales pendientes

`.github/workflows/windows.yml` corre manualmente con una versión numérica o mediante un tag `windows-v0.1.0`. En un runner Windows instala dependencias, comprueba el manifiesto, construye/audita, prueba el ejecutable congelado, realiza una instalación silenciosa por usuario, prueba el ejecutable instalado y desinstala. Carga instalador, manifiesto y avisos como artefactos privados del workflow según la visibilidad del repositorio. No hace un release ni solicita claves de API.

Antes de entregar a usuarios, comprobar en Windows real:

1. Instalación sin privilegios de administrador; páginas en español y cuatro vistas iniciales.
2. Primera apertura sin claves ni modelos; ausencia de descarga durante smoke test.
3. Escritorio e isla comparten estado/voz; una segunda apertura activa la instancia existente.
4. Ocultar, minimizar, bandeja, micrófono apagado, hotkey, autoarranque opcional y Salir.
5. Microsoft Edge (predeterminado); ElevenLabs solo con autorización del propietario de la cuenta.
6. Actualización conserva preferencias, historial y secretos; desinstalar conserva datos del usuario.
7. QtWebEngine sin Python instalado, resolución/DPI de 100–200 %, avisos/licencias completos.

## Arte editable

`packaging/windows/artwork/artwork-preview.png` es una **vista de recursos**, no una captura de Windows ejecutado. Incluye un panel 984×1884 con la proporción 164:314 de Inno Setup, cabecera, PNG, BMP y un ICO con tamaños de 16 a 256 px. Los SVG permiten editar la geometría. El símbolo `> | <` deriva del emblema existente `ap-emblem` en `assets/taki3d.html`; los anillos y composición grafito/salvia son originales.

Regenerar con Pillow (incluido en los requisitos), dando una fuente sans si el equipo no dispone de una compatible:

```powershell
python packaging/windows/generate_artwork.py --font 'C:\Windows\Fonts\segoeui.ttf'
```

Los PNG/BMP/ICO entregados ya están renderizados con Montserrat. No se redistribuye una fuente. El uso de otra fuente al regenerar puede modificar las métricas; revisar la imagen antes de compilar. [Inno Setup: tamaño y proporción del arte](https://jrsoftware.org/inno-setup/documentation/topic_setup_wizardimagefile.htm).
