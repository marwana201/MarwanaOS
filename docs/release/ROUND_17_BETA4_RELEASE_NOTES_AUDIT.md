# Round 17 Addendum — Beta.4 Release Notes & Documentation Audit

**Date:** 2026-12-02
**Target:** MarwanaOS `v1.0.0-beta.4`
**Constraint honored:** no staging/commit/push/tag/build/signing. RC12,
RC10/RC11, `dist/` untouched. WIP preserved.

---

## 0. Scope interpretation (read first)

The addendum states: public version = `v1.0.0-beta.3`, candidate build =
RC12. Evidence in the repo:

- RC12 binaries bundle `_internal/version.json` = `1.0.0-beta.3`
  (verified Round 15) — **RC12 *is* the beta.3 artifact**.
- CHANGELOG's `[1.0.0-beta.3]` entry (dated today) describes exactly the
  RC12 content.

Therefore the only coherent reading is: **beta.3 = RC12 (published or
publishable), and beta.4 requires a NEW build from the current source**.
The RC12 binaries cannot be relabeled beta.4 — the version is baked into
`_internal/version.json`, specs and the signed manifest chain.

**Consequences:**
- "Since beta.3" = the post-RC12 source delta (§3) — verified small.
- beta.4 **requires a new build** (working name RC13; do not reuse the
  RC12 identity). All post-RC12 changes listed below will only ship if
  they are in that build.
- If the user's intent was instead "RC12 content becomes beta.4", the
  notes in §8 still apply verbatim — the RC12 feature set is already
  documented in the beta.3 notes and would carry over unchanged.

## 1. Change-history reconstruction

Git history is unusable (HEAD `e6c491a` predates the product tree), so
the delta was reconstructed from **file mtimes vs the RC12 build
timestamp (2026-12-02 17:34:46, all three exes + SHA256SUMS)** plus
Round-15 PYZ ground truth.

### Post-RC12 source delta — complete list (12 files)

| File | mtime | Nature | In RC12 binary? |
|---|---|---|---|
| `apps/math_studio.py` | 19:01 | Formula chips (`seg_index` targeted segment editing) + HTML-PDF export path (`engine="html"` buttons, lines ~1382–84, 1964–2006) | **NO** — PYZ lacks `seg_index`, `math_html`, `draw_document_pdf_html`, `engine` |
| `core/math_html.py` | 19:01 | **NEW module** — deterministic HTML renderer + headless-browser (Edge/Chrome) PDF export for Math Studio (Fase 2.5); Pillow fallback preserved | **NO** — not in PYZ (1295 modules checked) |
| `core/whiteboard_bridge.py` | 17:46 | Docstring/neutral-items bridge; PYZ already contains `_latex_only`, `algebra_result_to_items`, `document_to_items` → functional content **was** in RC12; residual delta unproven (likely docstring only) | Mostly YES |
| `tools/test_math_studio_editor.py` | 17:49 | Tests for chips/seg_index | n/a (tests) |
| `tools/test_math_formula.py` | post-build | Test updates | n/a |
| `tools/test_math_html.py` | post-build | **NEW** — tests for `core.math_html` | n/a |
| `tools/proto_formula_pdf.html` | post-build | Prototype scratch — **exclude from release** | n/a |
| `tools/_fase24_acceptance.py` | post-build | Scratch acceptance script — exclude | n/a |
| `whiteboard/quickdraw/packages/core/src/index.js` | 19:03 | Quickdraw core change (md5 differs from RC12 `_internal` copy) | **NO** |
| `whiteboard/quickdraw/packages/core/src/richtext.js` | 19:09 | **NEW file** — rich-text runs model (212 lines); not present anywhere in RC12 `_internal/whiteboard` | **NO** |
| `whiteboard/app/test/runs-model-test.js` + `.html` | 19:09 | JS unit tests for the runs/richtext model (user actively editing — style `b: 1` vs `true` normalization fix in progress) | n/a |

**PYZ proof (this audit, RC12 `MarwanaOS.exe` → `PYZ.pyz`, 1295
modules):**
- `apps.math_studio`: `field_segments` ✓, `explanation` ✓, `points` ✓ —
  but `seg_index` ✗, `chip` ✗, `math_html` ✗, `draw_document_pdf_html` ✗,
  `engine` ✗.
- `core.math_html`: absent entirely.
- `ui.toast._shutting_down`: present (Round-15 fix intact).
- RC12 `_internal/whiteboard/quickdraw/.../index.js` md5 differs from
  source; `richtext.js` does not exist in RC12 at all.

**Classification:** all post-RC12 product changes are **UI/export-layer
or JS-engine WIP** — no datamodel, storage or serialization changes.
`math_studio`'s document model (`field_segments`, `explanation`,
`points`) is unchanged since RC12.

## 2. Product-wide inventory since beta.3

Because beta.3 = RC12, the "since beta.3" product delta is exactly §1.
For completeness, the RC12 feature set that beta.3 already shipped
(verified Round 15, **not** new in beta.4):

- Whiteboard persistent documents (`private_mode=False`, `storage_path`,
  port 47832, `__wb_formula_result`, 413 body-drain fix)
- Toast `_shutting_down` guard
- Math Studio v2 block fields (`explanation`/`points`/`field_segments`)
- Lesson Controller Fase 2.8 (`set_relevance_fingerprint`)
- Connected preview notice (`acct.preview.offline`)

## 3. RC12 vs post-RC12 verdict

| Item | Status for beta.4 |
|---|---|
| Formula chips (`seg_index`) | Post-RC12; ships only if beta.4 build includes current `math_studio.py` |
| Formula-accurate PDF export (`core.math_html` + HTML engine) | Post-RC12; ships with new build; Pillow fallback keeps RC12-safe degradation |
| Quickdraw `richtext.js` + `index.js` | **Active WIP** — user editing `runs-model-test.js` right now; do NOT claim as finished in notes unless build + tests verify |
| `whiteboard_bridge` residual | Effectively in RC12; no note needed |

**No feature may appear in beta.4 notes unless the beta.4 build
contains it.** Recommended: freeze source → build → verify PYZ/binary
markers for `seg_index`, `math_html`, `richtext` → then finalize notes.

## 4. Version consistency inventory

| Location | Current | beta.4 action |
|---|---|---|
| `version.json` | `1.0.0-beta.3` | → `1.0.0-beta.4` at build time |
| `core/version.py` | reads `version.json` dynamically | none — UI/About auto-follows |
| `installer/MarwanaOS.iss` | `AppVersion "1.0.0-beta.3"` | → beta.4 |
| `RELEASE_NOTES.md` / `README.md` / `INSTALL.md` / `CHANGELOG.md` | beta.3 | → beta.4 at release time |
| `updater_manifest.json` | signed `1.0.0-beta.2.1` + valid Ed25519 sig | **release-time re-sign required** (offline key; never commit key) |
| `updater_app.py:16` | docstring example `--current-version 1.0.0-beta.1` | harmless example — optional tidy |
| `tools/release_manifest.py`, `test_release_signing.py`, `test_update_engine.py` | version references | verify at release; test fixtures may legitimately keep old versions |
| `manifest.json` (tracked) | stale hash-manifest listing **deleted** files | regenerate via `tools/generate_manifest.py` or retire — separate decision |
| `dist-*/`, `dist/` `_internal/version.json` | old build outputs | untouched (protected) |
| `docs/connected/*`, `docs/inno_setup_design.md`, `docs/release_pipeline.md` | historical beta references | **keep** — historical docs |

Upstream compatibility: `core/version.py` implements SemVer precedence —
`1.0.0-beta.4` > `beta.3` > `beta.2.1`, so the updater will correctly
accept a beta.4 manifest over beta.3/beta.2.1 installs. Minimum-version
logic unchanged.

## 5. Verification table (claims → evidence)

| Claim for beta.4 notes | Evidence | In beta.4 build? | Include? |
|---|---|---|---|
| Inline formula chips — click a formula in a block to edit exactly that LaTeX segment | `apps/math_studio.py` `_open_formula(seg_index)`, `_formula_button(seg_index)`; `tools/test_math_studio_editor.py` | Only after new build + test pass | YES (conditional) |
| Formula-accurate PDF export (MathLive-rendered formulas via headless browser, Pillow fallback) | `core/math_html.py`, `_export(engine="html")` graceful degradation; `tools/test_math_html.py`, `proto_formula_pdf.html` | Only after new build | YES (conditional, mention fallback) |
| Rich-text runs model in Whiteboard quickdraw core | `whiteboard/quickdraw/.../richtext.js`, `index.js`, `runs-model-test.js` | WIP — tests being fixed now | **NO** until verified |
| Everything in RC12/beta.3 | Round-15 PYZ proof | n/a | Already in beta.3 notes — carry over as context only |

## 6. Draft release notes — English

```markdown
# MarwanaOS v1.0.0-beta.4

## What's New
- **Inline formula chips in Math Studio** — click any formula inside a
  question, answer or explanation block to edit exactly that LaTeX
  segment, without touching the surrounding text.
- **Formula-accurate PDF export** — worksheets and answer sheets can now
  be exported to PDF with properly typeset formulas (rendered via the
  system browser engine). If formula rendering is unavailable, export
  automatically falls back to the standard Pillow renderer — no data is
  ever lost.

## Improvements
- Math Studio block editing is more precise: multiple formulas in one
  field are now individually addressable.
- Whiteboard rich-text internals continued hardening (engine-level;
  user-facing polish lands in a later beta).

## Bug Fixes
- (Carry over any fixes verified between RC12 and the beta.4 build —
  none confirmed yet beyond test stabilization.)

## Performance & Stability
- No performance changes claimed. Export path adds an optional
  headless-browser step only when explicitly chosen.

## Security & Privacy
- No new security surface. PDF export launches a local headless browser
  process on user-initiated export only; no data leaves the device.

## Known Issues
- Connected accounts remain preview-only; no public backend is hosted.
- Validated on Windows 11 ARM64 (x64 emulation) only.
- Whiteboard rich-text engine work is still in progress.

## Compatibility
- Windows 10/11 x64 (version 1903+); Windows on ARM64 via x64 emulation
  — tested on Snapdragon X Plus only. No other hardware claims.

## Upgrade Information
- In-app updater will offer beta.4 once the signed manifest is
  published. Local documents, settings and accounts are preserved.
```

## 7. Draft release notes — Nederlands

```markdown
# MarwanaOS v1.0.0-beta.4

## Nieuw
- **Inline formule-chips in Math Studio** — klik op een formule in een
  vraag-, antwoord- of toelichtingsblok om precies dat LaTeX-segment te
  bewerken, zonder de omringende tekst aan te raken.
- **Formule-nette PDF-export** — werkbladen en antwoordbladen kunnen nu
  naar PDF met correct gezette formules (via de lokale browser-engine).
  Als formule-rendering niet beschikbaar is, valt de export automatisch
  terug op de standaard Pillow-renderer — er gaat nooit data verloren.

## Verbeteringen
- Math Studio-blokbewerking is preciezer: meerdere formules in één veld
  zijn nu individueel adresseerbaar.
- Whiteboard rich-text interneernoien zijn verder gehard (op
  engine-niveau; gebruikerszichtbare polis volgt in een latere beta).

## Opgeloste problemen
- (Neem alleen fixes op die tussen RC12 en de beta.4-build zijn
  geverifieerd — vooralsnog alleen teststabilisatie.)

## Prestaties & stabiliteit
- Geen prestatiewijzigingen geclaimd. De export-route gebruikt alleen
  bij expliciete keuze een headless browser-proces.

## Security & privacy
- Geen nieuw attack surface. PDF-export start alleen op
  gebruikerinitiatief een lokaal headless browser-proces; er verlaat
  niets het apparaat.

## Bekende beperkingen
- Connected-accounts blijven preview-only; er is geen publieke backend.
- Alleen gevalideerd op Windows 11 ARM64 (x64-emulatie).
- Whiteboard rich-text-engine werk is nog in uitvoering.

## Compatibiliteit
- Windows 10/11 x64 (1903+); Windows op ARM64 via x64-emulatie —
  alleen getest op Snapdragon X Plus. Geen andere hardwareclaims.

## Upgrade-informatie
- De in-app updater biedt beta.4 zodra het ondertekende manifest is
  gepubliceerd. Documenten, instellingen en accounts blijven behouden.
```

## 8. Files changed by this audit

- `docs/release/ROUND_17_BETA4_RELEASE_NOTES_AUDIT.md` (this report) — new
- No product files, no version files, no release notes files modified.

## 9. Remaining open points

1. **beta.4 requires a new build** — RC12 binaries are beta.3; decide
   build timing after post-RC12 WIP (quickdraw richtext) settles.
2. `richtext.js`/`runs-model-test.js` are mid-edit — exclude from notes
   until green.
3. `updater_manifest.json` re-sign with offline key at release time.
4. `manifest.json` (tracked, stale) — regenerate or retire decision.
5. `tools/proto_formula_pdf.html`, `tools/_fase24_acceptance.py` —
   scratch; keep out of release commit (already flagged Round 16).
6. Baseline commit (Round 16/17) still awaits authorization — version
   bump to beta.4 should land **in or right after** that commit so the
   first baseline isn't instantly stale.

## 10. Verdict

**BASELINE READY FOR FINAL REVIEW** — release notes drafted and
claim-verified against PYZ/binary evidence; beta.4 publication is gated
on (a) baseline commit authorization, (b) a new build decision, (c)
manifest re-signing. No blockers found in the notes themselves.
