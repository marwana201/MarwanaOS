"""G4.4 — Context Intelligence & Educational Awareness.

Deterministische, lichtgewicht contextlaag bovenop G4.1–G4.3.
Begrijpt *waarom* en *voor wie* een vraag wordt gesteld — niet
alleen *wat* er gevraagd wordt.

Bronnen (hoge → lage prioriteit, zie ``_SOURCE_PRIORITY``):

1. ``current_message``  — expliciete info in de huidige vraag;
   wint altijd van oudere context.
2. ``app_context``      — expliciet beschikbaar applicatiecontext
   (alleen wat de aanroeper echt heeft; nooit verzonnen).
3. ``conversation``     — relevante context uit eerdere berichten,
   alleen wanneer de huidige vraag ernaar verwijst of de info
   mist die de referent understandable maakt.

Privacy: contextselectie is per-request, in-memory, en bevat
nooit berichtinhoud — alleen veldwaarden en provenance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CONTEXT_VERSION = "1.0"

_SOURCE_PRIORITY = {
    "current_message": 3,
    "app_context": 2,
    "conversation": 1,
}

def _rx(pattern: str) -> "re.Pattern":
    return re.compile(pattern, re.IGNORECASE)


_TOPIC_PATTERNS = {
    "getallen_en_bewerkingen": _rx(
        r"\b(getallen|bewerkingen|optellen|aftrekken|"
        r"vermenigvuldigen|delen|tafels?|hoofdrekenen|"
        r"natuurlijke\s+getallen|decimale\s+getallen|"
        r"negative\s+getallen|breuk\s+en\s+procent)\b"),
    "breuken": _rx(
        r"\b(breuk\w*|fraction\w*|teller|noemer|"
        r"equivalente\s+breuk\w*|vervangende\s+breuk\w*)\b"),
    "procenten": _rx(
        r"\b(procent\w*|percentage|korting|rente|btw|"
        r"percent\w*)\b"),
    "verhoudingen": _rx(
        r"\b(verhouding\w*|ratio|schaal|schaalberekening|"
        r"eenheid\w*|km/h|m/s)\b"),
    "algebra": _rx(
        r"\b(algebra|variabele\w*|onbekende\w*|"
        r"uitwerken|haakjes|factoriz\w+|distributief)\b"),
    "vergelijkingen": _rx(
        r"\b(vergelijking\w*|equation\w*|ongelijkheid\w*|"
        r"stelsels?|lineaire\s+vergelijking\w*|"
        r"kwadratische\s+vergelijking\w*)\b"),
    "functies": _rx(
        r"\b(functie\w*|function\w*|grafiek\w*|graph\w*|"
        r"lineair\w*\s+verband\w*|"
        r"parabool|hyperbool|exponenti\w*|lineaire\s+functie\w*|"
        r"kwadratische\s+functie\w*)\b"),
    "meetkunde": _rx(
        r"\b(meetkunde|meetkundige|geometry|geometric\w*|"
        r"cirkel\w*|driehoek\w*|vierkant\w*|rechthoek\w*|"
        r"pythagoras|constructie|hoek\w*|oppervlakte|"
        r"inhoud|omtrek|volume|straal|diameter|congruent|"
        r"gelijkvormig)\b"),
    "statistiek": _rx(
        r"\b(statistiek\w*|statistisch\w*|dataset|gegevens\w*|"
        r"gemiddelde|mediaan|modus|standaarddeviatie|variantie|"
        r"correlatie|regressie|verdeling|boxplot|histogram|"
        r"centrummaten)\b"),
    "kansrekening": _rx(
        r"\b(kans\w*|probability|toevals\w*|steekproef|"
        r"willekeurig|random|verdeling)\b"),
    "differentiaalrekening": _rx(
        r"\b(afgeleide|differentiaal\w*|afleiden|"
        r"differentiatie|derivative|differentieer)\b"),
    "integraalrekening": _rx(
        r"\b(integraal\w*|integral|integreren|"
        r"primitief|anti-?afgeleide)\b"),
    "limieten": _rx(
        r"\b(limiet\w*|lim\b|gren\w+|convergent\w*|"
        r"oneindig\w*)\b"),
    "logaritmen_en_macht": _rx(
        r"\b(logaritme\w*|log\w*|machtsverheffing|exponent\w*|"
        r"wortel\w*|kwadraat\w*|macht\w*)\b"),
    "rekenkundig_denken": _rx(
        r"\b(redeneren|logica|puzzels?|wiskundig\s+denken|"
        r"bewijzen|bewijs\w*|theorem)\b"),
}

# Order matters: more specific topics before generic ones.
_TOPIC_ORDER = (
    "differentiaalrekening", "integraalrekening", "limieten",
    "vergelijkingen", "functies", "meetkunde", "statistiek",
    "kansrekening", "logaritmen_en_macht", "algebra",
    "procenten", "breuken", "verhoudingen",
    "getallen_en_bewerkingen", "rekenkundig_denken",
)

_OBJECTIVE_PATTERNS = {
    "begrijpen": _rx(r"\b(begrijp\w*|begrip|inzicht|"
                     r"uitleg|leg\s+uit|explain|understand)\b"),
    "toepassen": _rx(r"\b(toepas\w*|toepassen|"
                     r"pas\w*\s+[^.;]{0,20}?\btoe\b|"
                     r"apply|toepassing|gebruik\s+dit|"
                     r"gebruik\s+deze)\b"),
    "herkennen": _rx(r"\b(herken\w*|identificeer\w*|"
                     r"spot\w+|recognize|identify)\b"),
    "berekenen": _rx(r"\b(bereken\w*|reken\s+uit|los\s+op|"
                     r"calculate|compute|solve)\b"),
    "verklaren": _rx(r"\b(verklaar\w*|verklaring|uitleg\s+van|"
                     r"explain|clarify)\b"),
    "bewijzen": _rx(r"\b(bewijs\w*|toon\s+aan|aantonen|"
                    r"prove|proof)\b"),
    "analyseren": _rx(r"\b(analyseer\w*|analyse|onderzoek\w*|"
                      r"analyseer\s+deze|analyze)\b"),
    "vergelijken": _rx(r"\b(vergelijk\w*|compar|"
                       r"tegenover\s+elkaar|versus|vs\.)\b"),
    "evalueren": _rx(r"\b(evalueer\w*|beoordeel\w*|"
                     r"beoordeling|evalueer\s+deze|"
                     r"feedback\s+op|assess)\b"),
}
_OBJECTIVE_ORDER = (
    "bewijzen", "evalueren", "analyseren", "vergelijken",
    "toepassen", "herkennen", "berekenen", "verklaren",
    "begrijpen",
)

_PHASE_PATTERNS = {
    "introductie": _rx(r"\b(introductie|intro|introduceer\w*|"
                       r"start\s+van\s+de\s+les|opening|"
                       r"inleiding)\b"),
    "instructie": _rx(r"\b(instructie|uitleg\s+geven|"
                      r"doceren|presentatie|lesgeven|"
                      r"behandel\w*\s+de\s+stof)\b"),
    "begeleide_inoefening": _rx(
        r"\b(begeleide\s+inoefening|samen\s+oefenen|"
        r"guidance|guided\s+practice|stap\s*voor\s*stap)\b"),
    "zelfstandige_verwerking": _rx(
        r"\b(zelfstandige\s+verwerking|zelfstandig\s+werken|"
        r"independent\s+work|huiswerk|verdiepingsopdrachten)\b"),
    "differentiatie": _rx(r"\b(differentiatie|gedifferentieerd\w*|"
                          r"verschillende\s+niveaus|"
                          r"sterke\s+en\s+zwakke)\b"),
    "evaluatie": _rx(r"\b(evaluatie|toets\w*|examen|tentamen|"
                      r"beoordeling|cijfer\w*|assessment)\b"),
    "afsluiting": _rx(r"\b(afsluiting|slot\s+van\s+de\s+les|"
                      r"reflectie|napraatje|closing)\b"),
    "remediëring": _rx(r"\b(remediëring\w*|remediering\w*|"
                       r"interventie\w*|extra\s+oefening\s+voor|"
                       r"tekortkoming\w*|zwakke\s+leerlingen)\b"),
}
_INTENT_PATTERNS = {
    "nieuwe_stof_introductie": _rx(
        r"\b(introduceer\w*|nieuwe\s+stof|nieuw\s+onderwerp|"
        r"starten\s+met)\b"),
    "begrip_verdiepen": _rx(
        r"\b(verdiep\w*|dieper\s+ingaan|verder\s+bespreken|"
        r"aanscherpen|versterk\w*)\b"),
    "oefenen": _rx(r"\b(oefen\w*|oefening\w*|practice|"
                   r"repetitie|inuffening)\b"),
    "controleren": _rx(r"\b(controleer\w*|check\w*|"
                       r"controleer\s+deze|verifieer\w*)\b"),
    "toetsen": _rx(r"\b(toets\w*|examen|tentamen|"
                   r"test\s+mijn|toetsvoorbereiding)\b"),
    "remediëren": _rx(r"\b(remedieer\w*|remediëren|"
                      r"remediëring\w*|interventie\w*|"
                      r"herstel\w*)\b"),
    "uitdagen": _rx(r"\b(uitdag\w*|daag\w*[^.;]{0,40}?\s+uit\b|"
                    r"challenge|verdiepingsvraag\w*|"
                    r"extra\s+moeilijk)\b"),
    "differentiëren": _rx(r"\b(differentieer\w*|"
                           r"gedifferentieerd\w*|"
                           r"verschillende\s+niveaus)\b"),
}

# Deictic references — current message points back into history.
_DEICTIC_RE = _rx(
    r"\b(daar|daarbij|daarvoor|daarop|hier|hiervoor|"
    r"deze\s+(les|opdracht|som|toets|vraag|opgave|stof|"
    r"uitleg|methode)|dit\s+(onderwerp|hoofdstuk|thema)|"
    r"die\s+(les|opdracht|som|toets|vraag|opgave|stof|"
    r"uitleg|methode)|dat\s+(onderwerp|hoofdstuk|thema)|"
    r"de\s+(vorige|laatste|eerste)\s+(les|opdracht|som|"
    r"toets|vraag|opgave)|"
    r"dezelfde\s+(les|opdracht|stof|methode)|"
    r"mijn\s+(klas|leerlingen|groep|les|toets|leerjaar|"
    r"niveau|klassen)|onze\s+(klas|leerlingen|groep|les)|"
    r"de\s+klas|deze\s+groep|hun\s+les|hun\s+klas|"
    r"previous|earlier|same\s+(lesson|task|topic))\b")

# Explicit audience mentions.
_AUDIENCE_PATTERNS = {
    "students": _rx(
        r"\b(voor\s+(de\s+)?leerlingen|aan\s+(de\s+)?leerlingen|"
        r"voor\s+(mijn\s+)?klas|voor\s+(de\s+)?groep|"
        r"deze\s+leerlingen|mijn\s+leerlingen|"
        r"mijn\s+(?:[\w-]+\s+){0,3}[\w-]*leerlingen|"
        r"onze\s+(?:[\w-]+\s+){0,3}[\w-]*leerlingen|"
        r"voor\s+(de\s+)?klas|aan\s+havo|aan\s+vwo|"
        r"voor\s+havo|voor\s+vwo|voor\s+vmbo|voor\s+mbo|"
        r"students|pupils|learners|class\s+of)\b"),
    "teachers": _rx(
        r"\b(voor\s+(de\s+)?docenten|voor\s+collega'?s|"
        r"als\s+collega|voor\s+leraren|teachers|"
        r"colleagues|fellow\s+teachers)\b"),
    "parents": _rx(
        r"\b(voor\s+(de\s+)?ouders|aan\s+ouders|parents|"
        r"moeders|vaders)\b"),
    "general_public": _rx(
        r"\b(voor\s+iedereen|voor\s+algemeen|publiek|"
        r"general\s+audience|everyone)\b"),
}

_ROLE_PATTERNS = {
    "teacher": _rx(
        r"\b(ik\s+ben\s+(een\s+)?docent|ik\s+ben\s+(een\s+)?"
        r"leraar|als\s+docent|als\s+leraar|"
        r"mijn\s+leerlingen|mijn\s+klas|"
        r"ik\s+geef\s+les|i\s+am\s+a\s+teacher|"
        r"i\s+teach|my\s+students|my\s+class)\b"),
    "student": _rx(
        r"\b(ik\s+ben\s+(een\s+)?leerling|ik\s+ben\s+student|"
        r"als\s+leerling|als\s+student|"
        r"i\s+am\s+a\s+student|i\s+am\s+a\s+pupil)\b"),
    "parent": _rx(
        r"\b(ik\s+ben\s+(een\s+)?ouder|als\s+ouder|"
        r"moeder\s+van|vader\s+van|"
        r"i\s+am\s+a\s+parent)\b"),
}

_LEVEL_RE = _rx(
    r"\b(havo|vwo|vmbo(?:-?[tbk])?|mbo(?:\s+niveau\s*\d)?|"
    r"basisschool|basisonderwijs|primary\s+school|"
    r"secondary\s+school|high\s+school|college|university|"
    r"universiteit|hbo|wo)\b")

_YEAR_RE = _rx(
    r"\b(havo|vwo|vmbo(?:-?[tbk])?|mbo(?:\s+niveau)?)\s*"
    r"(\d{1,2}|eerste|tweede|derde|vierde|vijfde|"
    r"zesde|zevende|achtste|negende|tiende)\b|"
    r"\bgroep\s*(\d{1,2})\b|\bleerjaar\s*(\d{1,2})\b|"
    r"\bklas\s*(\d{1,2})\b|\bgrade\s*(\d{1,2})\b|"
    r"\byear\s*(\d{1,2})\b")

# Prior-knowledge cues: a clause around a knowledge verb, kept only
# when it refers to learners/class/prerequisites — never the user's
# own offhand "ik kan dit al".
_PK_CLAUSE_RE = _rx(
    r"[^.;!?\n]{0,80}?\b(?:kenne[nm]?|beheers\w+|behandeld|"
    r"geleerd|gedaan\s+met|bekend\s+met|vertrouwd\s+met|"
    r"kunnen\s+al|weten\s+al|heeft\s+eerder|"
    r"hebben\s+eerder|voorkennis|prerequisite)\b"
    r"[^.;!?\n]{0,80}")
_PK_ACTOR_RE = _rx(
    r"\b(leerlingen?|leerling|klas|groep|ze\b|deze\s+leerlingen|"
    r"mijn\s+leerlingen|onze\s+leerlingen|hun\b|de\s+groep|"
    r"voorkennis|prerequisite|students?|pupils?|class)\b")

_DIFFERENTIATION_RE = _rx(
    r"\b(sterke\s+leerlingen|zwakke\s+leerlingen|"
    r"snelle\s+leerlingen|langzame\s+leerlingen|"
    r"leerlingen\s+die\s+(?:sneller|langzamer|"
    r"beter|minder)\s+(?:werken|volgen|begrijpen)|"
    r"op\s+verschillende\s+niveaus|"
    r"passend\s+bij\s+(?:hun|het)\s+niveau|"
    r"strong\s+students|struggling\s+students|"
    r"advanced\s+learners)")

_SUBJECT_RE = _rx(r"\bwiskunde\w*|math\w*|wiskundig\b")

# How far back in the conversation we look for reusable context.
_HISTORY_WINDOW = 12


def _norm(message: str) -> str:
    return re.sub(r"\s+", " ", (message or "").strip().lower())


def _first(patterns: dict, norm: str):
    """Return the canonical key whose pattern matches, by declared
    order (first match wins — callers order specific→generic)."""
    order = list(patterns)
    for key in order:
        if patterns[key].search(norm):
            return key
    return None


@dataclass(frozen=True)
class ContextField:
    """One extracted context value with provenance."""
    value: object
    source: str            # current_message | app_context | conversation
    confidence: float


@dataclass(frozen=True)
class EducationalContext:
    """G4.4 context model — every field may be None/empty.

    ``context_fields`` maps field name → ContextField so provenance
    stays inspectable; unknown stays unknown — nothing is invented.
    """
    user_role: object = None
    audience: object = None
    education_level: object = None
    year_group: object = None
    subject: str = "mathematics"
    topic: object = None
    learning_objective: object = None
    prior_knowledge: tuple = ()
    lesson_phase: object = None
    teaching_intent: object = None
    differentiation_target: object = None
    relevant_context: tuple = ()
    clarification: object = None
    context_fields: dict = field(default_factory=dict)
    confidence: float = 0.0
    is_uncertain: bool = True
    context_version: str = CONTEXT_VERSION


def _extract_level_year(norm: str):
    """Return (level, year_group) from explicit mentions."""
    ym = _YEAR_RE.search(norm)
    year = None
    if ym:
        g = ym.group(2) or ym.group(3) or ym.group(4) \
            or ym.group(5) or ym.group(6)
        if g:
            level_word = (ym.group(1) or "").lower()
            g = _NUM_WORDS.get(g, g)
            year = f"{level_word} {g}".strip() \
                if level_word else g
    lm = _LEVEL_RE.search(norm)
    level = lm.group(0).strip().lower() if lm else None
    if level and "-" not in level:
        level = re.sub(r"\s+", " ", level)
    return level, year


_NUM_WORDS = {
    "eerste": "1", "tweede": "2", "derde": "3", "vierde": "4",
    "vijfde": "5", "zesde": "6", "zevende": "7", "achtste": "8",
    "negende": "9", "tiende": "10",
}


def _extract_prior_knowledge(norm: str) -> tuple:
    """Up to two short prior-knowledge snippets (≤80 chars each).

    Only clauses that mention learners/class/prerequisites are
    kept — the user's own "ik kan dit al" is not classroom context.
    """
    out = []
    for m in _PK_CLAUSE_RE.finditer(norm):
        snippet = re.sub(r"\s+", " ", m.group(0)).strip(
            " ,;:—-")
        snippet = snippet[:80]
        if len(snippet) < 8:
            continue
        if not _PK_ACTOR_RE.search(snippet):
            continue
        if snippet not in out:
            out.append(snippet)
        if len(out) >= 2:
            break
    return tuple(out)


def _extract_message_fields(message: str) -> dict:
    """Extract every supported context field from one message.

    Returns ``{field_name: ContextField}`` with source
    ``current_message`` — used both for the live question and for
    scoring historical turns (re-sourced later).
    """
    norm = _norm(message)
    out = {}
    if not norm:
        return out

    role = _first(_ROLE_PATTERNS, norm)
    if role:
        out["user_role"] = ContextField(role, "current_message", 0.9)

    audience = _first(_AUDIENCE_PATTERNS, norm)
    if audience:
        out["audience"] = ContextField(audience, "current_message", 0.85)

    level, year = _extract_level_year(norm)
    if level:
        out["education_level"] = ContextField(
            level, "current_message", 0.95)
    if year:
        y = re.sub(r"\b(" + "|".join(_NUM_WORDS) + r")\b",
                   lambda m: _NUM_WORDS[m.group(1)], year)
        out["year_group"] = ContextField(
            y, "current_message", 0.9)

    topic = None
    for key in _TOPIC_ORDER:
        if _TOPIC_PATTERNS[key].search(norm):
            topic = key
            break
    if topic:
        out["topic"] = ContextField(topic, "current_message", 0.9)

    objective = _first(_OBJECTIVE_PATTERNS, norm)
    if objective:
        out["learning_objective"] = ContextField(
            objective, "current_message", 0.85)

    phase = _first(_PHASE_PATTERNS, norm)
    if phase:
        out["lesson_phase"] = ContextField(
            phase, "current_message", 0.8)

    intent = _first(_INTENT_PATTERNS, norm)
    if intent:
        out["teaching_intent"] = ContextField(
            intent, "current_message", 0.85)

    pk_snippets = _extract_prior_knowledge(norm)
    if pk_snippets:
        out["prior_knowledge"] = ContextField(
            pk_snippets, "current_message", 0.8)

    diff = _DIFFERENTIATION_RE.search(norm)
    if diff:
        snippet = diff.group(0).strip()[:60]
        out["differentiation_target"] = ContextField(
            snippet, "current_message", 0.8)

    if _SUBJECT_RE.search(norm):
        out["subject"] = ContextField(
            "mathematics", "current_message", 0.95)

    return out


def _field_value(cf: ContextField):
    return cf.value


def _merge(base: dict, extra: dict, *, only_missing: bool = True) -> dict:
    """Merge ContextField dicts respecting source priority."""
    for name, cf in extra.items():
        if name not in base:
            base[name] = cf
            continue
        if not only_missing:
            continue
        cur = base[name]
        if _SOURCE_PRIORITY.get(cf.source, 0) > \
                _SOURCE_PRIORITY.get(cur.source, 0):
            base[name] = cf
    return base


def _needs_context(message: str) -> bool:
    """Does the current message lean on earlier context?"""
    norm = _norm(message)
    if _DEICTIC_RE.search(norm):
        return True
    # Short follow-ups without own topic/level often continue the
    # previous thread ("maak er drie extra bij").
    own_fields = _extract_message_fields(message)
    has_anchor = any(k in own_fields for k in
                     ("topic", "education_level", "year_group",
                      "lesson_phase", "teaching_intent"))
    return not has_anchor and len(norm.split()) <= 15


def _essential_missing(math_task, fields: dict, message: str) -> bool:
    """Decide whether ONE targeted clarification question is
    warranted (G4.4 §8-C). Conservative: only when the missing
    context is *essential* for a pedagogy-design task."""
    if math_task not in ("math_assessment", "math_lesson_design",
                         "math_differentiation", "math_didactics",
                         "math_curriculum"):
        return False
    norm = _norm(message)
    # Deictic class reference without level — the ask literally
    # depends on who "mijn klas" is.
    class_ref = re.search(
        r"\b(mijn\s+klas|de\s+klas|mijn\s+leerlingen|"
        r"onze\s+klas|deze\s+groep|hun\s+les)\b", norm)
    if not class_ref:
        return False
    return "education_level" not in fields \
        and "year_group" not in fields


def _clarification_question(fields: dict) -> str:
    """One targeted Dutch question — never a questionnaire."""
    if "education_level" not in fields and "year_group" not in fields:
        return ("Voor welk niveau of leerjaar is deze opdracht "
                "bedoeld (bijv. havo 2 of vmbo-t 3)?")
    if "education_level" not in fields:
        return "Voor welk onderwijsniveau is dit bedoeld?"
    return "Voor welke groep of welk leerjaar is dit bedoeld?"


def analyze_context(message: str, *,
                    conversation: list | None = None,
                    app_context: dict | None = None,
                    understanding=None,
                    math_profile=None) -> EducationalContext:
    """Build the G4.4 EducationalContext for one request.

    ``conversation`` is an optional list of ``{"role","content"}``
    dicts (oldest→newest); only the trailing ``_HISTORY_WINDOW``
    turns are inspected and only context-relevant fields are
    carried over.
    """
    fields = _extract_message_fields(message)

    # --- Conversation source -------------------------------------
    hist_fields = {}
    relevant_labels = []
    if conversation and _needs_context(message):
        tail = [m for m in conversation
                if isinstance(m, dict)
                and m.get("role") in ("user", "assistant")
                and m.get("content")][- _HISTORY_WINDOW:]
        # Scan backwards over the last few informative user turns:
        # the newest value wins per field, so a recent turn that
        # only carries e.g. a phase doesn't block the earlier turn
        # that carries the topic.
        informative = 0
        for item in reversed(tail):
            if informative >= 3:
                break
            if item.get("role") != "user":
                continue
            hf = _extract_message_fields(str(item.get("content")))
            if not hf:
                continue
            informative += 1
            # Re-source as conversation with lower confidence;
            # first (newest) value per field wins.
            for name, cf in hf.items():
                if name not in hist_fields:
                    hist_fields[name] = ContextField(
                        cf.value, "conversation",
                        min(cf.confidence, 0.75))
                    relevant_labels.append("conversation:" + name)
        _merge(fields, hist_fields)

    # --- App context (lowest explicit source) ----------------------
    if app_context:
        amap = {
            "education_level": "education_level",
            "level": "education_level",
            "year_group": "year_group",
            "topic": "topic",
            "audience": "audience",
            "lesson_phase": "lesson_phase",
            "teaching_intent": "teaching_intent",
            "user_role": "user_role",
            "prior_knowledge": "prior_knowledge",
            "differentiation_target": "differentiation_target",
        }
        for src_key, field_name in amap.items():
            val = app_context.get(src_key)
            if val is None:
                continue
            if field_name == "prior_knowledge" and \
                    not isinstance(val, (list, tuple)):
                val = (str(val)[:80],)
            cf = ContextField(val, "app_context", 0.7)
            if field_name not in fields or \
                    _SOURCE_PRIORITY["app_context"] > \
                    _SOURCE_PRIORITY.get(
                        fields[field_name].source, 0):
                fields[field_name] = cf

    # --- Assemble --------------------------------------------------
    def val(name):
        cf = fields.get(name)
        return _field_value(cf) if cf else None

    topic = val("topic")
    # Topic is also inferable from the G4.2 profile's domain hit.
    if not topic and math_profile is not None:
        edu_ctx = getattr(math_profile, "education_context", None) or {}
        t = edu_ctx.get("topic")
        if t:
            topic = str(t)[:60]

    pk = val("prior_knowledge") or ()
    if isinstance(pk, str):
        pk = (pk,)

    math_task = getattr(math_profile, "math_task", None) \
        if math_profile is not None else None
    clarification = None
    if _essential_missing(math_task, fields, message):
        clarification = _clarification_question(fields)

    # Confidence: coverage of the key dimensions + strongest source.
    key_dims = ("user_role", "audience", "education_level",
                "topic", "learning_objective", "lesson_phase",
                "teaching_intent")
    present = [d for d in key_dims if val(d) is not None]
    coverage = len(present) / len(key_dims)
    src_conf = max(
        (_SOURCE_PRIORITY.get(cf.source, 0)
         for cf in fields.values()), default=0) / 3.0
    confidence = round(0.35 * coverage + 0.45 * src_conf +
                       0.20 * (1.0 if present else 0.0), 3)
    confidence = max(0.0, min(1.0, confidence))

    is_uncertain = confidence < 0.35 or not fields
    # Ambiguous deictic follow-up with no resolved context is
    # inherently uncertain even if a weak field matched.
    if _DEICTIC_RE.search(_norm(message)) and \
            not any(f.source == "conversation" for f in fields.values()) \
            and len(_norm(message).split()) <= 8:
        is_uncertain = True

    return EducationalContext(
        user_role=val("user_role"),
        audience=val("audience"),
        education_level=val("education_level"),
        year_group=val("year_group"),
        subject=(val("subject") or "mathematics"),
        topic=topic,
        learning_objective=val("learning_objective"),
        prior_knowledge=tuple(pk),
        lesson_phase=val("lesson_phase"),
        teaching_intent=val("teaching_intent"),
        differentiation_target=val("differentiation_target"),
        relevant_context=tuple(relevant_labels),
        clarification=clarification,
        context_fields={k: v for k, v in fields.items()},
        confidence=confidence,
        is_uncertain=is_uncertain,
    )


__all__ = [
    "ContextField", "EducationalContext", "analyze_context",
    "CONTEXT_VERSION",
]
