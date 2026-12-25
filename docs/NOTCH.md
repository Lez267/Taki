# Notch de Taki

En Diseño → Presentación selecciona **Notch**. Conserva Esencial y Panorama. Abre la barra superior para ver Música, Chat, Clima, Equipo, Avisos, Timer y Notas. El engranaje abre las opciones del notch; el diseño completo sigue disponible en la pestaña Diseño de la isla expandida.

## Música y letras

En Música, activa **Letras**. La búsqueda opcional envía título, artista, álbum y duración a [LRCLIB](https://lrclib.net/docs); no necesita tu cuenta de Spotify o YouTube. Se respeta el ajuste general de Internet. La letra puede no existir o corresponder a otra versión de la canción: la duración ayuda a distinguirlas.

Spotify y YouTube utilizan la sesión multimedia que publica el sistema (MPRIS/playerctl en Linux; GSMTC en Windows). La portada se muestra si la aplicación la ofrece y puede leerse con seguridad. Si el navegador solo ofrece la miniatura del video, Taki busca la carátula del disco por título y artista; si no la encuentra o Internet está desactivado, conserva la miniatura. No se graba audio para identificar la canción.

- Lyricsfile y Enhanced LRC con tiempos por palabra: marcado progresivo con degradado.
- LRC por línea: seguimiento de líneas sin inventar tiempos de palabras.
- Texto sin tiempos: lectura manual.
- Sin posición reciente del reproductor: se suspende el marcado.
- El ajuste positivo adelanta las letras, el negativo las retrasa, hasta 20 segundos.

El reloj interpola entre muestras, contempla pausas, velocidad y saltos. Descarta respuestas de una canción anterior. El cambio de reproducción se detecta normalmente en hasta aproximadamente 1.2 segundos más la lectura del sistema; la calidad final depende también de los tiempos del proveedor. No se promete sincronización exacta en canciones sin tiempos adecuados. Se respeta movimiento reducido y se detiene el render de letras al cerrar esta vista.

## Avisos, privacidad y utilidades

Las opciones permiten ocultar el logo, desactivar avisos de Taki u otras apps, desactivar vistas previas y activar modo privado. El aviso nuevo reemplaza temporalmente la información de la barra; al abrirlo puede leerse completo. La bandeja conserva un máximo de 50 avisos locales en el perfil; no se envían a la IA. Descartar un aviso solo afecta la bandeja Taki.

En Linux, otras aplicaciones requieren dbus-monitor y que el bus de la sesión permita observar Notify. La capacidad informa fallos de conexión. En Windows, el instalador clásico aún no incorpora identidad de paquete y permiso UserNotificationListener: la opción se muestra no disponible y no se simula su funcionamiento.

Los temporizadores de la voz y del notch son los mismos. Se pueden pausar, reanudar y cancelar; sobreviven al reinicio. Las alarmas no bloquean la interfaz. Las notas comparten el almacenamiento existente del asistente. En un portátil se muestra batería; en un escritorio, estado de CPU.

## Verificación reproducible

Usar un perfil temporal con `TAKI_DATA_DIR` y `PYTHON_DOTENV_DISABLED=1`:

```bash
python -B -m unittest discover -s tests
node tests/test_lyrics_clock.cjs
node tests/test_lyrics_race.cjs
QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu python -B tests/frontend_notch_lyrics_smoke.py
python3 -B tests/frontend_notch_tools_smoke.py
```

Las pruebas usan letras inventadas, sesiones simuladas y servidores de loopback; no usan micrófono ni APIs personales. Windows GSMTC y su instalador requieren además una prueba nativa en Windows.
