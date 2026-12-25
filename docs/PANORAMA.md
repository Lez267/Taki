# Panorama, clima y calendario

La vista anterior se conserva como **Esencial** y en Git en `dj-v0.2-2026-12-22` (5c570a0). La nueva vista **Panorama** coloca al mismo Taki junto a la hora y la fecha, sobre superficies de color propias. No cambia el personaje por animales, astronautas u otros personajes de las referencias.

## Elegir el diseño

Expande la isla → **Diseño** → selecciona **Panorama** → **Guardar diseño**. Puedes volver a Esencial en cualquier momento. Panorama ofrece cuatro superficies propias: Grafito, Bosque, Tinta y Arcilla. El personaje sigue siendo Taki en todos ellos.

Los cambios del formulario se previsualizan y se conservan al guardar. En el asistente real se escriben en `datos/apariencia.json`; la demo mantiene las decisiones solo en su ventana. El reloj usa la hora y zona configuradas en el equipo, con opción de 24 horas.

Al escuchar, pensar, responder, recordar o pedir permisos, la información contextual sustituye al reloj. La música puede alternar canción y reloj cada doce segundos, siempre que el reproductor publique metadatos. Esa opción consulta únicamente datos locales y es independiente del modo DJ y sus llamadas de IA. Si hay dos sesiones en reproducción no se elige una canción por adivinación.

## Carrusel sin desplegar

En Panorama contraída, usa la rueda sobre la isla para recorrer reloj, clima, agenda y música. También puedes usar los cuatro indicadores inferiores o PageUp/PageDown con la isla enfocada. Cada vista ocupa la superficie de la isla, sin tarjeta ni marco interior; su altura se ajusta al contenido. Pulsa Taki para abrir el panel completo de la tarjeta. Dentro del panel abierto la rueda conserva su desplazamiento normal.

Pedir el clima o consultar recordatorios selecciona su tarjeta sin abrir el panel; hablar y volver a reposo mantienen esa selección. Los permisos sensibles sí despliegan el panel para mostrar la acción que debes aprobar. Esencial conserva su comportamiento anterior. La música muestra metadatos publicados por el reproductor, sin reconocimiento acústico.

## Calendario local

**Agenda** muestra el mes, el día actual y marcas de recordatorios. Puedes navegar meses, seleccionar un día, usar flechas del teclado y volver a todos los pendientes con el botón de la fecha. Los datos provienen de los recordatorios locales; la vista no equivale todavía a una agenda de eventos sincronizada.

La conexión **Conectar Google**, con inicio de sesión y permisos OAuth, queda para una etapa posterior, por decisión del usuario. El funcionamiento local no depende de Google.

## Clima

**Clima** consulta la ciudad que escribas. Muestra temperatura en °C, sensación térmica, viento, humedad, máxima/mínima y próximas horas. Un segundo bloque muestra amanecer, atardecer, duración de luz, UV máximo y presión cuando el proveedor los incluye. Las horas corresponden a la zona de la ciudad consultada, no necesariamente a la del equipo. Los valores ausentes aparecen como `—`.

Usa Open-Meteo sin clave para uso personal conforme a sus condiciones. Las consultas son asíncronas, tienen límites de tamaño/tiempo y una caché de doce minutos. No consulta ubicación por IP desde esta tarjeta ni usa Gemini. Se inicia la búsqueda al enviar la ciudad; abrir la pestaña solo lee la caché. Se necesita Internet habilitado en los ajustes.

Una consulta exitosa de la herramienta de clima del asistente también solicita esta tarjeta. En Panorama contraída selecciona la tarjeta compacta; si el panel ya está abierto, muestra su pestaña. La función de voz anterior conserva su búsqueda de ubicación aproximada cuando no especificas ciudad; la nueva tarjeta no añade detección automática por su cuenta. La tarjeta puede tardar un momento adicional en obtener su pronóstico por horas.

El clima de la demo es ficticio y está marcado como tal. Sus formularios no consultan APIs ni ejecutan acciones. Las ilustraciones son SVG/CSS locales, con movimiento reducido y sin descargas de imágenes ni tipografías remotas.

## Comprobación

135 pruebas de la base, incluidas las conexiones visuales de clima y agenda, con datos temporales/proveedores simulados. Qt se utiliza para comprobar los diseños, calendario, clima y persistencia real por HTTP con proveedor ficticio. También se comprobó una consulta pública real de Open-Meteo para Ciudad de México; no una detección de ubicación privada.

```console
python -B -m unittest discover -s tests -v
python -B tests/frontend_panorama_smoke.py
python -B tests/frontend_widgets_live_smoke.py
python -B tests/frontend_carousel_smoke.py
```

En Linux sin pantalla, usa las variables `QT_QPA_PLATFORM=offscreen` y `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` únicamente para esas pruebas. Los renders no certifican posicionamiento exacto, transparencia o audio en Windows/Wayland. En GNOME Wayland el compositor puede colocar la isla al centro aunque se solicite arriba.

Fuentes técnicas: [Open-Meteo Forecast](https://open-meteo.com/en/docs), [geocodificación](https://open-meteo.com/en/docs/geocoding-api), [OAuth de escritorio de Google](https://developers.google.com/identity/protocols/oauth2/native-app).
