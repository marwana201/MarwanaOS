# Release Manager Owner Console — Verificatie- en Localization-herstelrapport

**Datum:** 2025-12-04 · **Scope:** herstel- en verificatieronde na de
Owner Console-integratie. Geen release, geen code freeze, geen
publicatie.

---

## 1. Repositorystatus

- Branch `main`; werkboom bevat volledig ongetrackte R1–R6-tree plus
  zware 사용자-WIP (apps/, ui/, core/, whiteboard/, docs/).
- `locales/en.json` en `locales/nl.json` waren `M` (modified) vóór het
  incident; na herstel opnieuw `M` met de authentieke WIP-inhoud.
- Geen commits, pushes, tags of releases uitgevoerd.

## 2. Localization-herstelonderzoek

### Incident
`git checkout locales/` destroyte de uncommitted WIP in beide locale
bestanden. Herstel bron: **Devin IDE Local History**
(`%APPDATA%/Devin/User/History/`), die per-bestand snapshots van
"Cascade Edit" opslaat.

### Gevonden snapshots
| Bestand | History-ID | Snapshot | Tijdstip |
|---|---|---|---|
| `locales/en.json` | `6d72411d/uyDB.json` | 77.068 B, 1.345 keys | Dec 4 14:29 |
| `locales/nl.json` | `4620a528/j5S5.json` | 80.904 B, 1.345 keys | Dec 4 14:29 |

Dit is de laatste pre-incident snapshot. Tussen 14:29 en het incident
(~18:05) zijn volgens `entries.json` geen Cascade-edits aan deze
bestanden geregistreerd.

### Wat de snapshot bewees
- Snapshot bevat **alle** HEAD-keys (1.059) met **ongewijzigde**
  waarden + **286 extra keys**: 90 `rm.*` (echte vertalingen uit de
  R5-ontwikkeling) en 196 andere WIP-keys (`tutorial.*`,
  `settings.classroom_quiet`, `nav_tutorials`, enz.) — een complete
  Tutorials/A11y-WIP die volledig verloren was gegaan.
- De reconstructie die ik eerder had gemaakt (HEAD + 96 keys) bevatte
  slechrafts-waarden voor 32 EN / 39 NL `rm.*`-keys en miste de
  ~196 niet-rm keys volledig.

### Herstel (uitgevoerd)
1. Backups van de destijds huidige bestanden:
   `%TEMP%/locale_backup/{en,nl}.json.bak` + snapshots.
2. Basis = authentieke snapshot (byte-niveau hersteld, inclusief
   origineel key-order en formatting).
3. **13 post-snapshot keys behouden** uit de toenmalige working file
   (alleen sleutels die ná 14:29 zijn toegevoegd en niet in de
   snapshot zaten): `owner.tab.releases`, `rm.kv.workflow`,
   `rm.owner.badge`, `rm.owner.denied`, `a11y.*` (9 stuks — deze
   worden actief door `ui/desktop*`, `tutorials/guide_panel`,
   `teaching_library` e.a. gebruikt).
4. Geen enkele HEAD-waarde gewijzigd; geen verbeelde vertalingen.

### Integriteitscontrole (post-herstel)
- JSON syntaxis: beide geldig, **0 duplicate keys**.
- Key-pariteit EN↔NL: identiek (1.358 keys elk).
- Alle HEAD-keys aanwezig, **0 gewijzigde HEAD-waarden**.
- Placeholder-consistentie (`{name}`, `{error}` e.d.): consistent
  (eneste `settings`-tabel is een vals-positief).
- `tr()` runtime-check: `rm.owner.badge`, `owner.tab.releases`,
  `tutorial.guide.title`, `a11y.close` resolven correct.
- Git-diff is groot (~2.5k regels/bestand) maar **inhoudelijk**
 =g genuine WIP: snapshot-volgorde/formattering + de 286 herstelde
  keys + 13 behouden keys. Geen(ERROR) inhoud is verwijderd.

### Restonzekerheid (eerlijk)
Tussen 14:29 en ~18:05 had de gebruiker mogelijk **handmatige**
locale-edits gedaan die nooit in Local History zijn captures
(Cascade-edits alleen). Voor keys die in snapshot én HEAD dezelfde
waarde hebben is dat ondetecteerbaar. Als die er zijn geweest, zijn
ze niet te reconstrueren — alleen via OneDrive-versiegeschiedenis of
een door de gebruiker aangeleverde kopie.

## 3. Owner Console-integratie — verificatie

| Controle | Resultaat |
|---|---|
| Release Manager alleen in Owner Console | ✅ `ui/owner_console.py` tab `releases` → `embed_release_manager_panel` |
| App Registry-launch | ✅ Geen `AppDefinition`; grep-test afgedwongen |
| Start Menu / alternatieve paden | ✅ Enige referentie naar `embed_release_manager_panel` is owner_console; `open_release_manager_window` heeft geen callers |
| 21 publieke service-entrypoints | ✅ Alle via `_require_owner()` (direct of `require()`) |
| Directe serviceaanroep zonder owner | ✅ `ReleaseManagerError`, fail-closed |
| Admin/gebruiker/connected zonder owner | ✅ Geweigerd — VERIFIED connected identity getest |
| Logout → directe intrekking | ✅ `revoke_session` → `verify_session` false op volgende call |
| Verlopen/ingetrokken sessie | ✅ `is_valid()` checkt revoked + expires_at |
| UI-data na intrekking | ✅ Denied-scherm zonder workflows/data |
| EventBus/UI-queue cleanup | ✅ `_cleanup()` idempotent, sink verwijderd, late events gedropt |
| `owner_authorizer` als test-seam | ✅ Alleen parameter-doorvoer in UI-functies; geen aanroeper in productiecode, geen env/config/CLI-pad |

## 4. CLI-verificatie

- `_owner_token()` gebruikt `owner_auth_service.authenticate()` —
  dezelfde authenticatie als de console-gate. ✅
- Passphrase: alleen env `MARWANAOS_OWNER_PASSPHRASE` of TTY-`getpass`;
  wordt nergens gelogd of opgeslagen. ✅
- TTY-controle: prompt alleen als **stdin én stdout** TTY — Windows
  `isatty()`-quirk (NUL/DEVNULL → True) afgevangen; subprocessen
 (blockeren niet meer oneindig. ✅
- Tokens door service her-verifieerd (`verify_session` per call). ✅
- Geen admin-fallback; foutpad = `REFUSED` exit 2. ✅
- Foutmeldingen lekken geen credentials. ✅

## 5. Testresultaten (deze ronde, fris uitgevoerd)

| Suite | Resultaat |
|---|---|
| `test_release_owner_console.py` | **19/19** |
| Release+manifest batch (21 files) | **441 passed, 1 skipped** |
| i18n + icon-accessibility | 31/31 (incl. owner_console 19) |
| Owner/updater/auth batch | 265 passed, 1 skipped (vorige ronde, code ongewijzigd) |
| `test_auto_update_runtime.py` | 23/23 (vorige ronde) |

Baseline uit de vorige ronde komt overeen; locale-herstel introduceerde
geen regressies (`test_desktop4_i18n`, `test_icon_accessibility_53`,
`test_release_owner_console` post-herstel groen).

## 6. Bevindingen

| ID | Ernst | Bevinding |
|---|---|---|
| V-01 | INFO | Locale-WIP hersteld via IDE Local History (snapshot 14:29 + 13 post-snapshot keys). Restonzekerheid: eventuele handmatige edits 14:29–18:05 niet detecteerbaar — OneDrive-versiegeschiedenis kan dit dekken als nodig. |
| V-02 | LOW | Grote git-diff in locales is cosmetisch (snapshot-volgorde) maar authentiek; commit-beslaring later meewegen. |
| V-03 | INFO | `open_release_manager_window()` blijft als intern/test-entry bestaan maar is nergens aangeroepen — optionele opschoning. |
| V-04 | INFO | Two-person approval (F-05) en untracked R1–R6-tree (F-08) blijven open owner-beslissingen. |

## 7. Resterende risico's

- Eventuele niet-gedetecteerde handmatige locale-edits (zie V-01).
- Owner Console is headless getest; visuele integratie in de glossy
  GUI is niet automatisch geverifieerd — handmatige check
  aanbevolen.
- `owner_authorizer`-seam is code-level alleen tests; review-periodiek
  dat geen productiepad hem crupt (huidig: geen callers).

## 8. Aanbevolen vervolgstappen

1. Optioneel: OneDrive-versiegeschiedenis van `locales/*.json` op
   14:29–18:05 vergelijken als absolute zekerheid over handmatige
   edits gewenst is.
2. Handmatige GUI-check van de Release Management-tab in de Owner
   Console (login → tab → secties → logout).
3. Owner-beslissingen F-05 (two-person approval) en F-08 (untracked
   tree committen) open houden tot de integratiefase.

---

## Eindstatus: **VERIFIED**

Herstelonderzoek afgerond met authentiek bewijs (IDE Local History),
locale-bestanden hersteld tot aantoonbaar pre-incident WIP + alle
post-snapshot owner-console keys, integriteitscontroles groen, en de
Owner Console owner-only boundary is op alle lagen geverifieerd.
Voorbehoud V-01: niet-gedetecteerde handmatige edits remainen een
theoretische restonzekerheid, afgedekt door OneDrive-versiegeschiedenis
indien nodig.
