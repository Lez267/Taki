# Isla de escritorio de Taki

La isla es una ventana nativa opcional para Windows y Linux, sin marco, con fondo transparente y solicitada siempre encima de otras ventanas. Usa PySide6, QtWebEngine y la misma interfaz local `/isla`. El panel completo sigue disponible en el navegador.

## Instalación

Usa Python de 64 bits compatible con PySide6. En el entorno virtual del proyecto:

```console
python -m pip install -r requirements-desktop.txt
```

Esto basta para la demostración. Para el asistente real instala también `requirements.txt` y configura el asistente siguiendo el README del proyecto. PySide6 incluye QtWebEngine y QtWebChannel; no necesitas instalar paquetes `PyQt`.

Windows:

```console
start_isla.bat --demo
start_isla.bat
```

Linux:

```console
./start_isla.sh --demo
./start_isla.sh
```

También puedes ejecutar `python -m taki.isla`. Los lanzadores prefieren `.venv` en la carpeta del proyecto y en su ausencia utilizan el Python disponible. `python -m taki.isla --help` funciona incluso sin instalar Qt ni las dependencias del asistente.

## Opciones y controles

```console
python -m taki.isla --screen 1
python -m taki.isla --timeout 180 -- --silencio
python -m taki.isla --url http://127.0.0.1:8765/isla
```

`--screen` selecciona el monitor por índice, comenzando en cero. La ventana se centra horizontalmente en su área disponible, con 12 píxeles lógicos de margen superior. La interfaz puede expandirla y contraerla con una transición de geometría de 240 ms; sus dimensiones se limitan al monitor y a 960 × 800 píxeles lógicos.

El icono de la bandeja ofrece Mostrar, Ocultar, Abrir panel completo y Salir. Escape oculta la isla; Ctrl+Q cierra la aplicación; Ctrl+Shift+O abre el panel completo. Tab y Mayús+Tab recorren los controles web. Si no existe bandeja del sistema, Escape o cerrar la ventana termina la aplicación para no dejarla oculta sin acceso. Ocultar conserva activo el asistente. En demostración no se abre un panel real.

`--url` se conecta explícitamente a un asistente que ya está activo y no inicia ni termina ese proceso. Solo acepta HTTP con puerto explícito en `127.0.0.1`, `localhost` o `::1`, y la ruta `/isla`. `localhost` se normaliza a `127.0.0.1`. Lee la clave de acceso en `acceso.txt`, dentro de la carpeta de datos, así que ambos procesos deben usar la misma.

## Demostración sin acciones

`--demo` sirve únicamente `isla.html`, `isla.css` e `isla.js` desde un servidor efímero de bucle local y abre `/isla?demo=1`. No importa el asistente, no lee `.env`, no carga modelos, no abre el micrófono y no expone rutas de herramientas. Rechaza solicitudes POST. La secuencia visual la ejecuta el JavaScript de la página; cualquier campo o botón de demostración permanece local.

## Proceso y seguridad del puente

En modo real el lanzador elige un puerto libre e inicia un proceso hijo con el mismo Python: `python -m taki.app --ui --sin-ventana --puerto PUERTO`. Le entrega una clave aleatoria en `TAKI_ISLA_TOKEN` y espera a que `/salud` demuestre conocerla, sin que ninguno de los dos la envíe. Después, la ventana la añade como `X-Taki-Isla-Token` a cada petición dirigida al motor; la página no puede leerla. Así no se conecta por accidente a un servicio encontrado en `datos/puerto.txt` o a otro proceso que ocupe el puerto durante el inicio. El archivo de puerto habitual continúa siendo responsabilidad del asistente.

Salir termina únicamente el proceso hijo que creó la isla; ante un bloqueo intenta terminarlo y finalmente fuerza su salida. Si el hijo finaliza solo, la isla muestra el error y se cierra. Los mensajes del asistente permanecen en la consola de lanzamiento. `--texto` y `--pulsar` no se admiten porque este proceso no recibe entrada de consola; utiliza el campo de texto de la isla. `--timeout` controla la espera de inicio, por defecto 90 segundos y máximo 600.

QtWebChannel expone solo `window.TakiNative.resize(ancho, alto)`, `.openPanel()` y `.hide()`. Tras crear el puente la página recibe el evento `taki-native-ready`. El puente no expone una terminal ni comandos arbitrarios. Las navegaciones fuera de la isla, las descargas, las ventanas emergentes y las solicitudes de recursos fuera del origen local se bloquean. El botón del panel pide al motor un enlace de un solo uso y lo abre en el navegador habitual.

## Compatibilidad y comprobación

En Windows y escritorios Linux con X11, Qt solicita el posicionamiento y la permanencia superior. En Wayland, GNOME u otros compositores, las políticas del escritorio pueden limitar el posicionamiento exacto o la permanencia encima; no es una garantía del lanzador. La bandeja puede requerir soporte del escritorio o una extensión en GNOME. QtWebEngine necesita una sesión gráfica y las bibliotecas del sistema correspondientes a tu distribución.

Verifica geometría, URLs, propiedad del servidor, proceso y aislamiento de la demo con:

```console
python -B -m unittest discover -s tests -p test_isla.py -v
```

Para una comprobación visual sin llamadas al asistente, abre `--demo`, expande y contrae la isla, prueba Tab/Escape y las opciones de bandeja y repite con `--screen` si tienes varios monitores. La transparencia, la bandeja, el orden de ventanas y la escala de pantalla requieren esa comprobación en el escritorio de destino.

Referencias: [QWebEnginePage y navegación/fondo](https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineCore/QWebEnginePage.html), [intercepción de recursos](https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineCore/QWebEngineUrlRequestInterceptor.html).


Las comprobaciones gráficas automatizadas usan exclusivamente datos ficticios y la demostración:

```bash
QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu python -B tests/frontend_isla_smoke.py
QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu python -B tests/frontend_isla_live_smoke.py
```

Esas variables sirven para una ejecución sin pantalla en Linux; el uso normal no las necesita. La comprobación gráfica no equivale a una prueba real del micrófono, Spotify o una sesión de Windows.

La pestaña **DJ** agrega detección de música y comentarios opcionales; consulta [su guía](DJ.md). La prueba gráfica `tests/frontend_dj_smoke.py` verifica activación, comentario simulado, restauración de volumen y apagado usando el servidor real y medios/voz ficticios.

**Diseño** permite elegir Esencial o Panorama con el mismo personaje Taki. **Clima** y el calendario de **Agenda** están descritos en [Panorama](PANORAMA.md). La demo incluye vistas con información ficticia claramente indicada; la tarjeta real solo solicita datos de clima cuando consultas una ciudad.

## Aplicación unificada

Los lanzadores `start_taki` y `start_isla` ahora abren la misma aplicación de bandeja y activan su única instancia por perfil. Escritorio e isla comparten motor, voz, permisos y datos. La interfaz de bajo nivel sigue disponible mediante `python -m taki.isla`; los comandos antiguos de ese módulo no equivalen a opciones del lanzador unificado.

En la bandeja puedes elegir escritorio, isla, ambas vistas o segundo plano; el micrófono puede esperar voz, solo atajo o permanecer apagado. Ocultar una ventana no cambia la escucha. Salir cierra el motor propio. Sin bandeja disponible se mantiene una ventana accesible.

**Posición de la isla…** permite elegir monitor, moverla con vista previa y guardar el desplazamiento. **Centrar arriba** restablece el centrado; al cambiar resolución se limita al área visible. En Wayland el compositor puede impedir posiciones exactas. El emblema es Taki (> | <), con acabados según la paleta, sin la carita anterior.

En el escritorio integrado, cámara y pantalla requieren confirmación; la pantalla añade un selector de ventana/monitor. La demo rechaza capturas. La exportación usa un diálogo de guardado. [Voces y ElevenLabs](VOZ.md). [Compilación e instalación Windows](WINDOWS.md).

## Primera apertura y personalización

El arranque unificado pregunta por el proveedor de IA si falta configurarlo y después muestra una bienvenida de tres pasos: nombre del usuario y nombre de activación, gustos musicales opcionales y saludo de inicio o arranque en silencio. Se guarda en `datos/personalizacion.json`, separado de memoria, secretos y permisos. El saludo admite `{nombre}` y `{asistente}` sin evaluar código. Los gustos se usan como preferencias en conversación/DJ y no reproducen música automáticamente.

**Personalizar Taki…** en la bandeja permite editarlo; los cambios se aplican al volver a iniciar el motor. Abrir una segunda ventana no vuelve a saludar ni repite la bienvenida. Los datos del perfil pueden enviarse al proveedor configurado al conversar o activar el DJ.
