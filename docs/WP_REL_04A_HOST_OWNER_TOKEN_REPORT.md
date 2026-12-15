# WP-REL-04A — Whiteboard Host Owner-Token & Targeted Cleanup Report

**Werkpakket:** WP-REL-04A (implementatie van owner-besluit Optie C)
**Datum:** 2026-12-15
**Eindoordeel:** **GO**

---

## 1. Oorspronkelijke oorzaak

De whiteboard-host (`apps.whiteboard_window`, pywebview) bindt een **vaste
voorkeurspoort 47832**. `_wb_host_alive()` accepteerde élke responderende
service die `GET /__wb_pending` met een JSON-lijst beantwoordde — **zonder
identiteitscontrole**. Gevolgen (bewezen in WP-REL-02):

- hosts van dode MarwanaOS-processen (pre-fix orphans) werden door nieuwe
  instanties hergebruikt;
- een wedged host negeerde `/__wb_shutdown` en bleef de poort bezetten;
- hosts uit een ánder `MARWANAOS_DATA_DIR`-profiel quirren elkaars
  localStorage-origin (cross-profile documentlek);
- PID-reuse kon een verweesde host als "eigen" laten doorgaan.

## 2. Gekozen architectuur (Optie C)

**Owner-token** als primaire controle + **targeted cleanup** bij
stale/legacy hosts. Geen blindkillen: kill alleen na her-verificatie
van pid+create_time.

### Tokencontract

De host exposeert `GET /__wb_info` (nieuw, read-only, localhost):

```json
{"wb": 1, "pid": <host-pid>, "create_time": <epoch>,
 "parent_pid": <eigenaar-pid>, "parent_create_time": <epoch>,
 "data_dir_hash": "<sha256(normcase(resolve(data_dir)))[:16]>"}
```

- `pid`+`create_time`: identificeren het hostproces zelf — PID-reuse
  van de host detecteerbaar, kill-target verifieerbaar.
- `parent_pid`+`parent_create_time`: identificeren de eigenaar —
  echoed uit `MARWANA_PARENT_PID` (bestaand) + **nieuw**
  `MARWANA_PARENT_CT` env bij spawn.
- `data_dir_hash`: scheiding van `MARWANAOS_DATA_DIR`-profielen;
  hash i.p.v. pad (privacy).

Client (`apps.whiteboard`) valideert in `_wb_host_decision()`:

| Actie | Voorwaarde |
|---|---|
| `reuse` | zelfde `data_dir_hash` + host self-verified + eigenaar levend (pid+ct match) |
| `foreign` | `data_dir_hash` mismatch → **nooit** hergebruiken, **nooit** killen |
| `stale` | zelfde profiel + eigenaar aantoonbaar dood/vervangen → graceful + verified hard-kill |
| `graceful` | legacy (geen `/__wb_info`) of unverifieerbaar → alleen graceful shutdown |
| `none` | geen whiteboard-host (vreemd of vrij) |

### Legacy-beleid

- Hosts zónder `/__wb_info` (oud provenance) of zonder parent-info:
  graceful `POST /__wb_shutdown` → begrensd wachten (4s) → respawn.
  **Geen** hard-kill (identiteit niet verifieerbaar).
- `stale`: graceful → wacht → her-verificatie pid+create_time →
  `psutil.Process.kill()` → opnieuw verifiëren dat responderende
  host verdween. Faalt alles → `None` → caller valt terug op het
  browser-fallbackpad (eigen ephemeral poort, eigen origin).

### Cleanup-eigenschappen

- **Idempotent**: reeds verdwenen host → direct `True`, geen POST.
- **Profiel-bewust**: `foreign` shortlist nooit Cleanup.
- **Concurrency**: `_ensure_host` loopt onder `_lock`; cleanup+spawn
  kan niet dubbel draaien; tweede caller her-beslist na vrijgave.
- **Geen blinde kills**: kill vereist `_host_self_verified(info)`
  (pid bestaat + create_time matcht binnen 2s toleranties).

## 3. Gewijzigde files

| File | Wijziging |
|---|---|
| `apps/whiteboard_window.py` | `GET /__wb_info`-endpoint; `_proc_create_time`, `_dir_hash`, `_host_info` (+owner-token helpers) |
| `apps/whiteboard.py` | `_wb_data_dir`/`_dir_hash` (mirror van host-logica — frozen exe kan core.config niet importeren), `_wb_host_info`, `_pid_alive`/`_pid_create_time`/`_create_time_matches`, `_host_self_verified`, `_owner_alive`, `_wb_host_assess`, `_wb_host_decision`, `_wb_host_cleanup`; `_ensure_host` decision-flow; `MARWANA_PARENT_CT` env bij spawn |
| `tools/test_wb_owner_token.py` | **nieuw** — 18 tests (14 unit + 4 echte subprocess-smoke) |
| `tools/test_unified_app_experience_01.py` | mock `_wb_host_alive`→`_wb_host_decision` (contract-update) |

 Crafted blobs: `apps/whiteboard.py`, `apps/whiteboard_window.py`,
`tools/test_unified_app_experience_01.py` bevatten extensieve foreign
WIP (GeoGebra-proxy, geometry-push, doc/WIP-tests) — alleen de
owner-token-hunks zijn gestaged; foreign WIP blijft onaangeroerd
in de working tree. `tools/test_4d5_origin_dedup.py` is untracked
gemengde WIP (whiteboard-origin + chat-tests) — mijn contract-
updates blijven onaangeroerd als WIP in de working tree; de committed
coverage zit in `test_wb_owner_token.py`.

## 4. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_wb_owner_token.py` | **18/18 PASS** — alle 10 gevraagde gevallen + cleanup-idempotentie + kill-verificatie |
| `RealHostTokenSmoke` (echte subprocess) | PASS: `/__wb_info` velden correct, **cross-profile → foreign**, same-profile+live-owner → **reuse**, `parent_create_time` matcht echt proces, graceful shutdown rc=0 |
| `tools/wb_host_smoke.py` (echte host) | PASS (spawn, endpoints, shutdown, geen wees) |
| `pytest test_4d5_origin_dedup + test_math_whiteboard_roundtrip` | **61 passed** (incl. nieuwe foreign-profile test) |
| `test_unified_app_experience_01` | 29 PASS |
| `test_lesson_whiteboard_g474` | 19 PASS |
| `test_wb_storage_persistence` | 6 PASS |

**Case-dekking (brief §5):**
1. correct token+profiel → reuse ✔ (unit + real)
2. ander profiel → reuse geweigerd ✔ (unit + **real cross-profile**)
3. verkeerde PID → denied ✔
4. verkeerde create_time → denied ✔
5. legacy zonder token → graceful+respawn ✔
6. dode eigenaar → targeted cleanup ✔
7. levende eigenaar → behouden ✔
8. PID-reuse (parent ct mismatch) → niet geaccepteerd ✔
9. concurrent launches → geen dubbele host ✔ (`_proc`/`_port` guard + `_lock`)
10. cleanup herhaald → idempotent ✔

## 5. Cross-profile bewijs

Echte subprocess-test: host gespawned met `MARWANAOS_DATA_DIR=A`;
client decision met env `B` → `foreign` (hash mismatch, host
ongeraircpteerd); env terug naar `A` → `reuse`. Geen enkele
 kill/reuse over profielen.

## 6. Logging & diagnostiek

`_warn`-meldingen voor: legacy-host, foreign-profiel, self-verificatie-
falen, dode eigenaar, cleanup-start/eind, mislukte cleanup. Geen
volledige paden, geen tokens, geen sensitive data in logs
(data_dir_hash is afgekapt tot 16 hex chars).

## 7. Behouden WIP & scope

- WP-REL-02 parent-watchdog (`MARWANA_PARENT_PID`) onaangeroerd —
  `MARWANA_PARENT_CT` is een *aanvulling*, geen vervanging.
- Kill-on-close Job Object (`proc_guard`) onaangeroerd — blijft de
  crash-laag; owner-token is de *identiteits*-laag.
- Alle foreign WIP (GeoGebra-proxy-endpoints, geometry-push,
  work_rect-env, deliver_lesson/open_shared/open_whiteboard
  hunks, AppLoaderStatusTests) onaangeroerd in working tree.
- `_wb_host_alive` blijft bestaan als legacy-probe in
  `_wb_host_assess`.

## 8. Resterende beperkingen

1. **Legacy-host met negeerde shutdown**: `graceful`-cleanup kan
   falen → `_ensure_host` returnt `None` → browser-fallback. De
   squatter blijft op 47832 (bewust: geen unverifieerbare kill).
   Mitigatie: volgende launch identical pad; host stopt vanzelf bij
   parent-death (watchdog) of OS-reboot.
2. **`parent_create_time` optioneel**: hosts spawned zonder
   `MARWANA_PARENT_CT` (oudere dawn, manueel `python -m`) verifiëren
   owner alleen via pid_exists — PID-reuse van de *eigenaar* is dan
   een rest-risico (klein (shell is single-instance).
3. **`data_dir_hash` collision-sterkte**: 16 hex chars — voldoende
   tegen accidentieele cross-talk, niet tegen malice (niet het
   dreigingsmodel).
4. **Cleanup under `_lock`**: worst-case ~8s (4s graceful + 4s
   kill-verify) zonder UI-pump — alleen bij stale/legacy, eenmalig
   per addi-leven. `_spawn_busy` dekt alleen het spawn-stuk;
   acceptabel, maar-genoteerd.
5. **Shim-laag**: `.venv/python.exe` spawnt een child — `info["pid"]`
   is het echte server-proces (juist voor kill); `proc.pid` is de
   shim. Tests verifiëren daarom pid-leven+create_time i.p.v.
   pid-gelijkheid.

## 9. Conclusie

Owner-token + targeted cleanup is geïmplementeerd, getest (18/18
incl. echte cross-profile smoke) en backward-compatible (legacy →
graceful, geen breaking change). **GO.**

**Stop — WP-REL-04b niet gestart. Awaiting owner review.**
