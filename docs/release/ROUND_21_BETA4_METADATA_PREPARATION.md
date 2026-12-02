# Round 21 — Beta.4 Metadata Preparation & Release Commit Authorization

**Date:** 2026-12-02 · **Baseline:** `aceafc2` · **Target:** `v1.0.0-beta.4`
**Mode:** preparation only — **NO SECOND COMMIT HAS BEEN EXECUTED.**

---

## 1. Executive Summary

- Baseline `aceafc2` verified: `main`, correct message, clean tree
  (162 untracked = excluded scratch only).
- Version inventory complete: exactly **6 files** need beta.4 changes
  for commit 2; everything else is dynamic, historical, or
  release-time/post-build.
- Release notes drafted EN+NL, every claim mapped to evidence;
  conditional claims marked.
- `updater_manifest.json` re-sign is a **post-RC13 release-time** step
  (needs final hashes/URLs — impossible before build).
- **Verdict: READY WITH CONDITIONS** — conditions are RC13-build
  verification of two feature claims and the offline signing step.

## 2. Baseline Verification

| Check | Result |
|---|---|
| Branch / HEAD | `main` @ `aceafc2` ✅ |
| Commit message | `chore(release): establish MarwanaOS product baseline` ✅ |
| Working tree | clean; 162 untracked (excluded scratch/reports) ✅ |
| Round-20 report | present, untracked (see §12 docs checklist) |
| `dist/`, RC10–12 | untouched; RC12 hashes verified Round 20 ✅ |
| beta.3 metadata | intact in committed files ✅ |

## 3. Complete Version Inventory

| Location | Current | Class | beta.4 action |
|---|---|---|---|
| `version.json` | `1.0.0-beta.3` | product version | → beta.4 (**commit 2**) |
| `core/version.py` | reads version.json | dynamic | none — UI/About/Settings auto-follow (`get_version()` used in settings About + update UI) |
| `installer/MarwanaOS.iss` | `AppVersion "1.0.0-beta.3"`, `AppVersionNumeric "1.0.0.3"` | installer | → beta.4 / 1.0.0.4 (**commit 2**) |
| `RELEASE_NOTES.md` | beta.3 | release doc | rewrite beta.4 (**commit 2**) |
| `README.md` | beta.3 ×2 (release banner + download filename) | user doc | → beta.4 (**commit 2**) |
| `INSTALL.md` | beta.3 ×2 (zip + setup filenames) | user doc | → beta.4 (**commit 2**) |
| `CHANGELOG.md` | `[1.0.0-beta.3]` top entry | history | **add** `[1.0.0-beta.4]` entry on top (**commit 2**) — beta.3 entry preserved as history |
| `updater_manifest.json` | signed `1.0.0-beta.2.1` + valid Ed25519 sig | updater | **RELEASE-TIME re-sign** (post-RC13: needs final zip URL + SHA-256 + version; offline key; never commit key) |
| `manifest.json` (root) | stale beta.1 hash-manifest | generated artifact | regenerate/retire — **separate decision**, not commit 2 (§11) |
| `updater_app.py:16` | docstring example `--current-version 1.0.0-beta.1` | example text | optional tidy — leave (harmless) |
| `.github/workflows/release.yml` | reads `version.json` dynamically | CI | none |
| `tools/test_release_signing.py`, `test_update_engine.py`, `test_update_status.py` | semver fixtures `beta.1`/`beta.2` | test fixtures | **keep** — legitimate SemVer-rule tests |
| `tools/release_manifest.py` | `--minimum-version` arg | tooling | none |
| `updater/manifest.py` | optional `minimum_version` field | schema | manifest may set it at signing time (recommend `1.0.0-beta.2.1` or unset — decide at signing) |
| `locales/*.json` | no version strings (only unrelated "beta" words) | i18n | none |
| `docs/**` | historical beta references | documentation | **keep** — history |
| `dist*/`, `dist_phase*/` | old `_internal/version.json` | build output | untouched (protected) |

## 4. Historical Beta.3 Protection

- CHANGELOG keeps `[1.0.0-beta.3]` entry untouched; beta.4 entry added above.
- `updater_manifest.json` signature/history untouched until official re-sign.
- `docs/` historical reports untouched.
- No file gets blind `beta.3`→`beta.4` replacement; only the 6 listed files change.

## 5. Beta.4 Release Notes — English (draft for `RELEASE_NOTES.md`)

```markdown
# MarwanaOS 1.0.0-beta.4 Release Notes

**Release Date:** December 2026
**Platform:** Windows x64 (portable) / Windows installer
**License:** Proprietary

## About This Release

Second public beta. Builds on beta.3 (RC12) with more precise Math
Studio formula editing and professional PDF export.

## Highlights

### Math Studio
- **Inline formula chips** — every LaTeX formula inside a question,
  answer or explanation block now shows a clickable chip; click it to
  edit exactly that formula segment in the MathLive editor without
  touching surrounding text.
- **Formula-accurate PDF export** — export worksheets and answer sheets
  to PDF with properly typeset formulas via the local browser engine.
  If formula rendering is unavailable, export automatically falls back
  to the standard renderer — no data is ever lost.

## Improvements
- Multiple formulas in a single field are now individually editable.
- Token-level formula highlighting in block editors.

## Bug Fixes
- (Populated from RC13 regression results — none claimed beyond
  verified items.)

## Performance & Stability
- No performance regressions claimed. PDF export uses an optional
  headless browser only on explicit user action.

## Security & Privacy
- No new security surface. PDF export runs a local headless browser
  process on user-initiated export only; no data leaves the device.

## Known Issues
- Connected accounts remain **preview-only** — the Connect backend is
  not publicly hosted; a clear notice is shown when unavailable.
- Physical validation performed on Samsung Galaxy Book4 Edge
  (Snapdragon X Plus, ARM64 via x64 emulation) only; other hardware is
  untested.
- Whiteboard rich-text engine work is still in progress (not in this
  build).

## Compatibility
- Windows 10 (64-bit, 1903+) / Windows 11 (64-bit), x64 native or
  ARM64 via x64 emulation.

## Upgrade Information
- In-app updater offers beta.4 once the signed manifest is published.
  Documents, settings and accounts are preserved.
```

## 6. Beta.4 Release Notes — Nederlands (draft, GitHub/user comms)

```markdown
# MarwanaOS v1.0.0-beta.4

## Nieuw
- **Inline formule-chips in Math Studio** — elke LaTeX-formule in een
  vraag-, antwoord- of toelichtingsblok is nu een klikbare chip; klik
  om precies dat segment te bewerken zonder de rest aan te raken.
- **Formule-nette PDF-export** — werkbladen en antwoordbladen exporteren
  met correct gezette formules via de lokale browser-engine; bij
  ausência automatic terugval naar de standaardrenderer (geen dataverlies).

## Verbeteringen
- Meerdere formules in één veld zijn individueel bewerkbaar.
- Formule-tokens in blokeditors visueel gemarkeerd.

## Opgeloste problemen
- Wordt aangevuld vanuit RC13-regressies.

## Prestaties & stabiliteit
- Geen regressies geclaimd; headless browser alleen bij expliciete export.

## Security & privacy
- Geen nieuw attack surface; alles lokaal.

## Bekende beperkingen
- Connected = preview-only (geen publieke backend).
- Alleen fysiek getest op Samsung Galaxy Book4 Edge (Snapdragon X Plus,
  ARM64 via x64-emulatie); andere hardware ongevalideerd.
- Whiteboard rich-text is nog in ontwikkeling (niet in deze build).

## Compatibiliteit
- Windows 10/11 x64 (1903+); ARM64 via x64-emulatie.

## Upgrade
- In-app updater biedt beta.4 zodra het ondertekende manifest
  gepubliceerd is; documenten, instellingen en accounts blijven behouden.
```

## 7. Release Claims Evidence Matrix

| Claim | Source | Test evidence | RC13 verify | Status |
|---|---|---|---|---|
| Formula chips (per-segment LaTeX editing) | `apps/math_studio.py` `_formula_chips`/`_open_formula(seg_index)` | `test_math_studio_editor.py` (26/26 R15; re-run pending) | PYZ `seg_index` + GUI click-test | **CONDITIONAL** |
| Formula-accurate PDF export + Pillow fallback | `core/math_html.py`, `_export(engine="html")` | `test_math_html.py` **12/12** incl. real Edge render | PYZ `core.math_html` + export smoke | **CONDITIONAL** |
| Token highlighting in editors | `_style_formula_tokens`/`_token_spans` | same suite | visual check | CONDITIONAL (minor) |
| All beta.3 content (persistent whiteboard, math v2, lesson 2.8, connected preview, toast guard) | RC12 PYZ (Round 15) | packaged smoke 29/0/0 | re-run smoke on RC13 | CARRIED — proven |
| Connected preview-only | `ui/account_window.py` notice | connected 66/66 | — | CARRIED — proven |
| Hardware: Snapdragon X Plus only | — | physical tests on this machine | — | HONEST LIMIT — stated |
| Quickdraw rich text | `richtext.js` model only, no runtime imports | browser harness WIP | — | **EXCLUDED — not claimed** |

## 8. Version Bump Plan (commit 2)

| File | Field | beta.3 → beta.4 | Risk |
|---|---|---|---|
| `version.json` | `version` | `1.0.0-beta.3` → `1.0.0-beta.4` | none — SemVer precedence correct |
| `installer/MarwanaOS.iss` | `AppVersion` / `AppVersionNumeric` | beta.3/1.0.0.3 → beta.4/1.0.0.4 | none |
| `README.md` | banner + zip filename ×2 | beta.3 → beta.4 | none |
| `INSTALL.md` | zip + setup filenames ×2 | beta.3 → beta.4 | none |
| `RELEASE_NOTES.md` | full rewrite | beta.3 → beta.4 (§5) | none |
| `CHANGELOG.md` | prepend entry | add `[1.0.0-beta.4]` | none — history preserved |

**POST-BUILD / RELEASE-TIME (NOT commit 2):**
- `updater_manifest.json` — needs RC13 artifact URL + SHA-256 + version;
  offline Ed25519 re-sign; `minimum_version` decision at signing.
- `manifest.json` — regenerate via `tools/generate_manifest.py` post-
  commit-2 or retire (recommend regenerate; it's tracked).
- GitHub Release assets/notes — publication gate.

## 9. Updater Manifest & Signing

Current `updater_manifest.json`: version beta.2.1, channel beta,
Ed25519 signature over version+assets, one x64 asset (zip URL +
sha256). Schema supports `minimum_version` (optional, currently unset).

Post-RC13 release-time steps (documented, not executed):
1. Build RC13 → `dist_phase5/RC13/MarwanaOS/` (+ optional installer).
2. Zip + SHA-256 the payload; host at GitHub release URL.
3. On offline-key machine: `tools/release_manifest.py --version
   1.0.0-beta.4 --asset-url … --sha256 …` → `tools/sign_manifest.py
   --key <offline> --manifest …`.
4. Publish `updater_manifest.json` to `main` (clients poll it).
5. **Never** commit the private key; never fake-sign; beta.3/beta.2.1
   clients simply see "no update" until then (safe).

## 10. Installer & Upgrade Assessment

`MarwanaOS.iss`: builds `MarwanaOS-Setup-<ver>-win-x64.exe` from
`dist\MarwanaOS\*`; AppVersion/ numeric fields identified. Upgrade path
beta.3→beta.4: Inno `ignoreversion` flags + installer replaces app dir;
user data lives in `%LOCALAPPDATA%\MarwanaOS` (outside install dir) →
**preserved by design** (DPAPI creds, documents, config all under
LOCALAPPDATA). RC13 install test plan: install beta.3 → seed data →
install beta.4 over it → verify data intact + version shows beta.4 +
updater detects beta.4 manifest.

## 11. Root `manifest.json` Assessment

Re-verified: generated source-hash manifest (beta.1), written only by
`tools/generate_manifest.py`, **no runtime/CI/build/updater consumer**
(`core/backup.py` uses a different in-zip manifest; updater reads
`updater_manifest.json`). Tracked + committed in baseline unchanged.
**Recommendation: regenerate after commit 2** (it will then hash the
beta.4 tree) or retire it — either is safe; regenerating keeps the
integrity-check utility meaningful. Not part of commit 2.

## 12. Documentation Checklist

| File | Status | Needed | Priority | When |
|---|---|---|---|---|
| `RELEASE_NOTES.md` | beta.3 | rewrite (§5) | high | commit 2 |
| `README.md` | beta.3 ×2 | version+filename | high | commit 2 |
| `INSTALL.md` | beta.3 ×2 | filenames | high | commit 2 |
| `CHANGELOG.md` | beta.3 top | prepend beta.4 | high | commit 2 |
| `version.json` / `.iss` | beta.3 | bump | high | commit 2 |
| `docs/release/ROUND_20/21*.md` | untracked | include in commit 2 or docs commit | medium | commit 2 (recommended) |
| `docs/**` historical | beta refs | none — history | — | keep |
| `updater_manifest.json` | beta.2.1 signed | re-sign | release-time | post-RC13 |
| `manifest.json` | stale | regenerate/retire | low | post-commit-2 |

## 13. Exact Commit-2 File List

| File | Change | Commit 2? |
|---|---|---|
| `version.json` | beta.3→beta.4 | ✅ |
| `installer/MarwanaOS.iss` | AppVersion + numeric | ✅ |
| `README.md` | 2 version refs | ✅ |
| `INSTALL.md` | 2 filename refs | ✅ |
| `RELEASE_NOTES.md` | rewrite beta.4 | ✅ |
| `CHANGELOG.md` | prepend beta.4 entry | ✅ |
| `docs/release/ROUND_20_BASELINE_COMMIT_EXECUTION.md` | new (release audit trail) | ✅ recommended |
| `docs/release/ROUND_21_BETA4_METADATA_PREPARATION.md` | new (this report) | ✅ recommended |

**Totals:** 6 modified + 2 new docs = **8 files**. No product code, no
WIP, no deletions. Excluded: everything else (scratch, probes,
manifest.json, updater_manifest.json — all release-time/separate).

Staging (when authorized): `git add version.json installer/MarwanaOS.iss
README.md INSTALL.md RELEASE_NOTES.md CHANGELOG.md
docs/release/ROUND_20_BASELINE_COMMIT_EXECUTION.md
docs/release/ROUND_21_BETA4_METADATA_PREPARATION.md`

## 14. Exclusion List (commit 2)

All untracked scratch (`tools/_*`, probes, battery data), backend
runtime files, `experiments/` remnant, `manifest.json`,
`updater_manifest.json`, `dist*/`, any WIP edits that appear before
commit — **none expected; if new modifications appear, stop and
re-audit**.

## 15. RC13 Source-to-Commit Plan

1. `aceafc2` — product baseline ✅ done
2. **Commit 2** (this prep) — beta.4 metadata → HEAD becomes RC13 source
3. RC13 build from exact commit-2 tree → `dist_phase5/RC13/`
4. PYZ verify: `seg_index`, `core.math_html`, `field_segments` present;
   richtext inert
5. Full regression + GUI suite (Round 18 §19)
6. SHA256SUMS + hashes
7. Offline manifest re-sign
8. Independent release audit
9. Explicit publish authorization → GitHub Release

The build consumes only committed files → fully reproducible.

## 16. Open Decisions

1. Commit-2 scope: 6 metadata files only vs +2 release-report docs
   (recommended: include — they document the release).
2. `minimum_version` in beta.4 manifest: unset vs `1.0.0-beta.2.1`
   (decide at signing).
3. `manifest.json`: regenerate vs retire (post-commit-2).
4. Whether RC13 includes installer build or zip-only (RC12 precedent:
   both existed; decide at build).

## 17. Remaining Risks

- RC13 must be built **after** commit 2 so binary↔commit mapping is
  exact; any post-commit-2 source edit breaks provenance → freeze gate.
- Two feature claims remain conditional on RC13 PYZ/GUI verification —
  if they fail, notes must drop them (fallback: beta.4 = beta.3 +
  fixes only).
- Offline signing key availability is outside repo control.

## 18. Authorization Checklist

- [ ] Approve commit-2 file list (§13)
- [ ] Approve commit message `chore(release): prepare v1.0.0-beta.4`
- [ ] Confirm docs inclusion choice (§16.1)
- [ ] Then: staging → `diff --cached` review → commit → freeze → RC13

## 19. Final Verdict

**READY WITH CONDITIONS**

| Gate | Status |
|---|---|
| Version inventory | ✅ complete |
| Release notes EN+NL | ✅ drafted, claims mapped |
| Installer/upgrade | ✅ assessed, data-safe by design |
| Updater | ⏳ post-RC13 signing (by design) |
| Documentation | ✅ checklist ready |
| Commit-2 staging list | ✅ exact, 8 files |
| RC13 source readiness | ✅ pending commit 2 + freeze |

Conditions: (a) RC13 verification of chips/PDF claims before publication;
(b) offline signing at release time; (c) no source edits between commit 2
and RC13 build.

---

**NO SECOND COMMIT HAS BEEN EXECUTED.**

### Authorization block

- **Commit message:** `chore(release): prepare v1.0.0-beta.4`
- **Files:** `version.json`, `installer/MarwanaOS.iss`, `README.md`,
  `INSTALL.md`, `RELEASE_NOTES.md`, `CHANGELOG.md`, + 2 release-report
  docs (recommended) = 8 files
- **Excluded:** all scratch/WIP/artifacts; `updater_manifest.json` &
  `manifest.json` (release-time/separate)
- **Risk:** low — metadata-only; RC13 provenance depends on freezing
  source immediately after
- **On authorization:** stage listed files → show `diff --cached` →
  commit → stop (RC13 build is a separate authorization)

**Awaiting explicit authorization.**
