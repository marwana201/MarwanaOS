# WP-SCOPE-01 — MarwanaOS 1.0.0 Scope Lock / Owner Decision Document

**Datum:** 2026-12-13 · **Status: SCOPE LOCKED** — alle tien owner-besluiten Definitief vastgelegd
**Basis:** `docs/WP_MASTER_PRIORITY_04_WIP_INVENTORY.md`, `docs/MASTER_ROADMAP_STATUS.md`, `docs/marwanai/REIMAGINED_RELEASE_READINESS_REVIEW.md`

---

## 1. Reeds goedgekeurde besluiten (behouden)

- MarwanaOS 1.0.0 = **local-first teacher OS**; release **rechtstreeks naar stabiele 1.0.0, geen beta.6**.
- Identiteit: Elegant Floating Glass + Scientific Minimalism.
- Productdelen in de visie: Desktop, Whiteboard, Math Studio, MarwanAI, Connected, Display Guard, Owner Console/Release Management.
- Connected is 1.0.0-scope; Whiteboard is kernproduct; AI Math Animations is onderdeel van Math Studio/Whiteboard-ervaring; cloud én lokale AI blijven; NL/EN is releaseverwachting.
- Unified Experience **gesloten** — niet heropenen zonder concreet bewijs.
- Owner Console blijft lokaal/privé; productiebackend is **geen** harde voorwaarde.

## 2. DEFINITIEVE OWNER-BESLUITEN (Q1–Q10)

| # | Besluit | Definitieve scope |
|---|---|---|
| **Q1** | **MarwanAI: IN** | MarwanAI Reimagined behoort tot 1.0.0. Hybride AI-visie behouden; WebView2-default + Tk-fallback valideren; R4H-readiness als technische basis; migratie gecontroleerd integreren; geen onbedoelde config-wijzigingen. |
| **Q2** | **`apps/marwana_ai.py`-verwijdering: JA** | Oude module mag vervangen worden door `marwanai_web`. Voor commit: alle imports/registry/startup-controles, functionaliteit-overname verifiëren, Tk-fallback behouden, geen dual-active architectuur. |
| **Q3** | **Tutorials: DEFER** | Geen Tutorials-commit in 1.0.0-route; alle Tutorials-WIP behouden; `_ttag`-hunks niet verwijderen/herschrijven; geen functionaliteitsverlies in bestaande apps. |
| **Q4** | **GeoGebra: CONDITIONAL IN** | Opname als WP-05x volledig groen; bij onvoldoende validatie uitstellen; geen geforceerde integratie. |
| **Q5** | **Display Guard: IN** | Hoort bij 1.0.0; afzonderlijk commit-WP; gerichte stabiliteits- en lifecyclevalidatie; bestaande functionaliteit behouden. |
| **Q6** | **VLOEIENDHEID F-01/F-20: IN, KLEIN** | Kleine relevante polish; scope beperkt tot bestaand F-01/F-20-werk; geen breed redesign of visuele-identity-wijziging; niet-gerelateerde motion/design-WIP behouden. |
| **Q7** | **AI Math Animations: GEACCEPTEERD** | ANIMATION_01–05 + PLAYBACK-resultaten = productacceptatie. 2D-kern (maken/bewerken/previewen/afspelen/overdragen naar Whiteboard) in 1.0.0; **3D uitgesteld**; geen heropening van gevalideerde delen. |
| **Q8** | **10 unmanaged Tk-regressies: GEACCEPTEERD** | 9 stale m64 + 1 math_html als pre-existing testproblemen; geen automatische releaseblokkade; documenteren; optionele separate fix-WP (niet vermengen met andere streams). |
| **Q9** | **math_html SVG-duplicatie: BEKEND ISSUE** | Gedocumenteerde kleine beperking; geen verplicht herstel in 1.0.0-scope tenzij nieuw bewijs ernstige gebruikersimpact aantoont. |
| **Q10** | **Handmatige MarwanAI UX-acceptatie: NIET VEREIST** | R4H bridge-bewijs volstaat; geen extra acceptatieronde als releasevoorwaarde; technische beperkingen blijven gedocumenteerd; geen nieuwe settings/defaults. |

## 3. Gevolgen voor de 1.0.0-scope

### IN 1.0.0 (verplicht)
Committed HEAD-basis · Release Management + Owner Console · Startup/desktop/core-WIP (selectief per hunk) · Whiteboard · Connected + backend-share · Math Studio + generator · AI Math Animations (2D-kern) · MarwanAI Reimagined · i18n-residuals (NL/EN) · Display Guard · VLOEIENDHEID F-01/F-20 (klein).

### Voorwaardelijk IN
- **GeoGebra** — alleen als WP-05x volledig groen; anders deferred.

### UITGESTELD naar post-1.0.0
- **Tutorials** (Q3) — volledig subsystem WIP behouden, geen commit.
- **AI Math Animations 3D** (Q7).
- **MarwanCraft update-mode**, **experiments/**, **junk-cleanup** (P3).
- **math_html SVG-duplicatie** (Q9 — known issue, geen fix vereist).
- **10 Tk-regressies** — pre-existing, optionele aparte fix-WP (Q8).

## 4. Acceptatiecriteria & bekende beperkingen

- **MarwanAI:** R4H GO WITH LIMITATIONS geldt; WebView2-default + Tk-fallback proven; V1_SCOPE-volledigheid aangetoond; Q2-import/registry/startup-controles verplicht vóór commit; geen dual-active architectuur.
- **GeoGebra:** alleen bij volledig groene WP-05x-validatie.
- **Display Guard:** eigen stabiliteits/lifecycle-tests vereist.
- **F-01/F-20:** minieme scope, geen redesign.
- **Bekende beperkingen (gedocumenteerd, geen blockers):** R3 EOS-timeout, R4 blank-open, R10–R11 UX-gaps (MarwanAI); math_html svg-duplicatie; 10 pre-existing Tk-regressies; 3 i18n-consumer-wiring-skips (activeren bij owning-stream commits); `config_file`-diagnostic (onschuldig).

## 5. Roadmapconsistentie (Fase 2)

`docs/MASTER_ROADMAP_STATUS.md` en `docs/WP_MASTER_PRIORITY_04_WIP_INVENTORY.md` blijven **grotendeels consistent** — Priority-3-sectie "Existing 1.0.0 scope/release requirements remain in force" dekt deze lock. **Geen automatische roadmap-wijziging doorgevoerd**; eventuele status-update (owner-gates.closed) is een apart documentatie-WP.

## 6. Volgende stap (niet gestart)

Na owner review: **WP-RLS-01** (Release Management & Owner Console commit) en **WP-STARTUP-01** (selectieve startup/core-integratie) mogen worden voorbereid. Implementatie pas na expliciete opdracht.

*Scope vastgelegd conform alle tien owner-besluiten; geen code/staging/commit gewijzigd.*
