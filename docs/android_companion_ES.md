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
2. El teléfono en la **misma red local** que el Pi (fase LAN).
3. Un **token** válido para `/ws` (`?token=<usuario:hex>`).

> El emparejamiento automático del token desde el dashboard todavía está
> pendiente; por ahora el token se pega en la app.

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

## Conectar y usar

1. En **Host** poné la IP del Pi, por ejemplo `192.168.1.50` (o `192.168.1.50:9091`).
2. En **Token** pegá el token de `/ws`.
3. Tocá **Connect**. El estado pasa a *connecting…* y luego *connected*.
4. Mantené **PTT** para transmitir; soltá para recibir.

El botón **PTT** está pensado para pantalla táctil: vibra al apretar y soltar,
muestra el estado de pulsado y, si una llamada entrante, la cortina de
notificaciones o el apagado de pantalla te sacan el foco, **suelta la
transmisión solo** para que el canal nunca quede ocupado.

El audio corre en un **servicio en primer plano de tipo `microphone`**, así que
sigue funcionando con la pantalla apagada. Android muestra una notificación
mientras el servicio está activo.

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
$gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.9-bin\*\gradle-8.9\bin\gradle.bat" | Select-Object -First 1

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
- El token se configura a mano hasta completar el emparejamiento desde el
  dashboard.
- Audio real y Bluetooth necesitan un teléfono físico y el puente corriendo; el
  emulador solo valida que la app instala y abre.
