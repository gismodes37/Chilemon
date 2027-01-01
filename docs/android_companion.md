# Android Companion (APK)

Native Android app that gives the phone **radio audio**, as an alternative to
the Windows Companion. It is a **thin WebSocket client** for the Pi's `/ws`
bridge: it does not implement IAX2 or talk to Asterisk directly. The Pi does all
the heavy lifting (AMI Originate, IAX2, audio transcoding).

> This feature is **additive**: it does not touch the Windows companion
> (`companion/`) or the browser PTT (`public/assets/js/ptt-widget.js`).

---

## Requirements

1. The **`chilemon-webrtc`** service running on the Pi (port **9091**).
   See `docs/WEBRTC_BRIDGE.md`.
2. The phone on the **same local network** as the Pi (LAN phase).
3. An **authenticated dashboard session** to show the pairing QR (one time only).

> Pairing is one-time: the dashboard renders a QR that carries the host and the
> `/ws` token. Scan it once and the app reconnects on its own afterwards — the PC
> is not needed to use the radio.

---

## Get and install the APK

1. In the dashboard, open the **Companion App** dropdown and pick **Android (APK)**.
   It downloads `chilemon-companion.apk`.
2. Move the file to the phone (direct download, USB, Drive, etc.).
3. Tap the APK. If Android asks, enable **"Install unknown apps"** for the app
   opening it (browser or file manager).
4. Open **ChileMon Companion** and grant the **microphone** permission.

> The dashboard serves the APK from the node itself
> (`public/api/android-download.php`). If the file is missing on the server, the
> button shows a clear message instead of failing.

---

## Pair once (QR) and use

1. Install the APK and open **ChileMon Companion**; grant the **microphone** permission.
2. In the dashboard, open the **Companion App** dropdown →
   **Android: vincular con QR** to show the code, then either:
   - tap **Escanear el código** (scan the code) in the app and accept the one-time **camera** permission, or
   - scan it with the **phone camera** and pick *ChileMon Companion* when Android
     asks which app to open it with (the app then asks for confirmation, because
     a web page could also send such a link).
3. The app saves the host and token and connects automatically; status goes
   *Conectando con…* then *Conectado a…*.
4. Hold **PTT** to transmit; release to listen.

When the Pi has both cable and Wi-Fi on the same network, the QR carries the fixed
address. If its only address comes from the router, the panel warns it may change.

The QR encodes `chilemon://pair?host=<host>&token=<user:hex>`, also registered as
a deep link (`VIEW` + `BROWSABLE` for scheme `chilemon`, host `pair`) so the system
camera can hand it over. The token is
produced by the authenticated dashboard (`public/api/ptt-ws-token.php`); the app
never carries a compiled-in token.

If the phone has no camera, expand **Cargar los datos a mano** in the same modal,
copy **Host** and **Token**, paste them into the app (**Escribir los datos**) and
tap **Guardar y conectar**. To close the session and stop audio, use
**Desconectar** in **Ajustes** (settings). Once paired, the app connects by itself
when opened.

The **PTT** button is built for a touchscreen: it vibrates on press and release,
shows the pressed state, and if an incoming call, the notification shade or
screen-off steals focus it **releases transmission on its own** so the channel is
never left keyed. While there is no
audio call the button reads *Micrófono en pausa* and the app explains why: it
never pretends to transmit.

Audio runs in a **foreground service of type `microphone`**, so it keeps working
with the screen off. Android shows a notification while the service is active.

---

## Connect a node and hear it

Connecting the phone only opens the audio path; to **hear a node** the local node
must be linked to it, exactly like pressing *Connect* in the dashboard.

1. With the app **connected**, tap **Nodos** (nodes) and type the **remote node
   number**.
2. Tap **Enlazar** (link). The app asks the bridge to link it
   (`rpt fun <local> *3<node>`) and only reports success once the bridge has
   **verified** the link with `rpt stats`.
3. Audio from that node now plays on the phone; hold **PTT** to talk into it.
4. Each linked node is listed under **Nodos** with its own **Desconectar**
   button. The app asks for confirmation, because it drops the link for everyone
   using your node, not only your phone. Linking another node adds to the previous
   one; it does not replace it.

If the node is rejected the status line says why: digits-only validation, the
`NODE_WHITELIST` allow-list, Asterisk refusing the command (the AMI user needs
`command` write permission), or a link the bridge could not observe. The app
never claims a link it did not get confirmed.

> The bridge runs as an unprivileged user, so it uses the Asterisk CLI over AMI
> instead of the `chilemon-rpt` wrapper. See the *Node Links* section of
> `docs/WEBRTC_BRIDGE.md`.

---

## Choose where to listen

The button next to *Listening* changes the output without dropping the call:

| Output | When it is offered |
| --- | --- |
| **Speaker** | Always. It is the initial output |
| **Phone at the ear** | On phones, with no wired headphones. The screen turns off near your face |
| **Wired headphones** | When plugged in, by cable or USB. The audio moves to them by itself |
| **Bluetooth** | With a Bluetooth headset with microphone connected to the phone |

The app remembers the choice. Bluetooth has to be picked the first time, because a
watch or a car also counts as Bluetooth audio; after that it is used whenever it is
connected. With Bluetooth you normally talk through the headset microphone too.

To talk with the phone at your ear, press PTT before bringing it close: with the
screen off, the button does not respond.

If the audio does not come out where you expect, the **Audio** line at the end of
**Settings** shows the output requested and the one Android is using.

---

## Language

The app is available in Spanish and English. By default it follows the phone:
Spanish on Spanish phones, English on any other. **Settings → Language** offers
*Automatic*, *Español* and *English*; the choice is remembered and changing it does
not interrupt the audio session.

Texts live in `android/app/src/main/res/values/strings.xml` (English, the fallback)
and `values-es/strings.xml` (Spanish). `StringsTest` fails if one of them is missing
a text.

---

## Uninstall

If the app causes a conflict and you cannot open it, the dashboard provides an
uninstaller:

1. **Settings** → *Desinstalador de la App Companion* → **Android** →
   **Download uninstaller APK**.
2. Install and open `chilemon-companion-uninstall.apk`.
3. The system uninstall dialog appears for **ChileMon Companion**.
4. Confirm **Uninstall**.

The uninstaller deletes nothing else: it only removes the Companion from the
phone.

---

## Build from source

Requires Android Studio (or just the SDK + JDK that Studio installs).

```powershell
$env:JAVA_HOME = "$env:USERPROFILE\.jdks\jbr-21.0.11"
$gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.13-bin\*\gradle-8.13\bin\gradle.bat" | Select-Object -First 1

# Companion
& $gradle.FullName -p android :app:assembleDebug

# Uninstaller
& $gradle.FullName -p android :uninstaller:assembleDebug
```

Outputs:

- `android/app/build/outputs/apk/debug/app-debug.apk`
- `android/uninstaller/build/outputs/apk/debug/uninstaller-debug.apk`

To let the dashboard serve them, copy to:

- `android/release/chilemon-companion.apk`
- `android/release/chilemon-companion-uninstaller.apk`

Development details live in `android/README.md`.

---

## Status and limitations

- **Debug** APK (signed with the debug key): installs and runs for testing. A
  release APK signed with a project keystore is still pending.
- **LAN over `ws://`** (cleartext enabled in the manifest). The remote phase will
  use `wss://` over the Cloudflare tunnel with no port changes.
- Pairing is one-time. Re-pair only if the Pi address changes or the
  `webrtc_secret` is rotated (the old token stops matching).
- Devices without telephony (tablets) play RX on the media stream and Android picks the output; phones use the
  voice-call stream. Both report *No se pudo abrir el audio* if the
  audio engine fails, instead of looking dead.
- The app is ready for Android 16 and installs on Android 8 or later.
- Real audio and Bluetooth need a physical phone and the bridge running; the
  emulator only proves the app installs and launches.
