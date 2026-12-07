# WP-Connected-5 — Central Backend & Free Hosting Architecture Audit

**Audit & planning only.** No code/config/deploy changes; no commits;
all WIP preserved. Access date for all sources: 2026-02 (this audit).

## 1. Executive summary

- The FastAPI backend is **already host-portable by design**: env-driven
  config (`MARWANA_*`), SQLAlchemy with SQLite default + Postgres
  support, Alembic migrations, pluggable share-storage interface,
  health/ready endpoints, SSE with reconnect-safe semantics.
- Two real gaps for central hosting: **(a)** share documents live on
  the local filesystem (ephemeral on free PaaS), **(b)** no hosted
  endpoint exists — clients default to `localhost:8000`.
- **Recommendation: Render free web service (FastAPI) + Supabase free
  Postgres + Supabase Storage** — genuinely €0/month for development
  and a small pilot, no credit card, no architectural replacement.
- €0 is realistic for pilot with accepted limitations (cold starts,
  inactivity pauses, 500 MB DB / 1 GB storage / 5 GB egress). Real
  multi-school production: ~€30–50/month.
- Supabase should be used as **infrastructure (Option A)** — Postgres
  + object storage behind the existing FastAPI. Do NOT replace
  FastAPI/auth/share-permission logic.

## 2. Verified current backend architecture

| Area | Finding | Hosting impact |
|---|---|---|
| Framework | FastAPI (`backend/app/main.py`), `/api/v1` routers | Runs anywhere Python runs |
| Database | SQLAlchemy; default `sqlite:///./marwanaos_dev.db`; `MARWANA_DATABASE_URL` accepts `postgresql+psycopg://` (`backend/app/config.py:18`, `backend/app/db.py`, `backend/docker-compose.yml` postgres:16) | Postgres-ready today; Alembic migrations in `backend/migrations/` |
| Auth | JWT access (15 min) + refresh (30 d), argon2, session rows, logout/logout-all, rate limits | Stateless-ish; works multi-instance |
| Share storage | `LocalShareStorage` at `share_storage_dir` (`./data/share_storage`) behind a provider interface (`share_storage.py:47,106`) | **Needs object-storage provider for ephemeral disks** |
| Realtime | SSE `/chat/events` — in-process per-user queues, heartbeat 25 s, clients re-fetch REST (DB is truth) | Single-instance OK; multi-instance needs sticky sessions or one instance |
| Email | `email_service.py` + dev JSONL outbox (`dev_outbox_path`) | Production SMTP/provider config needed |
| Config | pydantic-settings, `MARWANA_` env prefix; secrets via env; `is_production_like` guard | Straightforward env mapping on any PaaS |
| Health | `/health`, `/ready` (DB check) | Render health checks compatible |
| Uploads | `share_max_bytes` 25 MiB/doc | Fits object storage fine |
| Client config | `MARWANA_CONNECTED_BASE_URL` → config.json → `localhost:8000` | Needs one documented prod URL at install time |

### Localhost/dev-only dependencies found
- Default `database_url` sqlite + `./data/share_storage` relative
  paths — fine for dev, wrong for containers (use absolute/env paths).
- `share_public_base_url` / `invitation_public_base_url` default
  `http://127.0.0.1:8000` — must be set to the public HTTPS origin or
  share links/invite links will be unreachable.
- `jwt_secret` dev default is guarded by `is_production_like` — must
  be set as a real secret.
- No machine-specific LAN addresses hardcoded anywhere — good.

## 3. Hosting provider comparison (current docs, Feb 2026)

| Criterion | Render | Railway | Supabase (as infra) |
|---|---|---|---|
| FastAPI | Native Python web service, Docker or native env | Native, Docker/native | N/A — hosts Postgres+Storage, not the app |
| Postgres | Free Postgres **expires after ~30 days** (not permanent) | Single-node free, sleeps with app | 500 MB free, pauses after 1 wk inactivity |
| File storage | Ephemeral disk on free tier — **unsuitable for share docs** | Volumes $0.15/GB, 0.5 GB free | 1 GB free file storage — fits share docs |
| SSE | Works; cold-start caveat | Works; sleeps 5–10 min idle | Realtime product irrelevant (we use own SSE) |
| Free tier | Web service free; spins down after 15 min idle (~1 min wake) | $5/mo credits (≈$1/mo perpetual free after trial); sleeps 5–10 min | $0: 500 MB DB, 1 GB storage, 5 GB egress, 50k MAU |
| Inactivity | 15-min sleep | 5–10-min sleep | 1-week project pause (API traffic resets) |
| TLS | Automatic | Automatic | Automatic |
| Secrets | Env vars dashboard | Env vars | Env vars / vault |
| Upgrade path | Paid instances $7+/mo | Usage-based, transparent | Pro $25/mo org |
| Portability | Standard container/env — easy exit | Standard — easy exit | Standard Postgres + S3-compatible — easy exit |
| Ops burden | Low | Low | Low |

**Verdict:** Render alone can't host files durably on free tier;
Railway's perpetual-free ~$1 credit is too small for Postgres+app+
egress combined. The **Render + Supabase combo covers all three
needs (compute, Postgres, object storage) at a genuine €0**.

## 4. Supabase assessment

- **Option A (recommended):** Supabase = managed Postgres
  (`postgresql+psycopg://` connection string → `MARWANA_DATABASE_URL`)
  + Storage bucket for share docs (S3-compatible API; small
  `ShareStorage` provider implementation, interface already exists).
  Existing auth/share/chat/workspace logic untouched.
- **Option B (partial replacement):** rejected — duplicates JWT/session
  logic, risks divergent permission semantics.
- **Option C (full replacement):** rejected — would discard
  share-permission enforcement, org directory privacy, workspace
  membership sync, idempotent chat keys; no technical justification.
- Migration compatibility: Alembic runs against Supabase Postgres
  directly; `aiosqlite`/sqlite pragmas are engine-gated already.
- Data residency: Supabase free projects are region-selected at
  creation (EU region available) — **GDPR/DPA review is an owner
  decision**, not assumed compliant.

## 5. Recommended architecture

```
MarwanaOS desktop (N installations)
   │  HTTPS → https://<service>.onrender.com/api/v1
   ▼
Render free web service — existing FastAPI, env-configured:
   MARWANA_DATABASE_URL → Supabase Postgres (pooler URI)
   MARWANA_JWT_SECRET, SHARE_* → Supabase Storage S3 creds
   MARWANA_SHARE_PUBLIC_BASE_URL / INVITATION_PUBLIC_BASE_URL → public origin
   ▼
Supabase free project: Postgres 500 MB + Storage 1 GB
```

Client change needed (one line of config, not code): set
`connected.base_url` in config.json or
`MARWANA_CONNECTED_BASE_URL` at install/profile time. Local dev
(`localhost:8000`) remains the default for development.

## 6. Security & operational requirements (must-do before pilot)

- Real `MARWANA_JWT_SECRET` (≥32 random bytes) — never the dev default.
- `MARWANA_SHARE_PUBLIC_BASE_URL`/`INVITATION_PUBLIC_BASE_URL` = the
  HTTPS origin (else share/invite links dead).
- New `ShareStorage` provider for Supabase Storage (S3-compatible);
  private bucket + signed URLs or backend-proxied downloads —
  permissions stay server-side.
- Postgres connection via Supabase **pooler** (transaction mode) +
  `pool_size`/`max_overflow` tuned for 0.5 GB instance.
- Backups: Supabase free has daily backups (limited); document a
  `pg_dump` runbook; treat as best-effort at €0.
- Rate limits already in code — verify they survive proxy headers
  (`X-Forwarded-For` handling in `client_ip()`).
- No secrets in client; desktop holds only user JWTs (already true).
- Logging: ensure no token/PII in backend logs (verify before pilot).
- GDPR: owner must review Supabase DPA/data-residency (EU region) —
  school data of minors-adjacent teachers; not claimed compliant here.

## 7. Cost scenarios

| Scenario | Assumptions | Monthly cost |
|---|---|---|
| Dev + internal test | 1–2 users, sporadic use, <100 MB docs | **€0** (Render free + Supabase free; cold starts acceptable) |
| Small pilot (~10–30 teachers) | Daily use, <500 MB DB, <1 GB docs, <5 GB egress | **€0, with risk**: Render 15-min sleeps cause ~1 min first-hit delays; Supabase pauses after 1 wk *total* inactivity (daily use prevents it); egress/DB headroom is the binding constraint — monitor, upgrade Supabase→Pro ($25) only if quotas hit |
| Multi-school production | Always-on, >500 MB DB or >1 GB docs, HA, real backups, SLA | **~€30–55/mo**: Render Starter $7 + Supabase Pro $25 + usage; or Railway Hobby $5 + Supabase Pro $25 ≈ $30; grows with storage/egress |

## 8. Migration risks & dependencies

- **Share storage provider** must be written (interface exists —
  smallest code change in the whole plan; ~1 service file + config).
- Postgres migration: run Alembic against Supabase; SQLite dev DB is
  NOT migrated (fresh start acceptable for pilot — owner decision
  whether dev data matters).
- SSE: fine on a single always-awake instance; on Render free the
  service sleeps when *inbound* idle — SSE is outbound-keepalive so an
  open stream may keep it awake or drop on sleep; clients already
  reconnect (verify `chat_events` resume behavior in pilot).
- Email delivery for invites/verification needs an SMTP/provider
  decision (owner action).
- `client_ip()` must trust proxy headers correctly behind Render.

## 9. Staged implementation plan

| Stage | Scope | Files/components | Tests | Rollback |
|---|---|---|---|---|
| S0 Owner decisions | Hosting accounts, region, domain, email provider, GDPR review | — | — | — |
| S1 Config hardening | Document env vars; validate `base_url` (https in prod, no localhost in packaged builds); proxy-header IP fix | `core/connected/config.py`, backend `client_ip`, docs | config-resolution unit tests | revert docs only |
| S2 Supabase infra | Create project (EU), run Alembic, create private bucket | ops only, no code | migration smoke on staging DB | drop project |
| S3 ShareStorage provider | S3-compatible provider + config switch | `backend/services/share_storage.py`, config | upload/download/permission tests vs local provider | feature-flag fallback to local |
| S4 Deploy backend | Render service from `backend/`, env secrets, health checks | `backend/` deploy config (Dockerfile exists) | `/health`,`/ready`, auth roundtrip, SSE smoke | keep free instance / redeploy previous |
| S5 Client pilot config | Set `connected.base_url` for pilot installs; verify session restore, share, chat, directory | installer/profile docs | WP-Connected-4 simulated suite + 1 physical laptop | revert config |
| S6 Pilot monitoring | Quota dashboards, cold-start UX, backup runbook | docs | weekly check | upgrade or pause |

Each stage is independently verifiable; none modifies approved scope.

## 10. Required owner decisions

1. Approve Render + Supabase (or alternative) accounts — €0, owner
   creates them (agent must not).
2. Choose Supabase region (EU recommended) + accept DPA review.
3. Production domain vs `*.onrender.com` default.
4. Email provider for invites/verification (SMTP vs transactional API).
5. Whether pilot starts with fresh DB (recommended) or migrated dev data.
6. Accept cold-start/sleep limitations for €0, or budget ~€7–30/mo.

## 11. Sources (accessed this audit)

- render.com/docs/free — free instance types & limits
- render.com/docs/faq — 15-min spin-down, ~1 min wake
- render.com/blog/free-tier — sleep behavior
- supabase.com/pricing — Free: 500 MB DB, 1 GB storage, 5 GB egress,
  50k MAU, 1-wk inactivity pause, 2-project limit
- supabase.com/docs/guides/platform/billing-on-supabase — org billing,
  pooled compute
- railway.com/pricing.md + docs.railway.com/pricing/free-plan —
  $5/mo credits, 5–10 min serverless sleep, $1/mo perpetual credit
- Repo: `backend/app/config.py`, `backend/app/db.py`,
  `backend/docker-compose.yml`, `backend/services/share_storage.py`,
  `backend/api/v1/chat.py` (SSE), `core/connected/config.py`

## 12. Uncertainties

- Exact Render free-tier current RAM/CPU ceilings (docs list features,
  not hard numbers) — verify at deploy.
- Whether Render free Postgres still offers 30-day expiry (docs say
  free Postgres exists; expiry terms change — Supabase chosen instead).
- SSE behavior across Render sleep cycles — needs pilot verification.
- Real production email volume — no data; assumed low.
