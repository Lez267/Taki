# Historial de cambios (Changelog)

Todos los cambios relevantes de **Taki** se documentan en este archivo siguiendo el formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Versionado Semántico](https://semver.org/lang/es/).

## [Unreleased]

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
