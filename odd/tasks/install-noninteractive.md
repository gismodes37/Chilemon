# Installer without tmux, without questions

Branch: `main` — Delivery: work-unit commits, one slice per task.
Test runner: `python -m pytest tests -q` (contract tests only; real validation on a Pi).

Goal: the installation stops asking questions and stops depending on `tmux`.
Everything it needs is on the node already; the record of the run lives on disk.

## Specs

**S1 — Zero questions.** The installer must never call `read`. Every value it needs is
detected from the node or has a default. If a required value cannot be detected, it fails
with an actionable message naming the flag that supplies it.
User: "no esta siendo amigable la parte mas importante que es la instalacion".

**S2 — No tmux.** No `tmux new-session`, no alternate screen, no `read _` hold, no
`Ctrl+B [`. The install command must not mention tmux anywhere.
User: "ya perdimos mucho tiempo luchando con tmux".

**S3 — The record survives.** The run writes a log on disk and ends with a short block
(the "ACCESO A CHILEMON" block) that fits one screen; the full summary is written to
`/opt/chilemon/logs/install-summary.txt`.
User: "toda la informacion relevante que se le quiere entregar al nuevo usuario se pierde
en una pantalla congelada sin scroling, solo se alcanzan a ver las ultimas lineas".

**S4 — Survives an SSH drop.** The documented command runs the install as a transient
systemd unit with output appended to a log file, so a dropped connection does not kill it
and the operator reattaches by reading the log. Not by reattaching a terminal multiplexer.

**S5 — Detection, not guessing.** Local node from `/etc/asterisk/rpt.conf` (`[494781]`),
AMI secret from the matching section of `/etc/asterisk/manager.conf` (`secret = ...`),
AMI host/port/user from `manager.conf`, host from the default route, tagline and hub URL
from their existing defaults. Explicit flags override detection.

**S6 — A is not thrown away when B lands.** B replaces the installer with a Go binary and
absorbs the `chilemon-rpt` updater. A must keep the installer as an ordered, idempotent
sequence of steps with no terminal interaction, so B can port the steps rather than
re-invent the ASL3 knowledge.

**S7 — Documentation tells the truth.** Every official doc publishes the command that
actually works; no doc keeps tmux instructions. Contract tests pin the command, the
absence of prompts, and the absence of tmux.

## Tasks

| ID | Specs | Route | Status | Commit |
|----|-------|-------|--------|--------|
| T1 | S1, S5 | inline | pending | — |
| T2 | S2, S4 | inline | pending | — |
| T3 | S3 | inline | pending | — |
| T4 | S7 | inline | pending | — |
| T5 | all | validation on Pi | pending | — |

## Log

**L1 — original request (verbatim)**

> no existe otra forma de hacer el instalador que no sea con tmux?
>
> esta claro que no es lo que se espera

> aunque tenga que aplazar el lanzamiento del sistema, no esta siendo amigable la parte mas importante que es la instalacion
>
> Go serviria para hacer un buen instalador?

> ya perdimos mucho tiempo luchando con tmux

> Yo creo que vamos con A para lanzarlo y B lo hacemos con calma y lo preparamos para subirlo como una actualizacion que cambiara el comportamiento de chilemon, que te parece?

**L2 — decision.** A now, B after launch. B = Go CLI that also replaces the
`chilemon-rpt` updater (`git stash` + `git clean -fd` + `git pull`, parsed through
`STASHED:$rc`), which is the fragile part of the current update path.

**L3 — evidence.** 6 prompts in NEW mode; 4 of them ask for values `detect_server_host`,
`detect_ami_user`, `detect_ami_host`, `detect_ami_port` already read; the node is in
`rpt.conf`; the AMI secret is plaintext in `manager.conf`. `tmux` exists only to hold an
interactive TTY alive and later to keep the banner on screen.
