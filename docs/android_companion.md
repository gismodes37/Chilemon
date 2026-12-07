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
3. A valid **token** for `/ws` (`?token=<user:hex>`).

> Automatic token pairing from the dashboard is still pending; for now the token
> is pasted into the app.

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

## Connect and use

1. Set **Host** to the Pi IP, e.g. `192.168.1.50` (or `192.168.1.50:9091`).
2. Paste the `/ws` token into **Token**.
3. Tap **Connect**. Status goes *connecting…* then *connected*.
4. Hold **PTT** to transmit; release to listen.

The **PTT** button is built for a touchscreen: it vibrates on press and release,
shows the pressed state, and if an incoming call, the notification shade or
screen-off steals focus it **releases transmission on its own** so the channel is
never left keyed.

Audio runs in a **foreground service of type `microphone`**, so it keeps working
with the screen off. Android shows a notification while the service is active.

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
$gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.9-bin\*\gradle-8.9\bin\gradle.bat" | Select-Object -First 1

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
- The token is configured manually until dashboard pairing is done.
- Real audio and Bluetooth need a physical phone and the bridge running; the
  emulator only proves the app installs and launches.
