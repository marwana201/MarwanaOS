# ROUND 37 — INDEPENDENT UPDATER PORT AUDIT

**Date:** 2026-12-03 · **Eindstatus: PASS**
**Scope:** audit van de oncommitte Round-36-port (`core/auto_update.py` + `tools/test_auto_update_runtime.py`)

---

## 1. Git-status en wijzigingscontrole

| Check | Resultaat |
|---|---|
| `git status` (tracked) | Enig product-spoor: `M core/auto_update.py` (+156/−1) |
| Untracked | `?? tools/test_auto_update_runtime.py` (nieuw) + bekende docs/screenshots/logs |
| Staged | **Niets** — alle wijzigingen uncommitted ✅ |
| RC14-artifacts | hashes her-verifieerd: manifest `d3753200…66ad`, ZIP `54273ddb…f7f9`, Setup `546793d8…1cd2` — **ongewijzigd** ✅ |
| Onbedoelde product-wijzigingen | **Geen** — whiteboard, versie, manifesten, signing onaangeroerd ✅ |

## 2. Bronvergelijking (onafhankelijk herhaald)

Gecontroleerd tegen `release/beta-4` @ `c281d98` (= eindtoestand van `e854278`+`2fb0135` na merge `8e89785`):

- **Byte-identiek overgenomen** (gefunctie-extractie + diff): `_updater_runtime_root`, `_sha256_file`, `_dir_signature` (deterministische 3-tuple incl. directory-paden), `_probe_remove_dir`, `cleanup_updater_runtimes`, `_stage_updater_runtime`, staging-call + launch-failure-cleanup in `install_update()`
- **Bewust aangepast** (enige deviatie): `_installing = False`-reset bij staging-falen — **noodzakelijk** omdat main's single-flight guard (die beta.4 niet had) anders na een mislukte staging de hand-off voor de rest van de sessie blokkeert
- **Main-specifieke functies behouden**: `manifest_verified`/`channel`-metadata, `_notify_update_once`-dedup, `_installing`-guard + 120s-cooldown — alle intact (resterende bestandsdiff =uitsluitend deze evolutionaire verschillen)

**Functionele equivalentie:** JA — identieke hardering als de publiek geroosterde beta.4-code, destined owner's eigen upstream-audit (commit `8e89785`: "Audited (GO)").

## 3. Technische veiligheidsaudit

| Scenario | Gedrag | Beoordeling |
|---|---|---|
| Staged exe corrupt/afwijkend | SHA-256-vergelijking → `OSError` → `None` → abort, install ongemoeid | ✅ |
| `_internal`-boom corrupt | deterministische signature (count+bytes+sorted paden) → mismatch → abort + cleanup | ✅ |
| Ontbrekend/wijziging/extra bestand | signature detecteert rename/extra/missing; **bekende scope**: content-drift bij gelijke size+pad niet gedetecteerd (expliciet getest) | ✅oorAcceptabel |
| Gedeeltelijk mislukte staging | `rmtree(runtime_dir, ignore_errors=True)` + `None` | ✅ |
| Launch-falen (Popen én elevated) | `_probe_remove_dir` guarded; cleanup-fout maskeert launch-fout niet | ✅ |
| Gelijktijdige updatepogingen | `_installing`-guard + unieke `run-<ts>-<pid>`-dirs | ✅ |
| Bestanden tijdelijk ontoegankelijk | exceptions → keep/`None`; cleanup "never raises" | ✅ |
| Running updater bij cleanup | rename-probe faalt op Windows-pin → "doubt means keep" | ✅ |
| Gebruikersdata / installatiemap | staging **leest alleen** `app_dir`, schrijft uitsluitend onder `LOCALAPPDATA` | ✅ |
| Stale runtimes | cleanup bij elke `AutoUpdateService()`-init (>300s, probe-guarded) | ✅ |

## 4. Testaudit (onafhankelijk herhaald)

| Commando | Resultaat |
|---|---|
| `.venv/Scripts/python.exe -m pytest tools/test_auto_update_runtime.py -v` | **23/23 passed** (0.57s) |
| `pytest tools/test_auto_update_runtime.py tools/test_update_engine.py tools/test_update_foundation.py tools/test_update_status.py tools/test_release_signing.py tools/test_owner_broadcast.py -q` | **139 passed** (10.79s) |
| `py_compile core/auto_update.py tools/test_auto_update_runtime.py` | OK |

**Foutscenario-dekking:** staging-falen, ontbrekende `_internal`/exe, corrupt-copy-detectie, Popen-falen, elevated-launch-falen, cleanup-fout-masking, locked-runtime-behoud, signature rename/unicode/empty-dir, frozen-path args — niet alleen het succespad. ✅

**Eerlijke leemte:** geen end-to-end echte update uitgevoerd (zou live installaties/thuis Wieb_data raken) — identiek aan beta.4-dekking; de code ís byte-gelijk aan wat in publieke beta.4 meedraait.

## 5. Scopecontrole

- Gewijzigd: `core/auto_update.py` (M), `tools/test_auto_update_runtime.py` (nieuw) — **exact de verwachte scope** ✅
- Geen whiteboard-, versie-, manifest- of signing-wijzigingen ✅
- RC13/RC14/beta.4-artifacts onaangeroerd (hashes geverifieerd) ✅

## 6. Bevindingen & resterende risico's

1. **PASS** — port is correct, volledig en compatibel; enige deviatie (`_installing`-reset) isnecessary en correct geïmplementeerd.
2. `_dir_signature` detecteert content-drift bij identieke size+pad niet — inherente scope-beperking, identiek aan beta.4, mitigerende SHA-256 goldt voor de exe; `_internal`-payload is PyInstaller-vendorcode (laag risico).
3. Staging dupliceert de volledige `_internal`-boom transient (~tientallen MB) onder LOCALAPPDATA — opgeruimd na 300s; zelfde afweging als beta.4.
4. Eerste live-update-verificatie_pas bij beta.5-release — acceptabel omdat code = publiek(beta.4.

## Eindstatus: **PASS**

De updater-hardening-port is onafhankelijk gevalideerd als functioneel equivalent aan de geharde, publiekSdraaibare beta.4-implementatie, met correcte integratie in main's `_installing`-guardarchitectuur.

**Geen wijzigingen doorgevoerd.** Wacht op expliciete Round-38-autorisatie (beta.5-versievoorbereiding + RC15-build).
