# Phase 4 — Core Applications

Status: complete (app-level pass) · Verdict: PASSED WITH LIMITATIONS
See also: PHASE_4_APPLICATION_AUDIT.md, PHASE_4_TEST_REPORT.md,
PHASE_4_VISUAL_VERIFICATION.md.

## What was done

1. **Census**: hardcoded palette hex literals counted per app. Small apps
   had few literals (mostly `#070B12` = BG_DEEPEST used without import);
   the mass offenders were the large files.
2. **`tools/_ux_token_migrate.py`** (kept as migration record): replaced
   exact-value hex literals with `ui.design` token names and auto-extended
   `from ui.design import` blocks. Ran over `apps/*.py` + `ui/*.py`.
3. **Result**: 33 files updated, ~150 literal→token substitutions.
   Values are identical (tokens ARE those hex values) → zero visual
   change, pure maintainability win. `#58D6E8`→`ACCENT` additionally makes
   those spots respect the user's configured accent.
4. **Incident + fix**: the script also processed `ui/design.py` itself,
   creating self-referential constants and a self-import. Repaired by
   hand: self-import removed, palette literals restored, the
   `accent_hover` cyan-check restored to `"#58D6E8"`. Verified:
   `import ui.design` clean, constants resolve to correct hex,
   `compileall ui apps` clean.

## Token map used

`#070B12`→BG_DEEPEST, `#0A1018`→BG, `#0D1520`→BG_ALT, `#111B28`→PANEL,
`#182636`→PANEL_HOVER, `#1D3145`→PANEL_ACTIVE, `#1A2735`→ELEVATED,
`#20303F`→BORDER, `#2C4054`→BORDER_STRONG, `#EAF3F8`→TEXT,
`#8FA9BB`→MUTED, `#5E7386`→FAINT, `#FF6B6B`→DANGER, `#FFB454`→WARNING,
`#4CC38A`→SUCCESS, `#3A1E24`→DANGER_SOFT, `#1B3A47`→ACCENT_SOFT,
`#58D6E8`→ACCENT.

## Still hardcoded (intentional, documented)

- One-off hover shades with no token: `#28536F`, `#235066`, `#4A242E`,
  `#5A2B36` — kept literal; candidates for future HOVER_* tokens.
- `ui/design.py` COLORS spec values (`#4695FF`, `#35B9D2`, `#1C293A`,
  `#67A8FF`, status-badge tints) — these ARE the token definitions.
- Off-palette literals not in the map (`#234668`, `#0D1724`, `#0E7490`,
  `#E5E7EB`, `#FFFFFF`, `#D7F1F6`, `#FF9B9B`, `#D99A9A`, `#3A1E24`-family
  status colors in big files) — need per-app visual review before
  mapping; several are semantic status colors that should map to
  SUCCESS/WARNING/DANGER families.

## Remaining Phase 4 work

- Per-app UX pass on the small apps (calculator, timer, notes, calendar,
  file_manager, terminal, task_manager, system_monitor): layout polish,
  empty states via `empty_state()`, `status_badge()` adoption.
- Large apps deferred to their phases: whiteboard→P5, marwana_chat/ai→P6,
  owner_console/settings→P8, connected windows→P7.
- Verify import blocks inserted cleanly in all 33 files (compileall
  passed; spot-check a few visually).

## Tests executed

- `python -m compileall ui apps` → clean.
- `import ui.design` smoke test → correct values.

## Verdict

IN PROGRESS — bulk migration landed safely; per-app UX polish continues.
