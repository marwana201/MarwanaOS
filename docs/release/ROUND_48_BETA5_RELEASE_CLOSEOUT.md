# ROUND 48 — Official beta.5 Release Close-out

**Date:** 2026-12-04 · **Verdict: PASS**
**Nature of this round:** documentation and release administration only.
No product code, release artifacts, manifests, signatures, tags, or
published assets were created, modified, or deleted.

This report consolidates Rounds 38–47 into a single authoritative
close-out record and establishes the transition baseline toward stable
MarwanaOS 1.0.0.

---

## 1. Executive summary

MarwanaOS **v1.0.0-beta.5** is an officially completed and closed
release cycle. It was built (Round 38), independently audited (Round
39), signed offline (Round 40), independently re-audited (Round 41),
reconciled through Git (Rounds 42–43), independently cleared for push
(Round 44), synchronized to GitHub (Round 45), publicly published with
verified assets (Round 46), and independently verified post-release
(Round 47 — PASS WITH WARNINGS).

Round 47 independently confirmed the published release end-to-end:
exact hash reproduction for all three public assets, a valid Ed25519
manifest signature, correct updater gating semantics, and intact
release history. Two non-blocking warnings were recorded (legacy
`marwana20` documentation references; a manifest hash delta fully
explained by CRLF→LF normalization).

**Release decision recorded here:** there is **no beta.6**. The project
moves directly from completed beta.5 toward stable MarwanaOS 1.0.0.
(An earlier draft close-out, `ROUND_48_FINAL_BETA5_CLOSEOUT.md`,
references a "beta.6 baseline" backlog section; that section is
superseded by this report and the official decision — see §9.)

## 2. Scope and methodology

- Reviewed the full text of `docs/release/ROUND_38_*` through
  `ROUND_47_*` (all ten reports) plus the pre-existing
  `ROUND_48_FINAL_BETA5_CLOSEOUT.md` draft.
- Re-checked current repository state: branch `main`, HEAD
  `6372ac0485fa0b1f2b8379c560f56a248dfa0957`, `main` in sync with
  `origin/main`, ~343 porcelain entries of unrelated parallel WIP —
  all preserved untouched.
- Historical results below are attributed to their originating round.
  Nothing in this report claims a newly executed verification unless
  explicitly stated; Round 48 performed no network, build, or test
  activity.
- Language note: source reports are Dutch; this close-out is English.
  All hashes, commits, versions, and verdicts were cross-checked
  verbatim against the source reports.

## 3. Overview of Rounds 38–47

| Round | Report | Purpose | Reported outcome |
|---|---|---|---|
| 38 | `ROUND_38_RC15_BUILD_REPORT.md` | Version bump to beta.5, metadata, RC15 build, installer/ZIP validation, packaged smoke test | **BUILD SUCCESSFUL** |
| 39 | `ROUND_39_INDEPENDENT_RC15_AUDIT.md` | Independent re-verification of RC15 artifacts, hashes, install/uninstall, updater code review, minimum-version decision | **PASS** |
| 40 | `ROUND_40_BETA5_MANIFEST_SIGNING_REPORT.md` | Manifest generation via official tooling, offline Ed25519 signing, crypto + tamper + update-semantics verification | **PASS** |
| 41 | `ROUND_41_INDEPENDENT_FINAL_RELEASE_AUDIT.md` | Independent final audit of manifest, package, updater compatibility, docs consistency, git status | **READY WITH CONDITIONS** (publication steps pending authorization) |
| 42 | `ROUND_42_GIT_RECONCILIATION_PREFLIGHT.md` | Read-only analysis of `main`↔`origin/main` divergence (ahead 4 / behind 2) and publication sequencing plan | **READY WITH CONDITIONS** |
| 43 | `ROUND_43_GIT_RECONCILIATION_REPORT.md` | Executed: beta.5 commit `e5fc08b`, merge `a77732d`, post-merge tests | **PASS** |
| 44 | `ROUND_44_INDEPENDENT_PRE_PUSH_AUDIT.md` | Independent audit of the six local commits before push | **PASS — SAFE TO PUSH** |
| 45 | `ROUND_45_GITHUB_SYNC_REPORT.md` | Executed `git push origin main`; remote verification | **PASS — GITHUB SYNCHRONIZED** |
| 46 | `ROUND_46_OFFICIAL_PUBLICATION_REPORT.md` | Executed: annotated tag, public GitHub release, 3 verified assets, live signed manifest | **PASS — PUBLICLY RELEASED AND VERIFIED** |
| 47 | `ROUND_47_INDEPENDENT_POST_RELEASE_AUDIT.md` | Independent read-only post-release audit: downloads, hashes, crypto, updater semantics, history | **PASS WITH WARNINGS** |

Context rounds 34–37 (branch strategy, whiteboard engine decision,
updater-hardening port, independent port audit) form the technical
basis of beta.5 and are referenced, not re-reviewed here.

## 4. Consolidated release verification

Everything in this section is **historical evidence reported by the
originating rounds** — not re-executed in Round 48.

### 4.1 Build and artifact integrity (R38–R41)

- RC15 built from `main @ 50d62bb` + the nine authorized beta.5
  changes; version `1.0.0-beta.5` consistent across `version.json`,
  Inno script, README, INSTALL, CHANGELOG, release notes (EN+NL).
- Binaries: three x64 exes (`0x8664`), updater-hardening and
  lesson-assistant fix confirmed present in source and PYZ.
- ZIP `MarwanaOS-1.0.0-beta.5-win-x64.zip` (109,3 MB): 1.304 items,
  1.304-item content verified, exe hashes bit-identical to build.
- Setup `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` (73 MB): silent
  install verified, installed exe hashes identical to build; uninstall
  clean; 2.310 user-data files untouched.
- Tests at build/audit time: 142 passed (R38), 142 re-run (R39),
  134 passed (R41), 156 passed (R44) across updater/broadcast/signing
  suites.

### 4.2 Cryptography and manifest (R40–R41, re-verified R47)

- Offline Ed25519 signing with the existing private key in
  `%LOCALAPPDATA%\MarwanaOS-Keys\`; derived public key =
  `OFFICIAL_RELEASE_PUBLIC_KEY` (`df6e24e5…7092f`).
- Signed package manifest SHA-256 `1a4d1ea7…4693`; tamper tests
  (version, asset hash, unsigned, wrong key) all rejected.
- Round 47 independently re-verified the **live** manifest:
  `verify_manifest_authenticity` = True; tampered version, tampered
  hash, and missing signature all rejected.

### 4.3 Git and publication chain (R42–R46)

- Divergence resolved non-destructively: commit `e5fc08b` (exactly the
  nine beta.5 files), merge `a77732d` (conflict-free; remote side only
  touched `updater_manifest.json`).
- Push `48d52e9..a77732d` accepted without force; remote repo had
  migrated `marwana20` → `marwana201` (redirect followed correctly).
- Annotated tag `v1.0.0-beta.5` → peeled commit `a77732d`; public
  GitHub release (draft=false, prerelease=true) with three assets whose
  remote digests matched the RC15 hashes.
- Manifest publication commit `6372ac0` placed the signed manifest at
  repo-root `updater_manifest.json` — the URL the updater fetches.

### 4.4 Independent post-release verification (R47)

Recorded here as Round 47's results:

- Independent downloads reproduced the **full** SHA-256 of all three
  assets: ZIP `5eadacd1148d30644c3c0a3b982783e541ce435fd92ca65c69807e8685fcdd7b`,
  Setup `61544b3a23c0212bc0689c700a45e8d2cb0b9ee07ee23f526bc900ebda39e171`,
  SHA256SUMS `dff03c825d568c75cbf8b24df125ffe48332d946657bb13a94d31c05096c4c5b`.
- All three assets answered public HTTP 200.
- Live manifest: version `1.0.0-beta.5`, channel `beta`,
  `minimum_version 1.0.0-beta.4`, assets x64 + arm64 alias.
- Updater semantics via the real `UpdateChecker`: beta.3 blocked
  ("too old for this update path"), beta.4 offered the update,
  beta.5 and beta.6 treated as current (no downgrade).
- Release history intact: beta.1–beta.4 tags/releases untouched,
  RC13/RC14 manifests unchanged, publication trail
  `a2bc42e` → `48d52e9` → `6372ac0` clean.

## 5. Official beta.5 completion status

beta.5 is **CLOSED** — formally completed:

| Item | Status |
|---|---|
| Release tag `v1.0.0-beta.5` | exists, points to `a77732d` (annotated tag object `1538629`) |
| Public release | live, prerelease, three correct assets |
| ZIP / Setup SHA-256 | `5eadacd1…dd7b` / `61544b3a…e171` — verified through R47 |
| SHA256SUMS | verified, remote digest matches |
| Live manifest | beta.5, channel `beta`, minimum `beta.4`, Ed25519 valid |
| Updater path | beta.4 → update; beta.3 → blocked; beta.5+ → current |
| Older releases | beta.4 (`c281d98`) and RC13/RC14 history intact |
| Repository | `main` = `origin/main` = `6372ac0` at Round 48 start |

## 6. Remaining warnings

Both warnings originate from Round 47 and are recorded without
exaggeration. Neither was remediated in this round (out of scope).

### Warning 1 — Legacy organization references (documentation inconsistency)

`README.md`, `INSTALL.md`, and `RELEASE_NOTES.md` still reference
`github.com/marwana20/MarwanaOS` instead of the canonical
`marwana201/MarwanaOS`. GitHub redirects keep every link functional;
no release-blocking impact was identified. Classification:
**documentation inconsistency**. Recommended action: correct the
references in a future documentation-maintenance task (requires a
commit; deliberately not done here).

### Warning 2 — Manifest hash normalization (explained, not a defect)

The live repo manifest hash differs from the signed package manifest:

- Live (`main/updater_manifest.json`): `04571240…0ab3`
- Package (`ReleasePackage/updater_manifest.json`): `1a4d1ea7…4693`

Round 47 established the cause: Git normalized CRLF→LF on publication
(live file: 0 CRLF / 21 LF; package file: 21/21). `json.loads` of both
is byte-identical in content, and the Ed25519 signature covers the
canonical payload, which is whitespace-insensitive — the signature
remains valid. **No integrity failure exists.** This note is recorded
so future audits do not re-investigate an already-explained delta.
Neither the manifest, package, signature, nor published assets were
modified.

## 7. Technical debt and outstanding risks

Structured per Round 48 requirements. Items marked "resolved" are
listed to prevent reopening.

### 7.1 Actual defects

None open against beta.5. The only defects found during the beta.5
cycle (lesson-assistant feedback, Round 27/28; updater staging risks,
Rounds 36–37) were fixed and verified before RC15.

### 7.2 Non-blocking warnings

| # | Item | Origin | Impact on beta.5 | Before 1.0.0? | Suggested workstream |
|---|---|---|---|---|---|
| W1 | `marwana20` references in README/INSTALL/RELEASE_NOTES | R47 | None (redirects work) | Recommended, not mandatory | Documentation maintenance |
| W2 | Live-vs-package manifest hash delta (LF normalization) | R46/R47 | None — explained | No | Process note: generate future manifests with LF endings / harmonize SHA256SUMS (R47 suggestion) |

### 7.3 Documentation improvements

- Correct canonical org references (W1).
- Optionally adopt LF-normalized manifest generation for future
  releases so live/package hashes match byte-for-byte.
- Keep `docs/release/ROUND_*.md` series as the authoritative release
  history; no index file exists or is required.

### 7.4 Future architectural / quality improvements

- Updater hardening must be preserved and regression-tested through
  1.0.0 (it is the most security-sensitive component).
- ARM64/x64 dual-asset aliasing in the manifest is a beta-era
  convenience; revisit packaging clarity for stable.
- Whiteboard dynamic-geometry work was explicitly deferred out of
  beta.5 (R35 decision) — a candidate 1.0.0 scope question, not debt.

### 7.5 Resolved — do not reopen

- Updater external-runtime staging, tree-signature validation,
  launch-failure cleanup, single-flight guard (R36–R39).
- Minimum-version gate `beta.4` protecting beta.3 users from the
  known gutted-installation risk (R39/R40).
- Git divergence and publication chain (R42–R46).
- Manifest signing, tamper rejection, updater gating (R40/R41/R47).
- Lesson-assistant fix included in RC15 (R27/R28, verified R38/R39).

## 8. Transition toward stable MarwanaOS 1.0.0

### 8.1 What beta.5 conclusively demonstrated

- A complete, repeatable release pipeline: version bump → build →
  independent audit → offline Ed25519 signing → independent re-audit →
  controlled Git reconciliation → independent pre-push audit →
  synchronized push → public release → independent post-release audit.
- Cryptographic release integrity end-to-end: signed manifest,
  per-asset SHA-256, tamper rejection, updater signature enforcement.
- Safe upgrade gating: minimum-version enforcement protects older
  installs from incompatible update paths.
- History preservation: no prior release, tag, manifest, or asset was
  modified at any step.

### 8.2 Requirements still open for stable 1.0.0

Evidence-based, not a roadmap authorization:

1. **Documentation consistency** — resolve W1 before or early in the
   1.0.0 cycle so the stable release notes and install docs reference
   the canonical organization.
2. **Independent verification of 1.0.0 candidates** — the same
   alternating execute/audit pattern that validated beta.5 should
   apply to the stable release; no shortcut via beta evidence.
3. **Scope decision for stable** — beta.5 deferred items (e.g.,
   whiteboard geometry, Connected breadth/stability from the S-series
   work) need an explicit include/exclude decision recorded before
   1.0.0 build; this report does not make that decision.
4. **Manifest hygiene** — adopt LF-consistent manifest generation so
   live and package hashes are directly comparable (W2 follow-up).

### 8.3 Priorities

- First: W1 documentation fix + manifest-generation hygiene (small,
  low-risk).
- Then: 1.0.0 scope definition and build/audit cycle planning.
- Continue, do not restart: all completed beta.5 work — the release
  machinery, updater hardening, and audit trail remain valid assets.

### 8.4 Explicit non-goals recorded now

- **No beta.6** release, milestone, or development phase exists or is
  planned. The next release target is stable `1.0.0`.
- This report authorizes no implementation work.

## 9. Explicit exclusions and unresolved questions

- The pre-existing `ROUND_48_FINAL_BETA5_CLOSEOUT.md` (dated
  2026-12-03, verdict "CLOSED WITH WARNINGS") contains a "beta.6
  baseline" backlog section. That section is **superseded** by the
  official no-beta.6 decision recorded here; the file is otherwise
  accurate and is preserved unmodified as a historical artifact. A
  one-line supersession pointer was added at its top (see §10).
- Round 48 performed no live network verification; all public-release
  facts are Round 46/47 results. If fresh evidence is required before
  1.0.0 planning, a dedicated read-only re-check round can be scoped
  then.
- Whether stable 1.0.0 includes deferred beta.5 scope items is an
  open product decision, deliberately not answered here.
- Local WIP continues to grow (343 porcelain entries at Round 48,
  including the S5 Connected lifecycle remediation and unrelated
  parallel work). It is preserved as-is; its relationship to 1.0.0
  scope is a future planning question.

## 10. Final Round 48 verdict

**PASS** — the beta.5 release cycle is officially closed, the evidence
chain from Rounds 38–47 is consistent and complete, both warnings are
accurately documented, and the transition baseline toward stable
MarwanaOS 1.0.0 — with no beta.6 — is established.

Files created/updated by this round:

- **Created:** `docs/release/ROUND_48_BETA5_RELEASE_CLOSEOUT.md` (this
  file).
- **Updated:** `docs/release/ROUND_48_FINAL_BETA5_CLOSEOUT.md` — a
  single supersession note at the top marking its beta.6 section as
  superseded by this report; body otherwise unchanged.

No product code, updater code, manifests, signatures, release
artifacts, published assets, README/INSTALL/RELEASE_NOTES, user data,
or Git history were modified. No commits or pushes were made. All
existing WIP is preserved.

---

*End of Round 48. beta.5 is closed; stable MarwanaOS 1.0.0 is the next
and only release target.*
