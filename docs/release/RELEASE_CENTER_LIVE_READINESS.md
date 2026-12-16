# WP-RELEASE-CENTER-LIVE-READINESS-01 — Live-Readiness Audit

**Onderwerp:** Owner Console Release Center — definitieve audit vóór de
eerste echte publicatie (MarwanaOS 1.0.0).

**Scope:** credentialketen, rechten, secret-hygiëne, capability/owner
gates, GitHub-transactiecoherentie, Cloudflare-deploy, productionele
verificatie, hervattingsveiligheid.

**Eindadvies: GO WITH LIMITATIONS**

De implementatie is consistent, fail-closed en exhaustief getest op
mock- en lokaal niveau. Externe live-validatie is per definitie niet
uitgevoerd (en mag niet zonder expliciete owner-bevestiging). De
beperkingen zijn concreet en overstijdbaar met de owner-acties in §7.

---

## 1. Credential-providerketen

| Laag | Implementatie | Status |
|---|---|---|
| GitHub write-token | `EnvironmentWriteCredentialProvider` (`MARWANAOS_GITHUB_TOKEN`, `GITHUB_TOKEN`) → `GitCredentialManagerTokenProvider` (`git credential fill`, Windows Credential Manager) via `ChainedCredentialProvider` | ✅ mock-gevalideerd |
| Cloudflare | Geen token nodig — deploy = `git push` van de website-repo; authenticatie loopt via dezelfde GCM/github.com credentials | ✅ lokaal gevalideerd |
| Signing key | `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`, Ed25519, alleen geladen in de publish-fase | ✅ pad-config gevalideerd |

**Bug gevonden en hersteld:** `ChainedCredentialProvider.status()`
rapporteerde geen aggregate `available`-flag → `live_status()` en de
UI toonden altijd "MISSING". Gefixt; `status()` aggregeert nu correct
(27 credential/client-tests groen).

## 2. Minimale rechten

- **GitHub PAT (fine-grained):** `Contents: Read and write` op
  `marwana201/MarwanaOS` dekt zowel de Releases-API (draft/assets/
  publish) als de Contents-API (`updater_manifest.json`). Metadata-read
  is impliciet. Geen `repo`-brede scope, geen Actions/Checks-nodig.
- **Website-repo push:** GCM-referentie voor `github.com` met write op
  `marwana201/marwanaos-website` (dezelfde PAT volstaat).
- **Cloudflare:** geen credential — Pages is Git-connected; push triggert
  build+deploy automatisch.

## 3. Veilige opslag op Windows

- Env-var: proces-scope, niets persistigs — alleen als bewuste keuze.
- GCM: token in Windows Credential Manager, uitgelezen via
  `git credential fill` — nooit gelogd, nooit weggeschreven.
- `CredentialGrant` heeft bewust geen `to_dict`; `__repr__` lekt de
  token niet; foutpaden zijn geredigeerd (getest: 401/403-messages
  bevatten geen tokenmateriaal).
- Geen credential in configuratiebestanden, frontendcode of
  release-artifacts aangetroffen (grep over alle nieuwe modules: geen
  print/log van tokens; signing key pad wordt nooit in de repo
 creation).

## 4. Credential-falen en -verloop

| Situatie | Gedrag | Validatie |
|---|---|---|
| Ontbrekende scopes | `acquire` per scope, falen → phase FAILED met named scope, niets remote | ✅ test |
| Verlopen grant | `CredentialGrant.use()` weigert bij `expired()` | ✅ test |
| 401 (ongeldig/verlopen token) | `PublicationClientError` definitief, geen retry | ✅ test |
| 403 (onvoldoende scope) | `PublicationClientError` definitief | ✅ test |
| Timeout/5xx op writes | `RemoteResultUnknown` → reconciliatie, geen blind retry | ✅ test |
| Onvoldoende rechten op push | `GitRemoteError` → phase FAILED, niets half gepusht | ✅ local fake |

## 5. LiveCapability + owner-permission in productie

- `ReleaseManagerService._require_owner()` draait op **elke** publieke
  methode; de Owner Console geeft de live `OwnerSession.token` door
  (`ui/owner_console.py:422`) — geverifieerd in code.
- `publish_release` eist `Permission.PUBLISH_RELEASE` (verified-only in
  production-readiness policy) én `owner_confirmed=True`.
- `LiveCapability` wordt pas in `_phase_publish_github` gemunt
  (`secrets.token_hex(24)`) — ná owner-confirm, credential-acquisitie
  en plan/approval-checks. Geen config/env/CLI-route naar LIVE.
- UI: publish-knop disabled bij blockers; confirm-dialoog voor externe
  acties; website-retry alleen na GitHub-succes.
- **Bug gevonden en hersteld:** ontbrekende per-workflow pipeline-lock
  → dubbele klik kon concurrerende publicaties starten. Nu
  fail-fast `PipelineError` (in-process lock per workflow_id).

## 6. GitHub-transactiecoherentie

Draft → asset-upload → draft-verify (re-download + re-hash) → publish →
manifest-sign → manifest-publish (Contents API, sha-bewust, idempotent
bij identieke content) → final-verify. Alle stappen idempotent per
`op_id`; `REMOTE_RESULT_UNKNOWN` reconcilieert vóór retry; approval
single-use/consumed ná side-effects — alles bestaand R4-mechaniek,
nu live aangestuurd. 16 pipeline-tests + 27 live-client-tests dekken:
request-shapes, allowlist, error-mapping, manifest-idempotentie,
draft-conflict-guard, double-publish-guard, resume-na-crash.

## 7. Cloudflare-deployment — alleen goedgekeurde versie?

**Gedeeltelijk.** `WebsiteDeployer` commit `git add -A` in de
website-repo — d.w.z. de volledige working tree, inclusief eventuele
niet-goedgekeurde lokale wijzigingen. De pipeline verifieert achteraf
wél dat de productionele URL de release-marker (versie) serveert,
maar kan niet onderscheiden wélke content is meegecommit.

**Mitigatie/vereiste:** de owner moet de website-repo vóór publicatie
reviewen (`git status` — de Publish-sectie toont `dirty_entries`) of
de website-wijzigingen vooraf committen. Dit is een procesvereiste,
geen codegat: de repo is dedicated en de WP-05-wijzigingen zijn de
bedoelde 1.0.0-content.

## 8. Productie-verificatie na deployment

- Release-pagina `…/releases/tag/v{version}` → HTTP 200 vereist.
- `raw.githubusercontent.com/…/main/updater_manifest.json` → version
  == release én Ed25519-signature geldig tegen
  `OFFICIAL_RELEASE_PUBLIC_KEY`.
- Website → marker (versie) binnen 240s op productie-URL.
- Alles fail-closed: elk.issue → verify FAILED + PipelineError.

## 9. Hervatten na onderbroken publicatie

- Fase-state per workflow gepersisteerd; completed fases nooit herhaald.
- Website-only retry (`phases=("publish_website","verify")`) raakt
  GitHub niet — getest.
- Bestaande published release met alle assets → "already published",
  geen duplicaat — getest.
- Bestaande draft → expliciete block + reconcile-instructie, nooit een
  tweede draft — getest.
- Approval-consumed + remote side-effects → hernieuwde approval vereist
  (single-use design) — getest.
- Console-crash → state op schijf, resume bij herstart — getest.

## 10. Validatie-niveaus

| Niveau | Bereik |
|---|---|
| **Mock-gevalideerd** | Volledige pipeline A–F, live-adapter request/response/error-mapping, credentials, website-deploy, idempotentie, partial-failure, resume — 43 tests |
| **Lokaal runtime-gevalideerd** | Git-history/diff van website-repo, repo_status, signing-key pad, owner-session wiring in Owner Console, compile/imports |
| **Live extern gevalideerd** | **Niets** — bewust niet uitgevoerd (vereist owner-bevestiging + credentials) |

## 11. Open restricties

1. **Geen live proof** — de eerste echte run is per definitie de
   eerste live test; de fail-closed gates maken dit beheersbaar.
2. **Website `add -A`** — zie §7; procesvereiste om de tree vooraf te
   reviewen.
3. **GCM push-aanname** — `git push` voor website-repo gaat via
   github.com-GCM; als die credential read-only is, faalt de push
   eerlijk (geen corruptie).
4. **Draft-reconcile is handmatig** — bestaand draft blokkeert tot
   owner repareert; geen auto-delete (bewust).
5. **Manifest publiceert naar `main`** — directe commit op de
   default branch; dat is de bestaande updater-contract
   (`raw.githubusercontent.com/.../main/updater_manifest.json`).

## 12. Concreet eigenaarsacties voor 1.0.0

1. **Credential klaarzetten:** fine-grained PAT met `Contents: Read and
   write` op `marwana201/MarwanaOS` aanmaken en opslaan — óf als env-var
   `MARWANAOS_GITHUB_TOKEN`, óf in Git Credential Manager
   (`git credential approve`, host `github.com`). Dezelfde github.com-
   credential moet write op `marwana201/marwanaos-website` hebben.
2. **Signing key verifiëren:** `%LOCALAPPDATA%\MarwanaOS-Keys\
   marwanaos_release_private.pem` moet de officiële Ed25519-key zijn
   (publieke helft == `OFFICIAL_RELEASE_PUBLIC_KEY` in
   `updater/integrity.py`).
3. **Release-WIP committen** in de MarwanaOS-repo (approval is
   candidate-bound; dirty tree is geen blocker maar de artefacten
   moeten uit de validated discovery komen).
4. **Website-repo reviewen:** `git -C ..\marwanaos-website status` —
   alleen de goedgekeurde 1.0.0-wijzigingen mogen mee; vooraf committen
   bevelen we aan.
5. **Builden:** installer + app-packages producen en in de
   discovery-dirs plaatsen; dry-run workflow draaien tot
   `DRY_RUN_COMPLETED`.
6. **Plan + approval** in Release Management; daarna **Publish** →
   blockers oplossen → bevestigen.
7. **Na publicatie:** live release + `updater_manifest.json` +
   productie-website handmatig spot-checken;Updater-detectie op een
   testinstallatie verifiëren.
