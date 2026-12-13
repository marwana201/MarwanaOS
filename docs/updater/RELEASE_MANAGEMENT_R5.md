# MarwanaOS Release Management — Phase R5

Production-readiness foundation: verified approver identity, explicit
authorization policy, credential-management boundary, the deferred
`installer_assets[]` manifest schema (now implemented compatibly), and
the native Release Manager UI. **Live publication remains DISABLED —
R5 activates nothing.**

Builds on R1–R4. All changes additive; every prior contract preserved.

---

## 1. Production-readiness architecture

```
ui/release_manager_window.py      native CTk window (registered app)
    └─ core/release_manager_service.py   typed service façade (UI+CLI share)
        ├─ R2 orchestrator/state      dry-run, workflows, recovery
        ├─ R3 candidate/gates/approval/plan   trust layer
        ├─ R4 execution/transaction/simulation  controlled execution
        ├─ R5 identity/authorization/credentials  NEW
        └─ EventBus (existing, +remove_sink)
```

## 2. Identity model (`core/release_identity.py`)

`ReleaseIdentity` (schema v1): subject_id, display_name, provider,
status (VERIFIED/STALE/UNVERIFIED/EXPIRED/MISSING), assurance
(NONE/LOCAL/SESSION/FRESH_SESSION), verified_at, session_ref.

- `subject_id` is the ONLY unique identifier — display names are never
  used as identity (test-proven).
- `ConnectedAccountProvider` reads the existing Connected session
  read-only (`account_auth.current_session().user` id/sub/user_id/
  account_id). No login, no refresh, no token exposure — `session_ref`
  is an opaque label.
- `LocalIdentityProvider` keeps `local-unverified` for development.
- `default_identity_provider()` prefers Connected, falls back to local.
- `is_usable_for_approval(require_verified, freshness_seconds)` is the
  single gate; `approval_binding()` produces the secret-free dict stored
  in approval records.

## 3. Authentication integration

Reused, not duplicated: the Connected account session is the only
authenticated identity source. Missing pieces documented honestly:
- No re-auth/step-up endpoint is wired — freshness uses session
  `expires_at` + `access_valid()`; a dedicated "recent auth" proof is
  deferred.
- Backend `user` must contain a stable id; display-name-only profiles
  yield MISSING subject (fail-closed).

## 4. Authorization policy (`core/release_authorization.py`)

`Permission` enum: VIEW_RELEASES, PREPARE_RELEASE, RUN_VALIDATION,
APPROVE_RELEASE, REJECT_RELEASE, REVOKE_APPROVAL, RUN_SIMULATION,
INSPECT_RECOVERY, MANAGE_RELEASE_CONFIGURATION.

`ReleaseAuthorizationPolicy(require_verified_approval=False)` — dev
default allows approvals with honestly-labeled unverified identity;
production mode (`True`) requires VERIFIED/FRESH_SESSION within
`approval_freshness_seconds` (900s default). `required_approvals=1`
leaves room for a future two-person rule (single-user account model
today — documented, not imposed). Every decision is typed + auditable.

## 5. Credential management (`core/release_credentials.py`)

- `CredentialScope`: READ_METADATA, UPLOAD_ASSETS, PUBLISH_RELEASE,
  MANIFEST_WRITE — granular, minimum-permission by design.
- `CredentialGrant`: memory-only, `use()` for one operation, `__repr__`
  redacted, no `to_dict`, expiry enforced.
- `GitCredentialManagerWriteProvider`: honestly reports write creds
  unavailable (deferred to live phase). `default_credential_provider()`
  returns it — nothing can acquire a write token in R5.
- `MemoryCredentialProvider` for tests only.

## 6. Approval identity binding (additive R3 extension)

`ApprovalRecord.approver_identity` (new optional dict) stores
`subject_id/provider/auth_status/assurance/verified_at` via
`create_decision(identity=...)`. Old records without the field remain
readable (`{}`); they are never retroactively "verified".

## 7. Manifest compatibility findings (R5B)

Audit result: `ReleaseManifest.from_dict` reads only known keys —
unknown top-level fields were already ignored. The signature covers ALL
top-level fields symmetrically (`canonicalize_manifest_payload`), so a
signed manifest containing `installer_assets` still verifies on old
clients, and old manifests parse identically on new clients.

**Decision: `installer_assets` implemented** as optional top-level
array — separate from `assets[]` (updater packages), strictly validated
(filename safe, HTTPS URL, 64-hex SHA-256, non-negative size_bytes,
arch ∈ {x64, arm64}, version string). Parsed into `InstallerAsset`
objects; never enters `asset_for()`/update selection. Proven by tests
incl. Ed25519 round-trip with a temporary key.

## 8. Release Manager UI (`ui/release_manager_window.py`)

Registered app (`core/app_registry.py`, System category, no auth
requirement — release management is a local operator function).
Elegant Floating Glass tokens reused (`ui.design`, PANEL_ACTIVE accent,
#0B131E/#111E2E surfaces). Sidebar nav: Workflows + 8 sections —
Overview, Preparation, Validation, Approval, Simulation, History,
Recovery, Configuration.

- All work via `ReleaseManagerService` on daemon threads; UI updates via
  `window.after(0, ...)` with `_closed` guards (same pattern as
  workspaces_window).
- EventBus subscription with `remove_sink` on close (added to EventBus).
- Approval requires approver id + full digest re-type (TOCTOU echo).
- LIVE PUBLICATION DISABLED badge + explanatory note; no publish button,
  no live path anywhere.
- i18n: 90 `rm.*` keys in both `locales/nl.json` (default) and `en.json`.

## 9. UI/domain separation

UI imports only `ReleaseManagerService` + enums — never github_client,
never adapters, never Tkinter in domain modules (test-asserted). CLI and
UI share the same services (CLI unchanged).

## 10. Security boundaries

- Live adapter still unimplemented/raising; service exposes no live path.
- No production key/credential access; tests use temp keys + memory creds.
- No GitHub writes; GET-only client untouched.
- Approval UI cannot bypass gates (service enforces `approval_permitted`
  + authorization before `create_decision`).
- UI cannot approve without digest echo; invalidation flows through R3.

## 11. Test commands

```
.venv/Scripts/python.exe tools/test_release_r5.py            # 37
.venv/Scripts/python.exe tools/test_manifest_pipeline.py     # 28
```

## 12. Known limitations

- Verified approval is architecturally ready but NOT enforced by default
  (`require_verified_approval=False`) — no production identity infra is
  live; flipping the flag is a policy decision for the live phase.
- Re-auth freshness uses session expiry, not a dedicated step-up flow.
- `installer_assets` is parsed/validated but not yet emitted by
  `manifest_for_files` callers in the transaction (manifest_sign stage
  builds `assets` only — installer manifest inclusion deferred to live
  phase where the schema is consumed).
- UI is functional-glass, not pixel-polished; advanced panels are
  deliberately minimal.
- Connected provider requires backend `user.id|sub|user_id|account_id`.

## 13. Deferred decisions

- Enabling `require_verified_approval` (needs live Connected deployment).
- Step-up/re-authentication endpoint integration.
- Write-scoped GitHub credential provider (fine-grained PAT or GCM
  write flow) — live phase only.
- Emitting `installer_assets` in generated manifests + client download
  UX for installers.
- Two-person approval (blocked on multi-account model).
