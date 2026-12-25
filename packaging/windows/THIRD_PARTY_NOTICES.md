# Componentes de terceros

El instalador conserva los textos de licencia disponibles en los metadatos de las distribuciones de Python del entorno de compilación, dentro de `THIRD_PARTY_NOTICES`. `inventory.json` identifica nombres, versiones y los textos encontrados. Los metadatos son un inventario, no sustituyen los términos originales.

Antes de distribuir un instalador: revisar licencias y avisos del inventario y de los recursos nativos que los hooks de PyInstaller incluyen (especialmente Qt/PySide6/QtWebEngine, Chromium, FFmpeg/PyAV, ONNX Runtime, CTranslate2 y PortAudio), verificar obligaciones de redistribución y fuentes, y añadir los avisos que falten. Una entrada sin `license_files` exige revisión. No presentar este inventario como una auditoría legal completa.

PySide6 se distribuye en directorio, con sus bibliotecas dinámicas y recursos separados. Qt ofrece opciones comerciales y de software libre; se debe elegir y cumplir la licencia aplicable. Las voces, APIs y servicios externos conservan sus propios términos.

Los recursos JavaScript locales `three.module.min.js` y `gsap.min.js` conservan sus cabeceras originales. Consultar sus términos vigentes y la licencia de los recursos originales del proyecto antes de publicar. Este repositorio no declara por este archivo una licencia nueva para el código ni los recursos del autor.
