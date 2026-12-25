# DJ personal opcional

En la isla abre **DJ**, elige las opciones y pulsa **Guardar opciones**. Viene apagado. **Probar comentario** permite comprobar una intervención sin esperar el intervalo. La demostración solo muestra datos ficticios y no habla ni consulta IA.

El DJ consulta el título y artista que publica una única sesión multimedia en reproducción. No graba el escritorio, no usa huellas acústicas y no identifica una canción si la aplicación no aporta esos datos. Dos sesiones sonando a la vez se consideran ambiguas. YouTube puede publicar el nombre del canal como artista; estos metadatos no certifican la autoría musical.

## Comportamiento

- Comentarios nuevos de Gemini o del proveedor Ollama configurado, sin herramientas del agente ni acceso al historial personal.
- Estilo natural, tranquilo o bromista; preguntas ligeras sin afirmar que conoce tu estado emocional.
- Espera 20 segundos de estabilidad. Intervalo mínimo configurable entre 5 y 120 minutos, 15 por defecto. Evita repetir las últimas 40 canciones durante la sesión. No habla en cada canción.
- Respeta No molestar, voz silenciada, consulta, conversación, captura/transcripción y permisos pendientes. El modo de consola `--pulsar` mantiene el DJ en pausa.
- Prepara el audio a volumen normal, revalida canción y cancelación y después baja solo el reproductor/aplicación. El 30% predeterminado significa el 30% del nivel anterior. Restaura el nivel al terminar incluso si falla la voz; un cambio manual del usuario se respeta.
- Si no puede atenuar esa aplicación, omite el comentario. Existe una opción explícita para permitir hablar sin atenuación.
- Cambiar la canción durante la generación, cancelar o desactivar descarta la respuesta. Una llamada de red que ya empezó puede terminar, pero su resultado no inicia voz si dejó de ser válido.

La opción **Buscar datos curiosos** consulta resultados web y exige una URL procedente de esa búsqueda para aceptar un dato. La fuente se puede abrir en la isla. La correspondencia entre el texto generado y la fuente todavía puede contener errores de IA; no equivale a una verificación editorial. Sin fuentes se solicita un comentario sin datos biográficos, fechas, significado de letras ni citas de canciones.

## Compatibilidad

Linux necesita `playerctl` y una aplicación que publique MPRIS. Para aplicaciones que no admiten volumen MPRIS se intenta `pactl` sobre la aplicación correspondiente (PipeWire con compatibilidad PulseAudio o PulseAudio). No modifica el volumen maestro. La atenuación por aplicación de un navegador puede afectar sus otras pestañas de audio. Algunas aplicaciones no ofrecen estas interfaces y se omiten.

Windows 10 1809 o posterior y Windows 11 utilizan sesiones GSMTC y volumen Core Audio por proceso. Instala en el entorno virtual de Windows:

```console
python -m pip install -r requirements-dj-windows.txt
```

Se incluyen adaptadores y pruebas simuladas para Windows; **no se han validado con un equipo Windows real**. No todas las aplicaciones publican artista/título ni admiten identificar su proceso de audio. El soporte completo requiere la comprobación real de cada reproductor.

Con micrófono continuo, música fuerte en altavoces puede ser detectada como una frase y hacer esperar al DJ. Auriculares o el modo solo atajo reducen esa interferencia. La cancelación durante reproducción depende de que el controlador de audio responda; una terminación forzada del proceso/sistema no garantiza restaurar volumen.

## Datos y privacidad

Las opciones se guardan en `datos/dj.json` (fuera de Git). Canción y último comentario permanecen en memoria; no se crea un historial de escucha. Al generar un comentario se envían título, artista, álbum y reproductor al proveedor de IA configurado. La búsqueda opcional envía título y artista al buscador. Apagado, el servicio no consulta reproductores ni genera comentarios. Consultar `/dj` solo devuelve el estado almacenado.

Referencias: [playerctl](https://github.com/altdesktop/playerctl), [sesiones multimedia de Windows](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager), [PyWinRT y apartamentos COM](https://pywinrt.readthedocs.io/en/latest/threads/), [audio por aplicación en Pycaw](https://andremiras.github.io/pycaw/examples/index.html).
