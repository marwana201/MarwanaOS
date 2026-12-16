# WP-DESKTOP-I18N-03 · Implementation Report

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Git state

- Start: **549** changed/untracked paths · End: **549** (+2 report
  files under `docs/localization/` untracked).
- No commit/push/tag/reset/stash/checkout. Protected whiteboard
  files untouched. Connected `minscale` fix intact.

## What was done

**Triage only — no code changes this phase.** Session context
budget was consumed by mandatory repo inspection and per-line
classification of the four highest-risk MarwanAI part-files
(`providers.py`, `transcript.py`, `quality.py`, `sessions.py`,
~230 lines). Full classification inventory in
`WP_DESKTOP_I18N_03_AUDIT.md`.

## Key triage findings

- ~80 confirmed **UI** strings in the 4 inspected files
  (provider picker, consent dialog, quality dialog, session menus,
  categories, export/import labels).
- ~60% of inspected lines are **PROMPT/REGEX/PROTOCOL** — correctly
  preserved (follow-up prompts, sort keys, stream event kinds,
  config keys, file extensions).
- **Latent bug found (flagged, not fixed):** `quality.py:208`
  sniffs Dutch cancel-strings (`"annuleerd"/"geannuleerd"`) in error
  messages — EN-locale errors will not match. Behavioral change
  needed → follow-up, not a blind string swap.
- NL-specific plural suffixes (`bericht{'en'}`, `gesprek{'en'}`)
  identified in `sessions.py` — need plural-aware keys, not
  mechanical replacement.

## Catalog

- 2,311 keys/locale — unchanged (no new keys added; implementation
  deferred).
- Parity/empty checks from I18N-02 remain valid.

## Tests executed

- None new (no code changed). Prior-phase `ast.parse` + catalog
  checks still apply to unchanged files.
- Full suite not run — same rationale as I18N-01/02.

## Remaining work (I18N-04 recommendation)

1. Implement the ~80 confirmed UI strings in the 4 triaged files
   (keys ~`marwanai.provider.*`, `marwanai.quality.*`,
   `marwanai.session.*`).
2. Triage + localize `chat_engine.py` (~92 hits), `marwana_chat.py`,
   remaining `marwana_chat_parts/*`.
3. Shell widgets (`desktop_widgets`, `quick_settings`,
   `command_palette`, `desktop_layout`), Display Guard,
   Teaching Library, FileManager, Calendar, Terminal.
4. Connected panes (`connected_chat/teams/activity`) inventory.
5. WebView i18n-flow audit (`webview_i18n.py` → JS injection order).
6. Plural-aware key design for session counters.
7. `quality.py` cancel-sniffing fix (locale-independent).
8. Final EN/NL runtime screenshot verification.

## Assessment

**GO WITH LIMITATIONS (triage milestone)** — classification is now
documented and implementation risk is understood, but **zero new
user-facing strings were localized this phase**. English mode
remains inconsistent in the MarwanAI chat surfaces. Recommend
I18N-04 focused purely on implementing the triaged UI strings
above before expanding scope again.
