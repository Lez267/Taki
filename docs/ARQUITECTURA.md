# Arquitectura de Taki

Este documento describe la **arquitectura real actual** de **Taki** verificada contra el código fuente, distingue explícitamente entre lo implementado hoy y las **reglas deseadas**, y detalla el trabajo pendiente.

> **Alcance de la verificación:** Las referencias de archivos, funciones, procesos, rutas HTTP y flujos de error corresponden al estado actual del repositorio. No existen límites físicos de paquete que impidan dependencias entre módulos Python en tiempo de ejecución; las capas descritas abajo son conceptuales y el estado real de acoplamiento se señala explícitamente en cada sección.

---

## 1. Arquitectura actual vs. arquitectura deseada

| Aspecto | Estado actual (verificado en código) | Regla deseada (objetivo) |
| :--- | :--- | :--- |
| **Procesos** | Dos procesos locales coordinados: aplicación **Qt padre** (`taki/escritorio.py` o `taki/isla.py`) y **proceso hijo del motor** (`taki/app.py`), comunicados por HTTP/SSE en `127.0.0.1`. | Mantener la separación de dos procesos con contrato HTTP/SSE estable y versionado. |
| **Mutaciones de configuración** | Con el motor activo, tanto las vistas web como *Personalizar Taki…* en la bandeja (`ControlEscritorio.personalize()`) mutan configuración vía HTTP (`POST /perfil`, `POST /apariencia`, etc.) sin escribir directo desde el padre Qt. **Excepciones de arranque/exportación:** antes de lanzar el hijo, el proceso padre escribe en `DATOS_DIR` y `keyring` (`PreferenciasEscritorio` por flags CLI, `preparar_proveedor`, primer inicio de `preparar_personalizacion`) y `export_backup` guarda el archivo elegido por el usuario. | Mantener toda mutación en ejecución centralizada en los servicios HTTP del motor y acotar las escrituras directas únicamente al arranque previo al hijo. |
| **Enrutamiento HTTP y controladores** | `taki/ui.py` usa tablas declarativas únicas (`_construir_rutas_get_json` y `_construir_rutas_post`). Los controladores de configuración de IA, perfil, apariencia, escritorio, ajustes y conexiones viven en `taki/controladores/` con dependencias explícitas; el resto de callbacks de runtime (voz, micrófonos, respaldo, extensión, música) sigue en `taki/app.py::main()`. | Completar la separación de los callbacks restantes de runtime/respaldo si aportan valor de prueba y claridad. |
| **Granularidad de módulos** | `taki/herramientas.py` es una fachada (~550 líneas) con implementaciones por dominio en `taki/acciones/`. Los widgets de la Isla se separaron en transporte (`isla-widgets-transporte.js`), estado (`isla-widgets-estado.js`) y dominios (`clima`, `agenda`, `musica`, `sistema`) bajo la fachada `assets/isla-widgets.js`. `taki/app.py` (~1,300 líneas), `assets/taki3d.js` y las hojas de temas CSS todavía concentran varias responsabilidades. | Mantener los dominios cohesivos, reducir el tamaño de la coordinación restante del Notch/barra y separar tokens/estilos por tema. |
| **Sincronización entre vistas** | Híbrida según función: SSE (`/events`), consultas periódicas (`setInterval`), peticiones bajo demanda y `BroadcastChannel('taki-voz')` exclusivamente para voz. | Unificar notificaciones de cambios de configuración sin multiplicar timers innecesarios. |

---

## 2. Vista general del sistema

### Leyenda de flechas (aplicable a todos los diagramas)
- `-->` **Llamada síncrona / petición directa** (HTTP `GET`/`POST`, invocación Python o petición a API externa).
- `-.->` **Evento asíncrono o señal reactiva** (SSE `/events`, `BroadcastChannel` o vigilancia de proceso).
- `==>` **Lectura o escritura persistente** (JSON atómico en `DATOS_DIR` o llavero `keyring`).

### Diagrama A · Vista general (8 bloques y límites de proceso)

```mermaid
flowchart TB
    subgraph P_QT["Proceso Padre · App Qt"]
        QT["Aplicación Qt"]
        VIEWS["Interfaces Web"]
    end

    subgraph P_ENG["Proceso Hijo · Motor Taki"]
        HTTP["Servidor HTTP / SSE"]
        ORQ["Orquestador"]
        AI["IA (Cerebro)"]
        TOOLS["Herramientas y Permisos"]
        HTTP -->|"despacho"| ORQ
        ORQ -->|"turnos"| AI
        ORQ -->|"servicios"| TOOLS
        AI -->|"wrappers"| TOOLS
    end

    STORE["Almacenamiento Local"]
    EXT["Integraciones Externas"]

    QT -->|"launch_child + HTTP"| HTTP
    VIEWS -->|"HTTP GET / POST"| HTTP
    VIEWS -.->|"suscribe SSE /events"| HTTP
    TOOLS ==>|"JSON y keyring"| STORE
    AI -->|"Gemini / Ollama"| EXT
    TOOLS -->|"TTS, SO y APIs"| EXT
```

> **Relaciones secundarias (detalladas en las secciones 3 y 4):** `ControlEscritorio` (Qt) también consume `SSE /events` para mostrar ventanas ante permisos o voz, escribe preferencias iniciales en `DATOS_DIR`/`keyring` antes de lanzar el hijo, y las dos vistas web solo comparten `BroadcastChannel('taki-voz')` para sincronizar `<taki-voz-preferencias>`.

---

## 3. Diagramas de detalle por subsistema

### Diagrama A1 · Arranque y límites de procesos

- **Proceso padre Qt (`taki_desktop.py`, `taki/escritorio.py`, `taki/isla.py`):** gestiona `QApplication`, `InstanciaUnica` (`QLocalServer`), bandeja y ventanas `QWebEngineView`. Lanza el hijo vía `launch_child()` con `TAKI_PARENT_PID` y `TAKI_ISLA_TOKEN`.
- **Escrituras directas del padre (solo arranque previo al hijo o exportación elegida):**
  1. `taki/escritorio.py::main()` actualiza `escritorio.json` al recibir `--initial-view` o `--view`.
  2. `taki/primer_inicio.py::preparar_proveedor(qt)` escribe `proveedor.json` y `keyring` antes de lanzar el hijo.
  3. `taki/personalizacion.py::preparar_personalizacion(qt)` escribe `personalizacion.json` y `apariencia.json` solo en el primer inicio (antes de arrancar el motor). Con el motor activo, `ControlEscritorio.personalize()` carga desde `GET /perfil` + `GET /apariencia` y guarda en vivo por `POST /perfil` + `POST /apariencia`.
  4. `ControlEscritorio.export_backup()` descarga `GET /exportar_datos` y guarda el JSON elegido por el usuario con `escribir_json_atomico`.

```mermaid
flowchart LR
    ENTRY["taki_desktop.py"] --> INIT["Asistentes Qt y flags"]
    INIT ==>|"arranque"| STORE["DATOS_DIR y keyring"]
    INIT --> QT["ControlEscritorio (Qt)"]
    QT -->|"launch_child"| ENG["Motor hijo (taki/app.py)"]
    QT -->|"GET/POST /escritorio"| ENG
    ENG -.->|"SSE /events"| QT
    ENG -.->|"vigila TAKI_PARENT_PID"| QT
```

### Diagrama A2 · Comunicación de interfaces y motores visuales

```mermaid
flowchart LR
    subgraph VISTAS["Interfaces Web (QWebEngineView)"]
        direction TB
        DESK["Escritorio (taki3d.html)"]
        ISLA["Isla / Panorama / Notch (isla.html)"]
        DESK -.->|"BroadcastChannel taki-voz"| ISLA
    end

    HTTP["TakiUI (127.0.0.1)"]

    DESK -->|"HTTP + frames"| HTTP
    HTTP -.->|"SSE /events"| DESK
    ISLA -->|"HTTP + polling"| HTTP
    HTTP -.->|"SSE /events"| ISLA
```

### Diagrama A3 · Servicios, almacenamiento e integraciones

```mermaid
flowchart LR
    subgraph MOTOR["Componentes del motor"]
        direction TB
        SERV["Servicios de configuración"]
        TOOLS["Herramientas, Voz y Oído"]
        CER["Cerebro IA"]
        BOTS["Bots opcionales"]
    end

    subgraph DEST["Local y externo"]
        direction TB
        KR["Llavero keyring"]
        DISK["DATOS_DIR JSON"]
        OS["Audio y MPRIS / SMTC"]
        TTS_EXT["Edge / ElevenLabs"]
        AI_EXT["Gemini / Ollama"]
        WEB_EXT["Web, Clima, Calendar, Bots"]
    end

    SERV ==>|"claves y tokens"| KR
    SERV ==>|"JSON atómico"| DISK
    TOOLS ==>|"datos locales"| DISK
    TOOLS -->|"SO"| OS
    TOOLS -->|"TTS"| TTS_EXT
    CER -->|"API"| AI_EXT
    TOOLS -->|"APIs"| WEB_EXT
    BOTS -->|"mensajes"| WEB_EXT
```

### Mapa detallado de módulos y motores visuales

| Componente | Archivos reales y responsabilidades |
| :--- | :--- |
| **Aplicación Qt** | `taki_desktop.py`, `taki/escritorio.py` (`ControlEscritorio`, `InstanciaUnica`), `taki/isla.py` (`launch_child`, `stop_child`), `taki/primer_inicio.py::preparar_proveedor`, `taki/personalizacion.py::preparar_personalizacion`. |
| **Vista Escritorio** | `assets/taki3d.html`, `assets/taki3d.js`, `assets/permisos-panel.js` (inyectado en `/`), 3 Web Components (`escritorio-`, `perfil-`, `voz-preferencias.js`). **Motores visuales:** `three.module.min.js`, `gsap.min.js`, `taki-star.js`, `liquid-glass.js`, `text-transition.js`. |
| **Vista Isla / Panorama / Notch** | `assets/isla.html`, `assets/isla.js`, `assets/isla-tema.js`, `assets/isla-widgets.js` (fachada y coordinación) + módulos `isla-widgets-{transporte,estado,clima,agenda,musica,sistema}.js`, `assets/notch-tools.js`, 3 Web Components. **Motores visuales:** `gsap.min.js`, `taki-star.js`, `liquid-glass.js`, `text-transition.js`, `letras.js` *(no carga `three.module.min.js`)*. |
| **Servidor HTTP / SSE** | `taki/ui.py` (`_construir_rutas_get_json`, `_construir_rutas_post`, `publicar`, `/events`, `_origen_confiable`). |
| **Orquestador y controladores** | `taki/app.py` (arranque, creación de dependencias, `crear_procesador`, `_cancelar`, `_vigilar_padre`), `taki/comandos_rapidos.py` (enrutador local rápido para multimedia, volumen, hora, fecha y batería respetando `GestorPermisos` y `ajustes`) y `taki/controladores/` (`ia.py`, `perfil.py`, `apariencia.py`, `escritorio.py`, `ajustes.py`, `conexiones.py`). |
| **Servicios de configuración** | `taki/apariencia.py`, `personalizacion.py`, `primer_inicio.py`, `escritorio_config.py`, `voz_config.py`, `conexiones.py`, `letras.py`, `ajustes.py`, `notch.py`, `clima_visual.py`. |
| **IA, Permisos y Herramientas** | `taki/cerebro.py`, `taki/permisos.py` (`GestorPermisos`), fachada `taki/herramientas.py` e implementaciones `taki/acciones/`, `taki/memoria.py`, `taki/calendario.py`, `taki/dj.py`, `taki/investigacion.py`. |
| **Voz, Oído y Reproductores** | `taki/voz.py`, `taki/elevenlabs.py`, `taki/oido.py`, `taki/aec.py`, `taki/reproductores.py`, `taki/multimedia.py`, `taki/sistema_monitor.py`. |
| **Bots opcionales** | `taki/discord_bot.py` (`DiscordBotListener`), `taki/telegram_bot.py` (`TelegramBotListener`). |
| **Almacenamiento local** | `taki/persistencia.py::escribir_json_atomico`, `taki/rutas.py::DATOS_DIR`, `keyring` (`AlmacenCredenciales`, `almacen_ia`). |

---

### Implementación de herramientas por dominio

`Herramientas` conserva construcción y cierre de recursos, el contexto vivo,
las firmas y documentación públicas, las rutinas que coordinan varios dominios
y `lista_funciones()` con su envoltura de permisos. Las operaciones reciben ese
mismo contexto en cada llamada; no se duplican locks, callbacks ni servicios.

| Módulo de `taki/acciones/` | Responsabilidad |
| :--- | :--- |
| `musica.py` | Volumen, controles y búsquedas multimedia mediante adaptadores existentes. |
| `web.py` | Clima, búsquedas, lectura de enlaces e investigación. |
| `sistema.py` | Información del equipo, aplicaciones, portapapeles, energía y domótica. |
| `archivos.py` | Búsqueda, explorador, lectura de documentos y vigilancia de descargas. |
| `productividad.py` | Recordatorios, notas, memoria, calendario y panel de datos. |
| `temporizadores.py` | Temporizadores compartidos con notch y respaldo local. |
| `proactividad.py` | Bucle de recordatorios y avisos de batería, respetando No molestar. |
| `capturas.py` | Captura multiplataforma y portal Wayland; reexportada desde la fachada. |
| `comun.py` | Normalización, carpetas de usuario y persistencia de listas JSON. |

Los dominios no importan la fachada ni arrancan recursos al importarse. La
separación es incremental: aún comparten su contexto explícito y usan algunos
helpers y operaciones de la fachada. No son servicios independientes ni límites
de aislamiento. El contrato de 44 métodos públicos se fija en
`tests/fixtures/herramientas_contrato.json` y se comprueba junto con persistencia,
permisos y ciclo de vida en `tests/test_herramientas_dominios.py`.

## 4. Sincronización real por función (sin generalizar)

Cada subsistema utiliza un mecanismo concreto según su frecuencia y origen:

| Función | Mecanismo real | Productor | Consumidor(es) | Referencia |
| :--- | :--- | :--- | :--- | :--- |
| **Estado del asistente** (`esperando`, `escuchando`, `pensando`, `hablando`, `permiso`, `ejecutando`, `error`) | **SSE** `GET /events` | `TakiUI.publicar()` llamado desde `taki/app.py` | `assets/taki3d.js`, `assets/isla.js`, `assets/permisos-panel.js`, `ControlEscritorio.read_events()` (`taki/escritorio.py`) | `taki/ui.py`, `taki/app.py` |
| **Apariencia (6 temas, modo, color, transiciones)** | `GET/POST /apariencia` + **SSE** `apariencia` en `/events` | `taki/controladores/apariencia.py::aplicar_apariencia` | `assets/isla-tema.js` (`EventSource('/events')`), `assets/taki3d.js` (`EventSource('/events')`) | `taki/controladores/apariencia.py`, `assets/isla-tema.js:1386` |
| **Voz de Taki (Edge / ElevenLabs)** | `GET/POST /voz/configuracion` + **`BroadcastChannel('taki-voz')`** + recarga al abrir/enfocar | `assets/voz-preferencias.js` | Instancias de `<taki-voz-preferencias>` en Escritorio e Isla (único uso de `BroadcastChannel`) | `assets/voz-preferencias.js:84` |
| **Preferencias de escritorio (vista, activación, micro)** | `GET/POST /escritorio` + **polling Qt** (`ControlEscritorio.poll`) | `taki/escritorio.py`, `assets/escritorio-preferencias.js` | `ControlEscritorio` (actualiza visibilidad y bandeja) y `taki/controladores/escritorio.py::aplicar_escritorio` | `taki/escritorio.py:210`, `taki/controladores/escritorio.py` |
| **Música y espectro de audio** | **Polling HTTP**: `GET /musica` (1.8 s Isla / 3 s Escritorio) y `GET /musica/espectro` (36 ms Isla / 45 ms Escritorio) | `Reproductores` (`taki/reproductores.py`) | `assets/isla-widgets-musica.js` (vía `isla-widgets.js`), `assets/taki3d.js` | `assets/isla-widgets-musica.js`, `assets/taki3d.js:1214` |
| **Letras sincronizadas** | **Polling HTTP** `GET /musica/letras` (350 ms ampliada / 500 ms barra) + reloj local (`requestAnimationFrame` / 120 ms) | `ServicioLetras` (`taki/letras.py`) | `assets/letras.js` (solo en `isla.html`) | `assets/letras.js:595` |
| **Notch (notas, temporizadores, avisos)** | **Polling HTTP** `GET /notch` (1 s) + `POST /notch` + tick local de temporizadores (250 ms) | `ServicioNotch` (`taki/notch.py`) | `assets/notch-tools.js` (solo en `isla.html`) | `assets/notch-tools.js:671` |
| **DJ personal** | **Polling HTTP** `GET /dj` (4 s solo si la pestaña DJ está visible) + `POST /dj`, `POST /dj/comentar` | `ModoDJ` (`taki/dj.py`) | `assets/isla.js` | `assets/isla.js:773` |
| **Monitor de sistema** | **Polling HTTP** `GET /sistema` (1.8 s abierto / 20 s Notch cerrado) | `MonitorSistema` (`taki/sistema_monitor.py`) | `assets/isla-widgets-sistema.js` (vía `isla-widgets.js`) | `assets/isla-widgets-sistema.js`, `assets/isla-widgets.js` |
| **Captura de pantalla / cámara en Escritorio** | **Envío periódico** `POST /frame` y `POST /cam_frame` (1.5 s mientras el usuario comparte) | `assets/taki3d.js` | `TakiUI.ultimo_frame()` / `ultimo_frame_camara()` leídos por `Cerebro` | `assets/taki3d.js:1783,1842` |
| **IA, Perfil y Conexiones** | **HTTP bajo demanda** (`GET`/`POST` al abrir sección o guardar; sin SSE ni `BroadcastChannel`) | `assets/escritorio-preferencias.js`, `assets/perfil-preferencias.js` | `taki/controladores/` (`ia.py`, `perfil.py`, `conexiones.py`) → `primer_inicio.py`, `personalizacion.py`, `conexiones.py` | `taki/controladores/` |

---

## 5. Catálogo verificado de rutas HTTP (`taki/ui.py`)

El servidor `TakiUI` escucha en `127.0.0.1` y valida `Host`, `Origin` y `Sec-Fetch-Site` en `_origen_confiable()`, además de límites de cuerpo (8 MiB), `Content-Type` y rechazo de `Transfer-Encoding` (`taki/ui.py:451-579`).

Además, cada petición debe identificarse (`_identificado()` y `taki/acceso.py`) con la clave del motor en `X-Taki-Isla-Token` o con la cookie que entrega un enlace de entrada; si no, recibe `401`. La clave cambia en cada arranque y se guarda en `acceso.txt`, legible solo por el usuario. Esto no protege frente a un programa que ya pueda leer los archivos de ese usuario.

| Ruta sin identificación | Qué devuelve |
|---|---|
| `/salud?reto=…` | Prueba HMAC de que el motor conoce la clave, sin revelarla |
| `/entrar?codigo=…` | Cambia un código de un solo uso (10 minutos) por la cookie y redirige a `/` |
| `/assets/…` | Archivos estáticos de la interfaz |

### Rutas que admiten `GET` y `POST` (JSON)
| Ruta | `GET` | `POST` (cuerpo) | Servicio / controlador real |
| :--- | :--- | :--- | :--- |
| `/ia` | Estado de proveedor y si hay clave guardada (nunca la clave) | JSON | `controladores/ia.py` (`obtener_estado_ia` / `aplicar_configuracion_ia`) |
| `/perfil` | Perfil actual | JSON | `controladores/perfil.py::aplicar_perfil` → `PerfilPersonal` |
| `/apariencia` | Diseño, tema, color y opciones visuales | JSON | `controladores/apariencia.py::aplicar_apariencia` → `Apariencia` + SSE |
| `/escritorio` | Vista, activación, micro y posición | JSON | `controladores/escritorio.py::aplicar_escritorio` → `PreferenciasEscritorio` |
| `/voz/configuracion` | Motor (Edge/ElevenLabs), voz, estado de almacén | JSON | `ServicioVoz` (`taki/voz_config.py`) |
| `/voz` | Resumen de voz activa (legacy/rápido) | JSON | `taki/app.py::_get_voz_info` / `_cambiar_voz` |
| `/conexiones` | Estado de Discord y Telegram (sin tokens) | JSON | `controladores/conexiones.py::aplicar_conexiones` → `ServicioConexiones` |
| `/musica/letras` | Estado, líneas y opciones de letras | JSON | `ServicioLetras` (`taki/letras.py`) |
| `/ajustes` | Interruptores funcionales y grupos | JSON (booleanos) | `controladores/ajustes.py::aplicar_ajustes` → `Ajustes` + `cerebro.recargar_herramientas()` |
| `/permisos` | Modo actual, solicitudes pendientes e historial | JSON (`id`, `permitir`) | `GestorPermisos` (`taki/permisos.py`) |
| `/dj` | Opciones y estado del DJ | JSON | `ModoDJ` (`taki/dj.py`) |
| `/clima` | Datos de clima en caché | JSON (`ciudad`) | `ClimaVisual` (`taki/clima_visual.py`) |
| `/notch` | Notas, temporizadores, avisos y opciones | JSON | `ServicioNotch` (`taki/notch.py`) |
| `/panel_datos` | Recordatorios, notas y recuerdos | JSON | `Herramientas.obtener_panel_datos` / `gestionar_panel_datos` |

### Rutas solo `POST`
| Ruta | Tipo de cuerpo | Propósito real |
| :--- | :--- | :--- |
| `/enviar` | JSON | Envía un mensaje del usuario al hilo de procesamiento (límite `BoundedSemaphore(4)`, `429` si satura) |
| `/voz/voces` | JSON | Consulta explícita de voces en ElevenLabs (`ServicioVoz.listar_voces`) |
| `/voz/probar` | JSON | Reproduce prueba de voz guardada (`ServicioVoz.probar`) |
| `/conexiones/probar` | JSON | Prueba explícita de conectividad de Discord o Telegram |
| `/dj/comentar` | JSON vacío `{}` | Dispara un comentario DJ de prueba |
| `/modo_permisos` | JSON | Cambia modo (`consulta`, `supervisado`, `amplio`) en `GestorPermisos.establecer_modo` |
| `/musica/control` | JSON | Envía `previous`, `play-pause` o `next` a `Reproductores` |
| `/microfono/probar` | JSON | Mide nivel de micrófono (`medir_nivel_microfono`) |
| `/extension/abrir` | JSON | Abre carpeta o paquete de la extensión `taki-yt` |
| `/importar_datos` | JSON | Restaura respaldo validado (`validar_respaldo`) |
| `/frame`, `/cam_frame` | Imagen (`jpeg`/`png`) | Almacena el último frame de pantalla o cámara en memoria |
| `/frame_clear`, `/cam_frame_clear` | Vacío | Limpia los frames almacenados |
| `/cancelar` | Vacío | Cancela turno actual, escucha, permisos pendientes y voz (`taki/app.py::_cancelar`) |
| `/callar` | Vacío | Detiene la síntesis/reproducción de voz activa |
| `/hotkey` | Vacío | Activa escucha directa o silencia si está hablando |
| `/nueva_charla` | Vacío | Reinicia historial de conversación |
| `/salir` | Vacío + `X-Taki-Isla-Token` | Cierra ordenadamente el motor (`403` si no lo pide la ventana que lo inició) |
| `/entrada` | Vacío | Crea un enlace de entrada de un solo uso para el navegador |

### Rutas solo `GET`
| Ruta | Contenido |
| :--- | :--- |
| `/`, `/isla`, `/assets/*` | HTML de Escritorio (inyecta `permisos-panel.js`), HTML de Isla y recursos estáticos |
| `/events` | Flujo SSE (`text/event-stream`) con estado inicial y eventos publicados por `TakiUI.publicar()` |
| `/estado` | Estado actual en JSON |
| `/musica`, `/musica/espectro`, `/musica/portada` | Pista activa, bandas FFT y carátula binaria (`204` si no hay portada) |
| `/sistema`, `/microfonos`, `/historial`, `/exportar_datos` | Métricas del sistema, micrófonos detectados, historial y descarga de respaldo JSON |

---

## 6. Diagrama B · Solicitud con herramientas, permisos y cancelación

Cómo la IA solicita herramientas y dónde se comprueban permisos (`taki/app.py::crear_procesador`, `taki/cerebro.py`, `taki/herramientas.py::lista_funciones`, `taki/permisos.py::GestorPermisos`):

- **Envoltorio de herramientas:** `Herramientas.lista_funciones()` (`taki/herramientas.py`) devuelve `[self.permisos.envolver(f) for f in funcs]`. Cada función expuesta a Gemini u Ollama pasa por `GestorPermisos.envolver()`, que realiza copia profunda de argumentos y llama a `solicitar()` antes de invocar la función real. La fachada delega después al dominio correspondiente en `taki/acciones/`.
- **Modos:** `consulta` solo permite `SOLO_LECTURA`; `amplio` o herramientas en `COTIDIANAS` permiten sin bloqueo; `supervisado` (predeterminado) con herramienta sensible publica `permiso` vía SSE y bloquea el hilo con `Condition.wait(timeout)`.
- **Capturas visuales:** `Cerebro._responder_gemini()` comprueba además `permisos.solicitar("ver_pantalla_o_camara", ...)` antes de adjuntar imagen de pantalla o cámara (`taki/cerebro.py:403`).

```mermaid
sequenceDiagram
    actor U as Usuario
    participant OIDO as Oido
    participant UI as TakiUI
    participant APP as app.py
    participant CER as Cerebro
    participant AI as IA
    participant PERM as Permisos
    participant TOOL as Herramienta

    alt Entrada web
        U->>UI: POST /enviar
        UI->>APP: procesar(mensaje)
    else Entrada por voz
        U->>OIDO: Audio hablado
        OIDO->>APP: procesar(mensaje) directo
    end

    APP->>PERM: iniciar_turno()
    APP-->>UI: SSE "pensando"
    APP->>CER: responder(mensaje)
    CER->>AI: Prompt + tools envueltas
    AI-->>CER: Llamar herramienta(args)
    CER->>PERM: deepcopy(args) + solicitar()

    alt Supervisado y acción sensible
        PERM-->>UI: SSE "permiso"
        Note over PERM: Espera en Condition.wait(timeout)

        alt Aprueba
            U->>UI: POST /permisos (true)
            UI->>PERM: decidir(id, True)
            PERM-->>UI: SSE "ejecutando"
            PERM->>TOOL: Ejecuta copia autorizada
            TOOL-->>CER: Resultado
            CER->>AI: Resultado
            AI-->>CER: Respuesta final
        else Rechaza
            U->>UI: POST /permisos (false)
            UI->>PERM: decidir(id, False)
            PERM-->>CER: Denegado
            CER->>AI: Informa rechazo
            AI-->>CER: Respuesta sin ejecutar
        else Vence timeout interno
            PERM->>PERM: Resuelve "vencido"
            PERM-->>CER: Vencido
            CER->>AI: Informa vencimiento
            AI-->>CER: Respuesta sin ejecutar
        else Cancela solicitud
            U->>UI: POST /cancelar
            UI->>APP: _cancelar()
            APP->>PERM: cancelar()
            PERM-->>CER: Cancelado
            CER-->>APP: Aborta turno
            APP-->>UI: SSE "esperando"
        end
    else Permitida por modo
        PERM->>TOOL: Ejecuta herramienta
        TOOL-->>CER: Resultado
        CER->>AI: Resultado
        AI-->>CER: Respuesta final
    end

    APP-->>UI: SSE "esperando" / "error"
```

---

## 7. Diagrama C · Guardar configuración de IA (flujo completo y recuperación)

Recorrido real implementado en `taki/ui.py`, `taki/controladores/ia.py::aplicar_configuracion_ia`, `taki/primer_inicio.py::actualizar_proveedor` y `taki/cerebro.py::Cerebro.reiniciar`:

1. `TakiUI` valida `Host`, `Origin`, `Content-Type: application/json` y cuerpo JSON, y despacha `rutas_post["/ia"]`.
2. `aplicar_configuracion_ia` adquiere `procesamiento_lock` y llama a `actualizar_proveedor(datos, cfg)`.
3. `actualizar_proveedor` valida todos los campos (rechaza `borrar_gemini_key: true` junto con una nueva `gemini_api_key`) antes de tocar disco, llavero o memoria.
4. Lee el respaldo previo con `ruta_json.read_bytes()`: si lanza `FileNotFoundError` continúa con `prev_json_bytes = None`; si lanza cualquier otro `OSError`, **aborta con `400`** sin modificar nada.
5. Escribe `datos/proveedor.json` con `escribir_json_atomico`. Si falla (`OSError`), **aborta con `400`** sin tocar `keyring` ni `cfg`.
6. Si se cambia o borra clave Gemini, opera sobre `keyring` (`almacen_ia()`). Si falla, ejecuta `_restaurar_archivo(ruta_json, prev_json_bytes)` y comunica ambos errores si la restauración también falla (`400`, interrumpiendo el flujo).
7. Solo con disco y llavero confirmados, actualiza `cfg` en memoria y llama a `Cerebro.reiniciar()` (bajo `_sesion_lock`: cierra `_client`, limpia `_chat` y `_ollama_historial`).
8. El nuevo `genai.Client(api_key=self.cfg.gemini_api_key)` se crea de forma diferida en el siguiente turno (`_responder_gemini()` → `_iniciar_gemini()`).

```mermaid
sequenceDiagram
    actor U as Ajustes
    participant UI as TakiUI
    participant APP as app.py
    participant CFG as primer_inicio
    participant FS as proveedor.json
    participant KR as keyring
    participant CER as Cerebro

    U->>UI: POST /ia
    UI->>APP: aplicar_configuracion_ia()
    APP->>CFG: actualizar_proveedor()
    CFG->>CFG: Valida campos y banderas
    CFG->>FS: read_bytes() respaldo

    alt Archivo existente ilegible
        FS-->>CFG: OSError
        CFG-->>UI: ValueError
        UI-->>U: HTTP 400 (sin cambios)
    else Respaldo OK o archivo nuevo
        CFG->>FS: escribir_json_atomico()
        alt Fallo al escribir disco
            FS-->>CFG: OSError
            CFG-->>UI: ValueError
            UI-->>U: HTTP 400 (keyring y cfg intactos)
        else Escritura OK
            alt Fallo en llavero al guardar/borrar
                CFG->>KR: guardar() / borrar()
                KR-->>CFG: Error
                CFG->>FS: _restaurar_archivo()
                alt Restauración OK
                    CFG-->>UI: ValueError (llavero)
                else Restauración falla
                    CFG-->>UI: ValueError (llavero + restauración)
                end
                UI-->>U: HTTP 400 (fin, cfg intacto)
            else Sin cambio de clave o llavero OK
                opt Cambio de clave solicitado
                    CFG->>KR: guardar() / borrar()
                    KR-->>CFG: OK
                end
                CFG->>CFG: Actualiza cfg en memoria
                CFG-->>APP: estado_proveedor(cfg)
                APP->>CER: reiniciar()
                CER->>CER: cerrar() + limpia _ollama_historial
                APP-->>UI: Estado JSON
                UI-->>U: HTTP 200
                Note over CER: Próximo turno Gemini crea nuevo genai.Client
            end
        end
    end
```

---

## 8. Brechas conocidas y hoja de ruta (`v0.2.0+`)

Diferencias concretas pendientes entre la arquitectura actual y la deseada:

1. **Callbacks restantes dentro de `taki/app.py::main()`:** los controladores de configuración de IA, perfil, apariencia, escritorio, ajustes y conexiones ya se extrajeron a `taki/controladores/` con inyección explícita de dependencias y pruebas dedicadas (`tests/test_controladores_config.py`). Todavía permanecen inline en `main()` los callbacks de voz (`_cambiar_voz`, `_probar_voz`), diagnóstico de micrófonos (`_listar_microfonos`, `_probar_microfono`), respaldo (`_exportar_datos`, `_importar_datos`), extensión (`_abrir_extension`) y control multimedia (`_controlar_musica`).
2. **Módulos grandes con múltiples dominios:**
   - `taki/herramientas.py`: separación inicial por dominio completada en `taki/acciones/`, manteniendo la fachada pública. Como mejora posterior puede estrecharse el contrato de contexto de cada dominio; el estado y los recursos siguen compartidos explícitamente.
   - `assets/isla-widgets.js`: transporte/ciclo de vida (`isla-widgets-transporte.js`), estado por instancia (`isla-widgets-estado.js`) y dominios de clima, agenda, música/espectro y sistema ya están separados manteniendo `window.TakiWidgets.create(api)` con descarte de respuestas atrasadas y limpieza en `dispose()` (`tests/test_isla_widgets.cjs`). La coordinación de navegación y la presentación de la barra/bandeja del Notch y letras compactas siguen en `isla-widgets.js`.
   - `assets/isla-tema.css` y `assets/taki3d.css`: pendiente separar tokens base y estilos por tema (*Hoshi*, *Sora*, *Iro*, *Washi*, *Suisei*, *Kagami*).
   - *Nota sobre personalización en vivo:* `ControlEscritorio.personalize()` ya delega en `POST /perfil` y `POST /apariencia` sin escribir en disco desde Qt y difunde apariencia vía SSE; al ser dos endpoints independientes no existe atomicidad entre ambos, por lo que cualquier fallo parcial se informa explícitamente al usuario con opción de reintentar.
3. **Cobertura de pruebas de integración por plataforma:** las suites unitarias, de controladores (`tests/test_controladores_config.py`), personalización en vivo (`tests/test_personalizacion_vivo.py`, `tests/frontend_personalizacion_vivo_smoke.py`) y contrato HTTP en loopback (`tests/test_ui_contratos_http.py`, `tests/test_ui_ia_endpoint.py`, `tests/test_http.py`) se ejecutan en Linux y CI con dobles de proveedores externos; el audio en hardware real de Windows y las llamadas reales a proveedores externos siguen fuera de las pruebas automáticas.

---

## 9. Mapa completo de componentes y relaciones

<details>
<summary>Mapa completo de componentes y relaciones</summary>

Vista unificada de referencia que conserva todas las relaciones reales entre ambos procesos, almacenamiento local y sistemas externos (usa la misma leyenda de flechas de la sección 2: `-->` llamada síncrona, `-.->` evento asíncrono, `==>` persistencia).

```mermaid
flowchart TB
    subgraph P_QT["Proceso Padre · App Qt"]
        QT_INIT["Asistentes iniciales Qt"]
        QT_CTRL["ControlEscritorio y Bandeja"]
        V_DESK["Vista Escritorio"]
        V_ISLA["Vista Isla / Panorama / Notch"]
        V_DESK -.->|"BroadcastChannel voz"| V_ISLA
    end

    subgraph P_ENG["Proceso Hijo · Motor Taki"]
        UI_HTTP["TakiUI HTTP"]
        UI_SSE["TakiUI SSE (/events)"]
        SERV["Servicios de configuración"]
        ORQ["Orquestador app.py"]
        BOTS["Bots Discord / Telegram"]
        CEREBRO["Cerebro IA"]
        PERM["GestorPermisos"]
        TOOLS["Herramientas y DJ"]
        AUDIO["Voz, Oído y Reproductores"]

        UI_HTTP -->|"callbacks"| SERV
        UI_HTTP -->|"despacho"| ORQ
        BOTS -->|"procesar"| ORQ
        ORQ -->|"turnos"| CEREBRO
        ORQ -->|"control"| PERM
        ORQ -->|"hablar / oír"| AUDIO
        ORQ -.->|"publicar"| UI_SSE
        CEREBRO -->|"wrappers"| PERM
        PERM -->|"si permitido"| TOOLS
        PERM -.->|"eventos permiso"| UI_SSE
    end

    subgraph LOCAL["Local y SO"]
        KEYRING["Llavero keyring"]
        DISK["DATOS_DIR JSON"]
        OS_MEDIA["Audio y MPRIS / SMTC"]
    end

    subgraph EXT["Sistemas Externos"]
        AI_EXT["Gemini / Ollama"]
        TTS_EXT["Edge TTS / ElevenLabs"]
        WEB_EXT["Web, Clima, Calendar, Bots"]
    end

    QT_CTRL -->|"launch_child"| ORQ
    QT_CTRL -->|"HTTP"| UI_HTTP
    V_DESK -->|"HTTP"| UI_HTTP
    V_ISLA -->|"HTTP"| UI_HTTP
    QT_CTRL -.->|"suscribe SSE"| UI_SSE
    V_DESK -.->|"suscribe SSE"| UI_SSE
    V_ISLA -.->|"suscribe SSE"| UI_SSE

    QT_INIT ==>|"clave Gemini"| KEYRING
    QT_INIT ==>|"arranque"| DISK
    QT_CTRL ==>|"vista / respaldo"| DISK

    SERV ==>|"secretos"| KEYRING
    SERV ==>|"JSON"| DISK
    PERM ==>|"permisos.json"| DISK
    TOOLS ==>|"datos"| DISK

    CEREBRO -->|"API"| AI_EXT
    AUDIO -->|"TTS"| TTS_EXT
    AUDIO -->|"SO"| OS_MEDIA
    TOOLS -->|"SO"| OS_MEDIA
    TOOLS -->|"APIs"| WEB_EXT
    BOTS -->|"APIs"| WEB_EXT
```

</details>
