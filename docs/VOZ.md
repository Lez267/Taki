# Voz compartida de Taki

La isla y el escritorio usan una sola instancia de `Voz`. Las respuestas y los comentarios del DJ pasan por `Voz.preparar`, por lo que comparten proveedor, reproducción, atenuación y cancelación. Cambiar opciones invalida el audio de la configuración anterior. Cada síntesis captura una instantánea privada; una petición en curso nunca mezcla voz o clave de dos configuraciones.

## Elegir un proveedor

En **Diseño** de la isla o **Ajustes** del escritorio, abre **Voz de Taki**.

- **Microsoft Edge:** conserva las voces neuronales, velocidad y tono existentes; requiere conexión.
- **ElevenLabs:** escribe tu clave API, pulsa **Guardar clave**, después **Consultar voces**, elige una y pulsa **Guardar voz**. También puedes escribir un identificador de voz manualmente. **Probar voz guardada** reproduce un texto breve; no se ejecuta al abrir ajustes ni al guardar.

ElevenLabs recibe el texto que sintetiza y consume créditos de tu cuenta. Consultar la lista realiza una petición explícita a ElevenLabs; abrir ajustes solo consulta preferencias locales. Ante errores de clave, permisos, conexión o créditos, no se cambia de proveedor automáticamente.

La clave se guarda mediante `keyring` en el almacén del sistema (Windows Credential Manager en Windows). No se acepta un backend de texto plano. Si el almacén no está disponible, se indica el error y se puede seguir usando Edge. La clave nunca se devuelve a la interfaz, se incluye en las preferencias JSON ni se rellena en el campo de contraseña. **Borrar clave guardada** la elimina del almacén; no cambia el proveedor seleccionado.

`?demo=1` muestra una demostración marcada sin consultas de configuración, llamadas al proveedor, guardado ni reproducción real.

## Integración local

```python
from taki.voz_config import ServicioVoz
servicio_voz = ServicioVoz(voz, cfg.ajustes_path.with_name("voz.json"))
```

El argumento `ruta` es una ruta del directorio de datos del usuario. Los parámetros opcionales `almacen=` y `cliente=` permiten dobles de prueba sin credenciales ni red.

| Ruta | Método público | Entrada | Salida |
| --- | --- | --- | --- |
| `GET /voz/configuracion` | `configuracion()` | — | Opciones públicas |
| `POST /voz/configuracion` | `actualizar(dict)` | Campos a cambiar | Opciones públicas |
| `POST /voz/voces` | `listar_voces(dict)` | `cursor` opcional, `page_size` de 1 a 100 | `voces`, `siguiente`, `hay_mas` |
| `POST /voz/probar` | `probar(dict)` | `texto` opcional de 1 a 500 caracteres | `{"ok": true}` |

Opciones públicas: `engine`, `voice` (Edge), `rate`, `pitch`, `elevenlabs_voice_id`, `api_key_guardada` y `almacen_disponible`. Los dos últimos son solo de lectura. `actualizar` también acepta `api_key` o `borrar_api_key: true`; nunca devuelve esos campos. No acepta campos adicionales, proveedores arbitrarios ni modelos remotos configurables. Los errores públicos son `ValueError`, `ErrorConfiguracionVoz` y `ErrorElevenLabs`, con mensajes sin respuestas brutas del proveedor.

La prueba es síncrona; el servidor HTTP debe ejecutarla fuera del hilo de interfaz. `Voz.hablar` devuelve `True` al finalizar la reproducción o `False` si no pudo preparar audio o se canceló. La reproducción conserva los reproductores y el lip-sync existentes.

Añade `<script src="/assets/voz-preferencias.js" defer></script>` a ambas páginas. El componente carga su CSS e inserta su interfaz en `#appearance-panel` o `#settings-panel #sp-scroll`. Resincroniza al abrir controles, recuperar foco y recibir un aviso local de otra vista; nunca propaga la clave mediante el canal entre vistas.

## Transporte ElevenLabs

El cliente usa exclusivamente HTTPS en `api.elevenlabs.io`, tiempo de espera acotado, tamaños máximos de respuesta y redirecciones desactivadas. Los identificadores de voz se validan antes de formar una ruta. La síntesis usa `POST /v1/text-to-speech/:voice_id?output_format=mp3_44100_128`, `xi-api-key` y el modelo fijo `eleven_multilingual_v2`. La lista usa `GET /v2/voices`, páginas de hasta 100 y `next_page_token` para continuar.

Referencias oficiales: [Crear audio](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) y [Listar voces](https://elevenlabs.io/docs/api-reference/voices/search).

## Validación

Las pruebas de `tests/test_elevenlabs.py` y `tests/test_voz_config.py` sustituyen transporte, almacén y reproducción. Cubren contratos HTTP, límites y errores sin filtraciones, persistencia sin clave, rechazo del almacén de texto plano, cambios durante síntesis y ausencia de respaldo en Edge para ElevenLabs. `tests/test_voz_cancelacion.py` conserva las regresiones existentes. No validan conectividad, facturación, credenciales reales ni audio de un equipo Windows.
