# Companion Android (APK)

App nativa para Android que da **audio de radio en el teléfono**, como
alternativa al Companion de Windows. Es un **cliente WebSocket delgado** del
puente `/ws` del Pi: no implementa IAX2 ni maneja Asterisk. El Pi hace todo el
trabajo pesado (AMI Originate, IAX2, conversión de audio).

> Esta característica es **aditiva**: no toca el Companion de Windows
> (`companion/`) ni el PTT del navegador (`public/assets/js/ptt-widget.js`).

---

## Requisitos

1. El servicio **`chilemon-webrtc`** corriendo en el Pi (puerto **9091**).
   Ver `docs/WEBRTC_BRIDGE_ES.md`.
2. Android 8 o superior, en la **misma red local** que el Pi (fase LAN).
3. Una **sesión autenticada en el dashboard** para mostrar el QR de vinculación
   (una sola vez).

> La vinculación es una vez: el dashboard genera un QR con el host y el token de
> `/ws`. Lo escaneás una vez y la app se reconecta sola después; no necesitás la
> PC para usar la radio.

---

## Obtener e instalar el APK

1. En el dashboard, abrí el desplegable **Companion App** y elegí **Android (APK)**.
   Se descarga `chilemon-companion.apk`.
2. Pasá el archivo al teléfono (descarga directa, cable USB, Drive, etc.).
3. Tocá el APK. Si Android lo pide, habilitá **"Instalar apps desconocidas"**
   para la app que lo abre (navegador o gestor de archivos).
4. Abrí **ChileMon Companion** y concedé el permiso de **micrófono**.

> El dashboard sirve el APK desde el propio nodo (`public/api/android-download.php`).
> Si el archivo no está en el servidor, el botón muestra un mensaje claro en
> lugar de fallar.

---

## Vincular una vez (QR) y usar

1. Instalá el APK y abrí **ChileMon Companion**; concedé el permiso de **micrófono**.
2. En el dashboard, abrí el desplegable **Companion App** →
   **Android: vincular con QR** para mostrar el código, y después:
   - tocá **Escanear el código** en la app y aceptá el permiso de **cámara** (solo para escanear), o
   - escanealo con la **cámara del teléfono** y elegí *ChileMon Companion* cuando
     Android pregunte con qué abrirlo (la app te pide confirmación, porque una
     página web también podría enviar ese link).
3. La app guarda el host y el token, y se conecta sola: el estado pasa a
   *Conectando con…* y luego *Conectado a…*.
4. Mantené **PTT** para transmitir; soltá para recibir.

Si el Pi tiene cable y Wi-Fi en la misma red, el QR entrega la dirección fija. Si
solo tiene una que asigna el router, el panel avisa que podría cambiar.

El QR contiene `chilemon://pair?host=<host>&token=<usuario:hex>` y está registrado
como deep link (`VIEW` + `BROWSABLE` para el esquema `chilemon`, host `pair`) para
que la cámara del sistema lo pueda entregar. El token lo
genera el dashboard autenticado (`public/api/ptt-ws-token.php`); la app nunca
lleva un token compilado adentro.

Si el teléfono no tiene cámara, desplegá **Cargar los datos a mano** en el mismo
modal, copiá **Host** y **Token**, pegalos en la app (**Escribir los datos**) y
tocá **Guardar y conectar**. Para cerrar la sesión y detener el audio, usá
**Desconectar** en **Ajustes**. Si ya está vinculada, la app se conecta sola al
abrirla.

El botón **PTT** está pensado para pantalla táctil: vibra al apretar y soltar,
muestra el estado de pulsado y, si una llamada entrante, la cortina de
notificaciones o el apagado de pantalla te sacan el foco, **suelta la
transmisión solo** para que el canal nunca quede ocupado. Mientras no hay
llamada de audio, el botón muestra *Micrófono en pausa* y la app explica el
motivo: nunca aparenta transmitir.

El audio corre en un **servicio en primer plano de tipo `microphone`**, así que
sigue funcionando con la pantalla apagada. Android muestra una notificación
mientras el servicio está activo.

---

## Conectar un nodo y escucharlo

Conectar la app solo abre el camino de audio; para **escuchar un nodo** el nodo
local tiene que quedar enlazado con él, igual que cuando apretás *Connect* en el
dashboard.

1. Con la app **conectada**, tocá **Nodos** y escribí el **número del nodo
   remoto**.
2. Tocá **Enlazar**. La app le pide al bridge que lo enlace
   (`rpt fun <local> *3<node>`) y solo avisa éxito cuando el bridge **verificó**
   el enlace con `rpt stats`.
3. El audio de ese nodo ya suena en el teléfono; mantené **PTT** apretado para
   hablarle.
4. Cada nodo enlazado aparece en **Nodos** con su botón **Desconectar**. La app
   pide confirmación, porque lo corta para todos los que usan tu nodo, no solo
   para tu teléfono. Enlazar otro nodo no reemplaza al anterior: se suma.

Si el nodo se rechaza, la línea de estado dice por qué: validación de solo
dígitos, la lista `NODE_WHITELIST`, Asterisk negando el comando (el usuario AMI
necesita permiso de escritura `command`) o un enlace que el bridge no pudo
observar. La app nunca muestra un enlace que no le confirmaron.

> El bridge corre como usuario sin privilegios, así que usa la CLI de Asterisk
> por AMI en vez del wrapper `chilemon-rpt`. Ver *Enlace de Nodos* en
> `docs/WEBRTC_BRIDGE_ES.md`.

---

## Elegir por dónde escuchar

El botón junto a *Escuchando* cambia la salida sin cortar la llamada:

| Salida | Cuándo aparece |
| --- | --- |
| **Parlante** | Siempre. Es la salida inicial |
| **Teléfono al oído** | En teléfonos, sin audífonos con cable. La pantalla se apaga al acercarlo a la cara |
| **Audífonos con cable** | Al conectarlos, por cable o USB. El audio pasa a ellos solo |
| **Bluetooth** | Con audífonos Bluetooth con micrófono conectados al teléfono |

La app recuerda la elección. Bluetooth se elige la primera vez, porque un reloj o
el auto también cuentan como audio Bluetooth; después se usa solo cuando está
conectado. Con Bluetooth, normalmente también hablás por el micrófono de los
audífonos.

Para hablar con el teléfono al oído, apretá el PTT antes de acercarlo: con la
pantalla apagada, el botón no responde.

Si el audio no sale por donde esperás, la línea **Audio** al final de **Ajustes**
dice qué salida se pidió y cuál está usando Android.

---

## Idioma

La app está en español e inglés. Por defecto sigue al teléfono: español si el
teléfono está en español, e inglés en cualquier otro caso. En **Ajustes → Idioma**
se elige entre *Automático*, *Español* y *English*; la elección se recuerda y
cambiarla no corta la sesión de audio.

Los textos están en `android/app/src/main/res/values/strings.xml` (inglés, el
idioma de respaldo) y `values-es/strings.xml` (español). `StringsTest` falla si a
uno de los dos le falta un texto.

---

## Desinstalar

Si la app causa algún conflicto y no podés abrirla, el dashboard ofrece un
desinstalador:

1. **Settings** → *Desinstalador de la App Companion* → **Android** →
   **Descargar desinstalador APK**.
2. Instalá y abrí `chilemon-companion-uninstall.apk`.
3. Aparece el diálogo de desinstalación del sistema para **ChileMon Companion**.
4. Confirmá **Desinstalar**.

El desinstalador no borra nada más: solo quita el Companion del teléfono.

---

## Compilar desde el código

Requiere Android Studio (o solo el SDK + JDK que Studio instala).

```powershell
$env:JAVA_HOME = "$env:USERPROFILE\.jdks\jbr-21.0.11"
$gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.13-bin\*\gradle-8.13\bin\gradle.bat" | Select-Object -First 1

# Companion
& $gradle.FullName -p android :app:assembleDebug

# Desinstalador
& $gradle.FullName -p android :uninstaller:assembleDebug
```

Salidas:

- `android/app/build/outputs/apk/debug/app-debug.apk`
- `android/uninstaller/build/outputs/apk/debug/uninstaller-debug.apk`

Para que el dashboard los sirva, copialos a:

- `android/release/chilemon-companion.apk`
- `android/release/chilemon-companion-uninstaller.apk`

El detalle de desarrollo está en `android/README.md`.

---

## Estado y limitaciones

- APK **debug** (firmado con la clave de debug): instala y funciona para probar.
  Un APK de release firmado con keystore propio queda pendiente.
- Transporte **LAN con `ws://`** (cleartext habilitado en el manifiesto). La fase
  remota usará `wss://` sobre el túnel de Cloudflare, sin cambios de puertos.
- La vinculación es una sola vez. Volvé a vincular solo si cambia la dirección
  del Pi o se rota `webrtc_secret` (el token viejo deja de coincidir).
- Los dispositivos sin telefonía (tablets) reproducen el RX por el stream de
  multimedia y Android decide la salida; los teléfonos usan el de llamada. Ambos muestran *No se pudo
  abrir el audio* si el motor de audio falla, en vez de quedar mudos.
- La app está preparada para Android 16 y se instala desde Android 8.
- Audio real y Bluetooth necesitan un teléfono físico y el puente corriendo; el
  emulador solo valida que la app instala y abre.
