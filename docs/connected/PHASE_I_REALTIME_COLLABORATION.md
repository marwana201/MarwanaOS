# Phase I — Real-Time Collaboration (architecture)

## Model
Server-authoritative operation log + SSE fanout (single-process,
same constraint as Phase G chat). No CRDT dependency.

```
Desktop/Browser client                Backend (FastAPI, 1 process)
-------------------                  ----------------------------
Whiteboard .mwb  ──wb.* ops──▶  POST /collaboration/documents/{id}/operations
Notes blocks     ──note.* ops─▶       │  validate → apply to canonical
                                      │  state → seq → persist op log
                                      ▼
                              GET  /collaboration/events (SSE, per user)
                                      │  collab.ops / collab.presence /
                                      │  collab.document → authorized set
                                      ▼
                              REST catch-up: GET .../operations?after_seq
                              State:      GET .../state  (snapshot+ops)
```

## Op vocabulary (backend/services/collab_ops.py)
- Whiteboard: `wb.object.upsert|delete`, `wb.page.upsert|delete|move`,
  `wb.doc.update` — object-granular; viewport/selection stay local.
- Notes: `note.title.set`, `note.block.insert|update|delete|move` —
  block-granular (documented model: concurrent edits to *different*
  blocks merge; same-block conflicts resolve by server sequence —
  deterministic LWW at block granularity, never character-level).

## Persistence
`collab_documents`, `collab_operations` (seq = revision),
`collab_snapshots` (version + single-slot auto every 200 ops),
`collab_sessions` presence (ephemeral, TTL 60s, never persisted).
Migration `0009_collaboration` (head after `0008_workspaces`).

## AuthZ
Share permissions authoritative for `resource_type=share` docs;
workspace role matrix for `workspace` docs (viewer = read-only,
archived workspace = read-only). Revocation is enforced on every REST
call and SSE recipient set is recomputed at publish time.

## Client sync
`core/whiteboard/collab_sync.py` — baseline-diff emit + remote apply
(no echo). `core/connected/collab.py` — REST facade + user-level SSE
with per-doc listeners, backoff reconnect, REST catch-up via
`operations(after_seq)` / `state` on `resync_required`.

## Known limitations
- Single-process SSE registry (same as chat); multi-worker needs a
  broker — clients recover via op log + REST.
- Desktop Whiteboard/Notes UI wiring, browser `collab.html`, Owner
  Console tab, and i18n keys are NOT yet implemented (see final
  report "remaining work"). Backend + desktop sync engine + tests
  are complete and green (20 tests, SQLite; PG16 pending).
