# WP-MARWANAOS-DESKTOP-PREVIEW-01 · Audit

**Repo:** `MarwanaOS` · `main` @ `1c6f1d5` · **563 changed/untracked paths** (was 558 — user edits incl. `MASTER_ROADMAP_STATUS.md`, `marwanai_web/accept_driver.py`). All preserved; zero git mutations.

## Pre-build state
- `version.json`: `1.0.0-beta.5` → **changed to `1.0.0-preview.1`** (local, uncommitted — required for preview identity; beta.5 artifacts untouched).
- Build: `tools/build_release.ps1` supports `-DistPath` (rejects `dist` overwrite, validates inside repo). Builds `MarwanaOS.spec` + `MarwanaOS-Updater.spec` via `.venv` PyInstaller.
- Release dir has beta.1–beta.5 zips; `dist/` intact.
- 563 dirty paths = accumulated WP-I18N-01..06 + NEXT-01 + Connected/user WIP — the preview packages the **working tree**, not a commit.

## Risk notes
- `version.json` bump is a tracked-file modification (shows as ` M`); must ride whatever future commit ships the preview.
- Build installs deps into `.venv` (pip activity observed) — normal for this script.
- Preview build does NOT touch stable/beta update channels (channel config untouched).
