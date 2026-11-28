# UI audit fixes — impeccable audit of the PHP panel (9/20)

Branch: `fix/ui-audit` (stacked on `fix/docker-dev-env`) · Delivery: one work-unit commit per impeccable command, no push/PR without explicit approval · Runner: dev container (`docker compose up -d --build`) + impeccable detector via CDP; `vendor/bin/phpunit` unavailable (no composer.json)

## Specs

**S1** — `harden`: admin panel must load without `SQLSTATE[HY000]: General error: 1 no such column: node_id`; keyboard focus visible (`:focus-visible`); login labels associated with inputs; no skipped heading levels in dashboard/admin; "Usuarios" stat shows the real count.

**S2** — `colorize`: status badges/text reach WCAG AA (white on `#ffc107` 1.6:1, white on `#0dcaf0` 2.0:1, `#0d6efd` on `#212529` 3.4:1, admin `#bfa233` on blue 3.4:1, login 3.2:1).

**S3** — `typeset`: no functional text below 11px (table badges, spectrum labels, PTT); body text ≥ 12px.

**S4** — `layout`: the fixed PTT widget must not cover the node filter, table actions (desktop) or "Conectar" (mobile).

**S5** — `optimize`: `dashboard.js` / `ptt-widget.js` cacheable (no `?v=time()`); vendors served locally so an offline node keeps styles/icons; Leaflet loaded only when the map is used.

**S6** — `animate`: `prefers-reduced-motion` alternative; no bounce easing.

**S7** — `distill`: remove side-tab stripes and nested cards flagged by the detector.

**S8** — `polish`: final pass; re-run audit.

## Tasks

- `T1` — S1, inline, **done** — admin schema columns, focus ring, login labels, heading levels, user count; RED 7 → GREEN; full suite = baseline (19 pre-existing failures)
- `T2` — S2, inline, **done** — emphasis tokens for outline buttons/text-info, dark badge text, header tints, btn-connect, temp, admin header, login tagline halo, PTT label; detector: 0 contrast failures in light/dark/mobile/admin/login (advisories ≥4.3:1 remain); tests 5 RED on old CSS → GREEN
- `T3` — S3, inline, **done** — table badges/buttons 0.72–0.75rem, PTT 11–12px, spectrum 11px; detector: 0 undersized/tiny text desktop+mobile; floor test RED on old CSS → GREEN
- `T4` — S4, inline, **done** — PTT widget docked as full-width bottom bar; body reserves dock height + 1rem; measured footer gap 15px desktop / 16px mobile, filter + Refrescar now visible; dock test RED on old CSS → GREEN
- `T5` — S5, inline, **done** — Bootstrap 5.3.0 + Icons 1.10.0 self-hosted in public/assets/lib (byte-identical: SRI hashes match the previous CDN integrity attrs; `vendor/` is gitignored, hence `lib/`); filemtime cache keys; Leaflet lazy-loaded on map open with offline message. Browser: 0 external requests on load, icon font loaded, Leaflet undefined until map open, then 4 tiles. Risk: none (same versions, hash-verified)
- `T6` — S6, inline, **done** — bounce easing → expo ease-out; reduced-motion block stops scaling pulses (state kept by color, static PTT glow), modal without scale, admin stat-card hover; row tints kept as feedback. Browser (emulated media): TX badge animation activityPulse → none, bg stays rgb(220,53,69); motion test RED 4 → GREEN. Found: RX badge white on #28a745 3.1:1 → T8
- `T7` — S7, inline, **done** — side stripes removed (section accent moved to heading icon; row stripes redundant with Enlace badge), system-info readouts flattened (4 inner cards → .system-stat), spectrum labels #5d7180 → #8b9aa5 (3.7 → 6.6:1, surfaced once text reached 11px). Detector: 0 side-tab, 0 nested-cards; spectrum grid stripes kept (measuring canvas). Distill test RED 2 → GREEN
- `T8` — S8, inline, **done** — favicon on all layouts (fixes /favicon.ico 404), RX badge #218838, light code color #c2185b, branded ::selection; focus ring fixed: Bootstrap `.btn:focus-visible { outline: 0 }` outranked the rule → `:root :focus-visible`, white ring on navy header, login and admin rings. Verified by real Tab presses: dashboard body 3px #0a58ca, header/admin/login 3px #fff. Final detector: 0 failures dashboard (light/dark, desktop/mobile) and admin; login keeps 3 brand-style findings (cyan gradient, orb glow) as incumbent identity

Route evidence: no Writer trigger (units touch the same `dashboard.css`, so they are not disjoint; each is small).

## Log

**L1** (2026-11-28) — User request after the audit report: "ejecuta todos en orden". Order from the report: harden → colorize → typeset → layout → optimize → animate → distill → polish.

**L2** (2026-11-28) — Verification: baseline before T1 = 19 failing Python tests (installer/bash on Windows + one iax2), JS 35 pass, PHPUnit fatal in `tests/Security/CompanionIdentityTest.php:14` (pre-existing). After T8: same 19 failures, 325 passed; JS 35 pass; `git diff --check` clean. Re-audit 9/20 → 14/20 (`.impeccable/audit/2026-11-28T16-40-22Z__public.md`). Remaining: P2 hex/inline styles to tokens, P3 quick-access colors, P3 login brand style.

**L3** (2026-11-28) — RDD: assess over `9e0b854..3fab8ef` = high / `review_due`. User granted review; START stopped with `lens_context_budget_exceeded` (21 files, 678 lines; minified Bootstrap in T5 is the likely cause). No authority created. Next: review as smaller candidates or skip — user decision. No push/PR.

**L4** (2026-11-28) — User: "el estilo del login dejemoslo asi igual" — login brand style (cyan gradient, orb glow) stays as is; not a pending item. User: "si arranquemos separando el arreglo del admin" — admin node_events fix split into `fix/admin-node-events` from upstream `origin/main` (`97d3fd2`, which moved 5 commits past `8d2a5f7`) as `e6e4274` (admin.php 4 lines + tests/ui/admin_schema_test.py; RED 2 → GREEN; live admin loads). `fix/ui-audit` will need a rebase onto the new main before its PRs.

**L5** (2026-11-28) — User: "hagamos la revision, quiero dejar todos los cambios listos la mejora de docker y estas esteticas listas para el PR" / "pero aun no hagas PR". Rebased `fix/docker-dev-env` and `fix/ui-audit` onto upstream `97d3fd2` (no conflicts; v0.4.4). Split the optimize commit into vendor-only `1972d31` + code `3e9bd28` (identical tree). Sliced review, each with user consent: docker `97d3fd2..8e4198a` approved+acknowledged; T1–T4 `8e4198a..0315110` approved+acknowledged; vendor `0315110..1972d31` medium/under_budget (SRI-identical third-party files); T5–T8 `1972d31..d5bdea5` approved+acknowledged. gentle-ai 5.0.0 crashed intermittently ("runtime: g 3: unexpected return pc"); recovered via bound STATUS/replay. Advisory findings fixed in `9514074` (Leaflet: offline hint only for load failure, cleared on retry, 15s timeout, console.warn; non-vacuous SRI/font/admin tests) — browser: blocked unpkg → offline hint + warn, unblocked → map with 4 tiles; under_budget. Docker docs `b7ce05b` (loopback port, reset deletes backups) — passive. `fix/ui-audit` intentionally stays on `8e4198a` (reviewed base); it does not touch the guide. Admin branch: `d247e93` non-vacuous test; under_budget. Final: suites = baseline (19 pre-existing), JS 37/37, container OK. No push, no PR.

**L6** (2026-11-28) — User moved all work to `feat/docker-dev-env-and-ui-audit` (main reset to upstream) and asked: "hagamos de momento del 1 al 5 ahora" on that branch. Done, one commit each: (2) `571872f` dark surfaces — modal outline buttons were dark-on-dark 1.2–2.0:1 after T2 (my regression, review R3-001); dark surfaces now get dark-theme emphasis tints, obsidian light modal keeps light-theme ones; four-skin sweep also fixed pre-existing obsidian issues (headings on dark headers 1.2–1.5:1, cyan title, RX/connect green 3.4:1). (1+3) `2ff03b1` PTT dock consolidated into one rule with fixed height + ellipsis; long status text measured 72px desktop/mobile, footer 16px clear. (5) `26d659f` quick access → one neutral style (8 buttons); original .btn-outline-custom kept because theme_foundation_test pins var(--asl-lime). (4) contrast tests read CSS values (mutation-checked). Detector: 0 contrast failures in clasico/obsidian × light/dark with the favorites modal open. User also asked to delegate to OpenCode via Herdr at 95% usage; usage % is not observable from inside the session.

**L7** (2026-11-28) — P2: move hardcoded colors and inline styles into tokens. User picked the hybrid criterion: existing semantic tokens where the value coincides or contrast AA holds, component tokens for the contrast-pinned/one-off colors. `dashboard.css`: added a `--cm-*` component token block (~30 tokens) and replaced the rule literals; the only rule-level hex left are the three test-pinned contrast fixes (`.btn-connect`, `.badge-activity-rx`, light `--bs-code-color`). Removed three declarations that were dead (overridden later): RX badge fill, and the recent/idle badge text colors. Deliberate theming: PTT status dots, volume gradient and label now follow `--asl-*`/`--bs-*` in obsidian (dots + a decorative gradient; non-text contrast ≥5:1 on the dock). Views: every static inline style became a class/utility (`admin-flag`, `text-favorites`, `node-filter-group`, `th-w-*`, `progress-thin`, `reg-map`, `header-flag`, `badge-allstar`); the JS-toggled `display:none` (fav pagination, geocoding spinner) moved to `.is-hidden`, with `dashboard.js`/`dashboard.php` switching to `classList`. `admin.php` does not load `dashboard.css`, so its own `<style>` block gained local tokens plus the two classes. Evidence: `pytest tests/ui` 76 passed; `node --test tests/js/*.test.js` 37 pass; full `pytest tests` = baseline (19 failed, 341 passed, 1 skipped); `git diff --check` clean. New contract test `tests/ui/audit_tokens_test.py`. Browser check (Chrome via CDP, authenticated dashboard, 4 skins; shots in `.impeccable/shots/p2-*.png`): the stylesheet parses (207 rules), `.is-hidden` beats `.d-flex` (hidden → `none`, class removed → `flex`), `.node-filter-group` 250px, `.reg-map` 350px, `.header-flag` border 1px, `--cm-badge-tx-bg`/`--cm-viz-tx` constant in every skin, and `--asl-red`/`--asl-green`/`--bs-secondary` resolve per skin (obsidian dark `#ff5c66`/`#3fb950`/`#9aa5b4`). Committed as `611cfdb`; not pushed.
