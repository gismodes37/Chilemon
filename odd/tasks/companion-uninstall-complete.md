# Complete companion uninstaller cleanup

Branch: `main` — Delivery: work-unit commits.
Test runner: `python -m pytest tests/ -q`

Goal: the uninstaller must leave no companion code or autostart entry behind,
regardless of whether the companion was installed from the dashboard download
(`~/.chilemon/src/`) or manually from the repository.

## Specs

**S1 — Autostart entries pointing to repository paths are removed.** The
uninstaller currently removes the scheduled task and HKCU Run value by name,
but if the autostart entry points to a repository path (e.g.
`C:\www\chilemon\companion\autostart-companion.bat`), that entry must also be
detected and removed. Detection: any Run value or scheduled task whose command
line contains `companion` and `autostart` or `start-companion`.

**S2 — Repository companion code is reported, not deleted.** The uninstaller
must NOT delete files under a git repository (the user may have uncommitted
work). Instead, it reports the repository path and suggests `git pull` or
manual removal. This keeps the uninstaller safe for community users who clone
the repo for development.

**S3 — Post-uninstall verification covers all autostart locations.** After
removal, verification must check: scheduled task, HKCU Run values matching
companion patterns, Startup shortcut, and any remaining process on port 9093.

**S4 — Reinstall after uninstall always uses fresh code.** The dashboard
installer already copies to `~/.chilemon/src/`. After a complete uninstall,
a fresh install must work without manual cleanup. The installer should warn
if it detects a stale autostart entry pointing elsewhere.

## Tasks

| ID | Specs | Route | Status | Commit |
|----|-------|-------|--------|--------|
| T1 | S1, S3 | inline | pending | |
| T2 | S2 | inline | pending | |
| T3 | S4 | inline | pending | |
| T4 | all | tests | pending | |

## Log

**L1 — original request (verbatim)**

> hay un archivo en setings del dashboard que te permite desinstalar el companion yo lo use antes de bajar el nuevo y no funciono, no se si ese archivo necesita ser vejorado para que haga una limpieza total del companion

> si por favor, de esa manera cada vez que alguien instale o reinstale no tenga problemas, chilemon es comunitario no solo para mi
