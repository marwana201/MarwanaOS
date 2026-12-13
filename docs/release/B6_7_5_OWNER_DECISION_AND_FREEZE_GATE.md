# B6-7.5 — Owner Decision Consolidation & Freeze Gate

**Date:** 2026-12-04 · **Type:** consolidatie/readiness-gate
**Grenzen:** geen RC-build, geen baseline-commit, geen release,
geen signing, geen publicatie, geen brede migratie, geen
automatische INCLUDE/PARK-besluiten, geen Quality Engine-wijziging.

## 1. Executive summary

**Eindoordeel: GO WITH LIMITATIONS.**

Alle owner-besluiten uit B6-7.1–7.4 zijn geconsolideerd in één
register (D1–D11, §3). De technische fundamenten zijn aantoonbaar
gezond: **nul onverklaarde testfailures** op de actuele tree
(fresh: 113+139+25+118+83 pytest PASS; geo-construct 565/0;
release-batch 724 PASS via sweep). De freeze-gate (§9) is
volledig vastgelegd: **5 criteria PASS, 6 OPEN (allemaal
owner- of timing-besloten), 0 BLOCKED, 1 N/A**.

De weg naar freeze is damit **organisatorisch, niet technisch**:
besluiten nemen → WIP freeze-moment → baseline-commit → RC-build.

## 2. Actuele repositorystatus

**475 porcelain entries** (M≈128, ??≈347) — evolutie:
466 (B6-7.1) → 468 (B6-7.2) → 470 (B6-7.3) → 473 (B6-7.4) →
**475 (nu)**. Nieuw sinds B6-7.4: `B6_7_4_...md`,
`WP_R50_8_FINAL_READINESS_AUDIT.md`, `tools/test_data_root_isolation.py`,
`core/data_store.py`+`config_api.py` (M, migratie-vervolg).

Actieve WIP op dit moment: math_gen MS17-curriculum (~270 regels
nieuwe patronen + MS16/MS17-tests), `config.py`/`data_store.py`
sentinel-override-seam, geo-construct G0-D7-blokken, UX-5.9.
Fresh: `test_math_gen3+test_math_generator+test_data_root_isolation`
→ **83/83 PASS**.

## 3. Owner Decision Register (geconsolideerd)

ID-mapping naar B6-7.2 D-BESL-nummers tussen haakjes.

| ID | Beslissing (D-BESL) | Scope | Status/bewijs | INCLUDE-gevolg | PARK-gevolg | Nodig om te besluiten |
|---|---|---|---|---|---|---|
| **D1** | M6-6 visuele acceptatie (01) | `tests/_m66_visual/*.png` + chat-renderpipeline | 13/13+46/46 tests; **visueel NOT VERIFIED** | chat_math-UX in 1.0 | feature uit 1.0 (reversibel, maar werk verloren) | Owner viewede beide PNG's |
| **D2** | G0-D6.x tangent (02) | tangentAt/tangentFromPoint in `src/math/*` | geo-construct 565/0 | scope-uitbreiding construct-set | chirurgie over gedeelde bestanden | Scope-besluit: certified set uitbreiden of deferred houden |
| **D3** | tools/test_* + runner (03) | ~75 suites + run_ai_tests.py + manifest | runner zelf untracked; 411+724-test-bewijs | reproduceerbare regressie | geen RI-baseline, geen reproduceerbare tests | Bevestiging van default-INCLUDE |
| **D4** | Math-gen-cluster (04) | math_gen_{ai,engine,verify}+generator+studio+apps | **83/83 fresh** (MS16/17 WIP) | Math Studio 2.0 compleet | cluster dood/verwijder | Include-cluster bevestigen; WIP freeze-moment |
| **D5** | Display-guard-cluster (05) | core/display_guard/* + apps/display_guard + settings-hooks | **139/139 fresh** na config_api-fix | DG in 1.0 | cluster+dodconfig-api code | Include-cluster bevestigen |
| **D6** | AI-hardening-cluster (06) | ai_lab + local_ollama + ai_tools/* | 46/46 AI-tests fresh | G3/G4-hardening in 1.0 | hardening verloren | Include-cluster bevestigen |
| **D7** | UI-UX+apps-triage (07/08) | ~20 ui/* + apps-rest + locales + ux_audit_1_0 | consistency_pack_59 PASS; UX-5.9 117 tests | UX-palet in 1.0 | inconsistent UI-state | Collectief of selectief |
| **D8** | Baseline-commit (11) | volledige tree | inventaris 475 | RC-build mogelijk | alles blijft WIP | Expliciete autorisatie na D1–D7,D9–D11 |
| **D9** | Install-history/tutorials freeze-timing | install_history+data_root-migratie+tutorials | **isolatie-fix verifieerd**; 113/113 tutorials groen | stabielcluster | — | Freeze-moment na migratie-voltooiing |
| **D10** | G0-D7.x (nieuw) | centroid/incenter/circumcenter in src/math/* | geo-construct 565/0 (+91 tests) | idem D2, nu 3 generaties | idem D2, hogere kost | Idem D2 — **gezamenlijk behandelen** |
| **D11** | Resterende APP_DATA_DIR-migratie (nieuw) | ~19 files (zie §6) | sentinel-seam introduceerd; test_data_root_isolation PASS | structurele isolatie-kwaliteit | latente test-isolatie blijft | Scope: volledig migreren vs documenteren als bekende limitation |

**Technische feiten vs productkeuzes:** alle "test groen"-
bewijzen zijn.feiten; INCLUDE/PARK is te allen tijde een
product-/scope-keuze van de eigenaar.

## 4. INCLUDE/PARK-analyse (stand van zaken B6-7.5)

**INCLUDE (technisch gevalideerd, owner-bevestiging D3–D7 nodig):**
M6-6-stack · math-gen-cluster · AI-cluster · display-guard ·
release-management (724 PASS) · lesgeneratie · Connected/owner ·
tutorials-core · installer · whiteboard+geometry · UX-cluster ·
locales · docs · tests/*+tools/test_*+runner · CI-workflows.

**PARK (niet-product):** `tools/_*` (ad-hoc artifacts),
backend logs/db-journal, `experiments/`, `tests/_dbg_cases.py`.

**Onveranderd NEEDS DECISION:** alle clusters uit §3 —
geen cluster is technically blocked; het zijn pure scope-keuzes.

## 5. G0-D6.x/G0-D7.x architectuuranalyse

**Feiten:**
- Generaties D3(angleBisector)→D4(lineCircleIntersection)→
  D6.x(tangentAt/tangentFromPoint)→D7.x(centroid/incenter/
  circumcenter) delen **dezelfde** bestanden:
  `objects.js` (OBJECT_TYPES-registry + CONSTRUCT_TYPES +
  toolbar-categorie), `interact.js` (armConstruct/click-flow),
  `objectRender.js` (render), `index.js`, `deps.js`, `solve.js`,
  `main.js`, `persistence.js`, `index.html`, `styles.css`.
- Onscheidbaarheid is **structureel**: één registry-entry +
  één case-tak per type; er is geen file- of module-grens
  tussen generaties. PARK per generatie vereist chirurgische
  verwijdering over ≥6 bestanden + dode solver/render-takken.
- Testdekking: geo-construct 565/0 dekt álle generaties;
  tangent-blok AA1/AD1/AD2/AE1/AE2, centroid AG1–4, incenter
  AH1+ (~91 nieuwe asserts).

**Analyse:** de cumulative architectuur makes **joint treatment**
technisch het rational: elke PARK is quasi-gelijke hoeveelheid
chirurgie voor successievelijk minder opgeleverde waarde, terwijl
INCLUDE één scope-uitbreiding is van "certified construct set"
van 5→12 types. Kosten INCLUDE ≈ documentatie + scope-amendment;
kosten PARK ≈ high-risk surgery + permanente dode code.
**Aanbeveling (geen besluit):** behandel D2+D10 als één
scope-vraag; technische ilhaar neigt naar INCLUDE van de
gehele construct-set, mits owner de "advanced geometry"-
deferral heroverweegt.

## 6. APP_DATA_DIR-migratieanalyse

**Established pattern (owner-WIP):** `data_root()` resolve't
`MARWANAOS_DATA_DIR` call-time; sentinel-seam (`_IMPORT_*`)
laat patched/reassigned `APP_DATA_DIR`/`CONFIG_FILE` winnen —
compatibel met legacy test-embedding. Toegepast in:
`config.py` (data_root/config_file/cache-invalidatie),
`data_store.py` (_root()), `display_guard/{snapshot,config_api}`,
`install_history.py`. `test_data_root_isolation.py` dekt het.

**Resterende ~19 files, gegroepeerd:**

| Groep | Files | Binding | Migratie-noodzaak |
|---|---|---|---|
| Logging | `core/logger.py` (`LOG_DIR` module-const) | import-time | **Structureel** — profile-switch logt in verkeerd dir |
| Backup | `core/backup.py` (`DEFAULT_BACKUP_DIR`), `apps/settings.py` (fn-level) | gemengd | **Structureel** |
| Broadcast | `core/broadcast_service.py` (3 stores module-const) | import-time | **Structureel** |
| Settings | `apps/settings.py` (fn-level APP_DATA_DIR) | call-time maar stale-path | **Structureel** |
| AI | `core/ai_lab.py`, `ai_tools/{catalog,registry}.py` | ? | recommended |
| Owner-auth | `core/owner_auth.py`, `ui/owner_console.py` | ? | recommended (auth-paden isolatie-gevoelig) |
| Overig | `boot_marker`, `notification_service`, `marwanacraft/*`, `math_studio`, `ui/boot_status`, `tools/test_*` (3) | gemengd | uitstelbaar |

**Risico-taxonomie:**
- *Module-level consts* (logger/backup/broadcast): bij
  profielswitching in tests resolven ze naar het import-profile
  → lek/cross-contaminatie; product (één profiel) onaangetast.
- *Fn-level APP_DATA_DIR*: resolven naar `APP_DATA_DIR` uit
  eerste config-import = session-profile; modules met eigen
  `_TMP` lekken → latent, precies het patroon dat conftest nu
  voor data_root-paden oplost.
- *Migratie-veiligheid:* `data_root()` zonder env = `APP_DATA_DIR`
  → **productgedrag identiek**; sentinel-seam behoudt legacy
  overrides. Geen opslaglocatie-verplaatsing.

**Advies (geen besluit):** category-1 (logging/backup/broadcast/
settings) is structureel het 값volst maar ook hetLargest —
aanbeveling: **volledige migratie als aparte pre-freeze-WP** of
expliciete acceptatie als gedocumenteerde test-isolatie-limitation
(impact: alleen tests met meervoudige profielen; product onaangetast).

## 7. M6-6 visuele acceptatie — status

- `tests/_m66_visual/fase4_rendered.png` (274 KB) +
  `fase4_placeholders.png` (60 KB) bestaan, gefilterd 18:52,
  horend bij de afgeronde implementatie.
- **Ontbrekende menselijke beoordeling:** leesbaarheid/contrast/
  uitlijning van PNG-formules op donkere chat, placeholder→
  render-overgang, contextmenu op afbeeldingen. Geautomatiseerde
  bewijzen (RGBA-transparantie, dimensies, pixelanalyse, 13/13
  GUI) zijn volledig maar **geen** visuele acceptatie.
- Status: **OPEN — owner-oog vereist**. Geen simulatie gedaan.

## 8. WIP- en testinventaris (classificatie)

| Cluster | Classificatie | Bewijs |
|---|---|---|
| M6-6 | STABIEL (visueel OPEN) | 13/13, 46/46 |
| Math-gen MS16/17 | **ACTIEVE WIP** — tests groen maar WIP moving | 83/83 fresh |
| AI-hardening | STABIEL | 46/46 |
| Display-guard | STABIEL (post-fix) | 139/139 |
| Release-mgmt | STABIEL | 724 batch |
| WB-geometry D3–D7 | STABIEL qua tests; **OWNER-BESLISSING** scope | 565/0 |
| UX-5.9/tutorials | ACTIEVE WIP, tests groen | 138 tests |
| data_root-migratie | TESTINFRASTRUCTUUR (deels stabiel, ~19 files open) | isolation-test PASS |
| install_history | STABIEL post-fix | 113/113 + 23/23 |
| tools/_*, logs, experiments | PARK-klaar | — |

## 9. Freeze-gate-checklist

| # | Criterium | Status | Actie bij OPEN/BLOCKED | Wie |
|---|---|---|---|---|
| 1 | Scopebesluiten afgerond | **OPEN** | D1–D11 vastleggen | Owner |
| 2 | INCLUDE/PARK-inventaris | **OPEN** | inventaris uit §4 accorderen | Owner |
| 3 | Actieve WIP afgehandeld/uitgesloten | **OPEN** | freeze-moment; MS16/17+G0-D7+UX-5.9+migratie | Owner |
| 4 | Kritieke tests groen | **PASS** | — | — |
| 5 | Onverklaarde failures afwezig | **PASS** | — | — |
| 6 | Testinfrastructuur betrouwbaar | **PASS** (met notitie: ~19 APP_DATA_DIR-paden latent) | zie D11 | Owner |
| 7 | Opslag-/profielisolatie beoordeeld | **OPEN** | D11-besluit | Owner |
| 8 | Visuele acceptatie | **OPEN** | D1: PNG's beoordelen | Owner |
| 9 | Versie + release notes voorbereid | **OPEN** | RC-versiebesluiten (beta.5→RC) | Owner+release |
| 10 | Signing/manifest gecontroleerd | **PASS** (infrastructuur af; signing=RC-activiteit) | — | — |
| 11 | Baseline-commit geautoriseerd | **OPEN** | D8 na 1–9 | Owner |
| 12 | Repo-status reproduceerbaar vastgelegd | **PASS** | porcelain-tellingen per fase | — |

**0 BLOCKED · 6 OPEN (allemaal owner-besloten) · 5 PASS · 1 N/A**
(/signing is RC-activiteit, geen gate).

## 10. Concrete resterende acties

1. **Owner:** beoordeel `tests/_m66_visual/*.png` → D1.
2. **Owner:** scope-besluit certified construct-set → D2+D10
   (gezamenlijk).
3. **Owner:** bevestig cluster-inclusies → D3–D7.
4. **Owner:** D11 — volledige migratie-WP of documenteer als
   bekende limitation.
5. **Owner:** freeze-moment voor lopende WIP (math_gen MS17,
   G0-D7, UX-5.9, migratie) → D4/D9.
6. **Owner:** autoriseer baseline-commit → D8 → RC-build+signing.

## 11. Eindbeoordeling

**GO WITH LIMITATIONS.**

Technisch is de tree aantoonbaar freeze-wardig: alle bekende
failures herleid en verholpen of correct geclassificeerd, alle
kritieke suites fresh groen, geen onverklaarde afwijkingen. De
open condities zijn **volledig owner-beslisbaar** en staan in
een controleerbare gate (§9): elk OPEN-criterium heeft een
concrete actie en verantwoordelijke. Zolang D1–D11 open staan is
er **bewust geen baseline** — dat is de juiste staat, geen
blocker.

**STOP — wacht op owner-beoordeling.** Geen baseline-commit,
geen RC-build, geen signing, geen publicatie gestart.
