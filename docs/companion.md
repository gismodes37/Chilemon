# ChileMon Companion — installation, runtime and security

The Companion is a small Python audio app that runs on the operator's PC. It gives the browser a local WebSocket for PTT and audio levels, and an IAX2 link to Asterisk on the Raspberry Pi. This guide explains what gets installed where, how the pieces connect, what security assumptions apply, and whether the dashboard's **Companion App** button can serve as an installer for other users.

> Status: current for `main` after dynamic IAX2 endpoint detection and live audio verification. Items marked **Verify** are contradictory in the repository and must be confirmed on the Pi before being treated as fact.

## Quick path (one action on Windows)

1. On the Pi, run `install/install_chilemon.sh`. It generates a random IAX2 secret and writes it to `config/local.php`.
2. In the dashboard, click **Companion App**. The downloaded `chilemon-companion-install.bat` already contains the Pi address as a starting hint and that secret (base64-encoded); the Companion re-checks the real IAX2 endpoint at startup and after an IP change.
3. On the Windows PC, double-click that file from Downloads. It downloads the companion source from GitHub, installs `numpy`/`sounddevice`/`aiohttp`, validates the config via `companion.install_config`, registers logon autostart and starts the companion. Python 3.11+ and internet access are required; the source ref is `main` unless `CHILEMON_COMPANION_REF` pins another branch or tag.
4. In the dashboard, confirm **Companion Connected**, then press **Reconectar** to open the IAX2 channel. PTT stays explicit: connect a node before keying.

> ⚠️ **Re-run this one-action installer after any Pi reinstall or format.** A fresh install generates a new `iax_companion_secret`; the Windows companion keeps the old `config.toml`, so the AUTHREP is rejected and the call dies with `Call setup timeout (no NEWACK)` — no RX/TX audio even though the dashboard still reports **Companion Connected**. Re-downloading `chilemon-companion-install.bat` from the dashboard rewrites `%USERPROFILE%\.chilemon\config.toml` with the current secret. Restart the companion afterwards.

## What the Companion is

| Piece | Role |
| --- | --- |
| `companion/main.py` | Wires audio, IAX2 session and WebSocket callbacks together. Starts WS → audio → IAX2. |
| `companion/session.py` | IAX2 call lifecycle: `place_call()`, hangup, DTMF, RX watchdog. |
| `companion/audio.py` | PortAudio capture/playback, µ-law codec, level metering, device re-resolution and health checks. |
| `companion/ws_server.py` | Local HTTP/WS server for the browser. |
| `companion/iax2.py` | IAX2 transport, including AUTHREP challenge-response. |

The browser never talks to Asterisk. It talks only to `ws://127.0.0.1:9093/ws`; the Companion owns the UDP/4569 connection to the Pi.

## Installation

### Windows PC

There is **no in-repo Windows installer**. `install/companion/build.bat` checks for Python and PyInstaller, installs `sounddevice`, `aiohttp` and `numpy`, and builds a single file with:

```bat
pyinstaller --onefile --name chilemon-companion ...
```

It then prints manual instructions: copy `dist\chilemon-companion.exe` somewhere, create `%USERPROFILE%\.chilemon\config.toml` yourself, and run the exe with `--config` if the file is not at the default path. SmartScreen may require a manual bypass because the binary is unsigned.

For a source checkout, the one-action installer and the launchers live in the repo:

- `companion/install-companion.bat` — the onboarding entry point. It checks Python, calls `python -m companion.install_config` to find/validate the dashboard download and install it at the default path, then reuses `install-autostart.bat` and `start-companion.bat`. It is idempotent, logs to `%USERPROFILE%\.chilemon\companion-install.log` and propagates failures. `--config PATH` uses an explicit config; `--config-only` stops before autostart/start.
- `companion/install_config.py` — config discovery, validation and placement. It refuses an empty `[peer].password` (auto-discovery learns the Pi IP but never invents the secret) and writes the config with mode 0600 on POSIX.
- `companion/start-companion.bat` — `cd` to the repo, checks whether 9093 is already listening, installs the autostart on the first manual run, resolves an absolute Python path, then runs `python -m companion.main` minimized. A failed spawn is written to `%USERPROFILE%\.chilemon\companion-startup.log` and returns a non-zero exit code. A loose copy (for example in Downloads) opens the Companion installed in `%USERPROFILE%\.chilemon\src`.
- `companion/autostart-companion.bat` — no-argument logon target; calls `start-companion.bat --autostart`.
- `companion/install-autostart.bat` — idempotent registration: checks for the `ChileMon Companion` logon task and creates it when missing. If Windows denies task creation to a standard user, it checks/creates the equivalent `HKCU\...\Run` entry.
- `companion/stop-companion.bat` — finds the PID listening on 9093 and kills it.
- `install/companion/install-firewall.ps1` — optional inbound UDP rule, optionally scoped to the Pi IP.

The configuration search order is `--config`, then `~/.chilemon/config.toml`, then the repo's `companion/config.toml` (`main.py:40-51`). Discovery can rewrite `~/.chilemon/config.toml` with mode `0600` (`main.py:287-339`).

**Audio self-check during install.** The installer runs `python -m companion.audio_check` before registering autostart. It opens input and output once through the same engine a call uses — including the native-rate fallback when a Windows host API (for example WASAPI) rejects 8000 Hz — and prints the devices it chose. When no output stream can be opened, the install exits with an error instead of reporting success. An output that opens but cannot be heard (for example Windows' default digital/HDMI output) is fixed from the dashboard's **Audio** modal by choosing the speakers or headphones.

**Login autostart.** Running `start-companion.bat` once (or `install-autostart.bat` directly) registers `ChileMon Companion` for every logon. The routine is idempotent: it queries the registration first and only creates it when missing. Windows Task Scheduler is preferred; when the user cannot create tasks, the routine falls back to an `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` entry pointing to `autostart-companion.bat` with an absolute path. Both paths call `start-companion.bat --autostart`, where the flag only suppresses the "already running" prompt. A pre-existing Startup shortcut is harmless: if 9093 is already listening, the autostart target exits quietly.

### Updating the installed companion (mandatory backup)

Never copy files into `%USERPROFILE%\.chilemon\src` by hand. Every change to the installed companion goes through:

```bat
python bin/deploy_companion.py
```

It byte-compiles the repo sources in memory, snapshots the current runtime to `%USERPROFILE%\.chilemon\backups\companion\<UTC-timestamp>\`, overwrites the packaged files (`.py`, `.bat`, `.tpl`, `.toml`) from the repo, verifies SHA-256 parity, restarts the companion and waits until port 9093 accepts connections. If any step fails after the snapshot, the snapshot is restored, the companion is restarted and the script exits non-zero naming the failing step. `config.toml`, the logs and `__pycache__` are never touched.

- `--list` — show snapshots (UTC timestamp and file count).
- `--restore [TIMESTAMP]` — restore a snapshot (default: the latest) and restart.
- `--keep N` — snapshots to keep (default 10; older ones are pruned automatically).
- `--no-restart` — copy and verify only, for debugging.

Unit tests: `python -m pytest tests/companion/deploy_backup_test.py -q` (temp directories only; it never touches the live runtime).

### Uninstall

When a user decides to stop using ChileMon, run `companion/uninstall-companion.bat` (or `python -m companion.uninstall`). By default it prints the exact plan, asks for confirmation and then removes the logon task, the `HKCU\...\Run` value, the Startup shortcut, the whole `%USERPROFILE%\.chilemon` directory (config, logs, downloaded `src` and bytecode) and the `%TEMP%\chilemon-install-*` staging directories. A process is stopped only when its command line contains `-m companion.main`; another application listening on port 9093 is reported and left running.

The Windows firewall rule `ChileMon Companion IAX2` is removed directly with `Remove-NetFirewallRule` when the uninstaller runs as administrator. This happens **before** any file is deleted, so a complete uninstall cannot leave the rule behind. Otherwise it does not fail: it prints the exact command to run from an elevated PowerShell.

**Settings** in the dashboard also offers `start-companion.bat` and `stop-companion.bat` for download (`public/api/companion-script.php`, login required). They work from any folder; starting requires the Companion to be installed already.

From the dashboard, open **Settings → Herramientas → Desinstalar Companion** to download `chilemon-companion-uninstall.bat`. That self-contained script downloads the pinned source, prints the `--dry-run` plan, asks for confirmation on the PC and only then removes the data. The dashboard only serves the file: it never authorizes or performs deletion. Run the downloaded `.bat` as Administrator to remove the firewall rule too.

Less invasive alternatives:

- `python -m companion.uninstall --dry-run` — print the exact plan and change nothing.
- `python -m companion.uninstall --keep-config` — keep `config.toml` and the logs, removing only code and autostart. Use this for a reinstall that preserves the paired secret.
- `python -m companion.uninstall --yes` — skip the confirmation prompt for automation.

User-installed pip packages (such as `numpy`, `sounddevice` and `aiohttp`) and the downloaded `.bat` in Downloads are deliberately reported, not deleted: another application may use them. The uninstaller is idempotent and exits non-zero if an autostart entry or a Companion listener still remains.

### Raspberry Pi (server side)

`install/install_chilemon.sh` does the authoritative setup:

- Generates `iax_companion_secret` with `openssl rand -hex 24` and stores it in `config/local.php` (mode `640`).
- The dashboard's `.bat` installer discovers the initial IAX2 host from the download request: the browser-facing `Host` header first, then `SERVER_ADDR`. It writes that address as the `host` hint and records the node's mDNS name as `node_host`; the shipped `companion/config.toml` leaves both empty, so one installer works for any address used to reach a running node.
- Detects the LAN CIDR, falling back to `127.0.0.1/32` if it cannot.
- Writes the `[companion-app]` peer from `install/asterisk/iax-companion.conf`, substituting the secret and the LAN ACL.
- Restricts the peer with `deny=0.0.0.0/0.0.0.0` plus `permit=<LAN>` and scoped `calltokenoptional`.
- Installs the `[radio-companion]` dialplan context with the node number entered during installation, from `install/asterisk/extensions-companion.conf`.
- Grants `www-data` passwordless sudo only for `bin/chilemon-rpt`, which allows `nodes`, `stats`, `connect`, `disconnect` and `git-*`. Destructive system verbs are absent.

The `[radio-companion]` context is installed by the Pi installer itself and is idempotent: re-running the installer preserves an existing context.

### Linux PC alternative

`install/companion/install.sh` installs to `/opt/chilemon/companion`, writes `/etc/chilemon-companion/config.toml` with mode `600`, creates an unprivileged `chilemon-companion` systemd service, injects the peer into Asterisk and installs the `[radio-companion]` context. Configure it with `CHILEMON_IAX_SECRET`, `CHILEMON_LOCAL_NODE`, `CHILEMON_PI_HOST` and `CHILEMON_LAN_ACL`.

## Runtime

### Endpoints and messages

| Direction | Transport | Details |
| --- | --- | --- |
| Browser → Companion | WS `/ws` | `ptt` (`key`/`unkey`), `dtmf`, `call` (`node` or `action:hangup`), `status`, `host` (`hostname` used to reach the dashboard), `volume` (`rx`/`tx`, 0..2, optional `txBoostDb` and `replay`), `audio_devices` (`action: list|select`, `input`/`output` names) |
| Companion → browser | WS `/ws` | `status`, `audio_level` (`rms`, four spectrum bins), `error`, `audio_device_list` (`inputs`/`outputs`, current selection) |
| Health probe | HTTP `GET /health` | `{"status":"ok","peers":N}` |

The WebSocket binds `127.0.0.1:9093` by default. IAX2 uses UDP `4569` to the discovered Pi host.

### Dynamic endpoint detection

The `host` in `config.toml` is a hint, not a contract. A `sendto()` on a UDP socket never proved reachability, so a stale IP could stay configured forever while calls died with `Call setup timeout (no NEWACK)`. Startup, reconnect and the `host` message from the dashboard now resolve candidates and send a small IAX2 REGREQ probe: the address that answers is the one used. Asterisk ignores PING from an unknown peer but answers REGREQ, and the probe never opens a call.

Candidate order: configured host, `[asterisk].node_host` (the node's mDNS name from the generated config), the dashboard hostname, then a bounded scan of the PC's own DHCP subnet (`[discovery].subnet_prefix`, default `/24`). No Pi address is hardcoded and no Pi-side daemon is required. A hostname is never trusted by itself: on a multi-homed node the *replying* IP is used, which avoids the trap where DNS advertises a secondary interface and Asterisk answers from the primary one. The reply is accepted from the probed address or from another address in the same `/24`, and rejected from other subnets so the probe cannot be redirected off-LAN.

A host message that actually changes the endpoint also triggers a full reconnect. `set_endpoint()` closes the stale UDP transport, so without that reconnect a live Companion would stay unregistered until some unrelated failure happened.

**Verify:** a stale host must produce `No IAX2 reply ... scanning local subnet` in `companion.log`, followed by `IAX2 endpoint switched`, and `place_call()` must then report `received > 0`. "Companion Connected" only means the local WebSocket is up; dashboard network activity is not proof of IAX2 audio.

### Call lifecycle

`place_call()` is idempotent: it hangs up any existing call first and derives the caller ID from the local node digits. Hangup sends DTMF `#` first and calls `audio.reset()` so buffered audio does not play after the call ends. `CALL_IDLE_TIMEOUT = 60.0` seconds causes an automatic hangup when no RX audio arrives; the check runs every five seconds. This is why a healthy WS with no active call is normal after a reload — press **Reconectar** to reopen the channel explicitly. Automatic WS reconnects never re-key the repeater.

### Hangup vs node unlink

`linkAndCallNode()` in `public/assets/js/dashboard.js` performs two separate actions: it links the node through `api/connect.php`, then opens the IAX2 call through the local WebSocket. A WS `call` message with `action: "hangup"` only tears down the IAX2 channel; it does **not** unlink the node in `app_rpt`. If the node stays linked, its carrier or telemetry can keep producing audio that sounds like a constant hum. Use the dashboard's disconnect action when finishing a test.

PTT is still a hard transmit gate: `send_audio()` drops every mic frame unless the session is in a call and PTT is active. A hum observed with `ptt=false` is therefore received/node audio, not the Companion transmitting. Live evidence from 2026-11-24: after the endpoint switched to `192.168.0.125`, a call to `54614` reached `received=1911`, `played=1909`, `dropped=0`; a later parrot test on `55553` reached `frames_received=4770` with `ptt=false` and `frames_dropped=0`.

### Audio and device handling

Sample rate is 8 kHz with 160-frame (20 ms) buffers. An empty or unmatched `input_device`/`output_device` follows the real OS default; a numeric ID or a name substring pins a device. Use `python -m companion.main --list-devices` to enumerate them.

On Windows a single device can be exposed once per host API (MME, DirectSound, WASAPI) under the same name, and the host APIs disagree on the sampling rates they accept: WASAPI often rejects 8000 Hz, which would force resampling and add audible imaging noise. Whether the output device is pinned by name or left on **Automático** (the OS default), the opener uses the resolved device's name to try every same-named variant at 8000 Hz first and opens the first one that accepts it natively, so the G.711 audio stays free of resampling. It reopens the chosen device at its native rate and resamples only when no variant accepts 8000 Hz. No device name, index or host API is hardcoded; detection is automatic.

`audio_level` is computed on each microphone callback and marshalled to the event loop with `run_coroutine_threadsafe`. A device can stay open and keep firing callbacks while delivering silence after Windows switches its default input. `check_health()` runs every two seconds and reopens the streams when:

- the freshly resolved device IDs differ from those captured at stream open, or
- input RMS stays below `0.0005` for 15 seconds, or
- an input/output callback stalls for more than three seconds.

A 30-second cooldown prevents a restart loop when the device stays broken. This is what removed the need to hardcode a device name.

### Volume control from the dashboard

The **Audio** modal's RX/TX sliders now send a `volume` message over the local WebSocket. Values are gains from `0` to `2` (`100%` = `1.0`). `PTTWidget` stores them in `localStorage` and replays them once per page load, so a companion started after the page load still receives them. A replay carries `replay: true`: it restores software gain and boost but leaves the Windows speaker level untouched, so connecting a node never forces the OS volume to 100%. Only an explicit slider move changes the OS endpoint.

On Windows, the companion first sets the microphone and speaker endpoint levels through `pycaw` (`companion/windows_volume.py`). This matters because an OS-muted microphone produces all-zero samples that no software gain can amplify. Above 100%, the extra boost comes from guarded gain applied to the PCM samples before µ-law encoding (TX) and before filling the output buffer (RX). At exactly 100% both callbacks keep their original byte path — no allocation, no resampling.

`pycaw` is an optional dependency installed by the dashboard's companion installer. If it is missing or no endpoint is available, the companion logs the fact and falls back to software gain for the full slider range. Volume never changes the 20 ms framing, device probing, jitter buffer, PTT gate or IAX2 session.

### Device selection from the dashboard

The **Audio** modal also offers input and output dropdowns. The companion enumerates the Windows PC's live devices and sends a `audio_device_list` message with `inputs` and `outputs` (`name` plus a human-readable `label`). The dashboard never hardcodes device names or indices. Duplicate names across host APIs are collapsed in favour of the richer variant; the companion still resolves the chosen name dynamically on the next stream start and, for output, prefers a same-named variant that opens at 8000 Hz natively.

Choosing **Automático** sends an empty name and follows the OS default. Any other choice stores the live device name in browser `localStorage` and is applied by the companion under the audio-operation lock. An explicit input is used exactly as chosen: the companion never substitutes another microphone based on a short liveness sample, so the mic you pick is the mic that transmits. Saved settings are sent once per page load and only resent when changed while the companion is offline, so reconnecting to another node never resets the RX level or restarts healthy streams. Streams are restarted only when the choice actually changes and they are already open; changing a device while idle only affects the next call. No `config.toml` file is edited by this flow. When the Audio modal is opened while idle, the companion reinitializes PortAudio before enumerating so devices connected after startup are discovered. This refresh is skipped while a call is active to avoid cutting audio; reopen the modal after the call.

### PTT transmit gate

PTT is a hard transmit gate. Mic frames only reach IAX2 while PTT is held; releasing PTT drops every frame and sends DTMF `#` to force the transmitter off. Closing the dashboard tab or losing the WebSocket also releases PTT immediately. This matters on a half-duplex (`duplex=0`) AllStar node: its VOX keys the transmitter from any audio on the channel, so forwarding mic frames with PTT up would re-key the node and feed a speaker-to-mic loop to the remote end as a constant tone.

The input stream stays open for the whole call so the visualizer keeps working; quiet periods never put the mic to rest. Use headphones: playing received audio through a speaker next to the mic can still cause acoustic feedback while PTT is held.

For a non-technical user, `start-companion.bat` now launches the app minimized and writes diagnostics to `%USERPROFILE%\.chilemon\companion.log` instead of showing a scrolling terminal. Failures before logging is configured are captured in `companion-startup.log`.

## Security assessment

No shipped secret exists: `companion/config.toml` has `password = ""` and `config/app.php` fails closed when `IAX_COMPANION_SECRET` is missing. Tests reject the legacy `chilemon2026` default. The literal still appears in legacy WebRTCBridge test scripts, but those are AMI credentials, not the companion peer.

| Area | Assessment |
| --- | --- |
| IAX2 peer | Random secret per install, LAN-scoped ACL, `deny` all by default. Loopback fallback when no LAN is detected. |
| Local WebSocket | Binds loopback, but sets `Access-Control-Allow-Origin: *` and has **no auth or origin check**. Any page open in the operator's browser can send `ptt`, `call` or `hangup` to `127.0.0.1:9093`. This is the main local exposure. |
| Secret delivery | `companion-download.php` requires a login session and returns HTTP 503 when no secret is configured, but has no rate limit, CSRF check or admin-role check. The response contains the shared IAX2 secret in cleartext TOML. |
| Sudo boundary | `www-data` may only run the allowlisted `chilemon-rpt` wrapper. `system_action.php` rejects every action. |
| Autostart | Runs with the user's own privileges at login, adds no elevation, but makes the local WS available for the whole session. Registered as a logon task when permitted, otherwise as a per-user `Run` entry. |

**Verify:** `install/asterisk/iax-companion.conf` uses `auth=md5` and expects AUTHREP; `docs/HISTORIA_AUDIO_END_TO_END.md` concluded that `auth=none` was required at an earlier point. Current `iax2.py` implements AUTHREP, so confirm the live peer setting on the Pi before changing it.

## Can the "Companion App" button install it for future users?

**Yes — as a one-action Windows installer.** The button (`dashboard.php:169-173`) calls `downloadCompanion()`, which downloads `api/companion-download.php` as `chilemon-companion-install.bat`. The endpoint reads the versioned `companion/installer-template.bat.tpl`, embeds the generated TOML as base64 and the configured repo ref, and serves CRLF batch bytes with an `.bat` attachment name.

On the PC the installer downloads the repository zip from GitHub, extracts only `companion/` and `app/Services/WebRTCBridge/iax2.py` into `%USERPROFILE%\.chilemon\src\`, installs `numpy`/`sounddevice`/`aiohttp` with pip, writes the config to a staging file and delegates validation and placement to the tested `companion.install_config` module. It then reuses the idempotent `install-autostart.bat` and the readiness-checked `start-companion.bat`; it does not create tasks or write the Run key itself.

Remaining considerations:

1. The PC needs internet access for the GitHub download and the pip install. Pin `CHILEMON_COMPANION_REF` to make the source revision reproducible.
2. The installer is a plain batch script, so there is no signed binary or SmartScreen prompt.
3. The endpoint requires a session, but rate limiting, an admin-role check and an origin check remain separate hardening work.

## Troubleshooting checklist

- [ ] `Get-Process python*` shows a companion process; `netstat -ano | findstr :9093` shows a listener.
- [ ] `GET /health` returns `{"status":"ok"}`.
- [ ] Dashboard says **Companion Connected**, not *Companion no detectado*. That message means the WebSocket handshake failed, i.e. no process is listening.
- [ ] After a reboot, `schtasks /query /tn "ChileMon Companion"` or `reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "ChileMon Companion"` shows the autostart registration, and the companion starts without a `pause` window.
- [ ] WS `status` reports `connected: true` for IAX2; press **Reconectar** if `call_active: false`.
- [ ] `audio_level` RMS is clearly above `0.0005`; a near-zero value with live callbacks means a stale silent device, which `check_health()` should reopen.
- [ ] The Pi peer secret matches `config/local.php`; a rotated secret breaks authentication silently.

## Next step

See `HISTORIA_AUDIO_END_TO_END.md` for the measured history of the audio path, and `GUIA_RAPIDA_INSTALACION_CHILEMON.md` for the Pi installation walkthrough. Before relying on the `auth=md5` statement above, verify the live peer on the Pi.
