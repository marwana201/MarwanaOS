# Increment 5.3 — Accessible Naming Strategy

## Principles applied

1. **Name the action, not the glyph** — "Sluiten" not "✕",
   "Widget verwijderen" not "x".
2. **Application-level metadata** — `_marwanaos_accessible_name`
   on every labeled icon control; test-enforced non-empty and
   non-vague.
3. **Tooltip for mouse users** — hover reveals the same action
   name; does not replace semantic metadata.
4. **Localization** — all names via `tr("a11y.*")` with nl+en
   keys; no hardcoded user-facing strings in migrated code.
5. **No visual change** — no permanent labels added; compact
   Elegant Floating Glass layout preserved (zero geometry/
   color/callback changes).
6. **Scoped, reusable** — `ui/a11y.py` is ~100 lines, no
   framework, no second a11y system.

## Rejected alternatives

- Visible text beside icons — violates compact design.
- Custom UIA bridge — out of scope, unjustified risk.
- Migrating all ~35 sites — protected WIP + already-adequate
  controls excluded per spec.
- Changing `icon_button` factory — only 1 call site (protected);
  helper approach covers ad-hoc CTkButtons which are the norm.
