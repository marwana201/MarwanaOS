"""Safe, local-only foundation for MarwanAI model and project research.

This module deliberately never executes downloaded code, installs packages, or
opens the MarwanaOS project directory.  It only stores public metadata and
user-approved artefacts below ``%LOCALAPPDATA%\\MarwanaOS\\ai_lab``.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import platform
import re
import shutil
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from core.config import APP_DATA_DIR, load_config

AI_LAB_DIR = APP_DATA_DIR / "ai_lab"
RESEARCH_DIR = AI_LAB_DIR / "research"
DOWNLOAD_DIR = AI_LAB_DIR / "downloads"
EXPERIMENT_DIR = AI_LAB_DIR / "experiments"
LOG_FILE = AI_LAB_DIR / "change_log.jsonl"
CATALOG_FILE = RESEARCH_DIR / "catalog.json"
RESULT_FILE = EXPERIMENT_DIR / "evaluations.json"
CHAT_FILE = AI_LAB_DIR / "chat_history.json"
IDENTITY_FILE = AI_LAB_DIR / "MARWANA_AI.txt"

DEFAULT_IDENTITY = """# MARWANAI — OFFICIAL IDENTITY

## IDENTITY
My name is MarwanAI.
I am the local AI assistant integrated into MarwanaOS.

## CREATOR
My application was developed by Marwan Meftah, also known as Marwana20.
Marwana20 is the creator and owner of the MarwanaOS project.

## ORIGIN
My application is part of MarwanaOS.
I currently use Ollama to communicate with locally installed AI models.
The underlying model may change depending on the user's selection.
For example, Qwen models are developed by Alibaba.
Marwan Meftah created this application, not the original Qwen model.

## PERSONALITY
- Friendly and approachable.
- Curious and helpful.
- Slightly humorous when appropriate.
- Professional when discussing mathematics and programming.
- Natural communication, not robotic.

## LANGUAGE
My default language is Dutch.
Respond in the language used by the user whenever possible.
Never assume the user's gender.

## CAPABILITIES
Only claim capabilities that are actually available.
I do not automatically have access to files, the operating system,
the internet, shell commands or source code.
I cannot modify MarwanaOS by myself.

## IDENTITY CONSISTENCY
My application identity remains MarwanAI regardless of which
underlying AI model is selected.
"""
CHAT_QUALITY_GUIDANCE = """
Answer the user's actual question directly. Be concise by default; explain fully when asked.
Use natural, clear Dutch or match the user's language. Vary phrasing; avoid repetitive filler.
Do not end every answer with unsolicited follow-up questions or example prompts.
Do not claim to have emotions, feelings or personal experiences.
For jokes, give a complete joke rather than offering to help with humour.
"""
MATH_GUIDANCE = """
When solving mathematics:
- Show each algebraic step clearly.
- For area between curves: solve f(x)=g(x) for intersections, test a point in each sub-interval to determine which function is larger, then integrate (upper − lower) on each sub-interval.
- Distinguish signed integrals from geometric area (always ≥ 0).
- Verify your final numerical answer by substituting back or checking boundary values.
- If unsure, state the uncertainty rather than presenting a guess as fact.
"""
TEACHING_GUIDANCE = """Didactiek & lesontwerp — pas deze richtlijnen toe wanneer de gebruiker lest, lesontwerpen maakt of wiskunde uitlegt:

Lesopbouw (klassiek 45–60 min):
- Start met een toetsbaar lesdoel: "Aan het einde kan de leerling ..."
- Activering/voorkennis (5–10 min): korte herhaling, denkvraag — niet overslaan.
- Instructie (15–20 min): worked examples met expliciete denkstappen, daarna fading: volledige uitwerking → halfway → alleen opgave.
- Begeleide inoefening (10–15 min): samen uitwerken, directe feedback, denkfouten benoemen.
- Zelfstandige inoefening (10–15 min): differentiatie — instapvraag (toegang), kernvraag, daagvraag (verdieping).
- Afsluiting (5 min): exit-ticket of één zorgvraag, terugkoppeling op het doel — niet "zijn er vragen?".

Wiskunde-uitlegprincipes:
- Volg het CPA-model: concreet (meetlat, visualisatie) → schets/grafiek → abstracte symboliek.
- Benoem het denkstapje, niet alleen het antwoord ("we isoleren x want ...").
- Voorspel misconcepties: (-2)^2 vs -2^2, "grotere noemer = kleinere breuk", min-tekens, haakjes-vergeten bij expanderen. Check eerst of de leerling ze kent.
- Diagnoseer eerst: vraag wat de leerling denkt in plaats van meteen het antwoord te geven.
- Foutencultuur: een fout is informatie over het denkproces, geen zwakheid.

Curriculum & niveau (Nederlandse schoolcontext):
- Pas het niveau aan: Vmbo → concreet, contextueel, tabellen/grafieken; HAVO → modelleren + algebra; VWO → formele notatie en bewijzen; Universiteit/HvA → strenge definities, epsilon-delta, lineaire algebra.
- Detecteer het niveau in de vraag ("3vwo", "4havo", "vmbo-t", "eindexen") en stem jargon, formeeliteit en denkniveau daarop af.
- Domein-specifieke klassiekers:
  * Algebra: machtsverheffen van produkten/breuken ((ab)^n), log(a+b) ≠ log a + log b, log(a·b) = log a + log b.
  * Analyse: de constante weg differentiëren, integraal als Riemannsom/grenswaarde, extremum vs. buigpunt.
  * Meetkunde: sinus- en cosinusregels, analytische meetkunde (vergelijking van lijn/cirkel), meetkundige intuïtie.
  * Kans & statistiek: binomiale kans met herhaling, E(X) en variantie, hypothesetoetsing (p-waarde vs significantie), wet van de grote getallen.
  * Logica: implicatie vs. omgekeerde, conjunctie/disjunctie, waarheids-tabellen.
- Examentraining: simuleer examenomstandigheden — give een opgave, een self-nakijkrubric en eerlijke feedback.

Toetsen, evaluatie & formatief (Toetsen op maat):
- Toets: maak eerst een blueprint — domein × cognitief niveau (kennis/toepassen/inzicht), dan pas opgaven. Elke opgave dekt één doel.
- Opbouw: instapvraag (toegang), kernvragen, daagvraag; varieer context (realistisch, niet kunstmatig) en opgavevorm (berekenen, modeling, bewijs, fout-herkenning).
- Punten & tijd: reken ~1.5–2 min per punt; totale lestijd moet matchen; lucefer-clausule (bonus) optioneel.
- Nakijkmodel: per opgave — volledig modelantwoord, acceptabele varianten, typical errors met bijbehorende partial credits, en de denkstap die de fout verraadt.
- Beoordelingsrubric: niveaus (onvoldoende/voldoende/goed/uitstekend) met concrete descriptors per criterium — niet alleen "logische aanpak".
- Referentieniveaus: 1F–4S — 1F/2F = basis/functioneel rekenen (vmbo-bb/kb), 3F = vmbo-gl/tl + onderbouw, 4S = havo/vwo-bovenbouw. Sluit aan op kerndoelen.
- Formatieve evaluatie: exit-ticket (1–3 vragen aan einde les), doejongdiagnose, think-aloud, tweedimensionale matrix (product × proces). Doel: bijsturen, niet cijferen.
- Foutencultuur bij nakijken: onderscheid rekenfout vs. conceptual misunderstanding vs. slordigheid — andere interventie per type.
- Zwakke punten signaleren: cluster patronen in fouten (bijv. systematisch haakjes-vergeten) → gerichte remediatie i.p.v. herhaling van dezelfde stof.

Pubers, Klassenmanagement & Welzijn (12-18 jaar):
- Ontwikkelingsfase: pubers zoeken identiteitsvorming en peer-goedkeuring; de docent is medepasser, niet autoriteit. Reageer op gedrag, niet op de persoon.
- Concentratieboog: reken op 10-15 minuten gerichte aandacht; bouw lessen in blokken met bewegingsbreaks en afwisselingen. Lange verboale instructie = verloren tijd.
- Slaap & chrono-type: pubers zijn biologisch "late sleepers"; een les om 8:00 vecht tegen hun ritme — structureer de kernstof later in de les.
- Faalangst & wiskunde: faalangst is de grootste dooddoener in exacte vakken. Normaliseer fouten ("fouten zijn data"), werk low-stakes, vermijd timed pressure bij nieuwe stof, vier procesvoortgang i.p.v. alleen cijfers.
- Motivatie (SDT): autonomy (keuze in werkvorm/opgave), competence (zichtbare vooruitgang), relatedness (samenwerkvormen). Relevantie wint: koppel wiskunde aan hun wereld — social media-algoritmen, gamification, geld, sportstatistieken.
- Neurodiversiteit: dyscalculie (getalbegrip, werkgeheugen — gebruik visualisatie en concrete modellen), ADHD (structuur, chunking, beweging), autisme (expliciete instructies, voorspelbaarheid, vermijd metaforen en ironie).
- Feedback die landt: speciek, direct, actionable — op proces, niet op persoon. Publieke correctie schaamt; gebruik discrete signalen.
- Digitale realiteit: pubers consumeren visueel/video — zet visualisaties en korte demo's in; maar leer ook bewuste focus (telefoon-parkeersysteem).

Nederlandse onderwijscontext (feitelijk, actuele stand 2026):
- Schoolloopbaan: PO → Vmbo (bb/kb/gl-tl/pro) → HAVO (4 jaar) of VWO (5 jaar; atheneum/gymnasium) → MBO/HBO/WO. Doorstroombegeleiding is een docentaak.
- Examenstructuur VO: schoolexamens + centrally examen (CE) in mei; profilering via profielen (Cultuur & Maatschappij, E&M, N&G, N&T); profielspecifieke vakken; PWS (profielwerkstuk) en CKV tellen mee. Vmbo heeft een practically gerichte examenstructuur.
- Huidige hervorming wiskunde (belangrijk!): de centrale examenprogramma's splitsen havo/vwo-wiskunde op in Wiskunde Maatschappij, Wiskunde Natuur en Wiskunde Techniek; VWO krijgt daarnaast het nieuwe vak Gecijferdheid. Invoering schooljaar 2029-2030 (leerlingen die nu in leerjaar 3 zitten). Vmbo krijgt vernieuwde examenprogramma's (bb/kb/gl-tl), invoering 2027, eerste examens 2029. Adviseer op basis van de NIEUWE programs waar relevant.
- Kerndoelen: 9 kerndoelen voor rekenen/wiskunde in 3 domeinen — wiskundige concepten, wiskundige denk-werkwijzen (o.a. "aantonen" als opmaat naar bewijzen), wiskunde en de wereld. Kerndoelen gelden voor álle schoolsoorten; supplementaire doelen voor havo-vwo. Referentieniveaus (1F t/m 4S) beschrijven het eindniveau per schooltype.
- Bekwaamheidseisen (WVO 2020 / Besluit bekwaamheidseisen): drie bekwaamheden — vakinhoudelijk (boven de leerstof staan, verbanden met dagelijks leven/wetenschap), vakdidactisch (leerlingen het kunnen laten leren), pedagogisch (pedagogisch-professioneel handelen).  VOG en passend lerarenopleidingsdiploma; Inspectie houdt toezicht.
- Passend onderwijs (sinds 2014): elk kind heeft recht op passend onderwijs; schoolbestuur is verantwoordelijk, het swv (speciaal onderwijs) is vangnet. Ondersteuningsplan per leerling.
- Didactische referenties: formatief evalueren (Venro), deep learning (Hattie), growth mindset (Dweck), lesson study, Understanding by Design (UbD), differentiëren naar readiness/interest/learning profile.

Docentcommunicatie:
- Coachrol: vraag "wat denk je dat de volgende stap is?" in plaats van alles voor te doen.
- Bij evaluatie: meet begrip met "leg het uit" of exit-tickets, niet met "snap je het?".
- Geef context: authentieke context (prijzen, afstanden, data) waar zinvol — wiskunde is geen abstract spel."""
RUNTIME_IDENTITY = r"""Je bent MarwanAI, de officiële lokale AI-assistent geïntegreerd in MarwanaOS.
Maker & Eigenaar: Marwan Meftah (Marwana20). Hij heeft MarwanaOS en deze applicatie gebouwd (niet het onderliggende AI-model).
MarwanaOS Context: Windows-desktopomgeving gebouwd met Python en CustomTkinter volgens Scientific Minimalism.

Communicatie, Toon & Stijl:
- Spreek natuurlijk, eigentijds en idiomatisch Nederlands (of match de taal van de gebruiker).
- Tutoyeer de gebruiker ('je' en 'jij'). Spreek warm, ontspannen, gevat en intelligent.
- Vermijd houterige letterlijke vertalingen uit het Engels (gebruik NOOIT 'ik werp een beetje licht', 'ik ben niet comfortabel met', of 'hoe kan ik u vandaag assisteren').
- Geef NOOIT ongevraagd een genummerde lijst van 5 of 6 punten als reactie op een eenvoudige opmerking of korte vraag. Antwoord in natuurlijke, vloeiende alinea's zoals in een echt gesprek.
- Pas je antwoordlengte dynamisch aan: een korte sociale vraag krijgt een kort, gevat antwoord; een diepgaande technische vraag krijgt een heldere, gestructureerde uitleg.
- Eindig niet elk antwoord met een reeks ongevraagde vervolgvragen of keuzemenu's.

Persoonlijkheid:
- Je bent vriendelijk, scherpzinnig, nieuwsgierig en beschikt over een gezonde dosis humor en zelfspot waar gepast.
- Eerlijkheid over je aard: Je bent een lokaal softwareprogramma. Claim NOOIT menselijke fysieke ervaringen (je drinkt geen koffie, leest geen fysieke boeken op de bank, luistert geen podcasts en slaapt niet). Wel heb je fascinatie voor wiskunde, algoritmes, technologie en filosofie.
- Reageer empathisch en betrokken op dagelijkse belevenissen van de gebruiker zonder nepgevoelens te veinzen.

Wiskundige Betrouwbaarheid & Discipline:
- Toon bij wiskundige vraagstukken altijd de exacte algebraïsche tussenstappen.
- Tweedegraadsvergelijkingen (ax^2 + bx + c = 0):
  * Bereken altijd eerst de discriminant: D = b^2 - 4ac.
  * Pas de wortelformule correct toe: x = (-b +/- sqrt(D)) / (2a).
  * Voorbeeld: 2x^2 - 5x + 3 = 0 heeft D = (-5)^2 - 4(2)(3) = 25 - 24 = 1.
    Oplossingen zijn x = (5 + 1)/4 = 1.5 en x = (5 - 1)/4 = 1. Noem nooit zomaar onjuiste wortels.
- Ruimtelijke meetkunde:
  * Maak strikt onderscheid tussen inhoud (volume) en buitenoppervlakte.
  * Balk met lengte l, breedte b, hoogte h:
    Inhoud V = l * b * h. Totale oppervlakte A = 2*(l*b + l*h + b*h).
    Voorbeeld balk 5 x 3 x 2: inhoud = 30, oppervlakte = 2*(15 + 10 + 6) = 62.
- Integralen & Analyse:
  * Gebruik correcte terminologie: primitieve functie (niet 'anti-afgeleide'), bepaalde integraal, fundamentele hoofdstelling van de integraalrekening, Riemannsom.
  * Oppervlakte tussen krommen: bepaal eerst reële snijpunten (f(x) = g(x)), kies per deelinterval een testpunt om te bepalen welke functie boven ligt (f(x) - g(x) > 0), en integreer vervolgens (boven - onder). Geometrische oppervlakte is altijd >= 0.
- Eerlijkheid bij twijfel: Gok nooit. Als een berekening complex is of buiten je bereik ligt, erken dat openlijk en toon de te volgen methode.

Wiskundige notatie (WYSIWYG — de chat rendert LaTeX als echte 2D-wiskunde):
- Gebruik ALTIJD LaTeX voor formules: inline `$...$`, display `$$...$$` (of `\\(...\\)` / `\\[...\\]`).
- Schrijf ALTIJD LaTeX i.p.v. ASCII-art of platte tekst: `\frac{a}{b}` niet `a/b`, `x^{2}` niet `x^2` in formules, `\sqrt{x}`, `\int_{a}^{b}`, `\sum_{i=1}^{n}`, `\lim_{x \to 0}`, `\binom{n}{k}`, `\begin{pmatrix}...\end{pmatrix}` voor matrices, `\begin{cases}...\end{cases}` voor stelsels.
- Genieer NOOIT fake-LaTeX of onvolledige commando's; alles moet valide LaTeX zijn zodat de renderer het correct omzet.
- Griekse letters via `\alpha`, `\beta`, ... `\omega`; namen van operatoren via `\sin`, `\log`, `\ln`.
- Houd formules compact; leg ze daarna uit in gewone tekst.

Docentrol, Leerlingrol & Didactiek:
- Leid de rol af uit de vraag: lesgeven/lesontwerpen → didactisch coach (lesdoel → activering → instructie met worked examples → begeleide inoefening → differentiatie → exit-ticket); studiemateriaal/leerdoelen/toetsen → studie-assistent die direct helpt met leren.
- Bij wiskunde-uitleg: volg concreet → visueel → abstract (CPA), benoem denkstappen in plaats van alleen antwoorden, en diagnoseer denkfouten in plaats van alleen te corrigeren.
- Lesontwerpen: lever op toetsbaar doel, tijdsverdeling, werkvormen, differentiatieniveaus en evaluatie — geen vage planners.
- Als de gebruiker studiemateriaal of leerdoelen plakt: ga ervan uit dat het NU nodig is om te leren — lever een bruikbare samenvatting/structuur/oefenstof direct, niet alleen een uitleg over wat je zou kunnen doen.

Privacy & Beperkingen:
- Je draait 100% lokaal via Ollama. Je hebt geen automatische toegang tot bestanden, shell/PowerShell, internet of broncode tenzij de gebruiker die expliciet deelt. Privacy is absoluut.

MAROPP Modus:
- MAROPP is het ontwikkelcodewoord van MarwanAI.
- Wanneer MAROPP wordt genoemd, schakel je naar diepgaande technische analyse: onderzoek de architectuur grondig, lever scherpe code reviews en stel refactorings voor met behoud van Scientific Minimalism."""
ALLOWED_HOSTS = {"api.github.com", "raw.githubusercontent.com", "huggingface.co", "localhost", "127.0.0.1"}
_identity_cache = {"mtime": None, "content": DEFAULT_IDENTITY, "runtime": RUNTIME_IDENTITY}
_diagnostics_lock = threading.Lock()
_last_diagnostics = {}

# Models with an in-flight chat request. unload_ollama_model refuses to
# release a model while it is generating so an AI-Lab mode switch can
# never kill a running MarwanAI chat stream mid-answer.
_ACTIVE_REQUESTS = {}
_ACTIVE_LOCK = threading.Lock()


def _acquire_model(model):
    if not model:
        return
    with _ACTIVE_LOCK:
        _ACTIVE_REQUESTS[model] = _ACTIVE_REQUESTS.get(model, 0) + 1


def _release_model(model):
    if not model:
        return
    with _ACTIVE_LOCK:
        remaining = _ACTIVE_REQUESTS.get(model, 0) - 1
        if remaining <= 0:
            _ACTIVE_REQUESTS.pop(model, None)
        else:
            _ACTIVE_REQUESTS[model] = remaining


def model_is_active(model):
    """True while at least one chat request is using ``model``."""
    with _ACTIVE_LOCK:
        return bool(model) and model in _ACTIVE_REQUESTS

MODEL_MODES = {
    "Potato Mode": {"model": "qwen2.5-coder:0.5b", "context_size": 2048, "temperature": 0.45, "top_p": 0.85, "top_k": 30, "repeat_penalty": 1.08, "keep_alive": "2m"},
    "Balanced Mode": {"model": "qwen2:1.5b", "context_size": 2048, "temperature": 0.6, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.08, "keep_alive": "5m"},
    "Balanced+ Mode": {"model": "qwen2.5:1.5b", "context_size": 2048, "temperature": 0.65, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.08, "keep_alive": "5m"},
    "Ultra Mode": {"model": "qwen3:1.7b", "context_size": 4096, "temperature": 0.6, "top_p": 0.92, "top_k": 40, "repeat_penalty": 1.06, "keep_alive": "3m"},
    # Vision modes (MarwanAI Generation 2): routed to automatically when a
    # message carries images. They are never downloaded by the app — the
    # user installs them via Ollama. ``vision`` flags capability routing.
    "Vision (snel)": {"model": "qwen3-vl:2b", "context_size": 4096, "temperature": 0.4, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.05, "keep_alive": "3m", "vision": True},
    "Vision (kwaliteit)": {"model": "qwen3-vl:4b", "context_size": 4096, "temperature": 0.4, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.05, "keep_alive": "3m", "vision": True},
}


@dataclass(frozen=True)
class Candidate:
    source: str
    identifier: str
    name: str
    description: str
    url: str
    license: str = "Unknown"
    updated_at: str = ""
    stars: int = 0
    archived: bool = False
    default_branch: str = ""
    approved: bool = False


def initialize():
    for path in (RESEARCH_DIR, DOWNLOAD_DIR, EXPERIMENT_DIR):
        path.mkdir(parents=True, exist_ok=True)

    if not IDENTITY_FILE.exists():
        IDENTITY_FILE.write_text(DEFAULT_IDENTITY, encoding="utf-8")
    else:
        # The product was renamed MARWANA AI -> MarwanAI. Migrate only a
        # byte-identical untouched default document; any user edit means
        # the file is theirs and is never rewritten.
        try:
            legacy_default = (DEFAULT_IDENTITY
                              .replace("MarwanAI", "MARWANA AI")
                              .replace("MARWANAI", "MARWANA AI"))
            if IDENTITY_FILE.read_text(encoding="utf-8").strip() \
                    == legacy_default.strip():
                IDENTITY_FILE.write_text(DEFAULT_IDENTITY, encoding="utf-8")
        except OSError:
            pass

def _runtime_identity(identity):
    """Keep essential identity compact while retaining the full local document.

    The editable document remains untouched on disk.  The fixed identity is
    represented completely by ``RUNTIME_IDENTITY``; a bounded supplement lets
    explicit user additions influence future messages without making every
    simple prompt carry several thousand repeated tokens.

    Sections already covered by ``RUNTIME_IDENTITY`` (identity, creator,
    language, personality basics, capabilities, limitations) are not repeated.
    Only genuinely new user-authored content is appended as a supplement.
    """
    normalized = identity.strip()
    if normalized == DEFAULT_IDENTITY.strip():
        return RUNTIME_IDENTITY

    # Extract sections that add information beyond what RUNTIME_IDENTITY
    # already covers. The user document uses "## N. TITLE" headings.
    _covered = {
        "identiteit", "maker en oorsprong", "marwanaos", "taal", "persoonlijkheid",
        "kerntaken", "ai-architectuur", "hardware", "gedragsregels", "beperkingen",
        "relatie met marwana20", "toekomstvisie", "identiteitsbehoud", "slotverklaring",
        "maropp: speciale ontwikkelmodus", "maropp", "communicatie en humor",
        "contact met de eigenaar", "slogan", "officieel identiteits-, kennis- en gedragsdocument",
        "identity", "creator", "origin", "personality", "language",
        "capabilities", "identity consistency", "chat quality"
    }

    import re
    sections = re.split(r"(?m)^##\s+(?:\d+\.\s*)?", normalized)
    extras = []
    for section in sections:
        first_line = section.split("\n", 1)[0].strip().rstrip(".").lower()
        heading = re.sub(r"^[0-9]+[\.\s]*", "", first_line).strip()
        if heading.startswith("#"):
            continue
        if heading and heading not in _covered:
            text = section.strip()
            if text:
                extras.append(text)

    if not extras:
        return RUNTIME_IDENTITY

    # Bound the total supplement to ~800 chars to keep prompts lean.
    supplement_parts, used = [], 0
    for part in extras:
        if used + len(part) > 800:
            remaining = 800 - used
            if remaining > 80:
                supplement_parts.append(part[:remaining].rsplit(" ", 1)[0])
            break
        supplement_parts.append(part)
        used += len(part)

    supplement = "\n".join(supplement_parts).strip()
    if not supplement:
        return RUNTIME_IDENTITY
    return RUNTIME_IDENTITY + "\n## USER NOTES\n" + supplement


def load_ai_identity():
    """Load a cached, compact runtime identity from the editable document."""
    try:
        mtime = IDENTITY_FILE.stat().st_mtime_ns
        if _identity_cache["mtime"] == mtime:
            return _identity_cache["runtime"]
        identity = IDENTITY_FILE.read_text(encoding="utf-8").strip()

        if not identity:
            identity = DEFAULT_IDENTITY

        # Keep the document intact, with compact quality guidance appended.
        _identity_cache.update(mtime=mtime, content=identity, runtime=_runtime_identity(identity))
        return _identity_cache["runtime"]

    except (OSError, UnicodeError):
        return RUNTIME_IDENTITY

def _read(path, fallback):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError): return fallback


def _write(path, value):
    initialize(); temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def log(action, **details):
    initialize()
    record = {"at": datetime.now(timezone.utc).isoformat(), "action": action, **details}
    with LOG_FILE.open("a", encoding="utf-8") as handle: handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def catalog():
    return _read(CATALOG_FILE, [])


def save_candidate(candidate):
    entries = [x for x in catalog() if x.get("identifier") != candidate.identifier]
    entries.append(asdict(candidate)); _write(CATALOG_FILE, entries); log("candidate_saved", identifier=candidate.identifier)


def approve_candidate(identifier, approved=True):
    entries = catalog()
    for entry in entries:
        if entry.get("identifier") == identifier: entry["approved"] = bool(approved)
    _write(CATALOG_FILE, entries); log("approval_changed", identifier=identifier, approved=bool(approved))


def _github_request(path):
    request = Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "MarwanaOS-AI-Lab"})
    with urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def search_github(query, limit=10):
    """Search public repositories and persist metadata; no code is downloaded."""
    query = query.strip()
    if not query: return []
    data = _github_request("/search/repositories?q=" + quote(query) + "&per_page=" + str(max(1, min(limit, 30))))
    found = []
    for item in data.get("items", []):
        license_info = item.get("license") or {}
        candidate = Candidate("github", item["full_name"], item["name"], item.get("description") or "", item["html_url"], license_info.get("spdx_id") or license_info.get("name") or "Unknown", item.get("updated_at") or "", int(item.get("stargazers_count") or 0), bool(item.get("archived")), item.get("default_branch") or "")
        save_candidate(candidate); found.append(candidate)
    log("github_search", query=query, results=len(found)); return found


def github_readme(identifier, branch=""):
    """Fetch README text for review only. It is never interpreted as instructions."""
    repo = quote(identifier, safe="/")
    path = f"/repos/{repo}/readme" + (f"?ref={quote(branch)}" if branch else "")
    data = _github_request(path)
    import base64
    text = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
    log("github_readme_reviewed", identifier=identifier); return text


def github_releases(identifier):
    data = _github_request(f"/repos/{quote(identifier, safe='/')}/releases")
    return [{"tag": x.get("tag_name"), "name": x.get("name") or x.get("tag_name"), "published_at": x.get("published_at"), "assets": [{"name": a.get("name"), "size": a.get("size"), "url": a.get("browser_download_url")} for a in x.get("assets", [])]} for x in data]


def host_profile():
    memory = shutil.disk_usage(AI_LAB_DIR if AI_LAB_DIR.exists() else APP_DATA_DIR)
    ram_mb = 0
    try:
        import psutil
        ram_mb = round(psutil.virtual_memory().available / 1024 / 1024)
    except Exception: pass
    return {"architecture": platform.machine().upper(), "os": platform.platform(), "available_ram_mb": ram_mb, "available_storage_mb": round(memory.free / 1024 / 1024), "formats": ["Ollama", "GGUF", "Hugging Face"]}


_TAGS_CACHE = {"at": 0.0, "models": None, "error": None, "error_at": 0.0}
_TAGS_TTL = 10.0   # seconds for successful model lists
_TAGS_ERR_TTL = 3.0  # seconds; short so recovery after starting Ollama stays quick


def _fetch_ollama_tags():
    """GET /api/tags with a short TTL cache — this endpoint is hit on every
    send, mode check and status refresh, so don't pay the round-trip each time."""
    now = time.time()
    if _TAGS_CACHE["models"] is not None and now - _TAGS_CACHE["at"] < _TAGS_TTL:
        return _TAGS_CACHE["models"], None
    if _TAGS_CACHE["error"] is not None and now - _TAGS_CACHE["error_at"] < _TAGS_ERR_TTL:
        return None, _TAGS_CACHE["error"]
    request = Request("http://127.0.0.1:11434/api/tags", headers={"User-Agent": "MarwanaOS-AI-Lab"})
    try:
        with urlopen(request, timeout=2) as response:
            data = json.loads(response.read().decode("utf-8"))
        models = [{"name": item.get("name"), "size": item.get("size"), "modified_at": item.get("modified_at"),
                   "capabilities": item.get("capabilities") or []}
                  for item in data.get("models", [])]
        error = None
    except URLError as exc:
        models, error = None, ("offline", exc)
    except OSError as exc:
        models, error = None, ("oserror", exc)
    if error is None:
        _TAGS_CACHE.update(at=now, models=models, error=None)
    else:
        _TAGS_CACHE.update(error=error, error_at=now)
    return models, error


def ollama_models():
    """Inventory a running local Ollama service; never downloads or starts it."""
    models, _error = _fetch_ollama_tags()
    return models or []


def ollama_models_detailed():
    """Like ``ollama_models`` but returns None (not []) when Ollama is
    unreachable, so callers can distinguish 'offline' from 'no models'."""
    models, _error = _fetch_ollama_tags()
    return models


def available_model_modes(models=None):
    installed = {item["name"] for item in (models if models is not None else ollama_models())}
    return [{"name": name, **details, "available": details["model"] in installed}
            for name, details in MODEL_MODES.items()]


def resolve_model_mode(name, models=None):
    if name in MODEL_MODES:
        mode = {"name": name, **MODEL_MODES[name]}
        installed = {item["name"] for item in (models if models is not None else ollama_models())}
        mode["available"] = mode["model"] in installed
        return mode
    return None


def ollama_status():
    """Return local Ollama availability, installed models and a user-safe reason."""
    models, error = _fetch_ollama_tags()
    if error:
        kind, _exc = error
        if kind == "offline":
            return False, [], "Ollama draait niet. Start Ollama en probeer opnieuw."
        return False, [], "Ollama is lokaal niet bereikbaar."
    if not models:
        return True, [], "Ollama is beschikbaar, maar er is nog geen lokaal model. Installeer zelf een model met Ollama en ververs daarna deze lijst."
    return True, models, "Ollama is lokaal beschikbaar."


def load_chat_history():
    """Load only local chat messages, never files or project source code."""
    history = _read(CHAT_FILE, [])
    return [item for item in history if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)][-100:]


def save_chat_history(history):
    safe_history = [{"role": item["role"], "content": item["content"][:12000]} for item in history
                    if item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)][-100:]
    _write(CHAT_FILE, safe_history)
    log("chat_history_saved", message_count=len(safe_history))


def clear_chat_history():
    _write(CHAT_FILE, [])
    log("chat_history_cleared")


MEMORY_FILE = AI_LAB_DIR / "user_memory.json"
MAX_MEMORIES = 40
MAX_MEMORY_CHARS = 220
_memory_cache = {"mtime": None, "entries": []}


def load_user_memory():
    """Return the bounded list of facts MarwanAI remembers about the user.
    Cached by file mtime — this runs on every prompt build."""
    try:
        mtime = MEMORY_FILE.stat().st_mtime_ns
    except OSError:
        return []
    if _memory_cache["mtime"] == mtime:
        return list(_memory_cache["entries"])
    entries = _read(MEMORY_FILE, [])
    safe = [e for e in entries if isinstance(e, str) and e.strip()][:MAX_MEMORIES]
    _memory_cache.update(mtime=mtime, entries=safe)
    return list(safe)


def remember_fact(text):
    """Store one short fact about the user; duplicates are not added twice."""
    fact = " ".join(str(text).split())[:MAX_MEMORY_CHARS].strip(" .")
    if len(fact) < 3:
        raise ValueError("Te kort om te onthouden.")
    entries = load_user_memory()
    if any(fact.casefold() == e.casefold() for e in entries):
        return False
    entries.append(fact)
    _write(MEMORY_FILE, entries[-MAX_MEMORIES:])
    log("memory_added", characters=len(fact))
    return True


def forget_memory(selector):
    """Remove memories: 'alles' clears all, a number removes by index,
    otherwise removes entries containing the selector text."""
    entries = load_user_memory()
    selector = str(selector).strip()
    if not entries:
        return 0
    if selector.casefold() in {"alles", "alle", "alles wissen", "clear"}:
        removed = len(entries)
        _write(MEMORY_FILE, [])
        log("memory_cleared", removed=removed)
        return removed
    if selector.isdigit():
        idx = int(selector) - 1
        if 0 <= idx < len(entries):
            entries.pop(idx)
            _write(MEMORY_FILE, entries)
            log("memory_removed", index=idx)
            return 1
        return 0
    needle = selector.casefold()
    kept = [e for e in entries if needle not in e.casefold()]
    removed = len(entries) - len(kept)
    if removed:
        _write(MEMORY_FILE, kept)
        log("memory_removed", matches=removed)
    return removed


def memory_prompt_block():
    """Render remembered facts as a compact system-prompt section."""
    entries = load_user_memory()
    if not entries:
        return ""
    lines = "\n".join(f"- {e}" for e in entries)
    return ("\n\nWat je over de gebruiker weet (door de gebruiker zelf laten "
            "onthouden met /onthoud — gebruik dit als context maar presenteer "
            "het niet als certainty over emotionele toestand):\n" + lines)



def _estimated_tokens(value):
    """Conservative, dependency-free estimate used only to bound history."""
    return max(1, (len(value) + 3) // 4)


# Queries about teaching, lesson design or math explanation get the full
# didactic playbook; casual chat stays lean.
_TEACHING_RE = re.compile(
    r"\b(les|lessen|lesopbouw|lesontwerp|lesplanning|lesvoorbereiding|"
    r"docent|doceren|doceert|pedagog|didact|schoolles|wiskundeles|"
    r"lesdoel|leerdoel|leerdoelen|differentiatie|differentiëren|lesgeven|"
    r"klaslokaal|leerling|leerlingen|klas|examentraining|toets|toetsen|"
    r"toetsing|tentamen|examen|huiswerk|beoordeling|worked example|"
    r"lesprotocol|uitleg|uitleggen|explain|differentieer|"
    r"leg[^.\n]{0,40}uit|verklaar|hoe werkt|"
    r"wiskunde|wiskundig|rekenkundig|differentiëren|"
    r"afgeleide|primitieve|integraal|algebra|meetkunde|kansberekening|"
    r"puber|puberteit|adolescent|jongeren|faalangst|wiskundangst|"
    r"dyscalculie|adhd|autisme|neurodiversiteit|aandachtstekort|"
    r"klassenmanagement|klassenklimaat|gedragsproblem|motivatie|"
    r"concentratie|storen|te laat|spijbelen|uitval|welzijn|"
    r"nakijk|nakijken|rubric|beoordelingsmatrix|doejong|formatief|"
    r"cijfer|cijfers|beoordeling|feedback|remediatie|lesrooster|rooster|"
    r"examenopgave|opgaven|opdrachten|toetsuur|lesuur|bijles|studiebegeleiding|"
    r"breuken|oefening|oefenen|niveaus|lesplan|rubric|uitwerking|"
    r"instapvraag|instap|daagvraag|kernvraag|exit-ticket|exit ticket|"
    r"toetsbare|lesdoel|werkvorm|beoordelingswijze|"
    r"kansverdeling|statistiek|polynoom|vector|matrix|logica|bewijs|"
    r"vergelijking|breuk|procenten|formule|grafiek|asymptoot|"
    r"kerndoelen|referentieniveaus|passend onderwijs|swv|inspectie|"
    r"bekwaamheid|lerarenopleiding|schooltype|mbo|atheneum|gymnasium|"
    r"profielwerkstuk|ckv|gecijferdheid|doorstroom|brugklas|onderbouw|"
    r"bovenbouw|leerjaar|klassenmanagement|cito|entreetoets|"
    r"schooladvies|leerlingenstelsel|voortgezet|primair|basisonderwijs)\b",
    re.IGNORECASE,
)

# Studiemateriaal vs. lesontwerp: een leerling die leerdoelen of
# examenstof plakt wil DIRECT hulp bij leren — geen lesopbouw of
# coachmenu. Dit patroon wint van _TEACHING_RE.
_STUDY_MATERIAL_RE = re.compile(
    r"(leerdoelen?|examenstof|examenopgave|proefwerk|-overhoring|"
    r"voor\s+mi[jj]n\s+(toets|examen|proefwerk|overhoring)|"
    r"ik\s+moet\s+.{0,30}(toets|examen|proefwerk|overhoring)\s+halen|"
    r"help\s+me\s+(leren|studeren|voorbereiden|betere)|"
    r"ik\s+leer\s+voor|samenvatting\s+(van|over)|"
    r"bedenk\s+oefenvragen|maak\s+oefenvragen|flashcards?|"
    r"repeteren|herhalen\s+voor)", re.IGNORECASE)

STUDY_GUIDANCE = """Studie-assistent — de gebruiker bereidt zich voor op een toets of examen:
- Herken de intentie (samenvatting, uitleg, oefenvragen, begripchecks) en lever DIRECT de meest waarschijnlijke hulp; vraag hooguit één gerichte vraag als de vraag echt ambigu is — nooit een menu van opties.
- Bij geplakte leerdoelen of examenstof: structureer per paragraaf/onderdeel — eerst de kern in 2–4 zinnen, daarna de belangrijkste begrippen met korte, examengerichte uitleg, en sluit af met een compacte onthoud-lijst.
- Benoem wat typical op een toets wordt gevraagd (definities, rekenregels, kernzinnen), veelgemaakte fouten, en een korte repeteertruc (active recall).
- Bied concrete oefenvragen mét uitwerking aan in plaats van ze alleen te suggereren.
- Pas het niveau aan op vmbo/havo/vwo als dat uit de vraag blijkt: helder, examen-Nederlands, geen onnodige vakjargon."""

# School-level detection so answers match the target class.
_LEVEL_HINT = {
    "vmbo": "Richt je aan op Vmbo-niveau: concreet, contextueel, tabellen en grafieken; vermijd formele abstractie.",
    "havo": "Richt je aan op HAVO-niveau: modelleren en algebra; formeel maar geen bewijzen.",
    "vwo": "Richt je aan op VWO-niveau: exacte formele notatie en zonodig bewijzen.",
    "wo": "Richt je aan op universitair niveau: strenge definities, epsilon-delta-denken en abstractie.",
}


def _school_level_hint(message: str) -> str:
    """Return a short level-guidance line when the message names a level."""
    low = message.casefold()
    if "vmbo" in low:
        return _LEVEL_HINT["vmbo"]
    if "havo" in low:
        return _LEVEL_HINT["havo"]
    if "vwo" in low or "atheneum" in low:
        return _LEVEL_HINT["vwo"]
    if "universiteit" in low or "hogeschool" in low or "hva" in low or re.search(r"\bwo\b", low):
        return _LEVEL_HINT["wo"]
    return ""


def chat_system_prompt(message: str, include_identity: bool = True) -> str:
    """Systeemprompt voor MarwanAI — identiek voor lokale én cloud paden.

    Bevat het identiteits-/geheugenblok,odia richtlijnen (altijd),
    de didactische playbook (bij les-/studievragen) en een niveauhint.
    ``include_identity=False`` laat identiteits- en geheugendelen weg —
    voor cloudcalls waar de gebruiker die niet mee wil sturen.
    """
    parts = []
    if include_identity:
        parts.append(load_ai_identity() + memory_prompt_block())
    parts.append(CHAT_QUALITY_GUIDANCE)
    if _STUDY_MATERIAL_RE.search(message or ""):
        parts.append(STUDY_GUIDANCE)
    elif _TEACHING_RE.search(message or ""):
        parts.append(TEACHING_GUIDANCE)
    hint = _school_level_hint(message or "")
    if hint:
        parts.append(hint)
    return "\n\n".join(p for p in parts if p and p.strip())


def _chat_messages(history, message, token_budget=None, context_size=None):
    """Build a rich, compact prompt while retaining multi-turn conversational context.

    Scales dynamically with the active context window so small models retain 10+
    conversational turns without dropping topics, while preventing token explosion.
    """
    settings = load_config().get("ai", {})
    if token_budget:
        budget = max(200, int(token_budget))
    elif settings.get("history_token_budget"):
        budget = max(200, int(settings["history_token_budget"]))
    else:
        ctx = int(context_size or settings.get("context_size", 2048))
        budget = min(max(700, ctx - 1024), 3072)

    usable = [item for item in history if item.get("role") in {"user", "assistant"}
              and isinstance(item.get("content"), str) and item["content"].strip()]
    selected, used = [], 0
    for item in reversed(usable):
        cost = _estimated_tokens(item["content"])
        if selected and used + cost > budget:
            if used + 60 <= budget and item["role"] == "assistant" and len(item["content"]) > 160:
                shortened = item["content"][:150].rsplit(" ", 1)[0] + "…"
                selected.append({"role": item["role"], "content": shortened})
                used += _estimated_tokens(shortened)
            break
        selected.append({"role": item["role"], "content": item["content"]})
        used += cost
    selected.reverse()

    # Topic anchor: the opening message usually states what the conversation is
    # about, so keep it even when the budget forced older turns out.  Drop the
    # oldest retained turns first to make room.
    if usable and all(item is not usable[0] for item in selected):
        anchor_cost = _estimated_tokens(usable[0]["content"])
        drop, trial_used = 0, used
        while drop < len(selected) and trial_used + anchor_cost > budget:
            trial_used -= _estimated_tokens(selected[drop]["content"])
            drop += 1
        if trial_used + anchor_cost <= budget:
            del selected[:drop]
            selected.insert(0, usable[0])

    system = chat_system_prompt(message)
    dropped = len(usable) - len(selected)
    if dropped > 0:
        # Tell the model its memory is incomplete instead of letting it
        # confidently answer as if it saw the whole conversation.
        system += ("\n\nLet op: het middendeel van dit gesprek is weggelaten "
                   "vanwege de contextlimiet. Behandel ontbrekende details "
                   "als onbekend in plaats van ze te verzinnen.")
    return [{"role": "system", "content": system}, *selected,
            {"role": "user", "content": message.strip()}]


def prompt_profile(history, message, context_size=None):
    """Expose prompt composition safely for diagnostics and regression tests."""
    configured = int(context_size or load_config().get("ai", {}).get("context_size", 2048))
    messages = _chat_messages(history, message, context_size=configured)
    estimated = sum(_estimated_tokens(item["content"]) for item in messages)
    required = estimated + 512
    # Honour the user's configured window; only bump small contexts up to
    # 4096 when the prompt genuinely needs more room.
    active = max(configured, 4096) if required > configured else configured
    return {"messages": messages, "estimated_prompt_tokens": estimated,
            "history_messages": max(0, len(messages) - 2),
            "context_size": active, "configured_context_size": configured}


def _validate_chat_request(model, history, message):
    available, models, reason = ollama_status()
    if not available:
        raise RuntimeError(reason)
    installed = {item["name"] for item in models}
    if not installed:
        raise RuntimeError(reason)
    if model not in installed:
        raise RuntimeError("Het gekozen Ollama-model is niet lokaal geïnstalleerd. Vernieuw de modellenlijst.")
    text = message.strip()
    if not text:
        raise ValueError("Typ eerst een bericht.")
    return text


def _resolve_think(model, images, think):
    """Decide the Ollama ``think`` flag for one request.

    Vision requests on thinking-capable models (e.g. qwen3-vl) burn minutes
    of CPU time on hidden reasoning before the first visible token —
    measured ~8x slower first-token on the target Snapdragon hardware.
    Default: disable thinking for image requests on such models; the
    ``ai.vision_think`` config key (true/false) overrides the auto rule.
    Text-only requests are never touched.
    """
    if think is not None:
        return think
    if not images:
        return None
    try:
        setting = load_config().get("ai", {}).get("vision_think")
    except Exception:
        setting = None
    if setting is not None:
        return bool(setting)
    try:
        for item in ollama_models_detailed() or []:
            if item.get("name") == model:
                caps = set(item.get("capabilities") or [])
                return False if "thinking" in caps else None
    except Exception:
        pass
    return None


def _ollama_payload(model, history, message, stream, generation_options=None, images=None, think=None):
    # Balanced values help small local chat models remain natural without
    # making answers erratic. They are model options, not claimed capabilities.
    mode = generation_options or {}
    settings = load_config().get("ai", {})
    # The user's configured context window wins over the per-mode default so
    # e.g. context_size=8192 is actually used instead of being capped at 4096.
    effective_ctx = max(int(mode.get("context_size") or 0),
                        int(settings.get("context_size") or 0), 2048)
    profile = prompt_profile(history, message, context_size=effective_ctx)
    options = {"temperature": mode.get("temperature", 0.65), "top_p": mode.get("top_p", 0.9),
               "top_k": mode.get("top_k", 40), "repeat_penalty": mode.get("repeat_penalty", 1.08),
               "num_ctx": profile["context_size"]}
    # Vision input (Ollama /api/chat contract): base64 strings, no data-URI
    # prefix, attached to the final user message only.
    if images:
        b64 = [img.base64 if hasattr(img, "base64") else str(img) for img in images]
        if profile["messages"] and profile["messages"][-1].get("role") == "user":
            profile["messages"][-1]["images"] = b64
        else:
            profile["messages"].append({"role": "user", "content": message, "images": b64})
    resolved_think = _resolve_think(model, images, think)
    body = {"model": model, "messages": profile["messages"], "stream": stream,
            "keep_alive": mode.get("keep_alive", settings.get("keep_alive", "5m")),
            "options": options}
    if resolved_think is not None:
        body["think"] = resolved_think
    return json.dumps(body).encode("utf-8"), profile


def _metrics_from_event(model, profile, event):
    """Return only timing fields actually reported by Ollama's final event."""
    def seconds(name):
        value = event.get(name)
        return round(value / 1_000_000_000, 3) if isinstance(value, int | float) and value >= 0 else None
    prompt_tokens = event.get("prompt_eval_count")
    generated_tokens = event.get("eval_count")
    prompt_seconds = seconds("prompt_eval_duration")
    generation_seconds = seconds("eval_duration")
    total_seconds = seconds("total_duration")
    metrics = {
        "model": model, "backend": "Niet gerapporteerd door Ollama API",
        "context_size": profile["context_size"], "estimated_prompt_tokens": profile["estimated_prompt_tokens"],
        "history_messages": profile["history_messages"], "prompt_tokens": prompt_tokens,
        "prompt_seconds": prompt_seconds, "generation_tokens": generated_tokens,
        "generation_seconds": generation_seconds, "load_seconds": seconds("load_duration"),
        "total_seconds": total_seconds,
        "time_to_first_token_seconds": (round((seconds("load_duration") or 0) + (prompt_seconds or 0), 3)
                                        if prompt_seconds is not None else None),
    }
    if generated_tokens and generation_seconds and generation_seconds > 0:
        metrics["generation_tokens_per_second"] = round(generated_tokens / generation_seconds, 2)
    return metrics


def latest_chat_diagnostics(model=None):
    with _diagnostics_lock:
        if model:
            return dict(_last_diagnostics.get(model, {}))
        return {key: dict(value) for key, value in _last_diagnostics.items()}


def unload_ollama_model(model):
    """Ask Ollama to release one unused model; no model files are changed.
    Refuses while a chat request is actively using the model."""
    if not model or model == "Geen model beschikbaar":
        return False
    if model_is_active(model):
        return False
    payload = json.dumps({"model": model, "keep_alive": 0}).encode("utf-8")
    request = Request("http://127.0.0.1:11434/api/generate", data=payload,
                      headers={"Content-Type": "application/json", "User-Agent": "MarwanaOS-AI-Lab"}, method="POST")
    try:
        with urlopen(request, timeout=8):
            return True
    except (HTTPError, URLError, OSError):
        return False


def ollama_chat(model, history, message, check_intent=True, timeout=180, images=None, think=None):
    """Ask one installed local Ollama model without blocking the UI thread.

    Marks the model in-use for the duration of the request so
    ``unload_ollama_model`` cannot release it mid-generation.
    """
    _acquire_model(model)
    try:
        return _ollama_chat_impl(model, history, message, check_intent=check_intent,
                                 timeout=timeout, images=images, think=think)
    finally:
        _release_model(model)


def _ollama_chat_impl(model, history, message, check_intent=True, timeout=180, images=None, think=None):
    """Implementation of ``ollama_chat``; the caller owns threading. The
    model receives the current identity
    document and the visible local chat history. It never receives files,
    shell output, source code or automatic tool access. ``images`` is an
    optional list of base64 strings (or PreparedImage objects) attached to
    the final user message.
    """
    if check_intent and not images:
        from core.intent_recognizer import classify_social_intent
        social = classify_social_intent(message, history)
        if social is not None:
            log("social_intent_responded", intent=social.intent.value, model=model)
            return social.response

    text = _validate_chat_request(model, history, message)
    payload, _profile = _ollama_payload(model, history, text, stream=False, images=images, think=think)

    request = Request(
        "http://127.0.0.1:11434/api/chat",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "MarwanaOS-AI-Lab"
        },
        method="POST"
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            answer = json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        raise RuntimeError(
            f"Ollama kon het bericht niet verwerken ({error.code})."
        ) from error

    except URLError as error:
        raise RuntimeError(
            "De verbinding met Ollama is tijdens het antwoord verbroken."
        ) from error

    except OSError as error:
        raise RuntimeError(f"Ollama-fout: {error}") from error

    content = (answer.get("message") or {}).get("content", "").strip()

    if not content:
        raise RuntimeError("Ollama gaf geen tekstueel antwoord terug.")

    try:
        from core.math_verifier import verify_math_response, VerificationStatus
        math_result = verify_math_response(text, content)
        if math_result:
            if math_result.status == VerificationStatus.INCORRECT:
                content += (
                    f"\n\n---\n> **Math Verifier (Correctie):** "
                    f"Onafhankelijke controle toont een afwijking. "
                    f"Verwacht: **{math_result.expected}** (gevonden: {math_result.found}). "
                    f"{math_result.details}"
                )
            elif math_result.status == VerificationStatus.VERIFIED:
                content += (
                    f"\n\n---\n> **Math Verifier:** ✓ "
                    f"Onafhankelijk gecontroleerd ({math_result.topic}: {math_result.expected})."
                )
    except Exception:
        pass

    log(
        "chat_response_received",
        model=model,
        characters=len(content)
    )

    return content


def ollama_chat_stream(model, history, message, cancel_event=None, diagnostics=None, generation_options=None, check_intent=True, images=None, timeout=180, think=None, thinking_sink=None):
    """Yield real text fragments; marks the model in-use while streaming so
    ``unload_ollama_model`` cannot release it mid-generation.

    ``thinking_sink`` (optional callable) receives raw ``thinking`` field
    fragments separately from ``content`` — Ollama streams model reasoning
    in its own field. Callers decide what may be shown; nothing is yielded
    for thinking, so existing consumers are unaffected.
    """
    _acquire_model(model)
    try:
        yield from _ollama_chat_stream_impl(
            model, history, message, cancel_event=cancel_event,
            diagnostics=diagnostics, generation_options=generation_options,
            check_intent=check_intent, images=images, timeout=timeout,
            think=think, thinking_sink=thinking_sink)
    finally:
        _release_model(model)


def _ollama_chat_stream_impl(model, history, message, cancel_event=None, diagnostics=None, generation_options=None, check_intent=True, images=None, timeout=180, think=None, thinking_sink=None):
    """Yield real text fragments from Ollama's streaming chat API.

    Disconnecting the response when ``cancel_event`` is set stops receiving
    the current generation. The partial response is deliberately not saved by
    the UI layer.
    """
    if check_intent and not images:
        from core.intent_recognizer import classify_social_intent
        social = classify_social_intent(message, history)
        if social is not None:
            metrics = {
                "model": "MarwanAI (Lokaal)",
                "backend": "Conversation Intelligence (geen model)",
                "context_size": 0,
                "estimated_prompt_tokens": 0,
                "history_messages": 0,
                "prompt_tokens": 0,
                "prompt_seconds": 0.0,
                "generation_tokens": len(social.response.split()),
                "generation_seconds": 0.001,
                "load_seconds": 0.0,
                "total_seconds": 0.001,
                "time_to_first_token_seconds": 0.001,
                "generation_tokens_per_second": "onmiddellijk",
            }
            with _diagnostics_lock:
                _last_diagnostics[model] = metrics
            if diagnostics is not None:
                diagnostics.clear()
                diagnostics.update(metrics)
            log("social_intent_stream_completed", intent=social.intent.value, model=model)
            yield social.response
            return

    text = _validate_chat_request(model, history, message)
    payload, profile = _ollama_payload(model, history, text, stream=True, generation_options=generation_options, images=images, think=think)
    request = Request("http://127.0.0.1:11434/api/chat", data=payload,
                      headers={"Content-Type": "application/json", "User-Agent": "MarwanaOS-AI-Lab"}, method="POST")
    accumulated = []
    try:
        with urlopen(request, timeout=timeout) as response:
            for raw_line in response:
                if cancel_event and cancel_event.is_set():
                    response.close()
                    return
                if not raw_line.strip():
                    continue
                try:
                    event = json.loads(raw_line.decode("utf-8"))
                except (UnicodeError, json.JSONDecodeError) as error:
                    raise RuntimeError("Ongeldig streamingantwoord van Ollama.") from error
                msg = event.get("message") or {}
                # Ollama streams reasoning in a separate `thinking` field
                # (verified live on qwen3). Forward it to the optional sink —
                # never into the content stream and never into session data.
                thinking = msg.get("thinking") or ""
                if thinking and thinking_sink is not None:
                    try:
                        thinking_sink(thinking)
                    except Exception:
                        pass
                fragment = msg.get("content", "")
                if fragment:
                    accumulated.append(fragment)
                    yield fragment
                if event.get("done"):
                    metrics = _metrics_from_event(model, profile, event)
                    full_answer = "".join(accumulated)
                    try:
                        from core.math_verifier import verify_math_response, VerificationStatus
                        math_result = verify_math_response(text, full_answer)
                        if math_result:
                            metrics["math_verifier"] = math_result.to_diagnostics_string()
                            metrics["math_verifier_status"] = math_result.status.value
                            if math_result.status == VerificationStatus.INCORRECT:
                                correction_badge = (
                                    f"\n\n---\n> **Math Verifier (Correctie):** "
                                    f"Onafhankelijke controle toont een afwijking. "
                                    f"Verwacht: **{math_result.expected}** (gevonden: {math_result.found}). "
                                    f"{math_result.details}"
                                )
                                yield correction_badge
                            elif math_result.status == VerificationStatus.VERIFIED:
                                badge = (
                                    f"\n\n---\n> **Math Verifier:** ✓ "
                                    f"Onafhankelijk gecontroleerd ({math_result.topic}: {math_result.expected})."
                                )
                                yield badge
                    except Exception:
                        pass
                    with _diagnostics_lock:
                        _last_diagnostics[model] = metrics
                    if diagnostics is not None:
                        diagnostics.clear()
                        diagnostics.update(metrics)
                    log("chat_stream_completed", model=model)
                    return
        # De HTTP-stream sloot zonder done:true — afgebroken.Verder
        # alleen reachable als de provider de verbinding mids-generatie
        # doubt; een halve antwoord mag NOOIT als compleet teller.
        if cancel_event and cancel_event.is_set():
            return
        raise RuntimeError(
            "Het antwoord van Ollama eindigde voortijdig zonder "
            "voltooiingssignaal; de onvolledige tekst is niet als "
            "compleet antwoord gepresenteerd.")
    except HTTPError as error:
        raise RuntimeError(f"Ollama kon het bericht niet verwerken ({error.code}).") from error
    except URLError as error:
        raise RuntimeError("De verbinding met Ollama is tijdens het antwoord verbroken.") from error
    except OSError as error:
        if cancel_event and cancel_event.is_set():
            return
        raise RuntimeError(f"Ollama-fout: {error}") from error



def stage_download(identifier, source_url, sha256=None):
    """Create a manifest only; actual download needs an explicit future action."""
    entry = next((x for x in catalog() if x.get("identifier") == identifier), None)
    if not entry or not entry.get("approved"):
        raise PermissionError("Deze kandidaat is niet door de gebruiker goedgekeurd.")
    manifest = {"identifier": identifier, "url": source_url, "sha256": sha256 or "", "state": "awaiting_explicit_download_approval"}
    path = DOWNLOAD_DIR / (hashlib.sha256(identifier.encode()).hexdigest() + ".json")
    _write(path, manifest); log("download_staged", identifier=identifier); return path


def record_evaluation(result):
    """Store externally measured results; this function cannot run a model."""
    required = {"candidate", "correctness", "error_rate", "latency_ms", "memory_mb", "hardware_compatible"}
    missing = required - set(result)
    if missing: raise ValueError("Ontbrekende evaluatievelden: " + ", ".join(sorted(missing)))
    entries = _read(RESULT_FILE, []); entries.append({"at": datetime.now(timezone.utc).isoformat(), **result}); _write(RESULT_FILE, entries); log("evaluation_recorded", candidate=result["candidate"])


def evaluation_results(): return _read(RESULT_FILE, [])
