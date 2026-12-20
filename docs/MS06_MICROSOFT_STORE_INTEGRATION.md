# MS-06 — Microsoft Store Integration

Research based on official Microsoft Learn docs (msstore-dev-cli,
store-submission-api, GitHub Actions guide). No account created,
nothing submitted.

## Official automation surface (VERIFIED)

### Microsoft Store Developer CLI (preview)
- Cross-platform CLI calling Partner Center APIs.
- Commands: `submission status|get|getListingAssets|updateMetadata|
  update|poll|publish|delete|rollout`; package upload support for MSIX.
- Auth: Entra ID — client secret OR certificate thumbprint
  (`msstore reconfigure`); needs sellerId; GitHub Actions guide exists
  (Manager role minimum).
- **Hard prerequisite:** app must exist in Partner Center AND its
  **first publication must be completed manually in Partner Center**
  (including age-ratings questionnaire). CLI only automates
  SUBSEQUENT updates.

### Submission API
- REST API (`manage.devcenter.microsoft.com` / Partner Center APIs)
  for programmatic submissions; Entra token auth (60-min tokens).
- Same constraint: first submission manual.
- MSIX submission JSON includes packages + listings; `updateMetadata`
  and `update` are equivalent for MSIX (send complete submission JSON).

### What CAN be automated (after first manual publish)

| Step | Automation |
|---|---|
| MSIX upload to submission | CLI/API — yes |
| Listing metadata update (desc, features, keywords) | CLI/API — yes |
| Submission status polling | CLI `poll`/`status` — yes |
| Certification result retrieval | status endpoints — yes |
| Gradual rollout control | CLI `rollout` — yes |
| Submit for certification (`publish`) | CLI — yes, but keep owner-gated |
| First-ever submission | **MANUAL — Partner Center only** |
| Age ratings questionnaire | **MANUAL (first time)** |
| Payout/tax/legal entity | **MANUAL — account holder** |
| App/reserving product name | **MANUAL — Partner Center** |

## Proposed integration architecture

```
MSIX artifact (CI)
  → staging store (workflow artifact / private blob)
  → owner review gate (Owner Console — see gates doc)
  → on approval: msstore CLI submission update
      auth: Entra app (cert preferred) via GitHub environment secrets
  → poll certification → report status to release audit log
  → owner decides publish/rollout via CLI or Partner Center
```

- Store credentials live ONLY in GitHub environment secrets with
  required-reviewer protection; the daily machine never holds them.
- `msstore` runs on `windows-latest` runner (cross-platform anyway).
- Submission JSON generated from release record + MS-05 listing docs
  (NL/EN listings already drafted — machine-readable conversion is
  an MS-06-implementation task).

## Blocking prerequisites (owner/manual)

1. Partner Center account + legal entity [OWNER].
2. Reserve app name "MarwanaOS" [OWNER].
3. Publisher identity CN → needed for MSIX manifest [OWNER].
4. First manual submission incl. IARC questionnaire [OWNER/publisher].
5. Store listing assets (screenshots) — need working product captures
   [MS-04 dependent].
6. Privacy declarations finalized after binary audit [MS-06 task].

## Certification reality

- Store certification runs automated checks + possible manual review;
  typical turnaround hours–days. Plan rollback = halt rollout /
  submit fixed build; Store keeps prior version live for users.
- Certification failures surface via `submission status`/`poll` —
  feed into monitoring/audit.

## Status

**CONDITIONAL GO** — API surface verified; everything downstream of
first manual publication is automatable, but the account, identity,
and first submission are hard manual gates.
