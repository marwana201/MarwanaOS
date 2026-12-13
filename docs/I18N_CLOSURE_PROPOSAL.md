# WP-I18N-CLOSURE-01 — Recovery Proposal (draft, pending owner approval)

**Date:** 2026-12-13 · **Status:** proposal only — **no locale files
modified**. Companion to `docs/MASTER_COMMIT_READINESS_AUDIT.md` §3.

Every value below is either **[RECOVERED]** (surviving source cited) or
**[DRAFT]** (authored from code context — needs owner/i18n-workstream
review before commit). Nothing here is committed yet.

## 1. Recovered values — ready to apply

### 1a. `connected.*` — Track-B dedup keys (12) — source: user-diff in
session history `history_6c79ad5650564f10.md` (EN block ~L293+, NL ~L349+)

| key | EN | NL |
|---|---|---|
| connected.chat_opened_with | Chat with {who} opened | Gesprek met {who} geopend |
| connected.colleagues_load_failed | Failed to load colleagues | Collega's laden mislukt |
| connected.logged_out | Logged out | Uitgelogd |
| connected.org_current | Current: {org} | Huidig: {org} |
| connected.org_invalid | Organization name is invalid | Organisatienaam is ongeldig |
| connected.org_required | Set your organization first (header) | Stel eerst je organisatie in (header) |
| connected.org_save_failed | Save failed: {exc} | Opslaan mislukt: {exc} |
| connected.org_set | Organization: {org} | Organisatie: {org} |
| connected.org_set_action | Set organization | Organisatie instellen |
| connected.org_title | Organization | Organisatie |
| connected.shared_doc_tag | shared document | gedeeld document |
| connected.start_failed | Failed to start | Starten mislukt |

### 1b. `marwanai.engine.*` — ANIMATION_01–05 keys — source: locale
grep outputs `history_5df7e47a2af643cf.md` (NL ~L1592+, EN ~L1614+)

| key | EN | NL |
|---|---|---|
| anim_build_failed | The animation could not be built ({err}). | De animatie kon niet worden opgebouwd ({err}). |
| anim_build_failed2 | The animation could not be built. Try a more concrete topic. | De animatie kon niet worden opgebouwd. Probeer een concreter onderwerp. |
| anim_cancelled | Animation proposal cancelled — nothing was opened or saved. | Animatievoorstel geannuleerd — er is niets geopend of opgeslagen. |
| anim_modify_hint | What exactly should I change? Examples: 'slow the animation down', 'change the squares' color', 'change side a to 6', 'let the squares appear one by one', or 'make it 20% bigger'. Say **yes** for Math Studio or **place in a new lesson** for the whiteboard. | Wat wil je precies aanpassen? Voorbeelden: 'vertraag de animatie', 'verander de kleur van de vierkanten', 'verander zijde a naar 6', 'laat de vierkanten één voor één verschijnen', of 'maak hem 20% groter'. Zeg **ja** voor Math Studio of **zet in een nieuwe les** voor het whiteboard. |
| anim_open_failed | Could not open Math Studio ({err}). The document is not lost — ask for it again. | Kon Math Studio niet openen ({err}). Het document is niet verloren — vraag het opnieuw aan. |
| anim_opened | Animation '{title}' opened in Math Studio. It is not saved yet — edit it and use Save if you want to keep it. | Animatie '{title}' geopend in Math Studio. Het is nog niet opgeslagen — pas het aan en gebruik Opslaan als je het wilt bewaren. |
| anim_opened_cant_cancel | The animation is already open in Math Studio; cancelling is no longer possible. Remove the document there if needed. | De animatie is al geopend in Math Studio; annuleren is niet meer mogelijk. Verwijder het document daar indien nodig. |
| anim_placing_busy | The animation lesson is already being placed on the whiteboard — please wait. | De animatie-les wordt al op het whiteboard geplaatst — even geduld. |
| anim_placing_cant_cancel | The animation lesson is still being placed on the whiteboard; cancelling is no longer possible. | De animatie-les wordt nog op het whiteboard geplaatst; annuleren is nu niet meer mogelijk. |
| anim_preview_expired | This animation preview has expired. Ask for the animation again for a fresh preview. | Deze animatiepreview is verlopen. Vraag de animatie opnieuw aan voor een verse preview. |
| anim_preview_failed | The preview could not be started ({err}). The proposal is kept — try again later or open the document in Math Studio. | De preview kon niet worden gestart ({err}). Het voorstel blijft bewaard — probeer het later opnieuw of open het document in Math Studio. |
| anim_preview_opened | Animation preview opened in your browser — it is not saved. Say **yes** to open the document in Math Studio. | Animatie-preview geopend in je browser — deze is niet opgeslagen. Zeg **ja** om het document in Math Studio te openen. |
| thinking_anim | Thinking about the animation… | *(NL not recovered — draft below)* |

### 1c. Misc recovered — sources: file-views `history_4c3ff…`,
`history_6801…`

| key | EN | NL |
|---|---|---|
| lesson_planner.conflict_body | This lesson changed elsewhere. Your text was kept — save again to store it as a new lesson. | Deze les is elders gewijzigd. Je tekst is bewaard — sla opnieuw op om hem als nieuwe les te bewaren. |
| notes.title | Notes | Notities |
| fm.title | File Manager | Bestandsbeheer |

### 1d. `launcher.*` EN values — source: file-view block
`history_4c3ff1af0d41465b.md` ~L2062–2087 (WP-U-2 session)

All 26 EN values recovered verbatim: action.{account,connected,
desktop,palette,settings}, favorites, group.{all,classroom,connected,
create,settings,system}, menu.{add_favorite,open,pin_taskbar,
remove_favorite,unpin_taskbar}, open_failed_{body,title}, recent,
results, time.{days_ago,hours_ago,just_now,minutes_ago,yesterday}.
(Full table in audit appendix / apply script.)

## 2. Draft values — authored, needs review

### 2a. `launcher.*` NL (26) — [DRAFT]

| key | NL draft |
|---|---|
| action.account | Account |
| action.connected | Connected |
| action.desktop | Bureaublad |
| action.palette | Palette |
| action.settings | Instellingen |
| favorites | Favorieten *(test-anchored)* |
| group.all | Alle |
| group.classroom | Klaslokaal |
| group.connected | Connected |
| group.create | Maken & Lesgeven *(test-anchored)* |
| group.settings | Instellingen |
| group.system | Systeem |
| menu.add_favorite | Aan favorieten toevoegen |
| menu.open | Openen |
| menu.pin_taskbar | Aan taakbalk vastmaken |
| menu.remove_favorite | Uit favorieten verwijderen |
| menu.unpin_taskbar | Van taakbalk losmaken |
| open_failed_body | De app kon niet worden gestart. |
| open_failed_title | {app} kon niet worden geopend |
| recent | Recent gebruikt |
| results | Zoekresultaten |
| time.days_ago | {n}d geleden |
| time.hours_ago | {n}u geleden |
| time.just_now | zojuist |
| time.minutes_ago | {n}m geleden |
| time.yesterday | gisteren |

### 2b. `settings.*` (26) — [DRAFT] (T() wrapper prefixes `settings.`)

| key | EN | NL |
|---|---|---|
| account_desc | Your MarwanaOS account and sign-in status. | Je MarwanaOS-account en inlogstatus. |
| account_open | Open account | Account openen |
| account_signed_in | Signed in as {name} | Ingelogd als {name} |
| account_signed_out | Not signed in | Niet ingelogd |
| account_title | Account | Account |
| connected_backend_state | Backend: {state} | Backend: {state} |
| connected_desc | Collaboration sign-in, presence and Connected services. | Samenwerking: inloggen, presence en Connected-diensten. |
| connected_open | Open Connected | Connected openen *(test-anchored NL)* |
| connected_presence | Presence | Presence |
| connected_presence_failed | Could not save the presence setting. | De presence-instelling kon niet worden opgeslagen. |
| connected_presence_saved | Presence setting saved. | Presence-instelling opgeslagen. |
| connected_show_presence | Show my presence to colleagues | Toon mijn presence aan collega's |
| connected_signed_in | Signed in | Ingelogd |
| connected_signed_out | Signed out | Uitgelogd |
| connected_signin_hint | Sign in to enable presence. | Log in om presence in te schakelen. |
| connected_title | Connected | Connected |
| general_desc | Language, regional and general preferences. | Taal, regionale en algemene voorkeuren. |
| general_title | General | Algemeen *(test-anchored)* |
| language_restart_notice | Language set to {language} — applies after restart. | Taal ingesteld op {language} — geldt na herstart. |
| nav_account | Account | Account |
| nav_connected | Connected | Connected |
| nav_general | General | Algemeen *(test-anchored)* |
| stat_favorites | Favorites | Favorieten |
| stat_last_backup | Last backup | Laatste back-up |
| stat_recent | Recent | Recent |
| stat_unread | Unread | Ongelezen |

### 2c. `focus_pane.*` (3) — [DRAFT] (a11y labels)

| key | EN | NL |
|---|---|---|
| close | Close pane | Paneel sluiten |
| open_pane | Open in pane | Openen in paneel |
| open_window | Open in window | Openen in venster |

### 2d. Remaining app keys — [DRAFT]

| key | EN | NL |
|---|---|---|
| notes.conflict_suffix | (conflict) | (conflict) |
| lesson_planner.write_failed | Could not save the lesson list. | De lessenlijst kon niet worden opgeslagen. |
| marwanai.engine.anim_edited ({note}) | Animation updated: {note} | Animatie bijgewerkt: {note} |
| marwanai.engine.anim_undo_empty | Nothing to undo — this animation has no earlier version. | Niets ongedaan te maken — deze animatie heeft geen eerdere versie. |
| marwanai.engine.anim_undone | Animation reverted to the previous version. | Animatie teruggezet naar de vorige versie. |
| marwanai.engine.thinking_anim (NL) | Thinking about the animation… | Ik bedenk de animatie… |
| calc.title | Calculator | Rekenmachine |
| cal.title | Calendar | Kalender |
| term.title | Terminal | Terminal |
| system_monitor.title | System Monitor | Systeemmonitor |
| system_monitor.live | Live | Live |
| system_monitor.processes | Processes | Processen |
| system_monitor.refresh | Refresh | Vernieuwen |
| task_manager.title | Task Manager | Takenbeheer |
| task_manager.processes | Processes | Processen |
| task_manager.refresh | Refresh | Vernieuwen |
| task_manager.unknown | Unknown | Onbekend |

## 3. Excluded — no locale keys needed

- `connected.doc_fallback` — **code typo**, fixed in
  `ui/connected_window.py:634` → `connected.document_fallback`
  (existing key, "Document"/"Document"). No new key required.
- `invitations.gate.body`, `share.tab.me` — e2e-script-only
  references (`tools/connected_e2e/run_s2.py`); product uses
  `auth.gate.body`/`chat.gate.body`/`ws.gate.body` and
  `share.tab.{links,people}`. Recommend fixing the script, not the
  catalog. *Owner decision.*
- Dynamic prefixes (`inv.*`, `taskbar.*`, `ws.role.*`, `settings.*`
  suffix families) — verified resolving; no action.
- Test fixtures (`no.such.key` etc.) — intentional.

## 4. Value-level fix required

`connected.no_conversations_yet` NL currently reads
"Geen gesprekken **yet** — start een nieuw gesprek om te beginnen."
→ fix to "Nog geen gesprekken — start een nieuw gesprek om te
beginnen." (EN value is correct.) Causes the last dedup-test failure.

## 5. Apply plan (after approval)

1. Insert ~95 keys into `locales/en.json` + `locales/nl.json`
   (alphabetical position per file convention).
2. Apply the `no_conversations_yet` NL value fix.
3. `python -m pytest test/test_unified_launcher.py
   test/test_settings_center.py test/test_lesson_planner_pane_foundation.py
   test/test_focus_pane_notes.py test/test_connected_ui_dedup.py -q`
   → expect 0 failures (currently 7).
4. Then proceed with commit groups C0→C4 per the audit.

**Stopped — awaiting owner approval of draft values + apply plan.**
