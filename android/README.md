# ChileMon Companion (Android)

Native Android companion that gives the phone radio audio, as an additive
alternative to the Windows companion. It is a **thin WebSocket client** for the
ChileMon WebRTC bridge `/ws` (port 9091). It does NOT implement IAX2: the Pi
bridge already does AMI Originate + IAX2 to Asterisk and audio transcoding.

This subsystem is isolated: it does not touch `companion/` or the browser PTT.

## Status

Functional slice (foreground + background audio):
- Gradle project (Kotlin, minSdk 26, targetSdk 36, compileSdk 36).
- `net/BridgeClient.kt` — OkHttp WebSocket client (`/ws` JSON protocol).
- `pairing/PairingUri.kt` — parses the dashboard QR payload
  (`chilemon://pair?host=...&token=...`); pure Kotlin, JVM-tested.
- `audio/PcmCodec.kt` — little-endian float32 hex <-> FloatArray, float <-> PCM16.
- `audio/AudioEngine.kt` — AudioRecord (16 kHz mono) TX gated by PTT + AudioTrack
  RX playback; voice-call stream on phones, media stream on tablets without
  telephony.
- `service/PttService.kt` — foreground service (type microphone) owning the WS +
  audio engine, so radio audio keeps running with the screen off.
- `MainActivity.kt` — QR pairing, host/token fields, Connect, PTT hold; requests
  RECORD_AUDIO/CAMERA/POST_NOTIFICATIONS; binds the service.
- `PcmCodecTest.kt`, `PairingUriTest.kt` — JVM unit tests.

Verified so far (this machine): compiles with Gradle 8.13 on JDK 21
(`~/.jdks/jbr-21.0.11`), unit tests pass, `assembleDebug` produces a signed APK
that installs and launches on an API 37 emulator (MainActivity resumed, no
crash).

Not yet: Bluetooth SCO routing, release-key signed APK, live audio against the
Pi bridge (needs a physical device).

## Uninstaller module (`:uninstaller`)

A tiny, dependency-free second app that removes the companion from the phone.
It does the only thing a normal app is allowed to do: fire
`Intent.ACTION_DELETE` for `com.chilemon.companion`, which opens the system
uninstall dialog.

- Source: `android/uninstaller/` (`UninstallActivity.kt`, no AppCompat).
- Package: `com.chilemon.companion.uninstaller`.
- Served by `public/api/android-uninstall-download.php`; the dashboard exposes it
  in **Settings → Desinstalador de la App Companion → Android**.
- If the companion is not installed it shows a toast and closes.
- Verified on the API 37 emulator: with the companion installed, the system
  `com.google.android.packageinstaller/...UninstallerActivity` opens for
  `android.intent.action.DELETE`; without it, no crash.

## Build without the Studio UI (PowerShell)

Android Studio already downloaded the JDK and Gradle this project needs, so you
can build from a terminal:

```powershell
$env:JAVA_HOME = "$env:USERPROFILE\.jdks\jbr-21.0.11"
$gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.13-bin\*\gradle-8.13\bin\gradle.bat" | Select-Object -First 1
& $gradle.FullName -p android :app:assembleDebug
# Uninstaller APK
& $gradle.FullName -p android :uninstaller:assembleDebug
```

- APK output: `android/app/build/outputs/apk/debug/app-debug.apk`
- Uninstaller output: `android/uninstaller/build/outputs/apk/debug/uninstaller-debug.apk`
- Copy them to `android/release/chilemon-companion.apk` and
  `android/release/chilemon-companion-uninstaller.apk` so the dashboard
  endpoints serve them.
- Unit tests only (no device): replace `:app:assembleDebug` with
  `:app:testDebugUnitTest`.

Debug builds are auto-signed with the local debug key, so they install fine for
testing. A release build needs a keystore (next section).

## Install on the phone (sideload)

1. Transfer `chilemon-companion.apk` to the phone (USB, Drive, or download it
   from the dashboard dropdown).
2. Tap the file; if asked, allow "Install unknown apps" for the app opening it.
3. Open **ChileMon Companion**, grant the microphone permission.
4. In the dashboard open **Companion App → Android: vincular con QR**, then scan
   the code either with the app's **Escanear el código** button (own camera screen) or
   with the **phone camera** (Android offers ChileMon Companion because
   `chilemon://pair` is a registered deep link; the app then asks for
   confirmation). Host + token are saved and it connects automatically.
5. Hold **PTT**.
   No camera? Use **Cargar los datos a mano** in the same modal and paste
   host/token, then **Guardar y conectar**.

## Open in Android Studio

1. Open the `android/` folder as a project.
2. On first sync, accept any prompt to upgrade AGP/Gradle (this repo was authored
   without a local Android toolchain, so versions may need one bump to match your
   installed Studio/JDK).
3. Run `:app:testDebugUnitTest` to verify the codec tests.
4. Run the app on an emulator/device.

## Build a sideload APK (release)

1. Create a keystore and wire a `signingConfigs.release` block in
   `app/build.gradle.kts` (keystore stays out of git).
2. `./gradlew :app:assembleRelease`
3. Output: `app/build/outputs/apk/release/app-release.apk` → served by
   `public/api/android-download.php` (T7).

## Connecting

- LAN: host `192.168.1.50` (or `192.168.1.50:9091`) → app calls
  `http://host:9091/ws?token=...`. Cleartext is allowed for LAN in the skeleton
  (`usesCleartextTraffic`); tighten to `wss://` for the remote/Cloudflare phase.
- Token: the `/ws` endpoint requires `?token=<user:hex>` (HMAC). The authenticated
  dashboard generates it and renders the pairing QR; the manual Host/Token fields
  remain as a fallback. Nothing is compiled into the app.
