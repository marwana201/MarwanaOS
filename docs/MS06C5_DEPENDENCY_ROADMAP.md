# MS-06c.5 — Dependency-Aware Roadmap (no dates, no promises)

Current state → first public Store release. Every arrow is an
owner-controlled or external gate.

```
                    ┌─────────────────────────────────────────┐
                    │  NOW: all code/docs READY (MS-06a/b/c.x) │
                    └───────┬───────────────────────┬─────────┘
                            │                       │
              ┌─────────────▼──────────┐   ┌────────▼──────────────┐
              │ G1: Partner Center     │   │ G3: Test env decision │
              │ enrollment (owner)     │   │ owner N1/N2 answers   │
              └───────┬────────────────┘   └────────┬──────────────┘
                      │                             │
        ┌─────────────▼─────────────┐   ┌───────────▼──────────────┐
        │ CN + family name obtained │   │ isolated env available  │
        └───────┬───────────────────┘   └───────────┬──────────────┘
                │                                   │
        ┌───────▼───────────────┐         ┌─────────▼──────────────┐
        │ G2: store.* config    │         │ G4: test-signing auth  │
        └───────┬───────────────┘         └─────────┬──────────────┘
                │                                   │
        ┌───────▼───────────────────────────────┐   │
        │ manifest renders → .msix build        │   │
        └───────┬───────────────────────────────┘   │
                │                                   │
        ┌───────▼───────────────────────────────────▼──┐
        │ TIER-3: isolated packaged validation          │
        │ (install/apps/integration/migration/channel/  │
        │  security/performance — MS06C2 plan)          │
        └───────┬──────────────────────────────────────┘
                │ evidence → ReleaseRecord gates
        ┌───────▼───────────────┐
        │ G5: thresholds        │
        │ confirmed + owner     │
        │ review of Tier-3      │
        └───────┬───────────────┘
                │
        ┌───────▼───────────────────────────────┐
        │ Store submission readiness            │
        │ (listing/assets/IARC/legal — MS-05)   │
        └───────┬───────────────────────────────┘
                │ owner manual submission (Microsoft policy:
                │ first publication is always manual)
        ┌───────▼───────────────┐
        │ Microsoft certification│
        └───────┬───────────────┘
                │
        ┌───────▼───────────────┐
        │ FIRST PUBLIC RELEASE  │
        │ (explicit owner auth) │
        └───────────────────────┘
```

## Parallel tracks (independent of MSIX)

- **GitHub channel**: continues independently — arm64 manifest fix at
  next signing; pre-existing test repairs; website 17→16 fix.
- **Hardening**: P1–P5 implementation phase (recommended before release).
- **Product**: Classroom Mode / Connected suite / MarwanAI — separate
  roadmaps, not Store-gates.

## Critical path

```
G1 (registration, days–weeks, external)
  → G2 → package → Tier-3 → review → submission → certification → release
G3 (env decision) → G4 → enables Tier-3 in parallel with G1 path
```

The two longest-lead items are G1 (external, owner) and G3 (owner
decision). Everything else is ready or staged.
