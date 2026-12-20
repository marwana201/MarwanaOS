# MS-06c — Acceptance Criteria (objective)

A release/package may only be called validated when EVERY applicable
criterion below has executed evidence. "Applicable" excludes cells
blocked by owner decisions — those are reported BLOCKED, never skipped
silently.

## Package integrity

- [ ] `.msix` hash matches build-metadata SHA-256 record.
- [ ] `AppxManifest.xml` passes `check_msix_manifest` with 0 errors.
- [ ] All 3 Store assets present; payload file inventory matches
      checksum manifest exactly.
- [ ] Signature validates (test-signed in isolated env; Store-signed in Tier-4).

## Installation & lifecycle

- [ ] Install succeeds in isolated env; `Get-AppxPackage` shows exact
      identity (Name/Publisher/Version/Arch).
- [ ] First start reaches interactive desktop; time-to-interactive
      recorded.
- [ ] Restart ×3 stable; shutdown leaves zero orphan processes.
- [ ] Uninstall removes package; user data preserved.
- [ ] Reinstall + in-place update preserve `%LOCALAPPDATA%\MarwanaOS`.
- [ ] Coexistence with GitHub install verified (no updater competition).

## Apps (all 16)

Per `MS06C_APP_BY_APP_VALIDATION.md`: entry point opens, core function
works, persists data, no crash. WebView2/subprocess/file-access risks
verified individually. Zero apps marked tested without execution.

## Windows integration

Loopback IPC, Job Objects, child-process containment, WebView2 data
location, file-system access breadth, logging path, DPI 100–200%,
multi-monitor — all executed on ARM64-native; x64 cells labelled
native-x64 or emulated, never conflated.

## Migration

Synthetic-tree migration `completed` with 0 mismatches; interrupted +
corruption cases roll back cleanly; real-data-dir guard refuses
unauthorized access.

## Update channel

- GitHub install → updater functions (regression).
- Store install → updater denied; Store mechanism owns updates.
- Unknown/foreign → denied. No competing updater processes observed.

## Security

Capabilities minimal; no secrets in payload/logs; DPAPI blobs intact;
tampered package rejected; evidence digest + TOCTOU approval intact;
publish remains blocked without gates+approval.

## Performance (measurable)

| Metric | Method | Threshold (proposed — owner may adjust) |
|---|---|---|
| Input-to-first-feedback | timestamp keypress→first paint | P50 < 150 ms, P95 < 400 ms |
| Time-to-interactive (cold start) | launch→desktop responsive | P50 < 5 s, P95 < 10 s on Snapdragon X Plus |
| Memory | working set after idle 5 min | < 1.5 GB |
| CPU idle | % CPU at idle desktop | < 5% sustained |
| Crashes | unhandled exceptions / session | 0 in acceptance run |
| Hangs | watchdog timeouts | 0 in acceptance run |

Measured on the packaged ARM64 build in the isolated env; x64 numbers
reported separately when an x64 env exists.

## Stability

- Soak: 4-hour session, mixed app usage — no crash, no memory growth
  >20% over baseline, no orphan processes.
- 10 consecutive install/uninstall cycles clean.
