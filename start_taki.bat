@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Instala primero las dependencias de Taki. Consulta README.md.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m taki.escritorio --view escritorio %*
