# WP-RELEASE-1.0.0-OWNER-CONSOLE-FIX-INTEGRATION — Eindrapport

Datum: 2026-12-16 · Integratie van de workflow-discovery fix in de
1.0.0 release candidate. **Geen push/tag/release/deploy/Publish;
geen workspace overschreven; geen history verwijderd; geen
signing-key of credential gewijzigd; artefacten onaangeroerd.**

---

## 1. Review van de uncommitted wijzigingen

Exact twee bestanden gewijzigd — beide minimo-invasief:

**`ui/release_manager_window.py`** (3 edits, +6/−2):
- `_render_workflows()`: bij lege workflow-lijst of `ctx=None` wordt
  automatisch de **Prepare**-sectie getoond (entry-point tot de
  dry-run die workflows creert).
- `_show()`: de `prepare`-sectie is zonder workflow-context
  bereikbaar; alle andere secties blijven fail-closed gated op
  `rm.select.workflow`.
- `_view_prepare()`: `ctx is not None`-guard (voorkomt
  AttributeError zonder workflow).

**`tools/test_release_owner_console.py`** (2 edits):
- Drie testen kregen `root=tempfile.mkdtemp()` — test-isolatie:
  ze assertingen op een lege store maarden voorheen de échte
  `%LOCALAPPDATA%`-store (failden sinds de BLOCKED-records bestonden).
  Geen productcode gewijzigd.

Geen extra bestanden vereist. `git status`: alleen deze 2 modified;
verder niets.

## 2. Workspace-rename verificatie

- `release-work\1.0.0` → `release-work\1.0.0.blocked-wf-20261216111509`
  (reversibel; oude dry-run data blijft volledig bewaard).
- De vier BLOCKED-workflow-records zijn **intact en zichtbaar** in
  `list_workflows()` (state=BLOCKED, history bewaard).
- Geen workspace is overschreven; het verse pad `1.0.0` is pas door
  de nieuwe dry-run opnieuw aangemaakt.

## 3. End-to-end verificatie (verse dry-run, default root)

`ReleaseOrchestrator` direct aangeroepen (local-only, identiek aan de
dry-run-engine; service/CLI-laag is owner-passphrase-gated):

- **`wf-20261216154753-1904a7` → `DRY_RUN_COMPLETED`**, 0 blockers,
  workspace `release-work\1.0.0` opnieuw aangemaakt,
  preview `READY_FOR_REVIEW`.
- `list_workflows()`: nieuw record staat **bovenaan** (auto-select
  target) — de 4 BLOCKED-records eronder als historiek.
- `load_context('wf-20261216154753-1904a7')` geslaagd via service
  (test-seam `owner_authorizer`):
  - `state=DRY_RUN_COMPLETED`, `version=1.0.0`
  - `candidate_id=cand-ee7d396bcdf755ea59730d56`
  - `approval_status=NONE` (owner moet nog approven — verwacht)
  - `gates` geëvalueerd; `plan=None` (owner bouwt plan in UI)
  - `identity_status=unverified` (wordt pas bij publish-fase
    live geverifieerd — verwacht)
- Prepare-zonder-workflow: codepad geverifieerd (`_show("prepare")`
  reachable, `_view_prepare` ctx-guard); visuele check door owner.

## 4. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_release_owner_console.py` | **19/19** (was 16/19 — isolatie-fix) |
| pipeline + live-client + status-gate + candidate + orchestrator + execution + approval + broadcasts_clean | **151/151** |

`ui/release_manager_window.py` compileert schoon. De tkinter-UI zelf
heeft geen unit-test — visuele verificatie door de owner is de
definitieve check ( WP-eis).

## 5. Ongewijzigde release-inhoud

- `release-config.json`, `version.json`, CHANGELOG, RELEASE_NOTES:
  onaangeroerd (git: geen wijzigingen).
- Artefacten: zip sha256 `37c59d05…` her-verified == SHA256SUMS;
  installer `bc22b082…`; dry-run validatie `pass`.
- Signing key (`%LOCALAPPDATA%\MarwanaOS-Keys\…pem`): niet aangeraakt;
  `OFFICIAL_RELEASE_PUBLIC_KEY` ongewijzigd.
- `updater_manifest.json` op main: nog beta.5 (pipeline herschrijft
  tijdens publish — verwacht).

## 6. Moet de geïnstalleerde app worden herbouwd?

**Ja, voor de Owner Console.** De Owner Console draait in de
PyInstaller-gefreezte MarwanaOS-build; die bevat de oude
`release_manager_window.py`. Twee opties:

1. **Repo-run** (snelst, geen rebuild): Owner Console vanuit de
   repository starten (`python main.py` → Owner Console), dan is de
   fix direct actief.
2. **Rebuild**: `tools/build_release.ps1` opnieuw draaien → nieuwe
   installer/dist met fix — alleen nodig als de owner de
   geïnstalleerde app blijft gebruiken. De releasé-artifacts zelf
   (zip/installer voor 1.0.0) hoeven **niet** herbouwd te worden:
   de fix zit in de Owner Console-laag, niet in het product dat
   publishes. Let op: de 1.0.0-zip bevat de oude UI — acceptabel,
   want de fix is pas relevant voor díe release zelf; een rebuild
   van de zip is optioneel en niet vereist voor publicatie.

## 7. Wat de owner nu doet

1. Owner Console openen (repo-run of herbouwde app).
2. **Releasebeheer** → de nieuwe workflow
   `wf-20261216154753-1904a7` (DRY_RUN_COMPLETED) staat bovenaan en
   is auto-geselecteerd; Prepare is direct bereikbaar.
3]. Verder: plan → approval → **Publish MarwanaOS 1.0.0** (met
   owner-passphrase).

## Conclusie

Fix is geminimaliseerd, getest (151 groen), end-to-end geverifieerd
tot `load_context`+candidate+gates, en de verse DRY_RUN_COMPLETED
workflow staat klaar in de default store voor de Owner Console.
Alle releasé-inhoud, artefacten en signing-materiaal ongewijzigd.

**READY FOR OWNER CONSOLE RETEST**
