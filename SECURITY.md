# Política de seguridad (Security Policy)

## Modelo de privacidad y seguridad de Taki

Taki está diseñado para mantener el control en tu propio equipo:

- **Claves API en el llavero del sistema:** las claves de Gemini, ElevenLabs u otros servicios configurados desde la interfaz se almacenan localmente mediante `keyring` (SecretService/KWallet en Linux, Credential Manager en Windows), nunca dentro del código fuente ni en el repositorio.
- **Sin telemetría oculta:** Taki solo se comunica con los servicios que tú actives (por ejemplo Gemini API, Edge TTS, clima u opcionalmente bots privados de Discord/Telegram).
- **Control de permisos por niveles:** el modo predeterminado (**Supervisado**) exige aprobación local explícita en pantalla antes de ejecutar herramientas sensibles. Los bots remotos no pueden aprobar sus propias solicitudes.
- **Contenido ajeno sin autoridad:** después de leer una página, un documento o una imagen, Taki pide permiso para visitar direcciones que no escribiste tú ni salieron de una búsqueda. El modo **Amplio** omite esta pregunta.
- **Límites de empaquetado:** los scripts `tools/build_windows.py` y `tools/build_linux.py` auditan cada paquete compilado y detienen la compilación si detectan `.env`, `datos/`, tokens o modelos locales.

## Cómo reportar una vulnerabilidad

Si encuentras un problema de seguridad (por ejemplo, fuga de credenciales, ejecución de comandos no autorizada o bypass de permisos):

1. **No abras un Issue público.**
2. Reporta el hallazgo de forma privada en [GitHub Security Advisories](https://github.com/Lez267/Taki/security/advisories/new).
3. Incluye pasos claros para reproducirlo, sistema operativo afectado y, si es posible, impacto estimado.

Te responderemos lo antes posible para coordinar una corrección y dar el crédito correspondiente si así lo deseas.
