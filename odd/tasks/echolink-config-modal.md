# EchoLink configuration modal

Objective: activate EchoLink on the node from the dashboard. Branch: `feat/echolink-config`. Delivery: `ask-on-risk`.
Tests: `python -m pytest tests/`, `php phpunit.phar`, `node --test tests/js/`.

## Specs

**S1 — Modal.** "crear un modal que nos permita configurar nuestra cuenta de echolink, con un boton en la sección de accesos rapidos".

**S2 — Existing account.** "el futuro usuario deve contar con una cuenta validada que ya este usando, este modal solo deve activar la posibilidad de conectarse a un nodo a travez de chilemon". The callsign must end in `-L` or `-R`. The modal warns about incoming stations, the EchoLink app on the same IP, and UDP 5198/5199.

**S3 — Root scope (approved).** Admin only. The wrapper changes only the account fields of `[el0]` in `echolink.conf` and the `chan_echolink.so` line of `modules.conf`, validates every value, keeps a backup, and never prints or logs the password. No Asterisk restart from the web.

**S4 — Disable.** A button turns EchoLink off without deleting the account data.

**S5 — Unconfirmed connections.** ChileMon warns when a connection does not complete, and recent activity does not record it as a connection.

## Tasks

- [x] T1 (S3, S4) wrapper verbs `echolink-status|save|disable` — inline
- [x] T2 (S1-S4) service, endpoint, modal, docs — inline
- [x] T3 (S5) confirm the link in `connect.php` — inline
- [x] T4 independent verification (high-risk items 2 and 5)
- [x] T5 check on the real node: hot load of the module, login, connection (user)

## Log

- L1 (2027-01-02, user): "Podemos crear un modal que nos permita configurar nuestra cuenta de echolink, con un boton en la sección de accesos rapidos?" — then "sí, avanza con el modal de EchoLink".
- L2: node 61916 reported `0 modules loaded` for echolink; recent activity showed `connect` anyway.
- L3: `chan_echolink` implements `unload_module`, so new settings apply with unload + load instead of a restart. Field limits in the C source: call 11, pwd 15, name/qth/email 31 characters.
- L4: independent verification of `d8575c6` found 7 defects (password ending in `=` truncated, no way to disable while a restart was pending, partial save without `[modules]`, symlink followed when tightening the backup, readable temporary file, dev mock blocking EchoLink, truncated backup on a full disk). All fixed; each one in the wrapper that can be reproduced has a regression test.
- L5: `waitForLink` ignores links marked `C` (connecting) in `rpt nodes` and the stats parser accepts continuation lines. Both formats need confirmation on the real node (T5).
- L6 (2027-01-02, node 61916): hot load, login and EchoLink links confirmed by the user. Station 3459328 linked but was logged `connect_failed`: it took longer than the 6 s wait. `rpt_link.c` confirms the `C` prefix and `rpt_cli.c` the continuation lines. Fix: wait up to 20 s while connecting, show "Conectando…", and let the tracker log only established links.
