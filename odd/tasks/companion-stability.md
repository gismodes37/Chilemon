# Companion Stability — mic-selection integrity + mandatory runtime backups

Branch: main (work-unit commits). Delivery: push to origin/main so the dashboard updater activates, then deploy to the Windows runtime with the new backup script. Runner: `node tests/js/<file>.test.js` and `python -m pytest tests/ -q`.

## Specs

### S1 — A stale companion echo can never revert the operator's device selection

Incident evidence (verbatim from `C:\Users\gismo\.chilemon\companion.log`, 2026-12-18):

- `12:37:54 [INFO] companion.audio: Audio devices selected from dashboard: input=Auriculares con micrófono (KSP4 output=Auriculares (KSP4010)`
- `12:37:55 [INFO] companion.audio: Using input device: 2: [MME] 'Auriculares con micrófono (KSP4' in=1 out=0`
- `12:38:34 [INFO] companion.audio: Audio devices selected from dashboard: input=Micrófono (High Definition Audi output=Auriculares (KSP4010)`

Requirements:

1. An `audio_device_list` message (fresh or stale) must never overwrite the operator's input/output selection held by `PTTWidget`; it only feeds the dropdown inventory. The selection changes solely through `setAudioDevices`.
2. A `select` sent on (re)connect must read the persisted localStorage choice at send time, so a newer choice made by another tab wins over this instance's stale memory.
3. Explicit selection stays exact: no fallback, no probe, no hardcoded device names (invariant from `0f77115`).
4. Existing replay semantics stay pinned by `tests/js/ptt-reconnect-replay.test.js`: saved settings are sent once per page instance and again only when changed while offline.

### S2 — Every companion modification gets a local safety backup automatically

User requirement verbatim: "cualquier modificacion al sistema que involucre el companion, backup de seguridad"

1. `bin/deploy_companion.py` deploys repo `companion/` and `app/` Python files to `C:\Users\gismo\.chilemon\src` in this order: validate sources (in-memory byte-compile) → snapshot the runtime tree to `C:\Users\gismo\.chilemon\backups\companion\<UTC-timestamp>\` → copy → hash-verify → restart the companion process → health check (TCP 9093 accepts and the process stays alive).
2. If any step after the snapshot fails: restore the snapshot, restart the companion, print the failing step, exit non-zero.
3. `--restore [TIMESTAMP]` restores a snapshot (default: latest) and restarts; `--list` prints snapshots; `--keep N` prunes older snapshots (default 10).
4. The script never modifies `config.toml` or `companion.log`.
5. Unit tests run against temp directories and never touch the live runtime.

### S3 — Documentation and changelog

1. `CHANGELOG.md` `[Unreleased]` documents the selection-integrity fix and the deploy/backup command.
2. `docs/companion.md` and `docs/companion_ES.md` document `bin/deploy_companion.py` as the required way to modify the installed companion.

## Tasks

- T1 (S1) inline — RED `tests/js/ptt-audio-device-selection-truth.test.js` failed with `'Micrófono (High Definition Audi' !== 'Auriculares con micrófono (KSP4'` (exact incident reproduction); GREEN after `_handleAudioDeviceList` stopped adopting `msg.input`/`msg.output` and `_sendAudioDeviceSelection` started reading localStorage via `_readPersistedDevice`. All 16 `tests/js/*.test.js` pass. Status: complete.
- T2 (S2) inline — RED/GREEN `tests/companion/deploy_backup_test.py` (17 tests: validate, copy scope, verify corruption/missing, snapshot roundtrip, logs/pycache exclusion, list/prune) plus `bin/deploy_companion.py`. Status: complete.
- T3 (S1, S2, S3) inline — full suites, docs, work-unit commit, push to origin/main, live deploy via the new script with health check. Status: in progress.

## Log

L1 (2026-12-18, user): "bien el TX sigue igual no sale y no hay visualizador de TX"

L2 (2026-12-18, user): "Una vez solucionado este problema, vamos ha realizar una copia del companion de seguridad en local, cualquier modificacion al sistema que involucre el companion, backup de seguridad. No podemos seguir repitiendo este probleba a cada rato. para el lanzamiento del video de presentacion fallo todo, ahora estoy tratando de subir un video de instalacion con un companion que dejo de funcionar. al parecer ese es nuestro talon de aquiles"

L3 (2026-12-18, diagnosis): The revert happened on the SAME WS connection (no reconnect between 12:37:54 and 12:38:34). `set_devices` only logs when the value changes, so the OLD input arrived in a second `audio_devices/select`. `scripts.php` busts the JS cache with `?v=time()`, so a stale cached widget is ruled out. Root cause: `_handleAudioDeviceList` adopts `msg.input` from every `audio_device_list`; a list response requested before the 12:37:54 pick was applied still carried `input=Micrófono (High Definition Audi`, rewrote `audioInputDevice` and the dropdown, and the next modal interaction re-sent the poisoned value. Deployed runtime command captured: `"C:\Python314\python.exe" -m companion.main --log-file "C:\Users\gismo\.chilemon\companion.log"` with cwd `C:\Users\gismo\.chilemon\src`.

L4 (2026-12-18, T1): RED observed — `node tests/js/ptt-audio-device-selection-truth.test.js` failed at the stale-echo assertion with the exact dead-mic value. GREEN after the widget fix; all 16 JS test files pass; `node --check public/assets/js/ptt-widget.js` clean.

L5 (2026-12-18, T2): `python -m pytest tests/companion/deploy_backup_test.py -q` → `17 passed`. Full suite: `439 passed, 1 skipped, 5 failed` — the 5 failures are the documented pre-existing ones (`webrtc_secrets_test` ×2 bash unbound variable, `activity_limit_test`, `map_quick_actions_test` ×2 button classes). `python -m compileall -q bin/deploy_companion.py companion` clean.
