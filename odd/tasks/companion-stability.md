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

### S4 — The PTT/TX chain must be diagnosable from companion.log in one test

Incident evidence (user probe 2026-12-18, verbatim from `C:\Users\gismo\.chilemon\companion.log`):

- `13:41:48 ... Audio devices selected from dashboard: input=Automático output=Auriculares (KSP4010)`
- `13:41:57 ... Automatic mic locked to 1: [MME] 'Micrófono (High Definition Audi' in=2 out=0 after 10 speech frames`

The auto-lock counter only advances while `session.ptt_active` is True (`audio.py:950-965`), so that line proves the whole front of the chain worked during the user's PTT hold: widget `ptt key` arrived, `ptt_key` passed its guard, the mic captured speech. The user reports no TX with every input device ("Probe con todas la versiones disponibles de entrada de audio... y ninguna me da salida") while RX works. The user's HD mic is an independent microphone connected to the PC and worked all previous week — it is not dead.

Requirements:

1. `CompanionSession.ptt_key` logs one WARNING when its guard refuses (`PTT key ignored: ...`) and one INFO when it keys, including the `send_dtmf("*")` result.
2. The first voice frame accepted by `send_audio` after a key logs one INFO (`TX voice flowing...`); frames refused by IAX2 while keyed are counted and the first refusal logs once.
3. `ptt_unkey` (and remote disconnect while keyed) logs one INFO summary with sent/refused frame counts for that key period.
4. Normal not-keyed frames stay silent (listening is expected silence; no log spam).
5. Existing gate semantics stay pinned by `tests/companion/ptt_audio_gate_test.py`: no frame leaves unless `_session`, `_in_call` and `ptt_active` all hold.

### S3 — Documentation and changelog

1. `CHANGELOG.md` `[Unreleased]` documents the selection-integrity fix and the deploy/backup command.
2. `docs/companion.md` and `docs/companion_ES.md` document `bin/deploy_companion.py` as the required way to modify the installed companion.

## Tasks

- T1 (S1) inline — RED `tests/js/ptt-audio-device-selection-truth.test.js` failed with `'Micrófono (High Definition Audi' !== 'Auriculares con micrófono (KSP4'` (exact incident reproduction); GREEN after `_handleAudioDeviceList` stopped adopting `msg.input`/`msg.output` and `_sendAudioDeviceSelection` started reading localStorage via `_readPersistedDevice`. All 16 `tests/js/*.test.js` pass. Status: complete.
- T2 (S2) inline — RED/GREEN `tests/companion/deploy_backup_test.py` (17 tests: validate, copy scope, verify corruption/missing, snapshot roundtrip, logs/pycache exclusion, list/prune) plus `bin/deploy_companion.py`. Status: complete.
- T3 (S1, S2, S3) inline — full suites (`439 passed, 1 skipped`; the 5 failures are the documented pre-existing ones), docs ES/EN + changelog, work-unit commits `afe1d39` (fix) and `c160223` (feat) pushed to origin/main (updater activates), first live deploy via `bin/deploy_companion.py`: validate 25 sources → baseline snapshot `20261218-161557` (25 files) → 34 files copied and SHA-256 verified → restart pid 14128 → healthy on port 9093 → `All components started - ready`. Status: complete.
- T4 (S4) inline — RED `tests/companion/ptt_tx_observability_test.py` (6 failed, 1 trivial pass), GREEN in `companion/session.py` (class-level TX counters, `PTT keyed (DTMF * sent=...)`, `TX voice flowing`, one-shot `TX voice refused`, `PTT unkeyed: N frames sent, M refused`, disconnect summary). 446 passed total (same 5 documented pre-existing failures), compileall clean, commit `a600470` pushed to origin/main, deployed via `bin/deploy_companion.py` (snapshot `20261218-170459`, 34 files verified, pid 25560 healthy). Local WS self-test against the live companion PROVED the whole chain: `PTT keyed (DTMF * sent=True)` → `TX voice flowing: first frame handed to IAX2` → `PTT unkeyed: 300 frames sent, 0 refused` (6 s hold, HD mic input). The companion transmits; any remaining no-TX is downstream (Pi/Asterisk/parrot). Status: complete.

## Log

L1 (2026-12-18, user): "bien el TX sigue igual no sale y no hay visualizador de TX"

L2 (2026-12-18, user): "Una vez solucionado este problema, vamos ha realizar una copia del companion de seguridad en local, cualquier modificacion al sistema que involucre el companion, backup de seguridad. No podemos seguir repitiendo este probleba a cada rato. para el lanzamiento del video de presentacion fallo todo, ahora estoy tratando de subir un video de instalacion con un companion que dejo de funcionar. al parecer ese es nuestro talon de aquiles"

L3 (2026-12-18, diagnosis): The revert happened on the SAME WS connection (no reconnect between 12:37:54 and 12:38:34). `set_devices` only logs when the value changes, so the OLD input arrived in a second `audio_devices/select`. `scripts.php` busts the JS cache with `?v=time()`, so a stale cached widget is ruled out. Root cause: `_handleAudioDeviceList` adopts `msg.input` from every `audio_device_list`; a list response requested before the 12:37:54 pick was applied still carried `input=Micrófono (High Definition Audi`, rewrote `audioInputDevice` and the dropdown, and the next modal interaction re-sent the poisoned value. Deployed runtime command captured: `"C:\Python314\python.exe" -m companion.main --log-file "C:\Users\gismo\.chilemon\companion.log"` with cwd `C:\Users\gismo\.chilemon\src`.

L4 (2026-12-18, T1): RED observed — `node tests/js/ptt-audio-device-selection-truth.test.js` failed at the stale-echo assertion with the exact dead-mic value. GREEN after the widget fix; all 16 JS test files pass; `node --check public/assets/js/ptt-widget.js` clean.

L5 (2026-12-18, T2): `python -m pytest tests/companion/deploy_backup_test.py -q` → `17 passed`. Full suite: `439 passed, 1 skipped, 5 failed` — the 5 failures are the documented pre-existing ones (`webrtc_secrets_test` ×2 bash unbound variable, `activity_limit_test`, `map_quick_actions_test` ×2 button classes). `python -m compileall -q bin/deploy_companion.py companion` clean.

L6 (2026-12-18, T3): Commits `afe1d39` (widget fix) and `c160223` (deploy tooling) pushed to origin/main. First live run of `python bin/deploy_companion.py`: `[1/6] validate 25 sources` → `[2/6] snapshot C:\Users\gismo\.chilemon\backups\companion\20261218-161557` → `[3/6] 34 files` → `[4/6] 34 match` → `[5/6] pid 14128` → `[6/6] healthy on 9093`, exit 0. Log shows `All components started - ready` and the dashboard reconnected by itself. Next step for the user: F5 on the dashboard (JS is cache-busted), pick `MME · Auriculares con micrófono (KSP4` as input, call 55553, hold PTT.

L7 (2026-12-18, user): "Yo uso hig definition por que tengo un microfono independiente conectado al PC, con ese microfono he estado trabajando, toda la semana pasada." — the HD mic is an independent microphone that worked all previous week; it is not dead. Earlier probe report: "Probe con todas la versiones disponibles de entrada de audio para el microfono y ninguna me da salida" — every input device tried (Mice HD, Asignador de sonido Microsoft, Controlador primario DirectSound, WASAPI variant, WDM-KS `Micrófono (HD Audio Microphone)`, `Input ()` which failed to open, Automático) produced no TX while RX worked.

L8 (2026-12-18, diagnosis T4): The log proves the front of the TX chain worked: `13:41:57 Automatic mic locked to 1: [MME] 'Micrófono (High Definition Audi' after 10 speech frames` — that counter only advances while `session.ptt_active` is True (`audio.py:950-965`), so `ptt key` arrived, `ptt_key` passed `_in_call`, and the mic captured speech. No `Cannot send DTMF: not in a call` warning appears, so `IAX2Session.in_call` was True too. `start_call` resets `_voice_format_sent` per call (iax2.py:485), so the VNAK-storm theory is out. Topology (L22): 55553 = AllStarLink parrot `55553.nodes.allstarlink.org` → 173.255.206.217; TX proven on air 10-12 Dec via the BRIDGE path, never yet via the Windows companion path. Remaining unknown: whether `send_voice` actually handed frames to IAX2 (it returns False silently) and what happened after. S4 adds the missing INFO logs.

L9 (2026-12-18, T4 evidence): Deploy `20261218-170459` (pid 25560). Local WS self-test (aiohttp client, `C:\Users\gismo\AppData\Local\Temp\opencode\ptt_selftest.py`, scratch — not committed): call 55553 answered (dest_callno=3317), input `1: [MME] 'Micrófono (High Definition Audi'`, then `PTT keyed (DTMF * sent=True)` → `TX voice flowing: first frame handed to IAX2` → `PTT unkeyed: 300 frames sent, 0 refused` (6 s = 50 fps exactly). Conclusion: the Windows companion sends DTMF `*`, passes every gate and hands all voice frames to IAX2 with zero refusals. The failure, if the parrot still does not echo, is downstream: Pi Asterisk → AllStarLink → 55553 (or the echo return path). Next evidence needed: the user's listening test (hold PTT, speak, listen for parrot echo); if silent, Pi-side inspection (`iax2 show channels` Tx seq during key, `rpt stats` Keyups) requires explicit user authorization for SSH.
