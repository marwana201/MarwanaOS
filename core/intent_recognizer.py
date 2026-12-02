"""Lightweight, local conversation intelligence for MarwanAI.

Provides deterministic, offline social intent recognition prior to calling Ollama.
Substantive, mathematical, technical or ambiguous queries are NEVER intercepted
and are always passed through to the model runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
import unicodedata


class SocialIntent(str, Enum):
    GREETING = "greeting"
    THANKS = "thanks"
    FAREWELL = "farewell"
    CONFIRMATION = "confirmation"
    APOLOGY = "apology"
    COMPLIMENT = "compliment"
    STATUS_QUERY = "status_query"
    IDENTITY_QUERY = "identity_query"
    CREATOR_QUERY = "creator_query"
    CASUAL_CHAT = "casual_chat"
    HUMOR = "humor"


@dataclass(frozen=True)
class IntentMatch:
    intent: SocialIntent
    confidence: float
    response: str


# Substantive trigger terms that indicate real question/instruction content.
# If ANY of these appear in any sentence, the input must NOT be treated as purely social.
_SUBSTANTIVE_TERMS = {
    # Mathematics & calculations
    "bereken", "berekenen", "berekening", "reken", "rekenen", "som", "integraal", "integreren",
    "integreer", "differentieer", "differentiëren", "afgeleide", "primitieve", "oppervlakte",
    "snijpunt", "snijpunten", "kromme", "krommen", "grafiek", "grafieken", "asymptoot",
    "functie", "functies", "formule", "formules", "vergelijking", "vergelijkingen",
    "kwadraat", "wortel", "breuk", "breuken", "machten", "matrix", "vector", "procent",
    "procenten", "gemiddelde", "kansrekening", "statistiek", "stelling", "bewijs",
    "vereenvoudig", "ontbind", "los op", "oplossen", "uitwerken", "waarde",
    
    # Programming & technology
    "python", "code", "coderen", "script", "programmeer", "programmeren", "bug", "error",
    "fout", "exception", "traceback", "tkinter", "customtkinter", "import", "class", "def",
    "functie", "variabele", "terminal", "shell", "powershell", "git", "github", "ollama",
    "model", "hardware", "cpu", "gpu", "ram", "arm64", "windows", "bestand", "folder",
    "directory", "json", "api", "pip", "spec", "maropp",
    
    # Question / task triggers
    "waarom", "waardoor", "uitleg", "uitleggen", "leg uit", "beschrijf", "analyseer",
    "vergelijk", "adviseer", "bedenk", "schrijf", "herschrijf", "vertaal", "vertalen",
    "zoek", "zoeken", "samenvatting", "samenvatten", "vat samen", "help me met", "hoe werkt",
    "hoe moet", "hoe kan", "hoe bereken", "hoe maak", "kun je", "kan je", "zou je", "wil je",
    "wat is", "wat zijn", "wat betekent", "welke", "wie was", "wanneer", "hoeveel",
    "geef", "oefening", "oefeningen", "opdracht", "opdrachten", "vraag", "vragen",
    "voorbeeld", "voorbeelden", "toets", "huiswerk", "bedoelde",
    
    # Logical connectors introducing substantive subordinate clauses
    "maar", "want", "omdat", "hoewel", "terwijl", "echter", "behalve", "zodat",
}

# Math symbols and operators that never occur in purely social chatter.
_MATH_SYMBOLS_PATTERN = re.compile(
    r"[+\-*/^=><±≤≥≠≈√∫∑∏%\\_~`\[\]{}|]"
    r"|\b[xyzabc]\s*[\^=]"
    r"|\bf\s*\([xX]\)"
    r"|\bg\s*\([xX]\)"
    r"|\bd[xy]\b"
    r"|\b\d+\s*[\+\-\*/\^]\s*\d+"
)

_GREETING_PREFIX_RE = re.compile(
    r"^(?:hallo|hoi|hey|heey|hee|hi|goedemorgen|goeiemorgen|goedemiddag|goeiemiddag|goedenavond|goenavond|goeiedag|goedendag|dag|ha|morguh)\s+",
    re.IGNORECASE
)


def _normalize_text(text: str) -> str:
    """Normalize diacritics, whitespace, and punctuation for robust matching."""
    text = unicodedata.normalize("NFKD", text)
    # Remove emojis and non-ascii graphic symbols while keeping dutch characters
    text = re.sub(r"[^\w\s\-\'.,!?]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def has_substantive_content(text: str) -> bool:
    """Determine whether text contains substantive mathematical, technical, or task-oriented content.

    If true, the message MUST be directed to the language model or math engine.
    """
    if not text or not text.strip():
        return False

    raw_text = text.strip()
    norm = _normalize_text(raw_text)

    # 1. Any mathematical symbol / formula check
    if _MATH_SYMBOLS_PATTERN.search(raw_text):
        return True

    # 1b. Exemption for common apology phrases
    stripped = re.sub(r"[^\w\s]", "", norm).strip()
    if stripped in {"mijn fout", "sorry mijn fout", "het is mijn fout", "oeps mijn fout"}:
        return False

    # 2. Backticks or code snippet indication
    if "`" in raw_text or "def " in raw_text or "class " in raw_text or "import " in raw_text:
        return True

    # 3. Length threshold: purely social messages are brief. Long messages (> 18 words)
    # almost always contain problem descriptions or instructions.
    words = norm.split()
    if len(words) > 18:
        return True

    # 4. Token-level substantive keyword check
    clean_words = [re.sub(r"^[^\w]+|[^\w]+$", "", w) for w in words]
    clean_words = [w for w in clean_words if w]

    for word in clean_words:
        if word in _SUBSTANTIVE_TERMS:
            return True

    # 5. Question check:
    # If the text has a question mark, verify that it isn't JUST a status/identity/social query.
    if "?" in raw_text:
        pure_social_questions = {
            "hoe gaat het", "hoe is het", "alles goed", "hoe maakt u het", "hoe staat het ermee",
            "hoe gaat ie", "hoe is het ermee",
            "wie ben jij", "wie ben je", "wat ben jij", "wat ben je", "wat kun je", "wat kan je",
            "wat is je naam", "wie ben je eigenlijk", "stel jezelf voor", "wat is marwanaos",
            "wie is marwana ai", "wie is marwanai", "wie heeft jou gemaakt", "wie is je maker", "wie is jouw maker",
            "wie is marwana20", "wie is marwan meftah", "door wie ben je gemaakt",
            "wat doe je", "wat ben je aan het doen", "ben je er", "ben je er nog",
            "ken je een grap", "ken je een mop", "vertel een mop", "vertel een grap", "heb je een grap"
        }
        # Strip greeting prefix if present, e.g. "hoi, hoe gaat het?" -> "hoe gaat het?"
        without_greeting = _GREETING_PREFIX_RE.sub("", stripped)
        is_social_q = (
            any(stripped.startswith(q) or stripped == q for q in pure_social_questions)
            or any(without_greeting.startswith(q) or without_greeting == q for q in pure_social_questions)
        )
        if not is_social_q:
            return True

    # 6. Two-clause check: e.g. "Bedankt, maar..." or "Hoi, kun je..."
    clauses = re.split(r"[,;!.]+", norm)
    clauses = [c.strip() for c in clauses if c.strip()]
    if len(clauses) > 1:
        for clause in clauses:
            clause_words = [re.sub(r"^[^\w]+|[^\w]+$", "", w) for w in clause.split()]
            if any(w in _SUBSTANTIVE_TERMS for w in clause_words):
                return True

    return False


# Response catalogues: natural, friendly, non-robotic Dutch, without fake human feelings
# and without unsolicited follow-up questionnaires.
_RESPONSES = {
    SocialIntent.GREETING: (
        "Hallo! Goed je te zien. Waar kan ik je vandaag mee helpen in MarwanaOS?",
        "Hoi! Fijn dat je er bent. Waar kan ik je vandaag mee van dienst zijn?",
        "Hé! Welkom. Waar gaan we vandaag mee aan de slag?",
        "Goedendag! Stel gerust je vraag over wiskunde, programmeren of het systeem.",
    ),
    SocialIntent.THANKS: (
        "Graag gedaan! Fijn dat ik kon helpen.",
        "Geen dank! Als je nog een vraag hebt, sta ik voor je klaar.",
        "Met alle plezier geholpen!",
    ),
    SocialIntent.FAREWELL: (
        "Tot ziens en een fijne dag gewenst!",
        "Dag! Succes en tot een volgende keer in MarwanaOS.",
        "Tot later! Aarzel niet om weer een bericht te sturen als je iets nodig hebt.",
    ),
    SocialIntent.CONFIRMATION: (
        "Prima, fijn dat het duidelijk is!",
        "Uitstekend. Laat gerust weten als je verder wilt gaan.",
        "Mooi zo! Ik sta klaar voor een eventuele volgende vraag.",
    ),
    SocialIntent.APOLOGY: (
        "Geen enkel probleem hoor, dat kan gebeuren!",
        "Maakt helemaal niets uit. Waar kan ik je mee helpen?",
        "Geen excuses nodig, alles is in orde.",
    ),
    SocialIntent.COMPLIMENT: (
        "Dank je wel voor het compliment! Fijn dat het antwoord nuttig was.",
        "Dank je! Ik doe mijn best om helder, nauwkeurig en behulpzaam te blijven.",
        "Veel dank! Mooi om te horen dat het heeft geholpen.",
    ),
    SocialIntent.STATUS_QUERY: (
        "Met mij gaat alles uitstekend! Mijn algoritmes draaien soepel en alle systemen functioneren naar behoren. Hoe is het met jou?",
        "Hier draait alles als een zonnetje binnen MarwanaOS en ik sta paraat! Waar ben jij vandaag mee bezig?",
        "Mijn systemen functioneren uitstekend en ik sta paraat! Hoe gaat het met jou?",
    ),
    SocialIntent.IDENTITY_QUERY: (
        "Ik ben MarwanAI, de officiële lokale AI-assistent van MarwanaOS, ontwikkeld door Marwan Meftah (Marwana20). "
        "Ik help je lokaal en privé met wiskunde, programmeren en dagelijkse taken binnen dit besturingssysteem.",
        "Aangenaam! Ik ben MarwanAI, gebouwd door Marwan Meftah (Marwana20) speciaal voor MarwanaOS. "
        "Ik werk 100% lokaal op jouw machine om je berekeningen, code en vragen privé te houden.",
    ),
    SocialIntent.CREATOR_QUERY: (
        "Ik ben ontwikkeld door Marwan Meftah, online ook bekend als Marwana20. "
        "Hij heeft MarwanaOS en mijn assistent-architectuur ontworpen en gebouwd.",
        "Mijn maker is Marwan Meftah (Marwana20), de ontwikkelaar en eigenaar van het MarwanaOS-project.",
    ),
    SocialIntent.CASUAL_CHAT: (
        "Verveling is de geboorteplek van creativiteit! Zullen we een wiskundig vraagstuk kraken, een algoritme schrijven of wil je een goede mop horen?",
        "Ik zit hier paraat in het geheugen! Noem een onderwerp dat je boeit of daag me uit met een code- of rekenopgave.",
        "Geen paniek, we gaan de tijd nuttig verdrijven! Waar heb je zin in: programmeren, wiskunde of even een luchtig gesprek?",
    ),
    SocialIntent.HUMOR: (
        "Waarom houden programmeurs niet van de natuur? Er zitten te veel bugs in! 😄",
        "Er zijn 10 soorten mensen op de wereld: zij die binair begrijpen en zij die dat niet doen.",
        "Waarom was het wiskundeboek zo verdrietig? Het had te veel problemen. 📘",
        "Een SQL-query loopt een café binnen, stapt naar twee tafels en vraagt: 'Mag ik erbij komen (JOIN)?'",
        "Wat zei de ene integraal tegen de andere? 'Ik voel me vandaag een beetje begrensd!'",
    ),
}


# Intent regex patterns (tested against normalized, punctuation-stripped strings)
_PATTERNS = [
    (
        SocialIntent.CREATOR_QUERY,
        re.compile(
            r"^(?:(?:hallo|hoi|hey|heey|hee|hi|dag)\s+)?"
            r"(?:wie\s+heeft\s+jou\s+gemaakt"
            r"|wie\s+is\s+(?:jouw|je)\s+maker"
            r"|wie\s+is\s+marwan\s+meftah"
            r"|wie\s+is\s+marwana20"
            r"|door\s+wie\s+ben\s+je\s+gemaakt"
            r"|wie\s+heeft\s+marwanaos\s+gemaakt)$"
        )
    ),
    (
        SocialIntent.HUMOR,
        re.compile(
            r"^(?:(?:hallo|hoi|hey|dag)\s+)?"
            r"(?:vertel\s+(?:eens\s+)?(?:een\s+)?(?:mop|grap(?:je)?)"
            r"|ken\s+je\s+een\s+(?:mop|grap(?:je)?)"
            r"|heb\s+je\s+(?:een\s+)?grap"
            r"|maak\s+een\s+grap"
            r"|vertel\s+(?:een\s+)?mop)$"
        )
    ),
    (
        SocialIntent.CASUAL_CHAT,
        re.compile(
            r"^(?:(?:hallo|hoi|hey|dag)\s+)?"
            r"(?:ik\s+verveel\s+me"
            r"|verveel\s+me"
            r"|wat\s+ben\s+je\s+aan\s+het\s+doen"
            r"|wat\s+doe\s+je(?:\s+nu)?"
            r"|vertel\s+(?:eens\s+)?wat\s+leuks"
            r"|ben\s+je\s+er(?:\s+nog)?"
            r"|praat\s+met\s+me)$"
        )
    ),
    (
        SocialIntent.STATUS_QUERY,
        re.compile(
            r"^(?:(?:hallo|hoi|hey|heey|hee|hi|goedemorgen|goeiemorgen|goedemiddag|goedenavond|dag)\s+)?"
            r"(?:hoe\s+gaat\s+het"
            r"|hoe\s+is\s+het"
            r"|alles\s+goed"
            r"|hoe\s+maakt\s+u\s+het"
            r"|hoe\s+staat\s+het\s+ermee"
            r"|hoe\s+gaat\s+ie)"
            r"(?:\s+(?:met\s+(?:jou|je|u)|ermee|vandaag))?"
            r"(?:\s+(?:met\s+jou|met\s+je|vandaag))?$"
        )
    ),
    (
        SocialIntent.IDENTITY_QUERY,
        re.compile(
            r"^(?:(?:hallo|hoi|hey|heey|hee|hi|goedemorgen|dag)\s+)?"
            r"(?:wie\s+ben\s+(?:jij|je)"
            r"|wat\s+ben\s+(?:jij|je)"
            r"|wat\s+kun\s+(?:jij|je)"
            r"|wat\s+kan\s+(?:jij|je)"
            r"|stel\s+jezelf\s+(?:eens\s+)?voor"
            r"|vertel\s+(?:eens\s+)?wie\s+je\s+bent"
            r"|wat\s+is\s+je\s+naam"
            r"|wat\s+is\s+marwanaos"
            r"|wie\s+is\s+marwana\s*ai)"
            r"(?:\s+(?:eigenlijk|allemaal|precies))?$"
        )
    ),
    (
        SocialIntent.GREETING,
        re.compile(
            r"^(?:hallo|hoi|hey|heey|heyy|hee|hi|goedemorgen|goeiemorgen|goedemiddag|goeiemiddag"
            r"|goedenavond|goenavond|goeiedag|goedendag|dag|ha|morguh|goede\s+morgen"
            r"|goede\s+middag|goede\s+avond)"
            r"(?:\s+(?:daar|marwana|marwana\s*ai|allemaal|vriend))?$"
        )
    ),
    (
        SocialIntent.THANKS,
        re.compile(
            r"^(?:bedankt|dankjewel|dankje|dank\s*je\s*wel|dank\s*u|dank\s*u\s*wel"
            r"|hartelijk\s+dank|super\s+bedankt|enorm\s+bedankt|veel\s+dank"
            r"|thanks|thx|thank\s*you)"
            r"(?:\s+(?:hoor|wel|marwana|zeer))?$"
        )
    ),
    (
        SocialIntent.FAREWELL,
        re.compile(
            r"^(?:doei|dag|dag\s+dag|tot\s+ziens|tot\s+later|tot\s+morgen|tot\s+snel"
            r"|fijne\s+dag(?:\s+nog)?|fijne\s+avond(?:\s+nog)?|prettige\s+dag|prettige\s+avond"
            r"|bye|bye\s+bye|vaarwel|see\s+you)(?:\s+marwana)?$"
        )
    ),
    (
        SocialIntent.CONFIRMATION,
        re.compile(
            r"^(?:oke|ok|oké|okee|is\s+goed|prima|top|akkoord|klopt|precies|helder"
            r"|begrepen|gezien|in\s+orde|perfect|mooi\s+zo|fijn|prima\s+zo|goed\s+zo"
            r"|helemaal\s+goed|duidelijk|top(?:\s+dankje)?)$"
        )
    ),
    (
        SocialIntent.APOLOGY,
        re.compile(
            r"^(?:sorry|het\s+spijt\s+me|excuses|mijn\s+excuses|pardon|mijn\s+fout|oeps)(?:\s+hoor)?$"
        )
    ),
    (
        SocialIntent.COMPLIMENT,
        re.compile(
            r"^(?:goed\s+gedaan|knap\s+werk|wat\s+slim|je\s+bent\s+geweldig|fijn\s+geholpen"
            r"|super\s+werk|topper|geweldig\s+gedaan|heel\s+fijn\s+geholpen|uitstekend\s+gedaan"
            r"|held|helder\s+uitgelegd|goed\s+bezig)$"
        )
    ),
]


def classify_social_intent(text: str, history: list | None = None) -> IntentMatch | None:
    """Classify user text as a pure social interaction, or return None.

    CRITICAL SAFETY PRINCIPLE:
    If there is ANY doubt or if substantive keywords/symbols exist,
    this function returns None so Ollama processes the query.
    """
    if not text or not text.strip():
        return None

    raw_text = text.strip()

    # Step 1: Reject any input with substantive keywords, math, or complex structures
    if has_substantive_content(raw_text):
        return None

    # Step 2: Normalize string for pattern evaluation
    norm = _normalize_text(raw_text)
    # Remove all punctuation for pure pattern matching
    stripped = re.sub(r"[^\w\s]", "", norm).strip()
    if not stripped:
        return None

    # Step 3: Match against strict social patterns
    for intent, pattern in _PATTERNS:
        if pattern.match(stripped):
            options = _RESPONSES[intent]
            index = len(raw_text) % len(options)
            response = options[index]
            return IntentMatch(intent=intent, confidence=0.98, response=response)

    return None
