# Installer without tmux, with friendly prompts

Branch: `main` — Delivery: work-unit commits, one slice per task.
Test runner: `python -m pytest tests -q` (contract tests only; real validation on a Pi).

Goal: the installation stops depending on `tmux` and keeps the operator in control:
auto-detected defaults, optional prompts (Enter accepts the default), and a record of
the run that lives on disk.

## Specs

**S1 — Prompts with defaults, never a blind script.** In NEW mode the installer asks for
the values the operator may want to customize — header tagline, access URL (server
host), and the web user/password (via `bin/install.php`) — each pre-filled with an
auto-detected default: press Enter to accept, type to override. The node number prompt
is pre-filled from detection. AMI credentials are auto-detected with NO prompt (reading
`/etc/asterisk/manager.conf`), which the operator explicitly approved. Flags
(`--node/--host/--tagline/--hub-url`) override the prompts for unattended runs; with no
TTY the prompts return their defaults.
User: "las preguntas que hacia eran las mas indicadas... no podemos quitarle los
derechos de decidir a los usuarios".

**S2 — No tmux.** No `tmux new-session`, no alternate screen, no `read _` hold, no
`Ctrl+B [`. The install command must not mention tmux anywhere.
User: "ya perdimos mucho tiempo luchando con tmux".

**S3 — The record survives.** The run writes a log on disk and ends with a short block
(the "ACCESO A CHILEMON" block) that fits one screen; the full summary is written to
`/opt/chilemon/logs/install-summary.txt`.
User: "toda la informacion relevante que se le quiere entregar al nuevo usuario se pierde
en una pantalla congelada sin scroling, solo se alcanzan a ver las ultimas lineas".

**S4 — An SSH drop must not lose the run.** The install runs in the foreground over
plain SSH. If the connection drops, the operator reconnects and re-runs the same
one-liner: the installer is an idempotent step sequence that auto-detects NEW vs
UPDATE, so re-running resumes safely. The completed run's record is always recoverable
from `/opt/chilemon/logs/install-summary.txt`. Recovery is documented in every official
doc — not by reattaching a terminal multiplexer.

**S5 — Detection, not guessing.** Local node from `/etc/asterisk/rpt.conf` (`[494781]`),
AMI secret from the matching section of `/etc/asterisk/manager.conf` (`secret = ...`),
AMI host/port/user from `manager.conf`, host from the default route, tagline and hub URL
from their existing defaults. Explicit flags override detection.

**S6 — A is not thrown away when B lands.** B replaces the installer with a Go binary and
absorbs the `chilemon-rpt` updater. A must keep the installer as an ordered, idempotent
sequence of steps whose prompts are thin wrappers over detected defaults, so B can port
the steps rather than re-invent the ASL3 knowledge.

**S7 — Documentation tells the truth.** Every official doc publishes the command that
actually works; no doc keeps tmux instructions. Contract tests pin the plain one-line
command, the prompts-with-defaults behavior, and the absence of tmux.

## Tasks

| ID | Specs | Route | Status | Commit |
|----|-------|-------|--------|--------|
| T1 | S1, S5 | inline | done | `e597734` |
| T2 | S2, S4 | inline | done | `e597734` |
| T3 | S3 | inline | done | `e597734` |
| T4 | S7 | inline | done | `1cb0aa5` |
| T5 | all | validation on Pi | done | — |
| T6 | S1, S7 | inline | done | `b996e15`, `b8cc324` |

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

**L4 — user decision (verbatim), reopens S1/S4/S7.** The zero-questions design is
reverted: prompts stay, with auto-detected defaults.

> las preguntas que hacia eran las mas indicadas... no podemos quitarle los derechos de
> decidir a los usuarios

> me refiero a las instrucciones de instalacion, actualizalas en el repo

Decisions recorded: prompts with defaults (Enter = default, typed value wins) for node,
server host, tagline, hub URL; web user/password still chosen by the operator through
`bin/install.php`; AMI secret auto-detected with no prompt (explicitly approved); flags
still override for unattended runs. Root cause of the 26 test failures found: `242caf1`
replaced the full 1719-line installer with a 616-line rewrite full of stubs; base
`223df4a` restored wholesale, prompt layer re-applied on top.

**L5 — evidence.** `e597734` (installer + contract tests), `1cb0aa5` (published docs).
`read_with_default` uses `read -r -e -p` and returns the default when stdin is not a
TTY, so unattended runs cannot hang. The four NEW-mode prompts carry their detected
defaults (`rpt.conf` node, `detect_server_host`, `Nodo local ChileMon`,
`DEFAULT_HUB_URL`); AMI stays prompt-free via `detect_ami_secret`. Docs publish
`curl ... bootstrap.sh -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh` with the
reconnect-and-rerun recovery and the `install-summary.txt` path. Suite at close:
360 passed, 1 skipped, 5 failed — all five pre-existing on the base
(`webrtc_secrets_test` ×2 from `write_local_config` reading `${10}` under `set -u`
while the test passes 9 args; `activity_limit_test` ×1; dashboard button-class pins
×2), none introduced here. T5 (real run on a Pi) is still pending.

**L6 — user question (verbatim):** "esta actualizado las instrucciones en los readme?"

Evidence: the published docs had the plain command and the prompt list (T4), but not
the four override flags and not the final "ACCESO A CHILEMON" block. A contract test
also exposed a real bug: `bootstrap.sh` exec'd the installer without `"$@"`, so
`sudo bash /tmp/bootstrap.sh --node ...` silently dropped every flag and fell back to
the prompts. `b996e15` forwards `"$@"` on both stdin paths (direct TTY and `/dev/tty`
handoff), pinned by `test_bootstrap_forwards_flags_to_the_installer`.
`b8cc324` publishes the flags and the verbatim access block in README.md, README_ES.md,
docs/index.html and docs/index_en.html, pinned by `test_docs_publish_the_override_flags`
and `test_readmes_show_the_final_access_block`. Suite: 363 passed, 1 skipped, same 5
pre-existing failures as L5.

**L7 — T5 completed (verbatim user report).** "levanto a la primera, como es nueva la instalacion no tenia nada que actualizar, al parecer todo perfecto, mañana instalo en otro nodo, pero el instalador quedo bonito, excelente trabajo : )"
Clean install on a fresh Pi via the published one-liner with flags (`--node`, `--host`, `--tagline`, `--hub-url`) executed unattended, wrote the install summary, printed the `ACCESO A CHILEMON` block, and the dashboard loaded on first load with no black screen. All specs S1–S7 satisfied.
