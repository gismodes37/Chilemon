# Changelog

Todos los cambios importantes de este proyecto serán documentados en este archivo.

El formato está basado en **Keep a Changelog**  
https://keepachangelog.com/es-ES/1.1.0/

y este proyecto utiliza **Semantic Versioning**  
https://semver.org/lang/es/

---

# [Unreleased]

### Agregado
- **Iniciar y detener la App Companion desde archivos descargables.** La ventana
  Settings ofrece `start-companion.bat` y `stop-companion.bat`, y ahora es más ancha.
- **Se puede corregir el número de un nodo favorito.** Al editarlo, el Nodo ID ya no
  queda bloqueado, y el lápiz lleva directo al formulario.
- **EchoLink se configura desde el panel.** El menú EchoLink de Accesos rápidos abre
  la configuración de la cuenta y enlaza a Node Number Lookup y Current Logins. Guarda una cuenta ya validada (`-L` o `-R`) y activa o desactiva EchoLink en el nodo.
  Requiere actualizar el comando `chilemon-rpt`; el panel indica cómo.
- **Aviso cuando una conexión no se concreta.** El panel comprueba que el nodo quedó
  conectado y, si no, lo anota como `connect_failed` en Actividad reciente. Mientras
  la otra estación no contesta, la tabla muestra "Conectando…".

### Corregido
- **Las ventanas del panel se leen en todos los temas.** En el tema claro casi no se
  veían los textos de ayuda ni los ejemplos de los campos, y en los temas AllStar
  y Obsidian claros casi no se veía la X para cerrar.

# [0.8.1] - 2027-01-01

## El nodo ya no se queda transmitiendo

### Corregido
- **El PTT se suelta si se cae quien transmite**, aunque haya otros teléfonos o
  pestañas del panel conectados. Antes el nodo podía quedar al aire.
- **Un teléfono sin red deja de transmitir en unos 2 segundos.** El puente corta
  si no llega audio y sigue si el audio vuelve con el botón todavía apretado.
- **Un segundo teléfono ya no apaga la transmisión del primero** al apretar el PTT.
- El puente ya no escribe una línea por cada trozo de audio ni guarda los tokens
  de conexión en el registro.

### Añadido
- **Límite de 3 minutos por transmisión** desde la app. Se cambia con
  `PTT_MAX_SECONDS` en la configuración del puente.

### Eliminado
- `bin/test_user.php`, que dejaba un usuario `admin` con contraseña conocida.

# [0.8.0] - 2027-01-01

## Companion para Android: elige por dónde escuchar, también por Bluetooth

### Añadido
- **Companion para Android 0.10.0: elegir por dónde escuchar.** Un botón en la
  pantalla de operar cambia entre parlante, teléfono al oído, audífonos con cable
  o USB y Bluetooth, sin cortar la llamada. Al conectar audífonos con cable el
  audio pasa a ellos; antes salía siempre por el parlante. Bluetooth se elige una
  vez y la app lo recuerda. Con el teléfono al oído, la pantalla se apaga al
  acercarlo a la cara. Ajustes muestra por dónde está saliendo el audio.
- **Companion para Android 0.7.0, en español e inglés.** Sigue el idioma del
  teléfono y en Ajustes se puede elegir Automático, Español o English. Se instala
  encima de la versión anterior y conserva la vinculación.
- **PTT flotante o fijo, a elección.** Una flecha junto al botón PTT permite
  dejarlo flotante, como siempre, o en una barra fija en la parte baja que no
  tapa los controles. Cada navegador recuerda su elección. La barra fija nace de
  una sugerencia de Guillermo Ismodes Bulnes.

### Cambiado
- **La app de Android está preparada para Android 16.** Las pantallas
  respetan las barras del sistema, la cámara y el teclado en los teléfonos
  nuevos. Sigue funcionando desde Android 8.0.
- **Web Site Chilemon**, en los accesos rápidos, abre la web oficial
  `https://www.chilemon.app/`.

### Corregido
- **`start-companion.bat` funciona desde cualquier carpeta.** Una copia suelta en
  Descargas no encontraba el programa y fallaba; ahora abre el Companion
  instalado o avisa que falta instalarlo.
- **El QR de Android entrega la dirección fija del nodo.** Con cable y Wi-Fi
  daba la dirección por la que se abrió el panel; si era la del Wi-Fi, la app
  quedaba sin conexión cuando el router la cambiaba. Si el nodo solo tiene una
  dirección que puede cambiar, el panel lo avisa.

# [0.7.0] - 2026-12-29

## Companion para Android: transmite, se mantiene conectado y estrena diseño

### Añadido
- **Companion para Android 0.6.0, con diseño nuevo y en español.** Pantallas
  separadas para operar, vincular, elegir nodo y ajustes; medidor de audio,
  tiempo al aire, nodos recientes, un botón para desconectar cada nodo e ícono
  propio.

### Cambiado
- La tarjeta del clima pasa a llamarse **Estación Meteorológica**.
- La app de Android se conecta sola al abrirla si ya está vinculada.
- Desenlazar un nodo desde el teléfono pide confirmación: lo corta para todos.
- El PTT se bloquea y explica el motivo cuando no hay llamada de audio; antes
  mostraba que transmitía aunque nada saliera al aire.

### Corregido
- **La transmisión desde Android sale al aire.** Asterisk marcaba el puente de
  audio como inalcanzable y rechazaba cada llamada; ahora el puente responde a
  sus sondeos.
- **La llamada de Android ya no se corta a los 42 segundos** y se vuelve a abrir
  sola si el enlace con Asterisk se pierde.
- **Android y el Companion de Windows funcionan a la vez.** Los dos se
  registraban en el nodo con el mismo nombre y el segundo desconectaba al
  primero.
- El panel indica el botón correcto de la app para escanear el código.
- El título del panel se lee en los temas claros.
- **El QR para vincular Android se lee en todos los temas.** Se dibujaba sin
  margen blanco y en los temas oscuros ninguna cámara lo reconocía.

# [0.6.0] - 2026-12-27

## Clima de la estación, tema AllStar y hub con dominio propio

### Seguridad
- **El token CSRF es obligatorio** en `connect.php`, `disconnect.php` y
  `system_action.php`: antes, una petición sin token pasaba la validación.
- Se retira `public/test-db.php`, una página de diagnóstico que no pedía sesión.

### Cambiado
- **El hub del mapa comunitario pasa a `https://hub.chilemon.app`.** Las
  instalaciones que tenían guardada la dirección anterior se traducen solas al
  actualizar; los hubs propios se respetan. `chilemon.app` queda para la web
  oficial.

### Corregido
- **Selección de micrófono automática e inestable**: al iniciar cada llamada se
  medía el RMS de cada entrada durante 100 ms y se elegía la más alta. Eso
  medía el ruido del momento, no la sensibilidad del micrófono, y podía
  reemplazar al mic elegido por el usuario con otro dispositivo. Ahora
  **Automático** sigue el default del sistema y una elección explícita se usa
  exactamente como se seleccionó, sin sonda ni reemplazo.
- **La selección del micrófono podía revertirse sola**: el widget adoptaba el
  `input` que el companion devolvía en cada lista de dispositivos; una
  respuesta pedida antes del último cambio llegaba tarde, devolvía el mic
  muerto al desplegable y el siguiente toque en el modal lo reenviaba (incidente
  2026-12-18: KSP4 aplicado a las 12:37:54, revertido a las 12:38:34). Ahora el
  eco del companion solo alimenta el inventario del desplegable: la selección
  cambia únicamente con `setAudioDevices` y el replay en (re)conexión lee la
  elección persistida en `localStorage`.
- Los menús de accesos rápidos ya no quedan detrás del visualizador de audio.
- El companion recupera la conexión IAX2 después de suspender y reanudar Windows.

### Agregado
- **Tema AllStar** con la paleta oficial de ASL3, en modo claro y oscuro.
- **Clima de la estación**: tarjeta de ancho completo al final del dashboard con
  condiciones actuales, pronóstico de 5 días (viento, lluvia y nieve), riesgo
  estimado para la antena y propagación HF (SFI y Kp). Nieve y helada aparecen
  solo cuando corresponden a la zona. Un administrador define la ubicación con el
  botón del mapa y la ajusta arrastrando el marcador; se guarda en SQLite
  (`app_settings`) y a Open-Meteo solo se envía redondeada a ~1 km.
  Fuentes: Open-Meteo y NOAA SWPC, con caché en `data/` y último dato disponible
  si no hay internet. No interviene en Asterisk ni en el companion.
- **Backup automático antes de cada modificación del companion**:
  `python bin/deploy_companion.py` valida las fuentes, snapshot del runtime en
  `~/.chilemon/backups/companion/<UTC>/`, copia empaquetada, verifica SHA-256,
  reinicia y comprueba el puerto 9093; si algo falla restaura el snapshot y
  revierte. `--list`, `--restore [TIMESTAMP]`, `--keep N`, `--no-restart`.

> El companion para Android sigue en la versión 0.5.4.

# [0.5.4] - 2026-12-09

## Desconectar el bridge y ver el nodo conectado

### Agregado
- **Botón Connect/Disconnect real**: el botón de conexión pasa a **Disconnect**
  mientras el WebSocket con el bridge está abierto y, al tocarlo, cierra la
  sesión completa (WebSocket + audio + servicio en primer plano).
- **Nodo conectado visible**: la línea sobre el PTT muestra *Connected node: <n>*
  en negrita, y *No node connected* cuando no hay enlace; se actualiza solo con lo
  que el bridge observa.
- La app escucha el estado de conexión del servicio (`onConnection`) y sincroniza
  los controles: **Connect node** queda deshabilitado sin conexión al bridge.

### Corregido
- El bridge no podía leer `rpt stats` por AMI: Asterisk 22 responde
  `Action: Command` con campos `Output:` repetidos y el parser los colapsaba en
  un dict (solo sobrevivía el último, vacío), así que el enlace se hacía pero la
  app reportaba *Link failed, could not read link state*. Ahora el bloque crudo
  se parsea en orden y se aceptan tanto `Output:` (Asterisk 22) como
  `Line1..LineN` (builds anteriores).
- **TX del companion: el audio del celular nunca llegaba al aire.** Se
  enviaban únicamente mini frames de voz y `chan_iax2` mantiene
  `voiceformat == 0` hasta recibir un frame VOICE completo, así que cada mini
  frame se respondía con `VNAK` y se descartaba. Además el bridge gastaba un
  `oseqno` en cada ACK y contaba ACK/VNAK hacia su `iseqno`, por lo que el DTMF
  que oprime PTT (`*`) llegaba fuera de orden y también se descartaba: `rpt
  stats` mostraba *Keyups* y tiempo de TX congelados. Ahora el primer frame de
  voz es completo (codec ULAW), los ACK no consumen secuencia y `0x12` se
  interpreta como `VNAK` (el `TXACC` real es `0x14`).

### Cambiado
- APK **0.5.4** (`versionCode 5`).

---

# [0.5.3] - 2026-12-08

## Conectar un nodo desde el celular y escuchar lo que recibe

### Agregado
- **Enlace de nodos desde la app**: campo de número de nodo + botón
  **Connect node** / **Disconnect node**. La app manda
  `{"type":"link","action":"connect"|"disconnect"|"status","node":"<n>"}` por el
  `/ws` ya autenticado y el bridge ejecuta `rpt fun <local> *3<node>` (o
  `*1<node>`), los mismos planes de marcado que `public/api/connect.php`.
- **Verificación real del enlace**: el bridge no confía en que Asterisk acepte el
  comando; comprueba `rpt stats <local>` ("Nodes currently connected to us") y
  solo responde `ok: true` cuando observó el estado pedido. Los `status`
  incluyen `links`.
- `NODE_WHITELIST` en la configuración del bridge, con la misma semántica que
  `config/app.php` (vacío = todos los nodos).
- El instalador abre **TCP 9091** en firewalld (idempotente, best effort) porque
  el celular se conecta directo al puerto del bridge, no por el proxy de Apache.

### Corregido
- **Audio recibido que nunca sonaba**: la app detectaba los frames RX con
  `text.contains("\"type\":\"audio\"")`, pero el bridge serializa con
  `json.dumps` y emite `{"type": "audio", ...}` (con espacio). Todos los frames
  recibidos se descartaban en silencio: se podía transmitir pero nunca escuchar.
  Ahora el protocolo se parsea por tipo JSON.
- `AMIClient` ahora correlaciona las respuestas de `Action: Command` por
  `ActionID`: antes una negativa de Asterisk (por ejemplo, usuario AMI sin
  permiso `command`) se perdía y el comando parecía exitoso. Una conexión AMI
  caída resuelve los comandos pendientes en vez de dejarlos colgados hasta el
  timeout.

### Cambiado
- APK `0.5.3` (`versionCode 4`).

---

# [0.5.2] - 2026-12-07

## El QR de vinculación también abre desde la cámara del teléfono

### Corregido
- **"No existe una aplicación que pueda usar la información de este código QR"**:
  el QR usaba el esquema `chilemon://pair`, que ningún componente declaraba, así
  que al escanearlo con la cámara del teléfono (o Lens) Android no sabía a quién
  entregarlo. `MainActivity` ahora registra un `intent-filter` `VIEW` +
  `BROWSABLE` para `chilemon://pair`, así que la cámara ofrece abrir ChileMon
  Companion. El botón **Pair with QR** de la app sigue funcionando igual (usa su
  propio escáner y no pasa por el sistema).
- **Vinculación silenciosa desde un link**: como cualquier página web puede lanzar
  ese esquema, un pairing recibido de afuera ahora muestra un diálogo de
  confirmación con el host antes de guardar y conectar. El escaneo hecho dentro
  de la app no pregunta: ahí el operador ya apuntó la cámara al código.

### Cambiado
- APK `0.5.2` (`versionCode 3`). El modal del dashboard ahora explica las dos
  formas de escanear.

---

# [0.5.1] - 2026-12-07

## Vinculación Android por QR + robustez de audio y PTT

### Corregido
- **La app Android no conectaba tras instalar el APK**: el puente `/ws` exige un
  token HMAC que solo el Pi puede firmar, pero el dashboard nunca lo mostraba y
  la app no explicaba que hacía falta. Resultado: se instalaba el APK, se tocaba
  PTT y no pasaba nada (sin conexión no se crea el servicio, no hay audio ni
  vibración). Ahora el dashboard expone **Companion App → Android: vincular con
  QR** y la app escanea un QR una sola vez.
- **PTT mudo sin conexión**: pulsar PTT antes de conectar ahora vibra y muestra
  *not connected* en lugar de no hacer nada.
- **Vibración dependiente del ajuste del sistema**: se reemplaza
  `performHapticFeedback` por `Vibrator` explícito (con permiso `VIBRATE`), que
  responde en teléfonos y tablets aunque el feedback háptico del sistema esté
  apagado.
- **Audio silencioso en tablets**: los dispositivos sin telefonía reproducen el
  RX por el stream de multimedia en lugar del stream de llamada, que puede
  descartarse en silencio. Si el motor de audio no arranca, el estado lo dice
  (*connected, but audio could not start*).

### Añadido
- **QR de vinculación** (`chilemon://pair?host=<host>&token=<user:hex>`):
  `public/api/ptt-ws-token.php` ahora devuelve `server_ip`/`ws_port`; el modal del
  dashboard genera el QR con `public/assets/js/qrcode.min.js` (vendoreado, sin
  CDN) y ofrece Host/Token con botón **Copiar** como alternativa manual.
- **Escáner QR en la app** (`com.journeyapps:zxing-android-embedded`): botón
  **Pair with QR**, permiso de cámara solo para escanear, parser
  `chilemon://pair` cubierto por tests JVM.
- APK `0.5.1` (`versionCode 2`).

### Cambiado
- El campo de cámara es opcional: las tablets sin cámara pueden instalar la app y
  usar la vinculación manual.

---

# [0.5.0] - 2026-12-06

## Companion Android (APK) + desinstalador

### Añadido
- **Companion Android**: app nativa (Kotlin) que da audio de radio al teléfono como alternativa al Companion de Windows. Es un cliente WebSocket delgado del puente `/ws` (el Pi sigue haciendo AMI Originate, IAX2 y transcoding): PTT con compuerta de transmisión, audio 16 kHz float32 ↔ PCM16, y **servicio en primer plano `microphone`** para que el audio siga con la pantalla apagada.
- **Descarga del APK desde el propio nodo** (`public/api/android-download.php`), sin Play Store: sideload servido por ChileMon.
- **Menú desplegable "Companion App" (Windows / Android)** en la barra del dashboard; el flujo de Windows queda intacto.
- **Desinstalador Android** en el modal de herramientas (`public/api/android-uninstall-download.php` + módulo `android/uninstaller`): abre el diálogo de desinstalación del sistema para quitar el Companion del teléfono, útil si causa conflictos.
- **PTT táctil** en la app Android: pulsar-y-mantener sobre la pantalla con **feedback háptico** (vibración) y visual al apretar y soltar, y **liberación automática** del PTT si una llamada, la cortina de notificaciones o el apagado de pantalla roban el foco, para que el canal nunca quede transmitiendo.
- Documentación de la característica (ES/EN) y tarjeta en el sitio de docs.

### Cambiado
- El modal de herramientas separa explícitamente herramientas de **PC Windows** y de **Android**.
- El proyecto Android es un subsistema aislado (`android/`): no modifica `companion/` ni el PTT del navegador.

---

# [0.4.10] - 2026-12-06

## Audio del Companion: salida sin remuestreo audible

### Corregido
- **Salida con remuestreo ruidoso al fijar un dispositivo**: al elegir un dispositivo por nombre, el Companion podía resolverlo a una variante WASAPI que rechaza 8000 Hz y terminaba remuestreando 8000→48000 con ruido de imagen audible. Ahora prueba primero todas las variantes homónimas (MME/DirectSound/WASAPI) a 8000 Hz y abre la primera que lo acepte de forma nativa; solo remuestrea si ninguna la acepta.
- **La misma mejora aplica en Automático**: sin dispositivo fijado, se usa el nombre del dispositivo por defecto resuelto para probar sus variantes a 8000 Hz antes de remuestrear, así una instalación dejada en Automático también queda libre de remuestreo. Sin nombres, índices ni APIs de host fijos: la detección es automática.
- **RX mudo en dispositivos que rechazan 8000 Hz**: si ninguna variante acepta 8000, la salida se reabre a la tasa nativa del dispositivo y se remuestrea; ya no se pierde el audio de RX.

### Añadido
- **Verificación de audio al instalar**: el instalador ejecuta `python -m companion.audio_check` y falla indicando el dispositivo cuando no se puede abrir una salida, en vez de reportar éxito.

### Cambiado
- Documentación del Companion (ES/EN) actualizada con la selección de la variante nativa por API de host.

---

# [0.4.9] - 2026-11-29

## Audio del Companion y versión instalable en `main`

Este apartado agrupa los avances publicados en `main` desde el release etiquetado v0.4.0. `main` es la rama que usa el instalador y el Companion de Windows, así que estos cambios ya llegan a una instalación nueva. El último release con tag sigue siendo v0.4.0.

### Añadido
- **Selector de dispositivos de audio** en el dashboard (entrada y salida), con inventario provisto por el Companion y opción `Automático` sin nombres de dispositivo fijos.
- **Control de volumen RX/TX** con boost en dB, restauración de valores por defecto y tono de prueba.
- **Detección de dispositivos en caliente**: el inventario de PortAudio se refresca solo con el bridge inactivo y bajo un lock compartido.
- **Desinstalador limpio del Companion** en el modal de herramientas del dashboard.
- **Badge de actualizaciones** documentado en la guía de soporte: avisa cuando hay commits nuevos en `main`.

### Corregido
- **TX silencioso por micrófono inactivo**: el dispositivo guardado se prueba al iniciar la llamada; si mide menos de 2 LSB se descarta y se elige un micrófono vivo. `DEAD_INPUT_RMS` subió de 0.25 a 2.0 LSB.
- **Línea de tiempo IAX2**: los timestamps duplicados y los saltos tras silencio causaban descartes y resincronización en el jitter buffer de Asterisk; el bridge avanza por duración de payload y se sincroniza solo ante pausas reales.
- **Volumen al conectar**: el replay de ajustes guardados ya no fuerza el endpoint de Windows al 100%; los mensajes WS de volumen incluyen un flag `replay`.
- **Orden de inicialización** del selector de audio y carreras entre el refresh de PortAudio y los streams activos.
- **Escalado µ-law** corregido byte a byte: el codec estaba cuatro veces fuera de escala.
- **Timbre metálico con el volumen correcto**: el boost de 30 dB calibrado para el micrófono muerto recortaba la voz de un micrófono vivo; se recomienda 0 dB y subir de 2 en 2 dB.

### Cambiado
- `APP_VERSION` es la única fuente de la versión (`config/app.php`).
- Documentación de instalación y soporte alineada en español e inglés.

---

# [0.4.0] - 2026-06-21

## ✨ WebRTC Audio Bridge + Seguridad v0.4.x

Esta actualización marca dos grandes áreas: el nuevo **Puente de Audio WebRTC** para Push-to-Talk desde el navegador, y un **overhaul completo de seguridad**.

### 📡 Añadido
- **Puente de Audio WebRTC**: Push-to-Talk (PTT) desde el navegador vía Python bridge (aiortc + aiohttp). Audio WebRTC (OPUS) → IAX2 (ulaw) hacia Asterisk.
- **Widget PTT en Dashboard**: Botón flotante con espacio/click para transmitir, barra de volumen, indicador de estado.
- **Inversión de Dirección IAX2 (bridge-reversal)**: El bridge ahora actúa como servidor IAX2; Asterisk lo llama mediante AMI `Originate` con `Async: true`, evitando el filtro callno=0 de ASL3.
- **Cliente AMI asíncrono**: Nuevo `ami_client.py` con reconexión automática y exponential backoff.
- **Soporte DTMF**: Envío de DTMF durante llamada para key/unkey del nodo ASL (implementado inmediato, no futuro).
- **Overhaul de seguridad**: Eliminación de credenciales AMI hardcodeadas, `config/local.php` obligatorio, SRI en todos los CDN.
- **Rate limiting**: Middleware RateLimiter aplicado a todos los endpoints API (12+ endpoints).
- **Roles de usuario**: Sistema admin/user con control de acceso en acciones sensibles.
- **Protección CSRF**: Tokens por sesión con validación timing-safe en todos los formularios.
- **Panel admin**: Nuevo `/admin.php` con gestión de usuarios (crear/eliminar/promover) e info del sistema.
- **Health check**: Nuevo endpoint `/api/health.php` (30 req/min, modo degradado en fallo DB).
- **Node whitelist**: Lista configurable de nodos permitidos para connect/disconnect.
- **Rate limit whitelist**: IPs de confianza exentas de rate limiting.
- **PHPUnit scaffold**: `phpunit.xml.dist` + tests de Auth e infraestructura.

### 🔧 Corregido
- IAX2 mini frames: Corrección de ACK innecesario en mini frames de voz (fire-and-forget).
- IAX2 seqno tracking: `iseqno` ahora se actualiza condicionalmente, no se copia ciegamente.
- Código muerto: Eliminados `ami/connect.php` y `ami/disconnect.php` vacíos.
- `declare(strict_types=1)` añadido a 13 archivos PHP faltantes.
- Refactor de sesiones: Todo acceso a `$_SESSION` centralizado mediante métodos de `Auth`.

---

# [0.3.1] - 2026-04-27

## ✨ Entorno Local y Docker

### 📡 Añadido
- **Entorno Local (Docker)**: Soporte completo para desarrollo local mediante Docker Compose, sin necesidad de un nodo AllStarLink físico.
- **Mock de Comandos**: Script simulador de `chilemon-rpt` para emular actividad RX/TX, nodos conectados y estadísticas en entornos Windows/Mac/Linux.
- **Documentación Bilingüe**: Actualización de los `README` (Inglés y Español) integrando los pasos para arrancar y probar el contenedor.

---

# [0.3.0] - 2026-03-21

## ✨ Integración de Favoritos y Simplificación (v0.3.x)

Esta actualización marca la integración total del sistema de favoritos y la optimización radical de la experiencia de instalación para usuarios finales.

### 📡 Añadido
- **Favoritos en Dashboard**: Ahora los nodos favoritos muestran una **estrella amarilla** y su **Alias personalizado** directamente en la tabla principal.
- **Toggle Rápido de Favoritos**: Nuevo botón en la columna de acciones para agregar o quitar favoritos con un solo clic, sin abrir paneles adicionales.
- **Instalación "Un Solo Paso"**: Documentación actualizada con un comando único de `git clone` y ejecución automática para usuarios no técnicos.
- **Refresco Inteligente**: El sistema de actualización en tiempo real (SSE) ahora refresca automáticamente el estado de favoritos y los alias si cambian.

### 🔧 Corregido
- **Sincronización de Nombres**: Se corrigió el problema donde los alias de favoritos no se mostraban en la carga inicial de la página.
- **Consistencia de UI**: Los botones de acción ahora tienen títulos (tooltips) claros para facilitar el uso a nuevos operadores.

---

# [0.2.3] - 2026-03-20

## ✨ Novedades v0.2.x (Dashboard Activo)

Esta actualización transforma el Dashboard de una vista estática a un centro de monitoreo vivo y robusto.

### 📡 Añadido
- **Monitoreo en Tiempo Real**: Indicadores visuales de **RX (Verde)** y **TX (Rojo)** que parpadean según la actividad del nodo.
- **Soporte EchoLink Nativo**: El Dashboard ahora reconoce y procesa conexiones de la red EchoLink (Prefijos 8 o 3 automáticos).
- **Limpieza de Prefijos**: La tabla de nodos ahora es más legible, eliminando prefijos técnicos de AllStarLink (`T`, `C`, `M`).
- **Instalador v0.2.3**: Nuevo proceso de instalación automatizada (`bash install/install_chilemon.sh`) con configuración de permisos de DB y wrapper robusto.

### 🔧 Corregido
- **Compatibilidad PHP 8.2+**: Arreglado el error de `ob_implicit_flush` que congelaba el refresco del Dashboard.
- **Wrapper Seguro**: Limpieza de parámetros (`tr -d "'\""`) para evitar fallos de ejecución desde PHP.
- **Parser de Tiempo**: Ahora se procesan correctamente las estadísticas con milisegundos de ASL3.
- **Estabilidad DB**: Corrección de bloqueos de SQLite mediante limpieza manual de archivos journal.

---

# [0.1.0] - 2026-03-13

## 🚀 Primer release funcional

Primera versión pública de ChileMon.

Este release introduce el dashboard inicial para monitoreo y control de nodos AllStarLink.

---

## ✨ Añadido

- Dashboard web para monitoreo de nodos AllStarLink
- Visualización de nodos conectados mediante `rpt nodes`
- Lectura de estadísticas del nodo mediante `rpt stats`
- Conexión de nodos remotos desde el dashboard
- Desconexión de nodos remotos desde el dashboard
- Visualización de red de nodos enlazados mediante modal
- Sistema de autenticación de usuarios
- Gestión de nodos favoritos
- Registro de actividad reciente
- Instalador automático para sistemas ASL3
- Wrapper seguro `chilemon-rpt` para ejecución controlada de comandos Asterisk
- Base de datos SQLite para almacenamiento local
- Interfaz moderna basada en Bootstrap

---

## 🔐 Seguridad

- Uso de wrapper seguro para comandos `rpt`
- Restricción de ejecución mediante sudo para usuario `www-data`
- Protección básica de autenticación

---

## ⚙ Instalación

- Script de instalación automática `install_chilemon.sh`
- Configuración automática de Apache
- Inicialización automática de base SQLite
- Creación de usuario administrador

---

## 📌 Notas

ChileMon está inspirado en el concepto de **Supermon**, pero implementado con una arquitectura moderna y modular.

Este proyecto **no modifica ni reemplaza Supermon**, y puede coexistir con instalaciones existentes de AllStarLink.

---

## 🔮 Próximas mejoras

- Indicadores de actividad RX / TX en tiempo real
- Mejoras visuales en el dashboard
- Optimización de refresco automático
- Eventos extendidos del nodo