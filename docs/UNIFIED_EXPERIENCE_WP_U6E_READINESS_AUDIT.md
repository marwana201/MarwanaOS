# WP-U-6E — Unified Experience Remaining Commit Readiness Audit

**Datum:** 2026-05-27 · **Type:** read-only audit (geen staging, commits of mutaties)
**HEAD:** `aff8f6e` — `feat(settings): WP-U-3 central settings categories + page deep-links`
**Basis:** `docs/UNIFIED_EXPERIENCE_WP_U6A_COMMIT_PLAN.md`, U6B/U6C/U6D-rapporten

---

## 1. Git-inventarisatie

- **Branch:** `main` · **HEAD:** `aff8f6e` (ongewijzigd sinds WP-U-6D) · **Upstream:** none (alles lokaal).
- **Commitreeks U-6A→HEAD:** 12 commits (`7cbe0e5`…`aff8f6e`) + 2 i18n-commits als basis (`a8112f2`, `6679d38`). Alle intact.
- **Status:** **680 regels** (498 `??` / 181 `M` / 1 `D`) vs 678 aan einde U-6D — delta = user's GeoGebra-WP-05A-werk (`apps/geogebra_studio.py`, `geogebra_window.py`, `docs/geogebra/*`, `tools/test_geogebra_*`, `core/geogebra_*`) en conceptmap `render.js`-edit. Geen UE-relevante mutaties.

## 2. Resterende UE-scope: **niets commit-klaar over**

Elke UE-WP (U-0 t/m U-6D) is gecommit. Resterende diffs in voorheen-Ue-bestanden zijn **uitsluitend andere werkstromen**:

| Bestand | Rest-diff | Classificatie |
|---|---|---|
| `core/app_registry.py` (+8) | Release-Manager-comment + GeoGebra-Studio/MarwanAI-swap | **D** — GeoGebra/Release-stream |
| `ui/desktop.py` (+449, 21 hunks) | 0 UE-referenties (verified): taskbar-suppressie, workspace-label, lesson-banner, notif-pulse, presentation, owner-withdraw, tutorials, clock-i18n | **D** — diverse streams |
| `ui/start_menu.py` / `ui/command_palette.py` (+10 elk) | `_ttag` tutorial-target blocks (exact de hunks die G3 bewust excludeerde) | **D** — Tutorials |
| `apps/settings.py` (+235/−11 rest) | Tutorials, MarwanAI `ui_engine`, Classroom Quiet, F-01 motion, `clamp_geometry` | **D** — zoals U-6C gecategoriseerd |
| `locales/nl.json`/`en.json` (+14 elk) |uitsluitend `whiteboard.geo.*`-keys | **D** — GeoGebra |
| `core/app_navigation.py` | geen diff | — volledig gecommit (G2) |

## 3. Speciale audit: `core/i18n.py` — **GEDEELDE INFRASTRUCTUUR, geen UE**

HEAD bevat een 12-regelige stub (`tr` only). De uncommitted versie (133 regels) voegt toe: `SUPPORTED_LANGUAGES`, `normalize_language`, `get_active_language` (mét diagnosticsLogging), thread-safe catalog-cache, `get_catalog`, `reload_translations`, `get_missing_keys`/`clear_missing_keys`, hardened `tr` (format-error-safe, EN-fallback, missing-key tracking).

**Consumentanalyse:**
- `core/webview_i18n.py` (**untracked**) → gebruikt door `apps/whiteboard_window.py`, `apps/whiteboard.py`, `apps/marwanai_web/{host,bridge}.py`, `apps/math_input_server.py`, `spikes/marwanai_r2` — d.w.z. **Whiteboard + MarwanAI + Math-Input streams**.
- `tools/test_i18n_foundation.py` (**untracked**, 17 tests) test beide modules — **17/17 groen** in werkboom.
- `apps/settings.py` (gecommit in `aff8f6e`) importeert `normalize_language`/`reload_translations` in `save_language`.
- Geen enkele UE-app vereist deze API's; `tr()` bestond al in de stub.

**Oordeels:** shared i18n-infrastructuurlaag — eigenaarschap ligt bij de bredere i18n/Whiteboard/MarwanAI-werkstroom, **niet** bij Unified Experience. **Echter: zie §5 — hij is nu een-required repair.**

## 4. KRITIEKE VONDST — twee latente ImportErrors in gecommitte code

1. **`aff8f6e` (U-6D) introduceerde een defect:** de gecrafte `apps/settings.py` bevat `save_language()` met `from core.i18n import normalize_language, reload_translations` — de HEAD-stub definieert deze names **niet**. Het-verander-pad in Settings crasht met `ImportError` zodra het vuurt. Tests dekten dit pad niet (settings_center-tests exercisen de handler niet; smoke testte het niet).
2. **Pre-existing (niet door U-reeks):** `apps/whiteboard_window.py` op HEAD importeert `core.webview_i18n` — dat bestand is **untracked**. De whiteboard HTML-injectie crasht bij gebruik. (De WIP-versies van whiteboard.py/math_input_server.py/marwanai_web gebruiken het ook.)

**Gevolg:** de i18n-infrastructuurcommit is geen optionele opschoning meer — hij repareert twee latent defective HEAD-state Paths. Dit had in U-6C als dependency gemarkeerd moeten worden; hier alsnog correct vastgelegd.

## 5. Classificatie van kandidaten

| Kandidaat | Bestanden | Class | Toelichting |
|---|---|---|---|
| **i18n-infrastructuur (repair)** | `core/i18n.py`, `core/webview_i18n.py`, `tools/test_i18n_foundation.py` | **B** | Gecureerde, standalone module (config/json/logging/threading only); 17/17 tests groen; repareert 2 ImportErrors. Overschrijdt echter-whiteboard/MarwanAI-eigenaarschap → **expliciete owner-goedkeuring vereist**. Optioneel: `ui/notification_center.py` (+16/−12) en `ui/toast.py` (+2/−1) als i18n-riders in aparte commit of deferred. |
| UE-docsclosure | `docs/UNIFIED_EXPERIENCE_WP_U6C_SETTINGS_AUDIT.md`, `docs/UNIFIED_EXPERIENCE_WP_U6D_COMMIT_REPORT.md` (+dit U6E-rapport later) | **A** | Docs-only, nul risico. |
| GeoGebra `whiteboard.geo.*` locales (+14×2) | `locales/*.json` | **D** | Behoort bij GeoGebra-WP-05A-stream; `webview_i18n` werkt zonder (missing-key fallback). |
| Whiteboard/MarwanAI i18n-JS | `backend/app/static/i18n.js`, `whiteboard/app/src/i18n*.js`, `tests/test_i18n05_*`, shareapp-wb | **D** | Andere streams, unfinished. |
| Overig | alle andere M/?? | **D** | tutorials, release, owner, display-guard, connected-backend, ~500 items. |

**Opmerking:** `get_active_language` bevat een eenmalige diagnostic-log (`_lang_diag_logged`) — controleer of dit debug-rest is; functioneel onschuldig, maar verdient een knipoog in commit-review.

## 6. Voorgestelde vervolgreeks

1. **`feat(i18n): catalog caching + validation + webview bridge`** — `core/i18n.py` + `core/webview_i18n.py` + `tools/test_i18n_foundation.py`. *(Repairt U-6D-defect + whiteboard_window-latent defect; alle dependencies in HEAD aanwezig.)*
2. **`docs(unified-experience): WP-U-6C/U-6D/U-6E reports`** — docs-only commit.
3. *(Optioneel, owner's-keuze)* `feat(i18n): notification center + toast localization` — `ui/notification_center.py`, `ui/toast.py` (self-contained, `tr`+`a11y` al in HEAD).

Daarna is de **gehele goedgekeurde Unified Experience-roadmap gecommit**; resterende WIP = andere streams met eigen WP's.

## 7. Integriteitscontrole

- 12 U-6B/U-6D-commits intact; geen van mijn audited bestanden wijkt af van de verwachte state.
- Geen protected files aangeraakt; `animation_preview_qa.py` en alle GeoGebra/Whiteboard/MarwanAI-WIP behouden (680 statusregels ongewijzigd na audit).
- Werkboom niet aangepast; enige schrijfactie = dit rapport.

## 8. Verdict

**GO WITH LIMITATIONS** — er zijn concrete, veilig isoleerbare kandidaten (i18n-trio + docs), maar:
- de i18n-commit is **gedeelde infrastructuur** die Whiteboard/MarwanAI-paden repareert → expliciete owner-goedkeuring + besluit over of `notification_center`/`toast` meegaan;
- hij lost bovendien een **door WP-U-6D geïntroduceerd defect** op —_owner dient te bevestigen dat deze repair-wijziging welcome is;
- alle overige UE-scope is al gecommit; verder UE-commitwerk bestaat niet.

**Risico's:** minimale — i18n.py is backwards-compatible (`tr`-signatuur compatibel met stub); webview_i18n is pure-additief; tests 17/17.

*Audit uitgevoerd zonder enige mutatie aan code, index of werkboom.*
