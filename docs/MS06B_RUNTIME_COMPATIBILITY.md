# MS-06b — Runtime and Windows Integration

## Implemented in this phase

### Distribution-channel detection — `core/distribution_channel.py`

Production module (previously only a CI probe). Returns
`github` / `store` / `unknown`, fail-safe:

- **Packaged as MarwanaOS** (family name part == package name):
  `store` only when family == configured `store.package_family`;
  otherwise `unknown` → updater denied. Until the publisher is
  registered the expected family is unknowable, so every real Store
  package correctly resolves `unknown` → **fail-closed**.
- **Foreign packaged process** (e.g. Store-installed Python hosting a
  source checkout): NOT treated as a MarwanaOS package → `github`
  path. This distinction was added after it broke
  `test_auto_update_runtime` on this dev machine.
- **Unpackaged**: `github` unless env/marker explicitly claims `store`
  (contradiction → `unknown`).

### Updater integration — `core/auto_update.py` (+54 lines, additive)

- `_run_check`: non-github channel → completes immediately with
  `is_available=False`, informative `error_message`, no network call.
- `install_update`: hard deny outside github channel.
- **Zero behavior change for existing installs**: all current GitHub/Inno
  installs are unpackaged → `github` → updater unaffected (verified by
  `test_auto_update_runtime` 23/23).

### Migration executor — `core/store_migration.py`

Copy → SHA-256 verify → rollback-on-mismatch, byte-for-byte (DPAPI blobs
and WebView2 profiles copied as opaque bytes, never decrypted). Hard
refusals: missing/empty source, existing destination, and — critically —
the real `%LOCALAPPDATA%\MarwanaOS` unless `allow_user_data_dir=True`
(never set by production code in this phase). Source is never modified.

## Existing capabilities confirmed (not re-implemented)

- Job Objects kill-on-close, DPAPI, loopback IPC: proven by Tier-2 probes
  (12/12, ARM64-native runtime).
- WebView2, StartupTask, file access: manifest declares them; real
  packaged behavior pending Tier-3.
- StartupTask ships `Enabled="false"` — startup integration is a
  separate owner decision, not silently enabled.

## Explicitly NOT done

- No real migration executed; synthetic test trees only.
- No changes to `%LOCALAPPDATA%\MarwanaOS` layout.
- No competing updater: Store channel can never reach the GitHub updater.
