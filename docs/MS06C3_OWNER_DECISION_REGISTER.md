# MS-06c.3 — Owner Decision Register (N7/N8/N9 ratified)

## N7 — Cross-channel single-instance: APPROVED — MUTUAL EXCLUSION

- GitHub + Store installs must NOT run simultaneously.
- Existing global `MarwanaOS_SingleInstance` mutex preserved.
- Both channels resolve the canonical user-data dir.
- Second launch gets a clear, actionable explanation.
- Where detectable, identify which channel owns the running instance.
- Mutex NEVER bypassed per channel; single-instance guarantees kept.
- Stale mutex / crash recovery / process ownership investigated.
- WebView2 shared-profile consequences documented.

## N8 — GeoGebra Studio: APPROVED — EXCLUDE from initial Store build

- Excluded from proposed Store package; product status unchanged.
- NOT removed from GitHub distribution.
- No commercial redistribution license is claimed to exist.
- Reconsider ONLY after written licensing clarification/permission
  obtained AND reviewed.

## N9 — Classroom Mode: APPROVED — KEEP OUTSIDE CANONICAL 16

- NOT reclassified stable; canonical count stays exactly 16.
- Product status unchanged.
- Assessed as potential future independent product component.
- Future reclassification requires evidence + owner approval.

## Ratification effects on prior docs

| Prior doc | Was | Now |
|---|---|---|
| MS06C2 risk HR-4 (concurrent writes) | OPEN pending decision | RESOLVED BY DECISION — mutex enforces exclusion; residual = other-process writers only |
| MS06C2 N7 question | open | DECIDED: mutual exclusion |
| MS06C2 N8 question | open | DECIDED: exclude Store, keep GitHub |
| MS06C2 N9 question | open | DECIDED: stays non-canonical |
| MS06C1 D5 proposal | CONDITIONAL GeoGebra/Classroom | SUPERSEDED: GeoGebra EXCLUDE, Classroom EXCLUDE |
| MS06C2 app matrix | CONDITIONAL rows | updated in MS06C3_STORE_APP_INCLUSION |

Historical reports preserved unchanged; this register is the
traceable decision record.
