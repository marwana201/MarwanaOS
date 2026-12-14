# MarwanaOS Share — Geïsoleerde releaseplanning (WP-SHARE-05)

Doel: Share wijzigt uitsluitend wat nodig is; bestaande WIP blijft
ongemoeid. Drie componenten, drie verschillende isolatie-afwegingen.

## Component 1 — Website (`marwanaos-website`) — ZUIVER

Working tree bevat **alleen** `functions/` als untracked share-work;
de i18n-WIP is inmiddels gecommit (`ae7f298` WP-WEB-13).

Release-inhoud (volledig):
- `functions/les/[token].js`
- `functions/les-app/[[path]].js`
- `functions/les-api/[[path]].js`

Afhankelijkheden: `SHARE_BACKEND_URL` + `SHARE_PROXY_KEY` (Pages env,
Production én Preview). Geen code-afhankelijkheden van andere WIP.

## Component 2 — Backend (`backend/`) — Bijna zuiver

**Share-only modified:** `api/deps.py`, `api/v1/share.py`,
`app/config.py`, `models/share.py`, `schemas/share.py`,
`services/share_service.py`, `tests/test_share.py`,
`tests/test_migrations.py` (head-agnostisch).

**Share-only untracked:** `app/static/shareapp/` (hele viewer-tree),
`migrations/versions/0010_publish_mode.py`.

**Gemengd:** `app/main.py` — 2 hunks: (a) DB-unavailable-handler
(andere WIP, getest via `test_db_unavailable.py`), (b) shareapp-mount
+ `/s//les/`-redirects (vereist voor share).

Opties:
- **A (aanbevolen):** neem `app/main.py` heel mee plus de bijbehorende
  geteste resiliëntie-bestanden (`app/db.py`, `tests/test_db_unavailable.py`).
  De handler is additief en de volledige backend-suite (404 tests) is
  groen mét deze bestanden. Scheelt risicovolle hunk-chirurgie.
- **B:** hunk-split van `main.py` —-technisch clean (2 independente
  hunks) maar vereist handmatige cherry-pick per hunk; alleen als de
  resiliëntie-WIP nog niet released mag worden.

**Uitsluiten (andere WIP, niet door share nodig):**
`app/static/{i18n.js,invite.html,login.html,workspaces.html}`,
`scripts/infra_status.py`, `tests/test_e2e_workflows.py`,
`static/share.html` (i18n-wijziging; legacy-viewer wordt niet gebruikt),
`*.log`, `*.db-shm/-wal` (runtime-artifacts — nooit committen).

Share heeft **geen** dependency op `db.py`/i18n-static.

## Component 3 — Desktop (whiteboard) — i18n-blocker OPGELOST (WP-SHARE-06)

`shareui.js` hing af van `src/i18n.js` (algemene whiteboard-i18n-WIP).
WP-SHARE-06 introduceerde `src/share/i18n.js`: eigen NL/EN-catalogi
(46 share-keys + `whiteboard.main.close`), taaldetectie via
`window.__MARWANA_LANG__`/`navigator.language`, NL-fallback, en
compatibiliteit met de host-`window.t`-injectie (die wint als hij het
key kent). `shareui.js` importeert sindsdien `./i18n.js` — de
general i18n-runtime is **niet meer vereist** voor Share.

/share-only en clean:
- `src/share/canonical.js`, `src/share/shareui.js`,
  `src/share/i18n.js` (nieuw, WP-SHARE-06)
- `src/persistence.js` (saveListeners — 2 hunks, share-only)
- `test/share-canonical.{html,js}`, `test/share-i18n.{html,js}` (nieuw)
- `apps/whiteboard_window.py` share-hunks (@@145 dispatch, @@636 route)
- `apps/whiteboard.py` share-hunk (@@654 route)
- `core/connected/{client.py,share.py}`, `MarwanaOS-Whiteboard.spec`

**Gemengd (share + andere WIP in één bestand) — resteert voor de
release-chirurgie (git-hunk selectief):**
- `src/main.js` — share is ~6 van 31 hunks (import ShareUI, twee
  doc-menu-items, ShareUI-instantie + saveListeners-hook,
  `window.__shareUI`). Let op: de menu-items gebruiken `t()` uit de
  algemene i18n — bij chirurgische overname naar HEAD moet dat óók via
  `share/i18n.js` (`t` is daar unobfuscatedAvailable) of literals.
- `app/styles.css` — share-regels (~35) + presenter/blank/menu-sub WIP.
- `apps/whiteboard_window.py` — ook `__wb_open_url` (mathda) en
  maximize-wijziging; `apps/whiteboard.py` — ook i18n-injectie.
- `locales/{nl,en}.json` — ~46 share-keys tussen duizenden andere keys.
  **Let op:** de share-UI gebruikt deze niet meer (eigen catalogus) —
  de share-keys in locales zijn voor de host-`window.t`-injectie
  nice-to-have, niet vereist.

**Scenario's (bijgewerkt na WP-SHARE-06):**

- **A — Desktop later:** backend+website releasen; desktop-share
  shipt samen met de i18n-WIP. Share zelf heeft i18n-WIP niet meer
  nodig, maar `main.js`/`styles.css` zijn nog steeds gemengd.
- **B — Gezamenlijke desktop-release:** shipt presenter-mode e.d. mee.
- **C — Chirurgie (nu smaller):** HEAD + share-only bestanden +
  share-hunks uit `main.js`/`styles.css`/`whiteboard_window.py`/
  `whiteboard.py`. `share/i18n.js` dekt alle share-teksten (NL/EN);
  menu-labels in de over te nemen hunks overschakelen naar
  `share/i18n.js` of literals. De host-`window.t`-injectie blijft
  optioneel compatibel. Resterend risico: menu-context op HEAD
  (submenu-helper) — alle whiteboard-suites moeten op de gesplitste
  tree opnieuw draaien.

## Releasevolgorde (aanbevolen)

1. **Backend** (Render): code + `alembic upgrade head` + env-vars.
   Onafhankelijk van alles.
2. **Website** (Pages): `functions/` + env-vars → `/les/<token>` live.
   Backend is dan al autoriteit; feature is end-to-end bruikbaar
   zodra desktop/owner publiceert.
3. **Desktop-exe**: wacht op beslissing A/B/C hierboven; spec is
   klaar, build is geverifieerd (`dist/MarwanaOS-Whiteboard/`).

## Technische blockers

- Geen voor backend/website.
- Desktop: i18n-afhankelijkheid opgelost (WP-SHARE-06). Scenario C is
  **uitgevoerd** in WP-SHARE-07 — de RC staat in
  `%TEMP%\marwanaos-share-rc` (+ website-RC `%TEMP%\marwanaos-website-rc`),
  volledig gedocumenteerd in `DESKTOP_RELEASE_CANDIDATE.md`.
  Build, tests en exe-smoke zijn groen; resterend is alleen de
  owner-release (geen commit/tag zonder expliciete toestemming).
