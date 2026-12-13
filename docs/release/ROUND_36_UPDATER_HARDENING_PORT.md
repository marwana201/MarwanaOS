# ROUND 36 — UPDATER HARDENING PORT

**Date:** 2026-12-03 · **Status:** PORT COMPLETE — tests groen
**Bron:** `release/beta-4` @ `c281d98` → doellij: `main` @ `50d62bb` (uncommitted)

---

## 1. Geselecteerde commits

| Commit | Inhoud |
|---|---|
| `e854278` | `fix(updater): stage updater runtime outside installation before launch` |
| `2fb0135` | `fix(updater): harden external runtime staging and cleanup` |

Beide Commit mausoleumped alleen `core/auto_update.py` + `tools/test_auto_update_runtime.py`. De merge `8e89785` is een mediums stitch zonder eigen diff.

## 2. Technische motivatie

Zonder deze hardening draait `MarwanaOS-Updater.exe` vanuit de installatiemap die hij zelf vervangt. thereby pinnt Windows het exe-image + `_internal`-DLLs, wordt de install-dir-rename geweigerd, en blijft bij falen een "gutted installation" achter. De port staging't de updater-runtime extern onder `%LOCALAPPDATA%\MarwanaOS\updater-runtime` met SHA-256 + boom-signature-validatie.

## 3. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/auto_update.py` | +156/−1: imports (hashlib/os/shutil/time), runtime-root + signature + probe-remove helpers, `cleanup_updater_runtimes()`, `_stage_updater_runtime()`, launch-failure cleanup, staging-call in `install_update()` |
| `tools/test_auto_update_runtime.py` | **nieuw** — 23 tests overgenomen van beta-4 |

### Port-adaptaties t.o.v._originele beta-4 code (noodzakelijk, gedocumenteerd)

1. **`_installing`-reset bij staging-falen**: main heeft een `_installing`-single-flight guard + 120s-cooldown die beta-4 niet had. Zonder reset zou een staging-falen `install_update` definitief blokkeren voor de sessie. Toegevoegd: `with self._lock: self._installing = False` vóór `return False`.
2. **Test-reset `svc._installing = False`** in `_service_with_status()` — singleton-vlag is main-only; ported tests moeten die tussen tests clearen.

Al het andere is **byte-equivalent** aan de gehardene beta-4-versie (geverifieerd per diff: resterende verschillen zijn uitsluitend main's eigen evoluties — `manifest_verified`/`channel`-metadata, `_notify_update_once`-dedup, `_installing`-guard).

## 4. Compatibiliteit

- `updater/`-package: identiek op beide branches — geen port nodig
- `install_update()`-signatuur en args (`--install-dir`, `--manifest-url`, `--parent-pid`, `--current-version`) ongewijzigd
- `_launch_elevated_if_needed` hergebruikt staged exe — `cwd` wordt automatisch `staged_exe.parent`
- Source-tree dev-fallback (`updater_app.py`) onaangeroerd

## 5. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_auto_update_runtime.py` (nieuw) | **23/23 passed** |
| Updater-totaal (`test_update_engine` + `test_update_foundation` + `test_update_status` + `test_release_signing` + `test_owner_broadcast`) | **139 passed** |
| `py_compile` beide bestanden | OK |

Gedekte scenario's: staging-kopie + SHA-256/tree-signature-validatie, launch-failure cleanup (Popen én elevated), cleanup-fout maskeert launch-fout niet, stale-runtime cleanup met rename-probe, signature rename/unicode/empty-dir, frozen-path arg-doorgave.

## 6. Bewust NIET getest

- Geen echte update-installatie op live installaties (mutex/-bescherming) — staging is unit-getest met fake bundles
- Geen GUI-inputinjectie
- ARM64: code is platform-onafhankelijk Python; runtimegedrag op Windows-ARM is identiek (Prism-x64)

## 7. Resterende risico's

| Risico | Ernst |
|---|---|
| Eerste echte update-flow pas bij beta.5-release operationeel bewezen | Laag — zelfde code als gepubliceerde beta.4 |
| `_probe_remove_dir` Windows-semantiek (rename-probe) is threads/context-afhankelijk | Laag — "doubt means keep"-ontwerp faalt veilig |
| Stale runtimes >5min blijven bij mislukte rename | Laag — opruimenattempt bij elke app-start |

## 8. Advies volgende fase

Port is productie-klaar voor RC15. Resterende beta.5-blokkers: versie-bump (`1.0.0-beta.5`), `main`↔`origin/main`-reconciliatie (manifest-commits), RC15-build + volledige audit-cyclus, manifest genereren/signeren, publicatie met aparte permissie.

**Geen commit/push/tag/publicatie uitgevoerd.** Gewijzigde state: `core/auto_update.py` (M) + `tools/test_auto_update_runtime.py` (nieuw, untracked).
