# Historial de cambios (Changelog)

Todos los cambios relevantes de **Taki** se documentan en este archivo siguiendo el formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Versionado Semántico](https://semver.org/lang/es/).

## [Unreleased]

### Seguridad
- Un texto malicioso en una página, documento o imagen ya no puede hacer que Taki envíe tus datos a otra dirección sin preguntarte: después de leer contenido ajeno, pide permiso para visitar direcciones que no escribiste tú ni salieron de una búsqueda, y para recordar algo que no dijiste.
- «Abrir aplicación» ya no puede ejecutar un binario cualquiera del sistema (por ejemplo, `poweroff`) sin pasar por la aprobación de permisos.
- La API local exige identificarse: otro programa del equipo ya no puede leer tus datos, dar órdenes a Taki ni aprobar permisos con solo conectarse al puerto. En un navegador se entra con un enlace de un solo uso.

### Corregido
- Taki sigue funcionando si no hay micrófono o no se puede descargar el modelo de voz, y vuelve a intentarlo.
- En Windows, la música de YouTube muestra la carátula del disco en lugar de la miniatura del video, igual que en Linux.
- Un archivo de notas, recordatorios o memoria dañado se aparta en lugar de sobrescribirse.
- Un fallo al avisar ya no detiene los demás recordatorios, y *No molestar* los aplaza en vez de borrarlos.
- El bot de Telegram solo obedece al dueño en su chat privado. Si el Chat ID es de un grupo o canal, Taki únicamente envía avisos.
- Las consultas a Gemini tienen un tiempo máximo de espera.
- Pellizcar el touchpad o usar Ctrl + rueda ya no amplía la isla ni el notch como si fueran una página web.
- `install.sh` ya no borra la aplicación si se ejecuta desde la carpeta instalada.
- El panel de PC reconoce los componentes en Windows y Linux: nombre de la CPU y de las tarjetas gráficas, tipo y velocidad de la RAM, modelo del disco y del equipo.
- Una tarjeta NVIDIA de portátil que tarda en despertar ya no deja de consultarse hasta reiniciar Taki.
- Los errores del motor en las versiones empaquetadas quedan en `taki-engine.log`.
- El reconocimiento de voz funciona en las versiones instaladas: los paquetes de Windows y Linux incluyen el detector de voz Silero VAD.
- `LICENSE` contiene el texto oficial de Apache 2.0.

### Pruebas
- Los smoke tests de las ventanas Qt se ejecutan en CI y la prueba de la hora ya no depende del reloj.

## [0.1.0] - 2026-12-25

### Añadido
- Identidad completa de **Taki** con emblema original animado (estrella y órbita) en Escritorio 3D, Isla, Panorama y Notch.
- **6 diseños visuales sincronizados** en modo oscuro y claro: **Hoshi**, **Sora**, **Iro**, **Washi**, **Suisei** y **Kagami** (con lente óptica refractiva).
- **Letras sincronizadas cinéticas** con resaltado progresivo por palabra/línea, división rítmica en bloques para versos largos y soporte para voces simultáneas (dúos), respetando `prefers-reduced-motion`.
- **Transiciones nativas de texto** en navegación entre secciones de Isla, Panorama, Notch y Escritorio 3D, con indicador deslizante coordinado.
- **Configuración visual de IA (Gemini / Ollama)** dentro de Escritorio y Notch, guardando la clave API únicamente en el llavero seguro del sistema operativo (`keyring`) y con guías paso a paso y enlaces directos.
- **Asistente de primer inicio** renovado sin sintaxis técnica entre corchetes, con saludo personalizable y vista previa en vivo.
- **Empaquetado y CI/CD multiplataforma**:
  - Workflow de pruebas automáticas (`.github/workflows/ci.yml`).
  - Workflow de publicación automática en GitHub Releases para **Windows x64** (`TakiSetup-<version>.exe`) y **Linux x64** (`Taki-Linux-x64-<version>.tar.gz`) más `SHA256SUMS.txt` y extensión opcional de YouTube.
- Documentación de proyecto: `LICENSE` (Apache 2.0), `NOTICE`, `THIRD_PARTY_NOTICES.md`, `CONTRIBUTING.md`, `SECURITY.md` y plantillas de Issues/PR.
