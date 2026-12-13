# Release Manager in de Owner Console — Owner-only integratie

**Status:** geïmplementeerd (toegangsarchitectuur + UI). Geen release,
geen code freeze, geen live-publicatie — die blijven uitgeschakeld.

## 1. Nieuwe locatie

De Release Manager is verplaatst van een losstaande app naar een eigen
sectie **"Release Management"** in de bestaande MarwanaOS Owner Console:

```
Owner Console
├── Dashboard
├── Broadcast
├── Updates
├── Security
├── Accounts
├── Notifications
├── Share
├── Invitations
├── Chat
├── Workspaces
├── Release Management   ← nieuw (owner-only)
└── Audit
```

De Owner Console zelf is al owner-only: `open_owner_console()` eist een
succesvolle `owner_auth_service.authenticate()` (handle + passphrase)
voordat de console überhaupt wordt opgebouwd. De Release Management-tab
erft die gate en voegt daarbovenop een eigen, live geverifieerde
sessiecheck toe.

## 2. Toegangsmodel

Drie identiteitsdomeinen blijven strikt gescheiden:

| Identiteit | Voorbeeld | Release Manager |
|---|---|---|
| **Local Owner** | `owner_auth_service` sessie (handle + passphrase) | ✅ ENIGE toegang |
| Admin / 일반 user / connected account | App Registry accounts, `connected` sessies | ❌ |
| Release identity (R5) | `ReleaseIdentity` voor approval-binding | alleen *binnen* owner-sessie relevant |

Belangrijk: de release-`identity_provider` (verified connected identity,
`local-unverified`, enz.) autoriseert **nooit** de toegang tot Release
Management. Owner-authenticatie is een afzonderlijke, eerder gelegen
grens. Er is geen fallback van owner → admin → user → connected.

## 3. Autorisatiegrenzen (backend)

`core/release_manager_service.py::ReleaseManagerService` is de enige
backend. **Elke** publieke methode start met `_require_owner()` —
direct of via `require(permission)`:

- `current_identity`, `identity_status`, `authorize`, `require`,
  `policy_mode`
- `list_workflows`, `load_context`
- `run_dry_run`, `compute_candidate`, `evaluate_gates`,
  `approval_status`, `decide`, `build_plan`
- `simulate_execution`, `execution_preview`, `execution_status`,
  `assess_execution`, `assess_workflow`, `list_executions`
- `credential_status`, `live_status`

`_require_owner()` verifieert **live** op elke call:

- `owner_token` → `owner_auth_service.verify_session(token)` —
  in-memory sessie, controleert `revoked` én `expires_at`.
- `owner_authorizer` → expliciete injectable seam, alleen voor
  tests/alternatieve geverifieerde owner-providers. Productiecode
  (UI, CLI) gebruikt dit nooit.
- Geen token / ongeldige / verlopen / revoked sessie →
  `ReleaseManagerError("owner authorization required …")`.
  **Fail-closed.**

De CLI (`tools/release_manager.py`) volgt hetzelfde model: elke
service-gebonden command roept `_owner_token(args)` aan, die de
**zelfde** `owner_auth_service.authenticate()` als de console-gate
draait (handle via `--owner-handle` of `MARWANAOS_OWNER_HANDLE`,
passphrase via `MARWANAOS_OWNER_PASSPHRASE` of een TTY-prompt). Het
resulterende sessietoken gaat mee naar de service, die het opnieuw
verifieert. Er is geen geprivilegieerd CLI-pad.

## 4. UI-integratie

- `ui/owner_console.py` — nieuwe tab `releases` in de bestaande
  sidebar-stijl; `_render_release_manager()` embedt het paneel in de
  content area en geeft `self.current_session.token` door.
- `ui/release_manager_window.py` — `_Controller` is embeddable gemaakt
  (`embed_release_manager_panel(host, owner_token=…)`). De volledige
  sectienavigatie (Overview, Preparation, Validation, Approval,
  Simulation, History, Recovery, Configuration) is behouden.
  `open_release_manager_window()` blijft bestaan als intern/test-pad
  maar is **nergens** geregistreerd.
- `core/app_registry.py` — geen `AppDefinition` voor de Release
  Manager: geen Start Menu-vermelding, geen `requires_authentication`-
  pad, geen alternatief toegangspunt. Alleen de Owner Console-link
  `ui/owner_console.py → embed_release_manager_panel` bestaat.
- Bij het construeren van het paneel wordt `_require_owner()` eenmalig
  gecheckt; bij weigering toont het paneel een fail-closed
  "owner authorization required"-scherm zonder workflows of data.
- EventBus-subscribed sink wordt op `_cleanup()` verwijderd; <Destroy>
  van de host (tab-wissel, logout, console-sluiting) ruimt op.

## 5. Sessie- en vensterlevenscyclus

| Gebeurtenis | Effect |
|---|---|
| Owner logout in console | `revoke_session(token)` → elke volgende service-call geweigerd; paneel wordt bij heropbouw van de consolevernietigd |
| Sessie verloopt (2u) | `verify_session` false → fail-closed op de eerstvolgende call |
| Console gesloten | host `<Destroy>` → `_cleanup()` → sink verwijderd, UI-queue gestopt |
| Tab gewisseld | host frame destroyed → `_cleanup()` |
| Achtergrondtaak actief bij logout | service-call die start ná revoke faalt; lopende workerTHREAD delivered via `_post` die na `_closed` niets meer queued |
| Andere gebruiker logt in | krijgt een **nieuwe** sessie; release-paneel wordt opnieuw opgebouwd en eist opnieuw owner-auth — nooit geërfd |

Geen gevoelige statusdata blijft zichtbaar: het denied-scherm toont
uitsluitend de weigering.

## 6. Behouden R1–R6-beveiliging

De integratie raakt **alleen** de toegangslaag. Onaangeroerd:

- PolicyMode / production-readiness enforcement
- Verified-identity policy voor approvals
- Approval digest-binding, single-use lifecycle, append-only audit
- Alle 12 candidate-integrity gates
- CredentialBroker-beperkingen, installer-asset-scheiding
- Transaction journal, recovery-beperkingen
- **Live-publicatie blijft volledig uitgeschakeld** (geen adapter,
  geen CLI/UI/env-pad — ongewijzigd t.o.v. audit)

## 7. Tests

`tools/test_release_owner_console.py` (19 tests):

- **Service**: geen token / foute authorizer / lege of ongeldige token
  → álle 21 publieke entry points `ReleaseManagerError` (fail-closed).
- **Geen fallback**: VERIFIED connected-account identity zonder
  owner-sessie → nog steeds geweigerd.
- **Lifecycle**: geldige sessie werkt; `revoke_session` (logout) en
  gemanipuleerde `expires_at` (expiry) → directe weigering.
- **CLI**: subprocess zonder credentials → `REFUSED` (exit 2);
  foute passphrase → `REFUSED`; correcte owner-env → succes.
- **UI-wiring** (broninspectie, headless): App Registry bevat géén
  Release Manager-definition; Owner Console embedt met session token;
  geen `open_release_manager_window(`-referentie buiten de definitie.
- **Controller-lifecycle**: EventBus-sink cleanup, late events na
  `_closed` bereiken de UI-queue niet, idempotente cleanup.

Bestaande R1–R6-tests zijn bijgewerkt om de owner-grens expliciet te
simuleren (`owner_authorizer=lambda: True` test-seam in service-tests;
`tools/cli_test_owner.py` provisioned een wegwerp-owner in een
geïsoleerde `MARWANAOS_DATA_DIR` voor CLI-subprocessen). De
owner-grens zelf wordt in bovengenoemde suite resistenciaal getest.

## 8. Beperkingen / open punten

- `open_release_manager_window()` bestaat nog als intern/test-entry;
  het is bewust niet registreerd. Verwijdering is optioneel.
- De owner-passphrase-prompt in de CLI werkt alleen op een echte
  terminal (stdin én stdout TTY); scripts/CI moeten
  `MARWANAOS_OWNER_PASSPHRASE` gebruiken.
- Two-person approval (F-05) blijft een open owner-beslissing —
  ongewijzigd.
- De R1–R6-tree is nog untracked (F-08) — geen Git-acties zonder
  expliciete toestemming.
