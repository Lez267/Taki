# Taki: plan de evolución

Plataforma principal: Windows. Linux se conserva desde el diseño. Android se incorpora como una fase futura; smart home al final. Este documento distingue la primera entrega de la visión completa.

## Punto de retorno

El estado personal anterior se conserva en la etiqueta Git `baseline-personal-2026-12-22` (commit `fc88fa9`). `.env`, `datos/` y `.venv/` permanecen fuera de Git. La configuración y los JSON existentes cuentan con un respaldo privado separado; los modelos y los audios no se duplican. Antes de futuras migraciones de datos se hará un nuevo respaldo.

## Primera entrega: base estable e isla

- Corregir restauración de memoria, cierres accidentales por voz, protección HTTP y ejecución/historial de herramientas Ollama.
- Añadir permisos de consulta, supervisado y amplio, independientes del modelo y compartidos por entradas locales/remotas.
- Ventana nativa opcional, transparente y siempre visible cuando el escritorio lo permite, con una isla que se expande al escuchar, responder o pedir permiso.
- Conversación escrita, activación de voz por atajo, agenda y decisiones desde la isla.
- Demo separada del asistente para revisar estados y animaciones sin micrófono ni llamadas de IA.
- Mantener el panel existente y los bots. No incorporar una migración destructiva ni sustituir el asistente actual por una maqueta.

Se valida con pruebas automáticas, render real de Qt y escenarios simulados de autorización. Una prueba en Linux no acredita Windows: se necesita una sesión de Windows para probar audio, atajos, escalado y empaquetado.

## Etapa 2: organización diaria

Tareas, recordatorios recurrentes, posponer, completar, resumen diario opcional y zona horaria explícita. Distinguir vencidos y entregados. Definir sincronización de Calendar y notificaciones cuando la PC no está disponible.

Cierre: sobrevivir reinicios y suspensión sin duplicar avisos ni perder datos; pruebas de fechas ambiguas y cambio de zona horaria.

## Etapa 3: control cotidiano

Spotify y reproductores, volumen, aplicaciones, sitios, clima y búsqueda con fuentes. Comandos sencillos con rutas deterministas. Rutinas editables y permisos por capacidad.

Cierre: pruebas reales en Windows y Linux, acciones confirmadas por su resultado, errores que indiquen cómo continuar. El soporte actual de estas funciones no equivale todavía a esa validación completa.

## Etapa 4: agente de escritorio

Buscar, leer, copiar, renombrar y mover dentro de carpetas autorizadas. Vista previa, conflictos de nombres, registro y recuperación. Después, operaciones de varios pasos en aplicaciones mediante integraciones y adaptadores de cada sistema.

Cierre: ninguna acción fuera de alcance, cancelación entre pasos y vista previa coherente con la acción ejecutada. La primera entrega no añade ejecución arbitraria de terminal ni control visual general de aplicaciones. Esas capacidades requieren un diseño y una validación propios; la isla no las habilita por sí sola.

## Etapa 5: canales y contenido

Discord y Telegram con texto/audio, archivos y análisis de imágenes/video por etapas. Tamaños y formatos acotados, propietario identificado y resultados privados. No afirmar soporte de video por el simple hecho de que un canal permita adjuntarlo.

## Etapa 6: Android y Google Workspace

- App compañera con agenda, chat, voz y notificaciones propias; misma identidad visual adaptada a móvil.
- Integraciones OAuth de Google Calendar, Drive, Docs y Sheets con permisos específicos y revocables.
- Conexión a una PC emparejada para acciones de escritorio, con identificación y autorización explícitas. La PC necesita estar disponible para ejecutarlas.
- Más adelante, servicio compartido opcional para sincronizar cuando la PC está apagada. No publicar la API local actual en internet.
- Android dispone de TTS y reconocimiento de voz; las voces y capacidades offline dependen del motor/dispositivo. La escucha continua y las superposiciones tienen restricciones propias: no asumir que una isla de escritorio se traslada sin cambios.

Referencias: [TTS Android](https://developer.android.com/reference/android/speech/tts/TextToSpeech), [reconocimiento de voz](https://developer.android.com/reference/android/speech/SpeechRecognizer), [servicios en segundo plano](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start), [Google Drive](https://developers.google.com/workspace/drive/api/guides/about-sdk).

## Etapa 7: smart home

Home Assistant con dispositivos elegidos por el usuario, control por habitaciones, escenas y permisos específicos. Mantener separadas las acciones administrativas y las del hogar.

## Criterios transversales

- El sistema de permisos comprueba las acciones; las instrucciones al modelo no sustituyen esa comprobación.
- Aprobar una acción concreta no otorga privilegios de administrador.
- Una cancelación impide nuevas acciones; no deshace efectos ya completados ni garantiza abortar una petición de red en curso.
- Cámara/pantalla compartidas con el proveedor de IA requieren autorización.
- No registrar argumentos privados de acciones en archivos sin una decisión explícita de diseño.
- Errores, desconexión, permisos rechazados y movimiento reducido son estados de producto.
- Cada etapa termina con evidencia verificable y un punto de retorno Git.

## Segunda entrega: DJ opcional

Se añade detección de metadatos multimedia, comentarios breves del proveedor configurado y atenuación/restauración por reproductor. La isla incorpora opciones y prueba manual. Apagado por defecto. La síntesis sucede antes de bajar el volumen; cancelación y cambio de pista invalidan el audio preparado. [Detalles y límites](DJ.md).

La entrega se comprueba con 111 pruebas unitarias/integración, interacción Qt real sobre medios simulados y consultas de solo lectura a MPRIS/Pulse en Linux. La presencia de una sesión publicada no prueba que esté reproduciendo ni que publique autoría correcta. No se realizó una prueba de audio real ni de un equipo Windows.

## Tercera entrega: Panorama y tarjetas

Se conserva Esencial y se añade Panorama con el mismo Taki junto al reloj/fecha, cuatro paletas, estados contextuales y metadatos opcionales de música. Agenda añade calendario mensual de recordatorios locales y Clima añade consulta por ciudad con Open-Meteo y próximos horarios. Preferencias persistentes y demostración aislada. [Guía](PANORAMA.md).

El usuario ha pospuesto explícitamente el inicio de sesión de Google: primero se completa la interfaz local; después se diseñará **Conectar Google** mediante OAuth y Calendar API, sin requerir una API key por usuario. Las referencias visuales sirven para composición y jerarquía, sin reemplazar al personaje Taki.

## Cuarta entrega: aplicación unificada y base del instalador Windows

Un supervisor Qt conserva un motor por perfil y coordina escritorio/isla, bandeja, visibilidad, activación de voz/atajo/micrófono apagado y posición manual por monitor. Ambas vistas comparten preferencias y servicio de voz. ElevenLabs es opcional, con clave en almacén seguro y consulta/prueba explícitas; Edge permanece como motor predeterminado. El emblema de la isla es Taki, con acabados por paleta.

Se prepara el instalador por usuario de Inno Setup con arte original, build PyInstaller onedir y workflow Windows. Verificación local: 174 pruebas y nueve escenarios Qt. **No se ha generado el .exe ni probado audio/instalación en Windows real**; esas verificaciones se describen en [Windows](WINDOWS.md).

La primera apertura también permite elegir nombre del usuario/asistente, preferencias musicales y saludo opcional. Perfil separado y editable desde bandeja.
