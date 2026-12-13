# Release Management — Audit Remediation R1–R6

Beperkte remediationronde op basis van
`docs/updater/RELEASE_MANAGEMENT_INDEPENDENT_AUDIT.md` (baseline: audit
status **READY FOR FUTURE RELEASE PREPARATION**, geen HIGH/CRITICAL).

**Dit is geen release, geen code freeze en geen live-publicatie-toestemming.**
Live publicatie blijft disabled; er zijn geen commits, pushes, builds of
publicaties uitgevoerd.

---

## 1. Status per bevinding

| ID | Ernst | Status | Samenvatting |
|---|---|---|---|
| F-01 | LOW | **Opgelost** | Centralized `approval_status_token()` in `release_gates.py`; enum/`.value`/any-case unified; unknown → WARNING, nooit PASS. Latente `**details`-botsing (`"status"`-key) ook verholpen. |
| F-02 | LOW | **Opgelost** | `FUTURE_OPERATIONS`-string describeert nu de geïmplementeerde R6B-pipeline; live publicatie blijft expliciet disabled. Geen andere verouderde code- of doc-referenties gevonden. |
| F-03 | LOW | **Opgelost** | `ConsumptionStore` heeft nu een cross-process OS-lock (`consumptions.json.lock`, msvcrt/fcntl) rond elke mutatie; verse reload onder lock. 2-proces-race test: exact één winnaar. |
| F-04 | LOW | **Opgelost** | `detect_unexpected_files` is recursief (`rglob`, symlink-safe); discovery blijft top-level (detector ≠ inventory). Nested stray artifacts falen nu de ARTIFACT_INVENTORY-gate. |
| F-05 | INFO | **Bewust uitgesteld** | Two-person approval: architectuuranalyse + aanbeveling (§4). Geen productbeslissing genomen, `required_approvals` ongewijzigd. |
| F-06 | INFO | **Opgelost** | `tools/release_manifest.py` heeft `--installer`/`--installer-architecture` via dezelfde `installer_asset_for_file`-pipeline; strict `InstallerAsset`-schema geverifieerd. |
| F-07 | LOW | **Opgelost (zelfde fix als F-03)** | De gemelde cross-process reserve-race ís de F-03 race; verholpen door dezelfde lock. |
| F-08 | INFO | **Gerapporteerd** | Untracked inventaris in §6; geen Git-acties undertaken. |

## 2. Gewijzigde bestanden

Code:
- `core/release_gates.py` — `approval_status_token()` + sanitized details;
  APPROVAL_GATE gebruikt centrale token.
- `core/release_manager_service.py` — passed `ApprovalStatus`-enum i.p.v. `.value`.
- `tools/release_manager.py` — idem voor `plan`-commando.
- `core/release_publication_plan.py` — `FUTURE_OPERATIONS`-tekst (F-02).
- `core/release_approval_consumption.py` — `_locked()` contextmanager +
  alle mutaties (`reserve`/`consume`/`release`/`mark`) eronder.
- `core/release_integrity.py` — recursieve `detect_unexpected_files`.
- `tools/release_manifest.py` — `--installer`, `--installer-architecture`.

Tests:
- `tools/test_release_gates.py` — `TestApprovalStatusNormalization` (9 tests).
- `tools/test_release_r6.py` — `TestCrossProcessConsumption` (2 subprocess tests).
- `tools/test_release_integrity.py` — 2 nested-directory tests.
- `tools/test_manifest_pipeline.py` — 2 CLI `--installer` tests.

Documentatie: dit bestand. Audit-baseline ongewijzigd bewaard.

## 3. Technische keuzes

**F-01.** De normalisatie zit op één plek (`approval_status_token`) die
`ApprovalStatus`-leden, `.value`-strings, `str(enum)`-vormen en willekeurige
hoofdlettervarianten accepteert; `""`/`"none"` → `"none"`, al het onbekende
→ `"unknown"` (WARNING "unrecognized approval status", nooit PASS). De
gate-`add()`-helper blijft onaangeroerd; de `**details`-botsing is verholpen
 door `approval_details` vóór unpacken te sanitizen (gereserveerde keys
`gate`/`status`/`message` worden weggelaten) — dit was een latente crash die
de case-bug maskeerde.

**F-03/F-07.** Byte-range lock (`msvcrt.locking` op Windows,
`fcntl.flock` elders) op `consumptions.json.lock`; lockfile blijft bestaan
(geen stale-lock na crash). Binnen de lock wordt de cache geforceerd
ververst — een tweede proces read ná de commit van het eerste en faalt
fail-closed ("already RESERVED/CONSUMED"). Geen ændring aan
state-machine, digest- of policycontroles; history blijft append-only in
de records. Reads (`get`/`state_of`) blijven unlocked (single-use
garantie hangt aan de mutaties).

**F-04.** `rglob("*")` met `recurse_symlinks=False` (default) +
`is_symlink()`-skip: de scan kan de search-root niet ontsnappen. Discovery
(`_stage_discovery`) blijft bewust top-level: het -file-check is
een detector voor "patronen die niemand had moeten neerzetten", geen
inventory-bron —-valid assets worden dus niet per ongeluk meegepikt.

**F-06.** De handmatige CLI is een ondersteunde workflow (manifest+sign
offline-flow uit R1); `--installer` hergebruikt `installer_asset_for_file`
+ `manifest_for_files` — identieke schema-validatie als de
Release-Manager-route. Installers blijven strikt buiten `assets[]`.

## 4. F-05 — Two-person approval: analyse (geen implementatie)

**Huidige architectuur:** `ApprovalStore` is append-only JSONL; elk record
draagt `approver_identity.subject_id` (subject ≠ display name) en
`authorization` (policy-digest-binding). `evaluate_approval_status`
berekent VALID uit de *laatste* decision voor de candidate-digest;
`create_decision` weigert een tweede APPROVED voor dezelfde candidate.
`ReleasePolicyConfig.required_approvals` bestaat als gereserveerd veld
(default 1) maar wordt nergens afgedwongen.

**Wat two-person vereist:**
- `ApprovalStore`/`evaluate_approval_status`: tellen van distinct
  `approver_identity.subject_id`s met geldige digest-binding i.p.v. "latest
  wins" — storage-schema kan ongewijzigd blijven (history is er al).
- `service.decide`: bij `required_approvals=2` een tweede APPROVED van een
  *andere* verified subject accepteren i.p.v. "duplicate approval"-weigering;
  pending-state tot quorum.
- Freshness per approver; revoked/invalidated van één approver invalideert
  de quorum-state.
- Policy: `required_approvals` uit `ReleasePolicyConfig` doorvoeren naar
  `policy.check`/`decide`.
- Tests: twee identiteiten, zelf-decisie weigeren, gemengde
  verified/unverified, quorum-invalidatie.

**Inzet:** matig — grotendeels service/store-logica; geen schema-break.
**Noodzakelijk voor 1.0.0?** Productbeslissing. Argumenten voor: een enkele
gecompromitteerde ofvergissing kan één signing-ready approval suscce
edaan. Argumenten tegen:MarwanaOS 1.0.0 is een single-operator desktop-
product; de audit-status staat de deferral expliciet toe. **Aanbeveling:**
vastleggen als expliciete owner-beslissing vóór code freeze; de
architectuur ondersteunt het zonder migratie.

## 5. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_release_gates.py` | 22/22 OK (was 13; +9 F-01) |
| `test_release_r6.py` | 58/58 OK (was 56; +2 F-03 subprocess) |
| `test_release_integrity.py` | 20 tests, 19 pass + 1 pre-existing env-skip (was 18; +2 F-04) |
| `test_manifest_pipeline.py` | 30/30 OK (was 28; +2 F-06) |
| **Volledige release+updater batch** | **486 passed, 1 skipped** in 74.6s (baseline audit: 471+1) |
| `test_auto_update_runtime.py` (PYTHONPATH=.) | 23/23 OK |
| `py_compile` op alle gewijzigde modules | OK |

De skip is de pre-existing environment-afhankelijke skip uit de audit
(baseline ongewijzigd). Geen test is verzwakt of verwijderd; de nieuwe
tests zijn additioneel.

## 6. F-08 — Untracked inventaris (gerapporteerd, geen actie)

`git status --porcelain`: 396 entries (was 386 bij auditstart; delta =
gebruikers-WIP + dit rapport). De volledige R1–R6-levering is **untracked**:

- `core/`: 23× `release_*.py` + `artifact_validator.py`,
  `github_client.py`, `installer_script.py`
- `tools/`: `release_config.py`, `release_manager.py`,
  `test_manifest_pipeline.py`, 16× `test_release_*.py`,
  `test_artifact_validator.py`, `test_github_client.py`
- `ui/release_manager_window.py`
- `docs/updater/` (gehele map, inclusief dit rapport)

Tracked maarmodified (bestaande WIP, niet door deze opdracht):
`tools/release_manifest.py`, `tools/sign_manifest.py`,
`.github/workflows/release.yml`, plus ~250 andere gebruikersbestanden.

**Benodigde toestemming voor latere versiebeheer:** een expliciete
beslissing om de release-management-tree al dan niet te committen
(bijv. als eigen commit(s) los van de Apps-WIP). Geen `.gitignore`- of
reset-acties verricht.

## 7. Resterende risico's en openstaande beslispunten

- **Open:** two-person approval (F-05) — owner-beslissing vereist.
- **Open:** untracked deliverable (F-08) — commit-strategie vereist
  expliciete toestemming.
- **Ongewijzigd uit audit:** geen live Connected-backend, geen
  write-credentials, live adapter onconstructeerbaar — by design.
- Lock-timeout (30s) is een bewuste afweging; een vastgelopen proces blokkeert
  andere transitions maximaal 30s voordat fail-closed.

## 8. Eindbevestiging

- Geen commits, pushes, merges, tags of releases.
- Geen builds/installers/publicaties; geen productiekeys of credentials.
- Geen destructieve acties; alle untracked WIP intact.
- Gewijzigde tracked bestanden: alleen `tools/release_manifest.py`,
  `tools/release_manager.py` (beide reeds modified WIP uit R1–R6,nu verder
  aangepast); alle `core/release_*.py` zijn untracked.
- Gebruikers-WIP (o.a. `apps/marwana_chat*.py`, `core/config.py`,
  `ui/glass.py`, docs) onaangeroerd.

**EINDSTATUS: REMEDIATION COMPLETED** — alle uitvoerbare bevindingen
verwerkt en getest; F-05 (two-person) en F-08 (untracked tree) zijn
bewust openstaande owner-beslissingen, geen technische blokkades.
MarwanaOS is damit **niet** klaar voor code freeze of publicatie.

---

## 9. Verificatieronde (opvolgopdracht, zelfde dag)

Opvolgopdracht verzocht expliciete herbevestiging dat alle bevindingen
werkelijk zijn verholpen, zonder dubbele wijzigingen. Controle uitgevoerd:

| Prompt-ID | Audit-ID | Status | Verificatie |
|---|---|---|---|
| F-01 | F-01 | Ongewijzigd opgelost | `approval_status_token()` aanwezig (`release_gates.py:127`), gate gebruikt token (`:423`); 9 normalisatie-tests groen |
| F-02 | F-02 | Ongewijzigd opgelost | `FUTURE_OPERATIONS` describeert R6B-pipeline (`release_publication_plan.py:40`); live publicatie explicit disabled |
| F-03 | F-06 | Ongewijzigd opgelost | `--installer`/`--installer-architecture` in `tools/release_manifest.py:58-64` via `installer_asset_for_file`; manifests-pijptests groen |
| F-04 | F-03 | Ongewijzigd opgelost | `_locked()` cross-process OS-lock intact (`release_approval_consumption.py:135`); 2-proces-race test groen |
| F-06 | F-04 | Ongewijzigd opgelost | `detect_unexpected_files` recursief via `rglob` (`release_integrity.py:522`); nested/symlink-tests groen |
| — | F-05 | Ongewijzigd uitgesteld | Two-person approval: geen wijziging, `required_approvals` ongewijzigd |
| — | F-08 | Ongewijzigd gerapporteerd | Untracked tree ongemoeid; geen Git-acties |

**Frisse testrun (deze ronde):** 175 passed / 1 skipped op de gerichte
set (`test_release_gates`, `test_release_integrity`, `test_release_r6`
inkl. cross-process, `test_manifest_pipeline`, `test_release_owner_console`,
`test_release_approval_cli`, `test_release_cli`,
`test_release_execution_cli`). Eerdere volledige batch: 441 passed /
1 skipped; owner/updater/auth: 265 passed / 1 skipped; runtime 23/23.

**Owner Console intact:** RM alleen via Owner Console-tab; geen
registry/start-menu-pad; alle 21 service-entrypoints owner-only;
`owner_authorizer` zonder productie-callers; CLI-auth ongewijzigd.
Locales (`en.json`/`nl.json`) onaangeroerd sinds heroestel — git-diff
identiek aan post-restore staat.

**Git-status vóór/na:** identiek (459 entries; delta = doorlopende
gebruikers-WIP + dit addendum). Geen commits, pushes, tags, releases,
builds of publicaties; geen destructieve Git-operaties.

**EINDSTATUS (vervolgronde): REMEDIATED** — alle uitvoerbare
bevindingen waren reeds opgelost en zijn nu herbevestigd getest.
F-05 en F-08 blijven bewuste owner-beslissingen. Geen vrijgave voor
code freeze of publicatie.
