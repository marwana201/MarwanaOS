# Risks & Decisions — MarwanaOS Connected

Status: **Living document.** Decisions marked **OPEN** need owner input
before the affected phase starts.

---

## 1. Key decisions

### D-1 · Backend hosting — **OPEN**

Options: (a) single VPS + Docker Compose (api/postgres/minio/caddy) —
recommended, lowest ops; (b) managed PaaS (Fly.io/Railway/Render) — faster
start, recurring cost, less control; (c) school/self-hosted — max privacy,
max ops burden.

**Recommendation:** (a) to start; keep deployment Dockerized so (b)/(c)
remain possible. Needs: domain name, VPS budget, backup target.

### D-2 · Database & storage

Postgres 16 + S3-compatible (MinIO initially). **Confirmed as proposal**;
revisit only if hosting choice forces managed equivalents (e.g. Supabase
Postgres is acceptable; Firebase is not — lock-in).

### D-3 · Local credential protection — **OPEN (verify)**

Plan: DPAPI (CryptProtectData) for refresh tokens. Risk: DPAPI is
per-user-per-machine — tokens won't roam; that's intended. Verify on
Windows 11 ARM64-emulated x64 build early in Phase B (step 5 is a spike).
Fallback: file ACL hardening + entropy-from-install-ID obfuscation
(weaker, documented).

### D-4 · P2P/LAN sharing (old Phase-6 vision)

`docs/product_vision` planned mDNS/LAN E2E sharing. Connected uses
server-mediated share. **Decision:** keep server model primary; optionally
add LAN-direct mode later for classroom same-network scenarios (nice for
students without accounts). Not in current roadmap — revisit post-J.

### D-5 · End-to-end encryption for chat/docs

v1: TLS + server-side storage encryption only; owner has no content
access by policy, but server *could* technically read (documented
honestly). E2E (MLS/Signal-style) is a major complexity jump —
**deferred**, requires dedicated design if privacy demands it. School
context may accept server-trust model; owner decides.

### D-6 · Real-time co-editing

Workspaces v1: no simultaneous editing — last-writer-wins with conflict
notification; optional document "checkout/lock" for `.mwb` later.
CRDT/OT evaluation deferred to post-I. Risk: teachers expect Google-Docs-
like editing; manage expectations in UX copy ("publish changes" model).

### D-7 · Update channel via backend

Updater stays GitHub-manifest-based initially (works, signed). Backend
can later serve manifests + rollout percentages. **Not required** for
Connected; optional Phase J+.

### D-8 · Share versioning semantics

Each publish → new revision; share points to `latest` (default) or pinned.
Editors publishing concurrently → conflict policy per COLLABORATION §5.
**Confirm** "latest" default acceptable (vs explicit version pick).

### D-9 · Deleted-author content

Account deletion anonymizes author but what happens to their shared
whiteboards/messages? Options: (a) retain anonymized (keeps group work
intact), (b) purge (privacy-max). **Recommend (a) for workspace content,
(b) for private chats** (private chats die with either participant's
deletion anyway). Needs policy sign-off (GDPR review).

### D-10 · Account model openness

Open registration vs invite-only beta. Schema supports both
(`accounts.open_registration` flag + `account` invites). **Recommend:**
invite-only until Phase G stabilizes, then open with rate limits.

### D-11 · Email dependency

Password recovery needs email. Options: transactional provider
(Resend/Postmark/SES) vs no-email (manual recovery via owner). v1 can
ship **without** email: recovery via owner-assisted flow + security
questions is weak — better: email provider required for reset; handle
optional at registration. **OPEN** — pick provider (cost/privacy).

### D-12 · MarwanaOS Chat naming

AI app is "MARWANA CHAT". New people-chat needs distinct name:
candidates "MarwanaOS Chat", "Messages", "Direct". **OPEN** (UX copy).

### D-13 · ARM64 support for Connected

Backend is platform-agnostic; desktop client is Python — works on both.
Verify DPAPI + WSS client libs on ARM64 emulation in Phase B spike.
Updater already handles `arm64` assets.

### D-14 · MinIO vs S3 vs filesystem storage

MinIO self-hosted on same VPS simplest; S3 later if scale demands.
Blobs are content-addressed → migration is a copy job. **Low risk.**

## 2. Technical risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Broadcast feed forgery (today) | certain (design) | med | Phase A warning + Phase D signed backend broadcasts; never execute feed content |
| WS/realtime complexity in Tkinter threading | med | med | dedicated `realtime.py` thread, marshal to bus via `publish_async`; polling fallback proven |
| Offline conflict UX confusing | med | med | explicit "as of" stamps + simple v1 conflict choice |
| `.mwb` v5 → future v6 (quickdraw `.mwbd`) migration during sharing | med | med | share payload = versioned doc; viewer requires min-format-version; pin revisions |
| Scale: `all_users` fan-out | low (school scale) | low | recipient rows fine ≤100k; add digest mode later |
| DPAPI unavailable/edge cases | low | med | spike early; ACL fallback documented |
| Secrets in logs | low | high | redaction patterns + review checklist every phase |
| Admin overreach perception | med | high | metadata-only policy + audit + public privacy notice |
| Git-feed broadcast transport abandoned mid-transition | low | low | keep `broadcast_sync.py` as fallback channel during D rollout |

## 3. Operational risks

- Single-VPS backend = single point of failure → desktop must degrade
  gracefully (designed); uptime target modest (school hours).
- Backups: nightly DB dump + blob sync to second location; restore
  drill before launch.
- Key management: JWT signing key, blob KEK, Ed25519 broadcast key —
  offline generation, escrow procedure documented.
- `git push` broadcast publishing requires owner's local git creds —
  Phase D removes this dependency (backend publish) — good riddance.

## 4. Open questions for owner

1. Hosting budget/domain? (D-1, D-11)
2. Invite-only beta or open registration? (D-10)
3. E2E encryption required for school/privacy policy, or is
   server-trust acceptable? (D-5) — **most consequential decision**
4. Email provider OK (cost) or owner-assisted recovery only? (D-11)
5. Chat product name? (D-12)
6. Real-time co-editing expectation — accept "publish changes" model
   for v1? (D-6)
7. Deleted-user content policy sign-off (D-9)
8. Any existing school GDPR/data-processing constraints to encode?

## 5. Decision log

| Date | Decision | Status |
|------|----------|--------|
| 2026-11-28 | Server-mediated share supersedes pure-P2P as primary | proposed |
| 2026-11-28 | FastAPI+Postgres+S3-compatible stack | proposed |
| 2026-11-28 | Local-first offline behavior mandatory | confirmed principle |
| 2026-11-28 | Owner has no private-content access | proposed (needs sign-off) |
