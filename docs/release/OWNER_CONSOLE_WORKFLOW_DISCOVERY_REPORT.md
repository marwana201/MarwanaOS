# WP-RELEASE-1.0.0-OWNER-CONSOLE-WORKFLOW-DISCOVERY — Eindrapport

Datum: 2026-12-16 · Read-only investigatie + minimale lokale fixes.
**Geen push/fetch/commit/tag/publish/deploy; geen passphrase Asked;
geen workflow gedupliceerd; geen security-control verzwakt.**

---

## 1. Root cause — drie samenwerkende lagen

### Laag A — Data: vier BLOCKED workflow-records, nul bruikbare

De store `%LOCALAPPDATA%\MarwanaOS\release-work\_workflows\` bevat
4 records, **allemaal `BLOCKED`**:

| Workflow | Stage vd. blockering |
|---|---|
| `wf-20261216111509-b6b972` | **validation**: FAIL×13 — oude beta-zips (beta.1/beta.2/…) en `dist_100` lagen nog in discovery-dirs (later gearchiveerd, maar record blijft BLOCKED) |
| `wf-20261216111545-36b7bb` | **workspace**: `release-work\1.0.0` bestaat al — "never overwritten" |
| `wf-20261216111553-56f6f1` | idem |
| `wf-20261216150150-1f0be2` | idem (mijn verify-run) |

Het workspace-conflict is **by design**: één workflow per versie per
workspace-root, existing data wordt nooit overschreven. Daardoor kon
sinds 11:15 géén enkele nieuwe 1.0.0 dry-run starten.

### Laag B — State: stale workspace blokkeerde elke retry

`release-work\1.0.0` (residu van de gefaalde 11:15-run) bestond nog
→ elke dry-run voor 1.0.0 eindigde direct op `workspace blocked`.

**Lokale fix uitgevoerd (reversibel, niets verwijderd):**
`release-work\1.0.0` → `release-work\1.0.0.blocked-wf-20261216111509`.
HetPad `1.0.0` is weer vrij; oude data blijft bewaard.

### Laag C — UI deadlock (codebug)

`ui/release_manager_window.py`:
- `_show()` toonde voor **elke** sectie `rm.select.workflow` wanneer
  `self._ctx is None` — inclusief **Prepare**, de enige sectie met de
  "Run dry-run"-knop die een workflow *creëert*.
- Auto-select kiest het nieuwste record (`wf-…150150`, zonder
  workspace-path) → `load_context()` gooit
  `"workflow has no workspace path"` → `_ctx` blijft `None` →
  **alle** secties tonen "Selecteer links een workflow."
- De sidebar toonde wel de 4 BLOCKED-workflows, maar elk selecteren
  faalt (3× geen workspace-path; 1×state BLOCKED zonder candidate).

**Lokale fix uitgevoerd** (`ui/release_manager_window.py`, 3 edits):
1. `_show()`: de `prepare`-sectie is nu ook zonder workflow-context
   bereikbaar (alle andere secties blijven gated — fail-closed
   ongewijzigd).
2. `_view_prepare()`: `ctx is not None`-guard toegevoegd.
3. `_render_workflows()`: bij lege/ falende context wordt automatisch
   de **Prepare**-sectie getoond — de Dry-run-knop is direct zichtbaar.

De permissie-laag is onaangeroerd: `service.run_dry_run()` eist nog
steeds `Permission.PREPARE_RELEASE` + live OwnerSession.

## 2. Where the workflow should appear

Owner Console → tab **Releasebeheer** (`releases`) → linker sidebar
**Workflows** + sectienavigatie (Overview / Prepare / Validation /
Approval / Simulation / Publish / History / Recovery / Config).
Een workflow-record ontstaat **uitsluitend** door een(voltooide)
dry-run: `service.run_dry_run(config)` → orchestrator →
`WorkflowStore` onder `%LOCALAPPDATA%\MarwanaOS\release-work\_workflows`.
Er is géén "pipeline registry" —records zijn de.discovery-bron.

## 3. Permissions / logs / pipeline-integriteit

- **OwnerSession**: niet het probleem — service is fail-closed zonder
  token en de panelkrijgt de live `OwnerSession.token` (getest).
- **Audit/logs**: de BLOCKED-state + workspace-conflict staat in de
  workflow-records zelf; Activity&Audit bevat geen discovery-fouten
  (het is een data/state-probleem, geen exception-path).
- **Pipeline**: `core/release_pipeline.py`, `release-config.json`,
  artefacten (zip+installer+checksums) en signing key zijn intact en
  geverifieerd (verse dry-run `DRY_RUN_COMPLETED`,
  FINAL_OWNER_CONSOLE_READINESS_REPORT.md).

## 4. Tests vereist vóór owner-retry

- `tools/test_release_owner_console.py`: **19/19 groen** —
  3 tests bleken environment-afhankelijk (hadden echte storerecords
  nodig); gefixt door `root=tempfile.mkdtemp()` (test-isolatie,
  geen productwijziging).
- Release-suite: pipeline + live-client + status-gate + candidate +
  orchestrator: **87/87 groen**.
- `ui/release_manager_window.py` compileert schoon; tkinter-UI heeft
  geen unit-test — owner-verificatie visueel vereist.

## 5. Resterende owner-acties

1. MarwanaOS (repo-code of geïnstalleerde build met deze fix)
   openen → Owner Console → **Releasebeheer**.
2. Links **Prepare** staat nu direct open (of klik erop) →
   **"Dry-run starten…"** → selecteer
   `C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS\release-config.json`.
3. Wachten tot `DRY_RUN_COMPLETED` → de workflow verschijnt links en
   wordt auto-geselecteerd → verder met plan → approval → Publish.
4. Optioneel opruimen: de 4 oude BLOCKED-records in de sidebar zijn
   onschuldig historiek (klik geeft een informatieve fout; ze zijn
   niet te laden). Het hernoemde
   `1.0.0.blocked-wf-20261216111509`-archief kan later worden
   verwijderd als alles grisjk is.

## Let op / riscos

- De UI-fix en test-fix zijn **lokaal, uncommitted** — de
  geïnstalleerde MarwanaOS-build bevat ze niet. Voor de Owner
  Console vanuit de repo te draaien of eerst committen+builden.
- De Sidebar toont nog 4 BLOCKED-workflows; het nieuwe
  DRY_RUN_COMPLETED-record wordt als nieuwste auto-geselecteerd.
- Geen externe actie mogelijk zonder owner-passphrase + confirm.

## Conclusie

Root cause was geen ontbrekende registry of permissieprobleem, maar
een combination van (a) vier BLOCKED dry-run records waarvan de
laatste niet-unloadbaar was, (b) een immutable leftover-workspace
die elke 1.0.0-retry blokkeerde, en (c) een UI-deadlock waardoor de
enige workflow-scheppende actie onbereikbaar was. Alle drie zijn
lokaal verholpen; de owner kan de dry-run opnieuw starten.

**WORKFLOW_DISCOVERY_FIXED_LOCALLY**
