# Owner Console — Release Center

One-click stable release publication for MarwanaOS, embedded in the
private Owner Console (Release Management → **Publish** section).

First target: **MarwanaOS 1.0.0 — First Stable Release**.

The owner never touches GitHub Releases or Cloudflare manually: the
Release Center prepares, validates, publishes (after explicit
confirmation), deploys the website and verifies everything live.

---

## 1. Architectuur

The Release Center is a thin orchestration layer on top of the existing
R1–R6 release machinery — no second updater or release architecture was
created.

```
Owner Console (ui/release_manager_window.py, "publish" section)
        │  owner session + Permission.PUBLISH_RELEASE + explicit confirm
        ▼
core/release_manager_service.py
        │  release_center_status / publish_release / retry_website_deploy
        ▼
core/release_pipeline.py            ← phases A–F, journal, resume
        │
        ├─ PREPARE / VALIDATE     local checks (repo, artifacts, hashes,
        │                          broadcasts.json, signing key, notes)
        ├─ PUBLISH_GITHUB         core/release_git_remote.py (commit push)
        │                          core/release_live_client.py (GitHub API)
        │                          core/release_publication_transaction.py
        │                          (draft → assets → publish → manifest → verify)
        ├─ PUBLISH_WEBSITE        core/website_deploy.py (git push →
        │                          Cloudflare Pages auto-deploy → live verify)
        └─ VERIFY                  release page + manifest signature + site
```

### New modules

| Module | Role |
|---|---|
| `core/release_pipeline.py` | Phase orchestrator A–F, persisted state, history journal, idempotent resume |
| `core/release_live_client.py` | Live `PublicationAdapter` for GitHub Releases + Contents APIs |
| `core/release_git_remote.py` | Remote commit verification + gated `git push` |
| `core/website_deploy.py` | Website deploy via git push + production-URL verification |
| `core/release_credentials.py` | `publication_credential_provider()` — env PAT → Git Credential Manager |

### Changed modules

| Module | Change |
|---|---|
| `core/release_execution.py` | `new_execution_request` accepts LIVE only with a valid `LiveCapability` + token |
| `core/release_authorization.py` | New `Permission.PUBLISH_RELEASE` (verified-only in production-readiness mode) |
| `core/release_publication_client.py` | Allowlist extended with read-only `/commits/<sha>` lookups |
| `core/release_manager_service.py` | `release_center_status`, `publish_release`, `retry_website_deploy`, real `live_status` |
| `ui/release_manager_window.py` | New "Publish" section: status grid, blockers, confirm dialog, retry-website |
| `locales/en.json`, `locales/nl.json` | `rm.publish.*`, `rm.pub.kv.*`, `rm.nav.publish` keys |

---

## 2. Publicatieproces (fases A–F)

| Fase | Wat er gebeurt |
|---|---|
| **A — Prepare** | `version.json` == releaseversie; `broadcasts.json` test-data check; artefacten bestaan + SHA-256; `RELEASE_NOTES.md` + `_NL`; signing key aanwezig; suspicious root files gerapporteerd |
| **B — Validate** | Plan readiness `APPROVED_FOR_FUTURE_REVIEW`, approval record, gates — plus de volledige `run_preflight` (fresh candidate-hashes, gate/her-evaluatie, approval-her-validatie) direct vóór de eerste remote call |
| **C — Owner Approval** | UI-toestemming: de publish-knop is disabled zolang blockers bestaan; de bevestigingsdialoog somt de externe acties op. De service eist daarnaast `Permission.PUBLISH_RELEASE` én `owner_confirmed=True` |
| **D — Publish GitHub** | Credential acquisition (env `MARWANAOS_GITHUB_TOKEN`/`GITHUB_TOKEN`, daarna GCM) → live adapter → remote commit-check (push van `source_commit` alleen als die nog niet remote is) → bestaand-release/draft detectie (idempotent, geen duplicaten) → Ed25519-signing key laden → `run_execution` LIVE: draft → asset-upload → draft-verify (re-download + re-hash) → publish → manifest sign → manifest publish (Contents API → `main/updater_manifest.json`) → final verify |
| **E — Publish Website** | `git add -A` + commit + push in de website-repo (Cloudflare Pages build automatish) → poll productie-URL tot release-marker verschijnt (timeout 240s) |
| **F — Verify** | Release-pagina live, `updater_manifest.json` live + Ed25519-signature verifieerd tegen `OFFICIAL_RELEASE_PUBLIC_KEY`, website geverifieerd, eindrecord in history |

### Partial-failure-afhandeling (WP-06)

- Elke fase-state wordt direct gepersisteerd
  (`<workspace>/release-pipeline/<workflow_id>.json`) en elke stap in
  `<workspace>/release-history.jsonl` gejournaled.
- Website-faal na GitHub-succes → status `GITHUB_DONE_WEBSITE_FAILED`,
  de GitHub-release blijft onaangeroerd, en de UI toont **"Retry
  website deploy"** die alléén `publish_website` + `verify` draait.
- Bestaande gepubliceerde release met alle assets → phase markeert
  "already published", er wordt niets gedupliceerd.
- Bestaande *draft* voor dezelfde tag → phase blokkeert met een
  reconcile-instructie; nooit een tweede draft.
- Timeouts/5xx op writes → `RemoteResultUnknown`; de transactie
  reconcilieert vóór elke retry (bestaande R4-mechaniek).
- Approval is single-use: na remote side-effects is een nieuwe
  (re-)approval vereist — exact zoals de bestaande consumptieregels.

---

## 3. Beveiliging (WP-07)

- **Owner gate**: elke service-methode eist eerst een live local-owner
  session (`owner_auth_service.verify_session`) — fail-closed.
- **Permission**: `PUBLISH_RELEASE` is verified-only in
  production-readiness policy mode; development mode staat het toe maar
  stamp het eerlijk als local-unverified.
- **LiveCapability**: LIVE-mode is alleen construeerbaar met een vers
  `LiveCapability`-token dat in `publish_release` wordt gemunt — geen
  config/env/CLI-route bestaat.
- **Credentials**: token mémoire-only (nooit gelogd/gepusht);
  acquisition via `MARWANAOS_GITHUB_TOKEN`/`GITHUB_TOKEN` of Git
  Credential Manager (`git credential fill`). Fine-grained PAT met
  `Contents: Read and write` is voldoende (dekt Releases + Contents APIs).
- **API-op-perking**: alle paden gevalideerd tegen de endpoint-allowlist;
  contents-writes alleen voor `updater_manifest.json`.
- **Signing key**: `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`
  — buiten de repo, nooit gelezen tot de publish-fase, nooit in logs.
- **Geen secret in frontend**: de UI praat alleen met de service.

---

## 4. GitHub-integratie

- `core/github_client.py` blijft strikt GET-only (ongewijzigd).
- Schrijfbewerkingen leven uitsluitend in `release_live_client.py`
  achter de `PublicationAdapter`-contract + `LiveCapability`.
- Gebruikte endpoints: `POST/PATCH/GET /repos/{o}/{r}/releases[...]`,
  `POST .../assets`, `GET .../releases/assets/{id}` (verificatie),
  `GET/PUT /repos/{o}/{r}/contents/updater_manifest.json`,
  `GET /repos/{o}/{r}/commits/{sha}`.
- Tag `v{version}` wordt door GitHub aangemaakt bij publicatie van de
  release; `source_commit` moet op de remote bestaan — anders push de
  pipeline precies die commit naar `refs/heads/{source_ref}`.

## 5. Cloudflare-integratie

- De website (`../marwanaos-website`, GitHub
  `marwana201/marwanaos-website`) is Git-connected aan Cloudflare Pages:
  push naar `main` triggert automatisch build+deploy. Geen API-token
  nodig, geen nieuwe infrastructuur.
- `WebsiteDeployer` committed lokale website-wijzigingen (dedicated
  repo), pusht, en pollt `MARWANAOS_WEBSITE_URL`
  (default `https://marwanaos-website.pages.dev`) tot de
  release-marker (versie) live staat.
- Als de Pages-koppeling ooit verandert (Direct Upload), is de
  deployer het enige punt dat moet worden vervangen — pipeline en
  transactie zijn daar onafhankelijk van.

## 6. Herstelprocedure

| Situatie | Actie |
|---|---|
| Website-deploy mislukt | "Retry website deploy" in de Publish-sectie (of `service.retry_website_deploy`) |
| GitHub-faal vóór side-effects | Oplossen + opnieuw `publish_release` — prepared phases worden overgeslagen |
| GitHub-faal ná side-effects | Recovery-sectie → `assess_execution`; approval is consumed → hernieuwen + reconciliëren |
| Draft blijft hangen | Draft handmatig verwijderen op GitHub of Publication ID noteren; pipeline blokkeert bewust tot dat gebeurt |
| Console-crash tijdens publicatie | Restart → Publish-sectie toont pipeline-state; run hervat idempotent |

## 7. Testresultaten

`tools/test_release_pipeline.py` — **16 tests, all mocks, geen network**:

- ✅ volledige pipeline (prepare→verify) met realistische R4-fixture
- ✅ owner-confirmation verplicht
- ✅ missing artifact / hash mismatch / test broadcasts / missing key → blocked
- ✅ ontbrekende credentials → github-phase blocked, niets remote
- ✅ GitHub ok + website fail → `GITHUB_DONE_WEBSITE_FAILED` → website-only retry zonder duplicate release
- ✅ netwerktimeout tijdens upload → `REMOTE_RESULT_UNKNOWN` vastgelegd, draft-conflict guard bij retry
- ✅ restart-hervatting slaat completed fases over
- ✅ dubbele publicatie → "already published", geen duplicate
- ✅ ongeldige manifest-signature → verify FAILED
- ✅ service-gating: owner vereist, confirmation vereist, status rapporteert blockers

Bestaande suites: 398 release-tests pass; 3 outdated invariant-tests
bijgewerkt (`live_status` AVAILABLE/BLOCKED, version.json-seed).

## 8. Bekende beperkingen

- De website-deploy estrategia is **git-push** — werkt alleen als de
  website-repo Git-connected is aan Cloudflare Pages (huidige opzet).
  Verificatie faalt eerlijk als dat niet zo is.
- `git add -A` in de website-repo commit alles — acceptabel omdat het
  een dedicated site-repo is; de pipeline commit NIET in de
  MarwanaOS-repo zelf.
- De MarwanaOS-repo mag dirty zijn; de release-artifacts komen uit de
 validated discovery-record, niet uit de git-state. `source_commit`
  wordt wel naar de remote gepusht als die er nog niet is.
- GitHub draft-reconcile is bewust conservatief: bestaand draft →
  block + instructie, geen auto-afhandeling.
- Live publicatie is ONLY bereikbaar via Owner Console (of directe
  service-call met owner_authorizer) — geen CLI-route.

## 9. InBEDRijfname-checklist (1.0.0)

1. Commit de release-WIP (goedgekeurd).
2. Build installer + app-packages, place in discovery dirs.
3. Genereer `updater_manifest.json` — de pipeline signeert en publiceert
   'm automatisch tijdens publish (signing key moet aanwezig zijn).
4. Zet `MARWANAOS_GITHUB_TOKEN` (fine-grained PAT) of sla PAT op in Git
   Credential Manager.
5. Owner Console → Releases → workflow selecteren → plan + approval.
6. **Publish** → blockers oplossen → bevestigen → pipeline draait A–F.
7. Verify de live release + website handmatig als extra controle.
