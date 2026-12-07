# ChileMon Android Companion

Objective: native Android app ("ChileMon Companion") so radio audio works on the phone as an alternative to the Windows companion, distributed as a sideloaded APK from ChileMon itself (no Play Store). Deliver it as an additive, isolated subsystem — the existing Windows companion and browser PTT must keep working untouched.
Branch: `feature/android-companion` (created from `main` @ 8494a41). Delivery: `ask-on-risk` (default). Test runner: Gradle JVM unit tests for protocol/codec logic; PHPUnit for the PHP endpoint/toggle; instrumented + manual checks for hardware audio/BT.

## Specs

S1 — Native app. The user wants "una app" (a real Android app) as a second companion option for radio audio, alongside the existing Windows one.
S2 — Additive / non-destructive. Verbatim: "para no tener que tocar el actual companion y terminemos arruinando lo que ya funciona." The Android work MUST NOT modify `companion/` or the working browser PTT path (`public/assets/js/ptt-widget.js`). It is a new isolated subsystem.
S3 — Platform toggle. Verbatim: "tener un boton deslizable con la opcion para windows, para android." The dashboard presents a Windows/Android selector in the existing companion download area (`public/views/dashboard.php`, `downloadCompanion()`), each leading to its own download/onboarding.
S4 — Distribution. APK is served from ChileMon itself (sideload), NOT Play Store.
S5 — Network scope. Must work on the local network now; remote via a Cloudflare Tunnel to the Pi is a LATER phase (not this iteration).
S6 — No hardcoding. Host/token/secret must be detected or configured, never compiled-in constants.

S7 — Android uninstaller tool. Verbatim: "prepara para el boton de setings en el dashboard de chilemon un programa o apk, para quitar el companion del telefono, por si causa algun conflicto tener la herramienta de desinstalacion, como en el otro companion." The Settings modal offers an Android uninstaller APK, mirroring the Windows `.bat`: it opens the system uninstall dialog for `com.chilemon.companion`, so the phone can be cleaned even if the companion app itself is unusable.

## Design decision (evidence-backed)

Transport = the existing production WebRTC bridge `/ws` (port 9091, `install/chilemon-webrtc.service`, systemd `Restart=always`). The app is a thin WebSocket+JSON client; it does NOT implement IAX2. The bridge already does HMAC auth, `AMI Originate`, IAX2 to Asterisk, and audio conversion (µ-law ↔ PCM ↔ 16 kHz float32).

`/ws` protocol (JSON text frames):
- client→server: `{"type":"ptt","action":"key"|"unkey"}`, `{"type":"audio_tx","data":"<hex float32 PCM>","rate":16000}`, `{"type":"dtmf","digit":"5"}`, `{"type":"ping"}`
- server→client: `{"type":"audio","data":"<hex float32 PCM>","rate":16000}`, `{"type":"pong"}`, status broadcasts
- auth: `?token=<HMAC>`. `audio_tx` is dropped server-side unless PTT is keyed.
- CAVEAT: browser does NOT use `/ws` today (`ptt-widget.js` only knows `127.0.0.1:9093`), so there is no first-party `/ws` client to copy from — the app is the first real consumer.
- DEPENDENCY: `chilemon-webrtc` bridge must be installed/running on the Pi. Cloudflare remote later rides `wss://` over TCP/443 (no UDP exposure, no Asterisk ACL relaxation).
- OkHttp note: WebSocket URL is given as `http(s)://` (OkHttp upgrades it); `ws://`/`wss://` are normalized to `http(s)://` in `MainActivity.buildWsUrl`.

## Tasks

- T1 | S1,S2 | Scaffold isolated `android/` Gradle project (Kotlin, minSdk 26, targetSdk 34). | route: inline | status: done (walking skeleton grew into the full app; see T2–T6 for build/run evidence)
- T2 | S6 | Bridge `/ws` client: token auth, ptt key/unkey, audio_tx + RX audio framing, ping/pong, status. JVM-testable codec/message layer. | route: inline | status: implemented (BridgeClient + PcmCodec; RX decode wired in PttService) — unverified
- T3 | S1 | Audio I/O: AudioRecord/AudioTrack 16 kHz float32↔PCM16 + hex, PTT as TX gate, audio focus `MODE_IN_COMMUNICATION`, BT SCO (8 kHz narrowband). | route: inline | status: implemented (AudioEngine: capture TX gated by PTT, RX playback, MODE_IN_COMMUNICATION) — BT SCO pending — unverified
- T4 | S1 | Foreground service `type=microphone` (API 34) + `FOREGROUND_SERVICE_MICROPHONE`, `RECORD_AUDIO`, `BLUETOOTH_CONNECT(31+)`; background audio with screen off. | route: inline | status: implemented (PttService FGS type=microphone, notification, owns WS+audio, bound from Activity) — unverified
- T5 | S6 | Onboarding/config: Pi host + WS token acquisition from the authenticated dashboard (no hardcoding); optional local discovery. | route: delegated | status: todo (MVP: host+token entered in-app; dashboard pairing flow pending)
- T6 | S4 | APK build + release signing via local Android Studio (`assembleRelease` + keystore). | route: inline | status: BUILD DONE (debug-signed) — `gradle 8.9` on `~/.jdks/jbr-21.0.11`, `:app:assembleDebug` OK; `android/release/chilemon-companion.apk` (3.58 MB); aapt: `com.chilemon.companion` v0.1.0, minSdk 26, targetSdk 34; `apksigner verify` exit 0 (v2, Android Debug cert); installed on AVD `Medium_Phone_API_37.0`, `MainActivity` top-resumed, process alive, no FATAL EXCEPTION. PENDING: release keystore + signed `assembleRelease` for distribution.
- T7 | S4 | `public/api/android-download.php` serving the APK (auth-guarded, stable `android/release/` path + gradle build-output fallback, JSON error when absent). | route: inline | status: implemented — unverified at runtime
- T8 | S3 | Windows/Android selector in `public/views/dashboard.php` companion area. | route: inline | status: implemented as dropdown (user changed slider→dropdown, L6); Windows item keeps `downloadCompanion()` untouched, Android item calls new `downloadAndroidCompanion()`. PHP lint OK — visual/run unverified
- T9 | S1,S3 | Docs ES/EN + `APP_VERSION` bump + CHANGELOG. | route: inline | status: implemented — `APP_VERSION` 0.4.10→0.5.0; `CHANGELOG.md` [0.5.0] entry; `docs/android_companion.md` + `_ES.md`; feature card + status in `docs/index.html` and `index_en.html`; Android sections in `README.md`/`README_ES.md`; `android/README.md` updated. APK `versionName` aligned to 0.5.0 (rebuilt). php/html unverified in browser.
- T10 | S7 | Android uninstaller: separate `android/uninstaller` module (`ACTION_DELETE` for `com.chilemon.companion`), `public/api/android-uninstall-download.php`, and a Settings-modal entry. | route: inline | status: implemented + build verified — APK 815 KB, versionName 0.5.0, `apksigner` OK; emulator: with companion installed the system `packageinstaller/...UninstallerActivity` opens for `android.intent.action.DELETE`; without it, toast + close, no crash.

## Log

L1 (verbatim): "lo que pasa es que quiero que sea una app, para no tener que tocar el actual companion y terminemos arruinando lo que ya funciona, tener un boton deslizable con la opcion para windows, para android"

L2 (prior constraints, from this thread): APK downloaded from ChileMon itself (sideload), not Play Store; must work on local network, with a Cloudflare tunnel for remote access as a later phase; auto-detection, no hardcoding.

L3 (evidence): bridge is production (systemd `chilemon-webrtc.service`, `/ws` + `/health`, port 9091); dashboard already has companion download UI; no Android toolchain on dev box (no java/gradle/ANDROID_HOME/adb).

L4 (decision): Build route = local Android Studio (user installing it). Scaffolded a walking skeleton in `android/` (build config + `/ws` client + PcmCodec + unit test + minimal UI) while Studio installs. Not compiled in this environment — verified on first Studio sync.

L5: Studio synced with JVM 21 (local.properties/.gradle/.idea present; no app/build yet → not compiled/run). Added audio slice: `AudioEngine` (AudioRecord 16k TX gated by PTT + AudioTrack RX, MODE_IN_COMMUNICATION) and `PttService` (foreground, type microphone, owns WS+audio, bound from Activity); MainActivity now requests RECORD_AUDIO/POST_NOTIFICATIONS, starts+[binds] the service, drives PTT via binder. Manifest declares the service with foregroundServiceType=microphone. Not compiled here — needs device build/run to verify.

L6 (verbatim, requirement change): "actualiza el boton de descarga del companion por uno que se deslice y aparesca la opcion del companion para android" → clarified "un dropdown" → "con mucho cuidado de lo que ya funciona". Dashboard companion button replaced by a Bootstrap dropdown (Windows / Android). Windows item keeps `downloadCompanion()` byte-identical in behaviour; Android item calls new `downloadAndroidCompanion()` hitting new `public/api/android-download.php` (auth-guarded, serves APK from `android/release/chilemon-companion.apk` or latest `app/build/outputs/apk/release/*.apk`; JSON 503 when absent). `companion/` and `ptt-widget.js` untouched; existing `/ws` client tests untouched. Evidence: `php -l` clean on both edited PHP files. Runtime/visual unverified.

L7 (verification, build + run): Found JDK at `C:\Users\gismo\.jdks\jbr-21.0.11` and Gradle 8.9 dist under `~/.gradle/wrapper/dists/gradle-8.9-bin/...`; SDK at `%LOCALAPPDATA%\Android\Sdk` (platforms android-35, build-tools 34/36). `gradle -p android :app:testDebugUnitTest` BUILD SUCCESSFUL (codec tests pass; only AudioTrack ctor deprecation warning). `:app:assembleDebug` BUILD SUCCESSFUL → `app-debug.apk` 3,754,189 bytes, copied to `android/release/chilemon-companion.apk`. `aapt dump badging`: package `com.chilemon.companion`, versionCode 1 / versionName 0.1.0, minSdk 26, targetSdk 34, label "ChileMon Companion". `apksigner verify` exit 0 (v2 scheme, CN=Android Debug). Emulator run on AVD `Medium_Phone_API_37.0`: install Success, `am start` → `topResumedActivity=com.chilemon.companion/.MainActivity`, process alive after 8s, no FATAL EXCEPTION. Caveat: debug APK (debuggable, debug key) → fine for sideload testing; a release keystore (T6 pending) is needed for a production signed APK. Audio TX/RX and BT still need a real device + bridge.

L8 (verbatim, requirement change): "prepara para el boton de setings en el dashboard de chilemon un programa o apk, para quitar el companion del telefono, por si causa algun conflicto tener la herramienta de desinstalacion, como en el otro companion". Implemented as T10: new `android/uninstaller` module (package `com.chilemon.companion.uninstaller`, dependency-free) that fires `Intent.ACTION_DELETE` for `com.chilemon.companion`; new `public/api/android-uninstall-download.php` (auth-guarded, same candidate-path pattern); Settings modal gets an Android item next to the Windows `.bat`. Verified on AVD `Medium_Phone_API_37.0`: companion installed → system `packageinstaller/...UninstallerActivity` opens for `act=android.intent.action.DELETE dat=package:` from the uninstaller uid; companion absent → toast "not installed" + finish, no FATAL. APK in `android/release/chilemon-companion-uninstaller.apk` (815 KB).

L9 (verbatim, requirement change): "al actualizar el repo recuerda versionarlo y documentar esta nueva caracteristica android, creo que merece una tarjeta especial". Implemented: `APP_VERSION` 0.4.10→0.5.0; `CHANGELOG.md` [0.5.0] entry (Companion Android + desinstalador); new `docs/android_companion.md` and `docs/android_companion_ES.md`; special feature card ("Companion Android (APK)", green border + "Nuevo/New" badge) and updated hero/novedades/estado/versión markers in `docs/index.html` and `docs/index_en.html`; Android sections added to `README.md`/`README_ES.md`; `android/README.md` documents the `:uninstaller` module and CLI build; both APKs rebuilt with `versionName=0.5.0`. Repo update planned as work-unit commits on `feature/android-companion`; push remains a user decision.

L10 (execution): Versioned on branch `feature/android-companion` (from `main` @ 8494a41) as two work-unit commits:
- `438f27b feat(android): add native Android companion app and uninstaller` — all of `android/` (app + uninstaller modules, both `android/release/*.apk`), `public/api/android-download.php`, `public/api/android-uninstall-download.php`, and the `public/views/dashboard.php` changes (dropdown + Settings entry). 28 files, 1366 insertions.
- `docs(release): bump to 0.5.0 and document the Android companion` (HEAD of the feature branch; hash shifts on amend) — `config/app.php` version, `CHANGELOG.md`, `README.md`/`README_ES.md`, `docs/android_companion*.md`, `docs/index.html`/`index_en.html`, this feature doc. 9 files, 376 insertions.
Pre-existing untracked files `public/api/log-call.php` and `public/assets/img/Flag_of_Chile2.png` were deliberately left out (not part of this work). RDD assessment per commit: commit 1 = medium/`under_budget` (`review_due:false`), commit 2 = medium/`under_budget` (`review_due:false`); assessed with `--untracked-scope=exclude` to declare the two unrelated untracked files. No auto review triggered; not explicitly requested. Push/PR/merge remain user decisions.
