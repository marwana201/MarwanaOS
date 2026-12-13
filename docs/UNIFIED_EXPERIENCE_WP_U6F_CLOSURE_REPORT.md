# WP-U-6F — Unified Experience Documentation Closure

**Datum:** 2026-12-13 · **HEAD voor commit:** `594fc4c` · **Type:** docs-only afronding

---

## 1. Definitieve commitreeks (Unified Experience + dependency)

| Hash | Inhoud |
|---|---|
| `7cbe0e5` | G1 — WP-DS-01 design foundation + motion tokens (+ crafted config.py motion-blok) |
| `56c6e23` | G2 — WP-U-1a `activate_app`-contract + nav groups + registry V1 |
| `beb1a96` | G3 — WP-U-2 unified launcher & overview + registry V2 |
| `7f8a26e` | G4 — WP-U-5A/B Focus Pane-host + Notes-pilot + registry V3 |
| `2a78204` | G5 — WP-U-5D/E Lesson Planner pane |
| `ce33190` | G6 — WP-U-5G Teaching Library pane + `conflict_body`-localehunk |
| `a3f82a0` | G7 — WP-U-5I Math Toolbox pane |
| `962ffc4` | G8 — Connected UI-deduplicatie + i18n-reparatie |
| `0abb163` | G9 — UE-documentatie (WP-U-0 t/m U-6B rapporten + readiness + screenshots) |
| `7723833` | repair — `ui/dialogs.py` shared dialog contract |
| `c03103c` | WP-U-6B commit-rapport (eindverificatie) |
| `aff8f6e` | WP-U-3 Central Settings (crafted blob; Tutorials/MarwanAI/Classroom/F-01/clamp uitgesloten) |
| `64d9c91` | WP-I18N-FOUNDATION-01 — shared i18n-infrastructuur (afzonderlijke dependency) |
| `594fc4c` | i18n-test skip-besherming voor consumer-wiring fixtures van andere streams |

**15 commits** — alle lokale, geen push. Dependencies: DS-01→pane-apps; nav-contract→builders/routes; i18n-infra herstelde door U-6D geïntroduceerde `save_language`-ImportError en pre-existing `webview_i18n`-ImportError in `whiteboard_window.py`.

## 2. Afgeronde onderdelen

- **WP-U-0** architectuur (D1–D7) · **WP-DS-01** tokens/motion/notify · **WP-U-1a** generiek activatiecontract · **WP-U-2** launcher/overview · **WP-U-3** central settings (17 categorieën, `kind="page"` deep links) · **WP-U-4** classificatie · **WP-U-5A–I** Focus Pane + 4 apps (Notes, Lesson Planner, Teaching Library, Math Toolbox) + U-5H consolidatie-audit PASS · **Connected UI-dedup** · **WP-I18N-FOUNDATION-01** shared i18n-infra.

## 3. Opgeloste afhankelijkheden

- `apps/settings.py::save_language` → `normalize_language`/`reload_translations` (was ImportError op HEAD-stub).
- `apps/whiteboard_window.py` → `core.webview_i18n` (was ontbrekend in schone checkout).
- `test_i18n_foundation.py` 3 consumer-wiring-tests skippen netjes tot `marwana_chat_parts`/`share`-streams committen (automatische activatie).

## 4. Openstaande beperkingen

- 3 i18n-foundation-tests geskippt in schone checkout (fixtures = uncommitted WIP andere streams).
- `get_active_language` diagnostic-log refereert `core.config.config_file` (ontbreekt op HEAD; try/except dekt af).
- `apps/settings.py`-rest (+235/−11), `ui/desktop.py`-rest (21 hunks), `core/app_registry.py`-rest, `start_menu`/`command_palette` `_ttag`-resten — bewust uitgesloten, andere streams.
- Bekende flaky `test_connected_notif_sse` (timing; 13/13 in isolatie, geen regressie).
- i18n-catalogen: 2895 keys parity; 14 `whiteboard.geo.*`-keys = GeoGebra-WIP.

## 5. Uitgestelde onderdelen (buiten UE-scope, eigen WP's)

- **Classroom Timer** pane — vereist shared-state-hook ontwerp-WP.
- **Calendar** pane — deferred naar fase C.
- **Marwana Chat** — deferred (R4H, GO WITH LIMITATIONS).
- Overige streams: MarwanAI, GeoGebra, Tutorials, Release/Owner Console, Whiteboard-rest, Math Animations-residuals, backend-share, Display Guard, `main.py`-diffs.

## 6. Documentatiebestanden in deze commit

- `docs/UNIFIED_EXPERIENCE_WP_U6C_SETTINGS_AUDIT.md` (nieuw)
- `docs/UNIFIED_EXPERIENCE_WP_U6D_COMMIT_REPORT.md` (nieuw)
- `docs/UNIFIED_EXPERIENCE_WP_U6E_READINESS_AUDIT.md` (nieuw)
- `docs/I18N_FOUNDATION_01_REPORT.md` (nieuw — expliciet als bronrapport aangewezen in WP-U-6F)
- `docs/UNIFIED_EXPERIENCE_WP_U6F_CLOSURE_REPORT.md` (dit rapport)
- `docs/UNIFIED_EXPERIENCE_READINESS.md` (status-update: committed/closed)
- `docs/MASTER_ROADMAP_STATUS.md` (U-6-series samenvatting + gate #4 resolved)

**Niet meegenomen:** `docs/I18N_COMMIT_01_REPORT.md` (behoort bij de reeds gecommitte i18n-commits `a8112f2`/`6679d38` — i18n-stream-documentatie, niet in WP-U-6F-bronlijst), alle release/docs van andere streams.

## 7. Integriteit

- HEAD voor commit: `594fc4c` (ongewijzigd). Geen historische rapporten herschreven — updates zijn additive status-blokken.
- Geen code, tests of niet-UE-documentatie staged. Broad staging niet gebruikt.
- Alle parallelle WIP behouden (~683 statusregels; alleen docs toegevoegd).

**Eindstatus: COMPLETE** — mits de docs-commit_validation slaagt;limitations zijn de §4-punten, geen UE-blockers.
