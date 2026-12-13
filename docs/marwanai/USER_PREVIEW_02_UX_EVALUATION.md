# MARWANAI — USER PREVIEW 02: UX EVALUATION

**Type:** Objectieve evaluatie o.b.v. de gestarte preview
(WP-MARWANAI-USER-PREVIEW-02)
**Datum:** 2026-12-11
**Belangrijke eerlijke vaststelling:** er is **nog geen expliciete
owner-feedback** beschikbaar — de preview is gesloten en de
sessie-opslag toont geen nieuwe berichten sessies na de
testruns. Deze evaluatie is daarom **objectief** (code-,
selftest- en DOM-bewijs), geen persoonlijke-belevingsreview.
Geen Feedback is verzonnen; geen voorkeuren ingevuld.

---

## 1. Samenvatting huidige toestand

| Aspect | Bevinding |
|---|---|
| Preview-proces | **Gesloten** — 0 python-processen, 0 `apps.marwanai_web.host`, geen stray `r4g_mathstudio_e2e` (de in een ander WP genoemde PIDs 27784/43248 draaien niet meer). WebView2-restprocessen horen bij andere apps. |
| Git-status | 583 entries (was 580; +3 = RRR-rapport, USER_PREVIEW_01-rapport, screenshot) — consistent, geen unexpected changes. |
| Configuratie | Intact: `marwanai_ui_engine` afwezig (=web), `provider_mode=local_only`, `last_mode=Potato Mode`. |
| Gebruikersdata | `chat_sessions.json` 38 sessies; 신규 berichten-sessies newest = 14:08 (testartifacten van e2e/selftests). **Geen bewijs dat de eigenaar na de preview-start (~16:19) daadwerkelijk heeft getypt** — sessies werden na 15:32 niet meer geschreven. |
| Preview-artifacts | `docs/marwanai/USER_PREVIEW_01_REPORT.md`, `preview_01_screen.png` — aanwezig. |

**Conclusie:** de preview was correct gestart en draait niet meer;
er is geen tussenkomst-signaal (crash, orphan, config-drift)
waargenomen. De below is de objectieve laag.

---

## 2. Objectieve UX-bevindingen

Bewijsbronnen: selftest- DOM-checks (mock én echt), bridge-events,
workspace.js/css-inspectie, e2e-runs. Geensubjectieve oordelen.

### Bewezen werkend (objectief)

- Lege-staat-afhandeling: `mw-empty`-componenten met
  `empty_title`/`empty_sub`-i18n-keys (nieuwe + lege sessies,
  bibliotheek).
- aria-attributen aanwezig: `aria-label` op iconknoppen,
  `aria-current` op nav, `aria-pressed` op seg-controls,
  `role=button`+Enter/Space op sessierijen.
- Composer: send disabled tijdens streaming (`state.sending`),
  typen blijft toegestaan; cancel-knop apart.
- Variant-navigatie met prev/next disabled-state.
- Themaconsistentie: token-gebaseerde dark/light, `data-theme`-
  wissel zonder herstart, `prefers`-fallbacks in CSS.
- Sessie-acties (pin/delete/menu) via hover-acties + keyboard.

### Objectieve UX-verbeterkansen (klein, afgebakend)

| # | Bevinding | Categorie | Ernst |
|---|---|---|---|
| U1 | **Geen "model termineert niet"-indicator**: bij non-terminating lokale modellen (0.5b) ziet de gebruiker een eindeloze stream zonder Erklärung; cancel is de enige uitweg. Een subtiele statusregel ("nog bezig…") bestaat al via stream.status — maar geen "taking long"-hint. | UX-verbetering | Laag |
| U2 | **Export-formaat niet via UI**: `session.export` ondersteunt markdown/json/html maar de UI biedt alleen default. | UX-verbetering | Laag |
| U3 | **Geen thumbnails historische attachments**: alleen pending-koppen hebben previews; oude berichten tonen naam-chips. | UX-verbetering | Laag |
| U4 | **Research & Library sober**: catalogus+zoeken werken, maar geen detailpaneel/leesmijweergave-verbetering; `lab.search`-hits overschrijven catalogusweergave (documented). | UX-verbetering | Laag |
| U5 | **Sessiewissel tijdens stream**: transcript toont de in-flight exchange pas na `stream.done` (R4c-documented; data is correct, alleen timing). | UX-verbetering | Laag |
| U6 | **MathStudio-empty-open** bij malformed IPC (blank "Nieuw werkblad"). | Technisch (kosmetisch) | Laag |

### Geen nieuwe proven defecten gevonden

Deze review vond **geen** reproduceerbare productfout in de
web-laag. De `math_html`-svg-duplicatie zit in MathStudio-export
(buiten web-UI); de 9× m64 zijn testinfrastructuur.

---

## 3. Reproduceerbare technische problemen

**Geen** in deze preview-evaluatie. De eenmailige runtime-
bevindingen uit eerdere fases (allemaal gedocumenteerd):

- `qwen2.5-coder:0.5b` EOS-timeout (MODEL-DEPENDENT).
- Empty/malformed IPC → blank MathStudio (cosmetisch).
- 9× m64 stale-async tests + 1× math_html (Tk-side, unrelated).

---

## 4. Kleine verbeterkansen (optioneel, owner's keuze)

Alles "small, clearly scoped" — geen van deze is vereist voor
acceptatie:

1. **U1** — "taking long"-hint in composer/status bij
   streams >30s (1 CSS-class + timer in workspace.js).
2. **U2** — export-formaat-keuze in sessie-menu (ops al live).
3. **U3** — thumbnails voor historische image-attachments
   (preview-op bestaat al voor pending; transcript-pad extensão).
4. **U4** — Lab detailweergave / aparte zoekresultaten-filter.
5. **U5** — live-tail van in-flight exchange bij sessieterugkeer
   (UX-verfijning, geen datarisico).
6. **U6** — parent-side 400 bij `document=None`-POST (1-regel).

---

## 5. Owner-voorkeuren die nog bevestigd moeten worden

Alles watCosmetisch/subjectief is, is **owner-terrein** —
ik vul niets in:

- **Dichtheid:** sidebar 248px + transcriptbreedte — goed?
- **Accentgebruik:** blauw accent + hairlines — passen bij
  "stille academische werkkamer"?
- **Motion:** er is een motion-toggle in settings — default
  aan/uit?
- **Lege-staat-copy:** tone van `empty_title`/`empty_sub` NL/EN.
- **Sessie-acties:** hover-verbergend vs. altijd-zichtbaar.
- **R&L-positionering:** als eigen nav-item (huidig) of onder
  Instellingen?
- **MathLive vs. plat tekstvak:** hoe prominent de math-knop?
- **Provider-pill:** zichtbaarheid van "Potato Mode"-info in
  header — duidelijk genoeg dat je weet welke model draait?

Deze zijn **geen defecten**; het zijn ontwerpkeuzes die R3 al
genomen heeft en die alleen door jou als goedgekeurd worden.

---

## 6. Gevolgen voor releasegereedheid

**Onveranderd:** de vier oordelen uit de Release Readiness Review
blijven staan (MarwanAI GO WITH LIMITATIONS; OS-release
NOT ASSESSED). Deze preview voegt **geen nieuwe defecten** toe;
de objectieve UX-bevindingen zijn allemaal "klein" of
"owner-voorkeur". De preview bevestigt dat de interface in de
echte app-context start, opent en de verwachte DOM-structuur
heeft — dat was het doel.

**Nog steeds open (owner-besluiten,zie §8):** de 7 checklist-
punten uit de RRR + eventuele personalizado UX-wensen.

---

## 7. Aanbevolen kleine vervolgstappen

1. **Owner gebruikt de preview** (opnieuw starten — instructies
   in USER_PREVIEW_01 §8) en geeft expliciete feedback op de
   §5-voorkeuren + eventuele nieuwe observaties.
2. Eventueel U1 (taking-long-hint) als smallest-safe UX-fix —
   alleen op owner-goedkeuring.
3. math_html-duplicatie blijft een apart klein investigate-
   blot (optioneel).
4. Geen andere code-wijzigingen tot feedback.

---

## 8. Owner-besluiten die nodig zijn

| # | Besluit |
|---|---|
| B1 | De §5-voorkeuren (dichtheid/accent/motion/copy/etc.) — OK of aanpassen? |
| B2 | U1-U6 verbeterkansen — welke (indien) doorvoeren? |
| B3 | 10 Tk-regressies accepteren als pre-existing? |
| B4 | `apps/marwana_ai.py`-verwijdering bevestigen? |
| B5 | Handmatige UX-test  gewenscht? |
| B6 | Opname-besluit MarwanAI in 1.0.0? |

---

**Stop — wacht op ownerfeedback.** Geen UX-herontwerp, geen
nieuwe features, geen releasebesluit uitgevoerd.
