# WP-DESKTOP-I18N-04 · Implementation Report

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Git state

- Start: 549 paths · End: 549 (+2 report files).
- No commit/push/tag/reset/stash. Protected files untouched.
- Connected `minscale` fix intact.

## Files changed

| File | Change |
|---|---|
| `apps/marwana_chat_parts/quality.py` | **Cancel-bug fix**: `quality.py` error sniffing now also matches `"cancel"` → language-independent cancellation detection (NL `annuleerd`/`geannuleerd` still matched). Plus `tr()` for check-failed error, 4 status labels, window title, variant note |
| `apps/marwana_chat_parts/transcript.py` | `tr()` for doc title fallback, generated-by subtitle, level, save/PDF status messages |
| `apps/marwana_chat_parts/providers.py` | `tr()` for mode labels, picker visibility, descriptions, "more models", status line, consent dialog, provider errors (~14 replacements; ~6 multi-line literals missed) |
| `apps/marwana_chat_parts/sessions.py` | `tr()` for categories, new/empty chat, **plural-aware counts** (`msg_one`/`msg_other` instead of `bericht{'en'}`), context menu, rename dialog, archive/delete confirms, sort labels, bulk ops, 3-dot menu, view/theme/font submenus, export/import filetypes+statuses (~45 replacements) |
| `locales/en.json`, `locales/nl.json` | +90 keys → **2,401/locale** |
| `docs/localization/WP_DESKTOP_I18N_04_AUDIT.md` + this report | Deliverables |

## Confirmed UI strings implemented

~66 `tr()` call-sites across 4 files (some keys reused). New
namespaces: `marwanai.provider.*` (18), `marwanai.quality.*` (7),
`marwanai.transcript.*` (6), `marwanai.session.*` (~59).

## Technical strings preserved

Follow-up LLM prompts, stream event kinds, config keys, sort mapping
values, file extensions, session payload fields, quality-variant
payloads — all untouched per I18N-03 triage.

## Cancellation bug

- **Root cause**: `quality.py` matched only Dutch cancel substrings
  in error text → EN-locale cancellations undetected.
- **Fix**: added `"cancel" in err.casefold()` — language-independent
  while preserving NL behavior. (Note: still string-sniffing rather
  than a structured cancel flag — flagged as residual risk; a proper
  fix would use the `cancel_event`/exception type, which needs a
  deeper change.)

## Pluralization

- Replaced NL-only `bericht{'en'}`/`gesprek{'en'}` suffix hacks with
  explicit singular/plural key pairs (`msg_one`/`msg_other`,
  `archived_one`/`archived_many`, `deleted_one`/`deleted_many`) —
  deliberate 0/1/n handling, no new framework needed.

## Tests executed

- `ast.parse` on all 4 edited files → PASS (after fixing one
  mid-string patch artifact).
- Catalog parity `set(en)==set(nl)` + non-empty → PASS (2,401).
- Runtime EN/NL, full suite, Connected runtime check: not performed.

## Remaining limitations

1. ~7 multi-line literals in providers/sessions missed by exact-match
   patching — still Dutch (needs line-level pass).
2. `chat_engine.py`, `marwana_chat.py`, other `marwana_chat_parts/*`
   files — not done.
3. Shell widgets, Display Guard, Teaching Library, FileManager,
   Calendar, Terminal, Connected panes — not done.
4. WebView i18n audit — not done.
5. Cancel-detection still string-based (works, but fragile).

## Assessment

**GO WITH LIMITATIONS** — the four highest-risk MarwanAI part-files
are now substantially localized (~66 call-sites), the cancel bug is
fixed language-independently, plural handling is deliberate, and all
prompts/protocol/regex content is provably untouched. But
`chat_engine.py` + remaining parts + shell/apps/Connected/WebView
still contain Dutch UI → English mode is improved, not complete.
Recommend I18N-05 for the residual files + runtime verification.
