# MS-06c — Validation Architecture

**Mode:** READ-ONLY planning. No implementation authorized.
**Purpose:** define exactly how the real Store MSIX package will be
proven safe, reliable and complete — before any package exists.

## Validation pyramid (extends MS-06 tier model)

```
Tier 1  Static          — DONE (MS-06a/b): manifests, gates, checksums,
                          inventory proposal, CI static job
Tier 2  Isolated probes — DONE: 12/12 ARM64-native (DPAPI, Job Objects,
                          loopback IPC, channel detect, synthetic migration)
Tier 3  Packaged runtime— THIS DOCUMENT'S CORE: real .msix installed in
                          an isolated environment; install/start/stop/
                          uninstall/reinstall/update, all 16 apps,
                          Windows integration, migration, channel isolation
Tier 4  Distribution     — Store-signed package, Store install/update,
                          GitHub install/update coexistence
```

## Guiding rules

1. **Nothing is "tested" without execution.** Every matrix cell carries
   an explicit status: `NOT TESTED` until a real run produces evidence.
2. **Evidence honesty**: native ARM64 vs x64-emulated vs static are
   always labelled; no packaged claim from probes.
3. **No destruction**: daily machine (Galaxy Book4 Edge, Win11 Home ARM64)
   never receives cert-trust, MSIX installs or admin changes. All Tier-3
   execution happens in an isolated environment (see
   `MS06C_TEST_ENVIRONMENT_OPTIONS.md`).
4. **Existing release engine is canonical**: validation results feed
   `ReleaseRecord.gate_results` / evidence digests; no parallel system.
5. **Migration uses synthetic data only** until owner authorizes a
   dedicated migration test with disposable data.

## Validation flow (future, when unblocked)

```
owner provides publisher CN + package family
  → tools/msix_build.py --bundle <dist> --out <pkg>   (manifest renders)
  → makeappx pack (later, separately authorized)
  → test-signed .msix → isolated env install matrix (Tier-3)
  → evidence → ReleaseRecord gates → owner review
  → (later) Partner Center submission → Store-signed Tier-4
```

Every arrow is an owner-controlled gate; no step auto-advances.
