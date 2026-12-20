# MS-06c.5 — Final Architecture Consistency Verification

Cross-check of all approved decisions vs verified code across
MS-01→MS-06c.4. Historical reports preserved.

## Consistency matrix

| Architectural element | Canonical decision | Verified implementation | Consistent? |
|---|---|---|---|
| User-data directory | ONE canonical `%LOCALAPPDATA%\MarwanaOS` | `core.config.data_root()` — both channels resolve it; env override for tests | ✅ YES |
| Single instance | Global `MarwanaOS_SingleInstance` mutex, mutual exclusion (N7) | `main.py:925` + `owner_recovery.py:40` — same name, session-wide | ✅ YES |
| Channel mutual exclusion | GitHub XOR Store, never simultaneous | mutex is channel-agnostic → enforces exclusion for both | ✅ YES |
| Update mechanisms | GitHub→updater; Store→Store; unknown→denied | `auto_update` gates on `updater_permitted()`; `distribution_channel` fail-safe | ✅ YES (logic); packaged verify pending |
| Channel detection | store/github/unknown, fail-closed | `distribution_channel.py` — foreign-package distinction verified | ✅ YES |
| App inclusion | exactly 16 canonical; GeoGebra/Classroom/beta/dev excluded | `app_status.py` + `release_inventory_gate` PASS | ✅ YES |
| Migration | copy→verify→rollback, synthetic-safe | `store_migration.py` implemented+tested | ✅ YES |
| WebView2 data | shared profiles safe under single-writer | WV2 dirs inside canonical root; mutex ensures one writer | ✅ YES (post-N7) |
| Release record/gates | ReleaseRecord + digest + `assert_publish_allowed` fail-closed | MS-06a modules; guard unreachable in production | ✅ YES |
| Publisher identity | required, no placeholders | `ManifestSpec.identity_blockers` → `identity_blocked` | ✅ YES |

## Contradictions / undocumented assumptions found

| # | Item | Severity | Disposition |
|---|---|---|---|
| C1 | `--marwanacraft`/`--marwanai-web` bypass mutex while writing inside data dir | LOW | documented (MS06C4); exempted subdirs; revisit if Store build exposes them |
| C2 | `safe_modify_json` has zero production callers — TOCTOU surface is ad-hoc RMW on shared files | MEDIUM | documented; P1 lockfile proposal (not implemented) |
| C3 | `.channel` marker mechanism proposed but NOT implemented — second-launch message can't identify channel yet | LOW | proposal in MS06C4; future phase |
| C4 | `store.package_family` unset → all packaged installs resolve `unknown` → updater denied | INFO | correct fail-safe until registration |
| C5 | Updater hand-off ordering vs mutex release (app exits → updater spawns → new instance) assumed safe; verify in Tier-3 A8 | LOW | test-plan item |
| C6 | Non-canonical registry apps (Owner Console, Invitations, AHK Center, MarwanaCraft, Classroom Mode, GeoGebra Studio) exist in-app but excluded from Store proposal | INFO | consistent — inventory gate fails closed |

## Verdict

Architecture is **internally consistent**. All approved decisions map
to verified mechanisms or documented proposals. No contradictions
block progression; C1–C3 are tracked hardening/UX items, C5 is a
Tier-3 verification point.
