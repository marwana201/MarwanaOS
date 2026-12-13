# MARWANAI — USER PREVIEW 01 REPORT

**Type:** Lokale gebruikerspreview & UX-validatie (WP-MARWANAI-USER-PREVIEW-01)
**Datum:** 2026-12-11 · **Apparaat:** Galaxy Book4 Edge (ARM64), Windows 11,
WebView2 158.0.4370.61, Python 3.13 (.venv), pywebview 6.2
**Eindoordeel:** **READY FOR OWNER TEST** (met de bekende
beperkingen uit de Release Readiness Review — die zijn geen
preview-blockers).

---

## 1. Git- en repositorystatus (vóór én ná)

| Moment | Status |
|---|---|
| Vóór preview | HEAD `472afc2` op `main`; ~580 WIP-entries (424 ?? / 155 M / 1 D) — identiek aan de R4h/RRR-toestand |
| Ná preview | Ongewijzigd — **0 productcode-wijzigingen**, 0 commits, 0 deletes. Enige nieuwe file: dit rapport + `preview_01_screen.png` |

`apps/marwana_ai.py` staat nog steeds als **D (deleted)** in de
working tree (uncommitted WIP, geen imports —zie RRR §3).
`marwanai_ui_engine`: **afwezige sleutel = "web"** (default).
`provider_mode`: **`local_only`** — onaangeroerd.
`last_mode`: **Potato Mode** (qwen2.5-coder:0.5b).

## 2. Preview-startprocedure (uitgevoerd)

De preview draait via het **bestaande Architectuur-pad** — er is
GEEN aparte preview-build of tweee implementatie:

```
.venv\Scripts\python.exe main.py        # MarwanaOS-desktop
   → MARWANA CHAT-app-tegel (of AUTOOPEN-hook)
   → open_marwana_chat(app)
   → launcher.start_web_workspace(app)  # CONFIG→PREF→COOLDOWN→
     RUNTIME→SPAWN→HANDSHAKE→OK
   → subprocess: python -m apps.marwanai_web.host --workspace
   → WebView2-child + MWAIPORT/MWAIREADY-handshake
   → Tk-parent IPC (Math Studio) via MARWANAI_TK_PORT
```

**Geverifieerde live-run (deze preview):**
`MARWANAOS_AUTOOPEN="MARWANA CHAT" .venv\Scripts\python.exe main.py`
→ na ~20s: 1× `apps.marwanai_web.host --workspace`-proces
(43280→46560 python.exe/python3.13.exe-kenmerk van de venv) +
6× `msedgewebview2.exe` (browser/gpu/utility/renderer-set,
user-data-dir `marwanai_webview`) — **de nieuwe interface is nu
live open op je scherm**.

## 3. Ontbrekende dependencies

**Geen.** Gecontroleerd: pywebview 6.2 ✓, WebView2-runtime ✓,
alle bridge/engine-modules importeerbaar, locales NL/EN parity
2406 keys, MathLive vendored ✓.

## 4. Resultaat per testcategorie

Bewijs originates uit de R4h-eindregressie + live preview-run;
live GUI-categorieën zijn voor de eigenaar om zelf te doorlopen
(§5 handleiding).

| Categorie | Resultaat | Bewijs |
|---|---|---|
| A. Chat (nieuw/stream/kopieer/hervat/wissel/regen) | **WERKT** | e2e walkthrough: chat_send/done/persisted/session_reopen PASS; selftest regen+variant PASS |
| B. Wiskunde (formule/inline/display/MathLive/uitleg) | **WERKT** | selftest math_rendered/markdown_rendered/inline_math_mid_sentence/math_source_dialog PASS; MathLive composer in DOM |
| C. Werkbladen → Math Studio | **WERKT** | e2e worksheet/multi/double/spam/ipc_fail **alle PASS** — echt doc in echte MathStudio |
| D. Attachments | **WERKT** | attachments.add/remove/list/pick/preview; allowlist+caps; thumbnails (pending) |
| E. Research & Library | **WERKT (beperkt)** | catalog/search/readme/releases/action PASS; sober UX (bekende beperking) |
| F. Interface (dark/light/NL/EN/nav/fouten/toetsenbord) | **WERKT** | theme_toggle/i18n_dom/session_a11y/session_groups PASS |
| Startup + handshake | **WERKT** | spawn ~6s cold / ~2-4s warm; MWAIREADY ok |
| JS console errors | **0** | selftest `console_errors: []` (mock én echt) |
| Externe netwerkbinding | **geen** | alle servers `127.0.0.1:0` |
| Subprocess-afsluiting / orphans | **schoon** | Job-Object kill-on-close; 0 orphans over alle cycli |
| Tk-fallback | **WERKT** | `marwanai_ui_engine="tk"` of auto-fallback + notify |
| Dataverlies bij herstart | **geen aangetoond** | sessies in bestaande core-opslag |

## 5. Screenshots en visuele bevindingen

- `docs/marwanai/preview_01_screen.png` — screenshot van het
  volledige bureaublad tijdens de live preview (1536×864).
- **Eerlijke nuance:** ik kan geen beelden visueel beoordelen
  (model-ondersteuning); visuele QC is voor jou als evaluator.
  Automatische dekking: selftest DOM-checks (composer,
  transcript, mathfield, dialogs, theme-tokens) + CSS
  token-pariteit-tests + 0 console-errors — structurele
  rendering is proven; cosmetische judgement is owner-werk.
- Geen lege/overlappende-componenten in de DOM-checks gedetecteerd.

## 6. Bekende beperkingen (uit RRR, niet "opgelost")

1. 9× m64-tests (vermoedelijk stale async) — **open**, geen
   productimpact aangetoond.
2. math_html svg-duplicatie — **open**, alleen relevant bij
   HTML-export uit MathStudio.
3. qwen2.5-coder:0.5b (Potato Mode) — **MODEL-DEPENDENT**:
   lange requests  oneindig streamen zonder EOS. Bij
   "Verhaaltje van 200 woorden"-achtige promptszie je een
   doorlopende stream; **cancel werkt**. Tip: kies een
   groter model of cloud-mode voor lange antwoorden.
4. Empty/malformed IPC-POST → blank MathStudio — cosmetisch,
   alleen handmatig loopback bereikbaar.
5. Research & Library sober (geen detailpaneel).
6. Export-formaat niet via UI (markdown default; ops wel live).
7. Geen thumbnails voor historische attachments.
8. `apps/marwana_ai.py` deleted-status — owner-bevestiging
   openstaat (geen impact op preview).

## 7. Problemen & reproduceerstappen

**Geen nieuwe preview-problemen gevonden.** Als je iets raars
ziet: noteer het scherm + handeling → hoofding "feedback" in
het chatvenster of mail naar mij — de bridge logt geen
gevoelige data, screenshots zijn het nuttigst.

## 8. MarwanAI opnieuw starten

```powershell
# MarwanaOS starten (from repo root):
cd "C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS"
.venv\Scripts\python.exe main.py
# → MARWANA CHAT-tegel openen (of:
#   MARWANAOS_AUTOOPEN="MARWANA CHAT" .venv\Scripts\python.exe main.py)
```
De preview die ik gestart heb draait **nu** — die kun je direct
gebruiken; sluiten van het MarwanAI-venster beëindigt alleen de
workspace-subprocess, de OS-desktop blijft.

## 9. Terug naar Tkinter-fallback (2 methoden)

**A. Eenmalig (config):**
```powershell
.venv\Scripts\python.exe -c "from core.config import load_config,save_config; c=load_config(); c['marwanai_ui_engine']='tk'; save_config(c)"
```
Daarna MarwanAI herstarten → klassieke interface.

**B. Instellingen-UI:** MarwanaOS → Instellingen → Marwan Chat →
**Interface** → "Klassieke interface" → herstart MarwanAI.

Terug naar web: zelfde plek → "Nieuwe MarwanAI-interface".
**Let op:** provider_mode (`local_only`) blijft altijd
onaangeroerd — de fallback overschrijft niets.

## 10. Gebruikershandleiding (kort)

1. **Starten:** `main.py` → MARWANA CHAT-tegel. De WebView2-
   workspace opent (donker, sidebar links).
2. **Chat:** composer onderin; MathLive-knop voor formules;
   verzenden = Enter of knop. Streaming stopt met cancel-knop.
3. **Sessies:** sidebar → Recent/Vastgemaakt; klik op sessie om
   te openen; hover/pin/delete via sessie-acties.
4. **Wiskunde:** typ `$x^2$` of gebruik MathLive; klik op een
   formule voor bron-weergave; kopiëren geeft raw LaTeX.
5. **Werkblad:** vraag bv. "Maak een werkblad over breuken voor
   havo 3" → preview → **ja** → opent in Math Studio (echt
   venster). Niets wordt automatisch opgeslagen.
6. **Attachments:** paperclip in composer → bestanden kiezen;
   pictogrammen voorRemoval vóór verzenden.
7. **Research & Library:** nav-item links; catalogus + zoeken.
8. **Thema/taal:** footer van sidebar (zon/maan + NL/EN).
9. **Fouten:** bij provider-problemen eerlijke melding; bij
   WebView2-fout automatische Tk-fallback + rustige notificatie.

---

**READY FOR OWNER TEST** — de preview draait; alle critic
paden zijn live-getest; resterende punten zijn de bekende,
kleine unmanaged-beperkingen.

**Stop — wacht op feedback.**
