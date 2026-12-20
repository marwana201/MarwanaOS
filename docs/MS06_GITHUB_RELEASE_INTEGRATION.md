# MS-06 — GitHub Release Integration

Design only — preserves existing proven architecture.

## Existing state (verified)

- `release.yml`: builds ZIP + Inno installer + checksums → workflow
  artifacts (30-day retention). GitHub Release creation is MANUAL.
- Signed `updater_manifest.json` committed to `main` — updater's
  update source. Manifest schema: version, channel (stable|beta),
  assets[{arch,url,sha256,filename}], minimum_version,
  release_notes, ed25519_signature, optional installer_assets.
- Offline signing via `tools/sign_manifest.py`; pubkey embedded.
- Docs: `docs/release_pipeline.md` — complete manual runbook.

## Proposed automation (post-approval)

```
CI build (release.yml extended)
  → artifacts + unsigned manifest candidate
  → Tier-1/2 test gates
  → Owner Console: Awaiting owner review → Approved
  → GitHub Release creation (draft) + asset upload        [automatable]
  → offline Ed25519 signing (owner machine)               [manual, unchanged]
  → commit signed updater_manifest.json to main           [owner or gated bot]
  → verify: updater fetch round-trip on test install      [Tier-4 checklist]
```

## Channel design

- `channel` field already supports `stable`/`beta` — keep.
- Proposed manifest channels map: GitHub Stable → `stable`,
  GitHub Beta → `beta`.
- **Store installs must never see this manifest** — channel
  detection must identify Store package identity and disable the
  GitHub updater entirely (fail-safe design exists; packaged proof
  pending — MS-04 blocker).
- No third channel for Store; Store updates are Store-managed.

## Automation candidates

| Step | Automatable? | Notes |
|---|---|---|
| Tag creation | yes (on approval) | `v<semver>`; validate against version.json |
| GitHub Release draft + assets | yes | `gh release create --draft` |
| Release notes generation | yes | from RELEASE_NOTES.md template |
| Artifact upload | yes | zip, installer, .sha256 files |
| Manifest generation | yes | `tools/release_manifest.py` exists |
| Manifest signing | **NO — stays offline/manual** | private key never in CI |
| Manifest commit to main | gated — owner action or protected bot | history integrity |
| Update E2E verification | semi — test install checklist | Tier-4 |

## Security rules (preserve)

- `contents: write` only on the release job; everything else read.
- Tag push must not auto-publish: releases created as DRAFT, published
  only via owner action.
- Artifact retention: keep workflow artifacts 30d; GitHub Release
  assets permanent — storage quota awareness for 124MB+ MSIX later.
- Provenance: record run ID + commit SHA in release audit log.
- Security scanning: `pip-audit`/`npm audit`-equivalent step optional
  enhancement; Python dep audit via `pip install pip-audit` — propose
  as Tier-1 addition.

## Inconsistencies to resolve before automation (from audit)

- `repository_owner` mismatch: `marwana201` vs `marwana20` — pick
  canonical owner [OWNER].
- arm64 asset in signed manifest points to x64 zip — remove or fix
  before next manifest signing (updater could mislead arm64 devices).
- version.json (1.0.0) vs manifest (1.0.0-beta.5) drift — release
  record must become authoritative.

## Rollback

- GitHub rollback = publish previous version's assets + re-sign
  manifest pointing at them (updater refuses downgrades for clients —
  rollback manifests must keep `minimum_version` semantics; document:
  yanked release → manifest update to last-good, or re-release under
  new patch version — prefer new patch).
- Store rollback = halt rollout / submit previous package via Partner
  Center or CLI.

## Status

**GO for design** — all components exist or are standard; automation
bounded by the deliberate offline-signing manual step.
