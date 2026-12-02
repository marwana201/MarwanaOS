"""G4.2 — deterministic math-teacher task profiling.

Sits ON TOP of ``core.task_understanding``: given a user message it
decides WHICH kind of mathematics-teaching work is being asked for
(explain, solve, verify, analyse a pupil error, generate exercises,
design a lesson, ...). It never picks a provider or model — that is
the job of ``core.intelligent_routing``.

Fully deterministic: normalisation + weighted regex groups + a small
priority table. No network, no models, no file reads, no state.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

CLASSIFIER_VERSION = "1.0"

# Minimum total score before a subtask may be crowned. Support groups
# weigh 1.2–2.0, so a lone weak hit can never win alone.
_MIN_TASK_SCORE = 2.0

# All recognised math-task profiles. ``None`` is NOT a member: when no
# math context exists the profile reports ``math_task=None``.
MATH_TASKS = (
    "math_explanation",
    "math_problem_solving",
    "math_verification",
    "math_error_analysis",
    "math_misconception",
    "math_exercise_generation",
    "math_assessment",
    "math_differentiation",
    "math_lesson_design",
    "math_didactics",
    "math_visualization",
    "math_geometry",
    "math_statistics",
    "math_curriculum",
)

# Tie-break order when two profiles score equally (lower wins).
# Verification/error-analysis lead: they are the most safety-relevant
# (a wrong "just solve it" loses the pedagogical point).
_PRIORITY = {name: i for i, name in enumerate((
    "math_error_analysis", "math_misconception",
    "math_verification", "math_problem_solving",
    "math_explanation", "math_assessment",
    "math_exercise_generation", "math_differentiation",
    "math_lesson_design", "math_didactics",
    "math_visualization", "math_geometry",
    "math_statistics", "math_curriculum",
))}


@dataclass(frozen=True)
class MathTaskProfile:
    """Stable math-task classification result.

    ``math_task`` is ``None`` when the message shows no mathematics
    context at all — a general question is never forced into a math
    profile. ``education_context`` only contains keys that were
    EXPLICITLY present in the message (level/grade/topic hints);
    missing context is never invented.
    """
    math_task: str | None
    confidence: float
    signals: tuple = field(default_factory=tuple)
    is_ambiguous: bool = False
    classifier_version: str = CLASSIFIER_VERSION
    education_context: dict = field(default_factory=dict)


_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return _WS_RE.sub(" ", text.lower()).strip()


def _rx(*alts: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(alts) + r")\b", re.IGNORECASE)


# ---------------------------------------------------------------------
# Math-context gate: is this message about mathematics at all?
# ---------------------------------------------------------------------

_EQUATION_RE = re.compile(
    r"(\d+\s*[\+\-*/^=]\s*\d+|\b\d+\s*[x×]\s*\d*|"
    r"\b[xyz]\s*=\s*-?\d|\b\d+\s*=\s*\d+\s*[x×a-z]|"
    r"\b\d+(\.\d+)?\s*(km|m|cm|mm|liter|kg|procent|%)\b|"
    r"\b(los op|oplossen|bereken|reken uit|uitwerking)\b)",
    re.IGNORECASE)

# Stems are matched with \w* so Dutch/English plurals and compounds
# ("breuken", "vergelijkingen", "meetkundige") all hit. School-level
# words (havo/vwo/...) are deliberately NOT math signals — they are
# captured in ``education_context`` instead.
_MATH_DOMAIN_RE = _rx(
    r"wiskunde\w*|math\w*|algebra|meetkunde\w*|meetkundige|"
    r"trigonometrie\w*|calculus|"
    r"vergelijking\w*|ongelijkheid\w*|stelsels?|breuk\w*|procent\w*|"
    r"kwadraat\w*|wortel\w*|machtsverheffing\w*|logaritme\w*|"
    r"functie\w*|grafiek\w*|parabool\w*|hyperbool\w*|"
    r"cirkel\w*|driehoek\w*|vierkant\w*|rechthoek\w*|pythagoras\w*|"
    r"oppervlakte|inhoud|omtrek|volume|straal|diameter|"
    r"congruent|gelijkvormig|"
    r"kansrekening\w*|statistiek\w*|statistisch\w*|gemiddelde|"
    r"mediaan|modus|standaarddeviatie|variantie|correlatie|"
    r"regressie|verdeling|boxplot|histogram|dataset|"
    r"lineaire|kwadratische|exponentiele|derdegraads|"
    r"tweedegraads|uitwerking|oplossing|onbekende|variabele|"
    r"coefficient|discriminant|misconcepties?|misconceptions?|"
    r"antwoord|cijfer|"
    r"equation|inequality|fraction\w*|percent\w*|geometry|"
    r"geometric|triangle|circle|square|rectangle|square root|"
    r"logarithm|function|graph|derivative|integral|theorem|"
    r"proof|trigonometry|statistic\w*|linear|quadratic|"
    r"polynomial|mean|median|mode|modes|standard deviation|"
    r"variance|correlation")

# Education-design tasks are pedagogy-shaped: they may fire on a
# school/lesson context even without explicit math vocabulary (a
# "lesplan" or "voorkennis" question is education work either way).
# Content-math tasks (solve/verify/geometry/...) always require real
# math context — a history question never becomes math_problem_solving.
# EXCEPTION: the self-contextualising profiles below, whose strong
# patterns are themselves math-teaching specific (pupil mistakes,
# verification of worked solutions, solving equations) — they may fire
# on a plain school context (learling/student/...) without extra math
# vocabulary.
_SELF_CTX_TASKS = frozenset((
    "math_error_analysis", "math_misconception",
    "math_verification", "math_problem_solving"))

_EDU_TASKS = frozenset((
    "math_assessment", "math_exercise_generation",
    "math_differentiation", "math_lesson_design",
    "math_didactics", "math_curriculum"))

_EDU_CONTEXT_RE = _rx(
    r"les\b|lesuur|lesblok|lesplan|lesontwerp|lesidee|"
    r"lesvoorbereiding|lesmethode|lesstof|lesdoelen|"
    r"toets|examen|tentamen|proefwerk|cijfer|beoordeling|"
    r"leerling\w*|student|pupil|klas\w*|leerjaar|docent|"
    r"leraar|school|onderwijs|lesgev\w*|studie|huiswerk|"
    r"opdracht\w*|opgave\w*|oefening\w*|werkblad|"
    r"differentiatie|nivellering|remediering|verdieping|"
    r"didactiek|pedagogiek|werkvorm\w*|lesstrategie|"
    r"voorkennis|leerdoelen|kerndoelen|eindtermen|"
    r"leerstof|curriculum|leerplan|"
    r"misconcepties?|interventie\w*|remediëring|remediering|"
    r"lesopzet|lesopbouw|lessenreeks|lesreeks|"
    r"lesson|classroom|teaching|homework|assignment|"
    r"worksheet|quiz|exam|student|pupil|grade|"
    r"learning objective|prior knowledge")


def _has_math_context(norm: str, understanding) -> bool:
    """Math relevance: explicit equation or math-domain vocabulary."""
    if _EQUATION_RE.search(norm):
        return True
    if _MATH_DOMAIN_RE.search(norm):
        return True
    if understanding is not None:
        if getattr(understanding, "primary_task", None) == "mathematics":
            return True
    return False


def _has_edu_context(norm: str, understanding) -> bool:
    """School/lesson context — enough for pedagogy-shaped tasks."""
    if _EDU_CONTEXT_RE.search(norm):
        return True
    if understanding is not None:
        primary = getattr(understanding, "primary_task", None)
        if primary in ("education", "mathematics"):
            return True
    return False


# ---------------------------------------------------------------------
# Weighted task profiles
# ---------------------------------------------------------------------

_PATTERNS: dict[str, list[tuple[re.Pattern, float]]] = {
    "math_error_analysis": [
        (_rx(
            r"waar gaat\b[^.?!]{0,40}?\bfout\s+in\b|"
            r"waarom\s+(klopt|werkt)\s+dit\s+niet|"
            r"deze\s+(stap|uitwerking|berekening)\s+klopt\s+niet|"
            r"fout\s+in\s+(deze|mijn|zijn|haar)\s+(uitwerking|"
            r"berekening|antwoord|oplossing)|"
            r"leerling\w*\s+(maakt|heeft|doet)\s+(een\s+)?fout|"
            r"welke\s+fout\s+maakt|"
            r"analyseer\s+(deze\s+)?(leerling\w*\s+)?"
            r"(uitwerking|fout\w*|berekening)|"
            r"wat\s+gaat\s+er\s+mis|"
            r"mist\s+(de\s+)?leerling|"
            r"incorrecte\s+(stap|uitwerking|berekening)|"
            r"where\s+(did|does|is)\s+the\s+(student|pupil|"
            r"learner|mistake|error)|"
            r"what\s+went\s+wrong|"
            r"analyse\s+(this|the)\s+(student|pupil|work|error)|"
            r"spot\s+the\s+mistake"), 4.0),
        (_rx(
            r"\bfout\b|\berror\b|\bmistake\b|\bincorrect\b|"
            r"\bwrong\b|\bniet\s+klopt\b|\bklopt\s+niet\b"), 1.5),
        (_rx(
            r"leerling|leerlingen|student|pupil|kind|"
            r"klas|leerjaar|docent|leraar"), 1.2),
    ],
    "math_misconception": [
        (_rx(
            r"misconcepties?\b|verkeerd\s+begrip|"
            r"meerdere\s+misconcepties|verschillende\s+misconcepties|"
            r"denkt\s+(de\s+)?(leerling|kind|student)\s+dat|"
            r"gelooft\s+(de\s+)?(leerling|kind|student)\s+dat|"
            r"waarom\s+(denkt|gelooft|meent)\s+\w+\s+dat|"
            r"welke\s+(mis)?conceptie|"
            r"typische\s+(fout|misconception)|"
            r"muchvoorkomende\s+fout|"
            r"common\s+misconception|which\s+misconception|"
            r"which\s+mistake|"
            r"why\s+does\s+(the\s+)?(student|pupil|learner)\s+think|"
            r"what\s+misconception"), 4.0),
        (_rx(
            r"denkt\s+dat|gelooft\s+dat|meent\s+dat|"
            r"aannemelijk|veronderstelt\s+dat"), 1.5),
    ],
    "math_verification": [
        (_rx(
            r"controleer\s+(deze|mijn|zijn|haar|de|dit|het)?\s*"
            r"(uitwerking|berekening|antwoord|oplossing|"
            r"resultaat|toets|examen|tentamen|werk)?|"
            r"check\s+(this|my|the|these)?\s*"
            r"(work|answer|solution|calculation|result)?|"
            r"verifieer\s+(deze|mijn|de|dit)?|"
            r"is\s+dit\s+(juist|correct|goed|klopt\s+het)|"
            r"klopt\s+(mijn|deze|dit|het)|"
            r"controleer\s+of|"
            r"beoordeel\s+(deze|mijn|de)\s*(uitwerking|"
            r"antwoord|oplossing)|"
            r"grade\s+(this|the|my)\s+(work|answer|solution)|"
            r"mark\s+(this|the)\s+(work|answer)|"
            r"verify\s+(this|my|the)\s+(answer|calculation|work)"), 4.0),
        (_rx(
            r"juist|correct|goed|foutloos|volledig\s+juist|"
            r"klopt|accurate|right"), 1.5),
        (_rx(
            r"uitwerking|berekening|antwoord|oplossing|"
            r"resultaat|toets|examen|tentamen|cijfer|"
            r"solution|answer|calculation|result|work|"
            r"marking|grading|assessment"), 1.2),
    ],
    "math_problem_solving": [
        (_rx(
            r"los\s+(deze|dit|de|het|mijn)?\s*"
            r"(vergelijking|ongelijkheid|stelsel|opgave|"
            r"probleem|vraag|som|exercitie)?\s*op|"
            r"\blos\b[^.?!]{0,60}?\bop\b|"          # "los 3x+5=20 op"
            r"\b(bereken|reken|bepaal)\w*\b[^.?!]{0,60}?\b(uit|op)\b|"
            r"oplossen\s+van|"
            r"bereken\s+(de|het|deze|dit|mijn)?\s*"
            r"(waarde|uitkomst|resultaat|oppervlakte|inhoud|"
            r"omtrek|lengte|breedte|snelheid|prijs|"
            r"percentage|kans|verhouding)?|"
            r"reken\s+(de|het|deze|dit|mijn)?\s*uit|"
            r"wat\s+is\s+de\s+oplossing|"
            r"geef\s+het\s+antwoord|"
            r"solve\s+(this|the|for)|"
            r"calculate\s+(the|this|a)|"
            r"what\s+is\s+the\s+(answer|solution|value|result)"), 3.5),
        (_rx(
            r"los\s+op|oplossen|bereken|berekenen|reken|"
            r"uitrekenen|solve|calculate|compute|"
            r"hoeveel|wat\s+is\s+\d|find\s+the\s+value"), 2.0),
        (_rx(
            r"vergelijking|ongelijkheid|stelsel|opgave|"
            r"probleem|som|exercitie|vraagstuk|"
            r"equation|inequality|problem|exercise|"
            r"word\s+problem"), 1.5),
    ],
    "math_explanation": [
        (_rx(
            r"leg\s+(deze|dit|de|het)?\s*(uitleg|begrip|"
            r"concept|theorie|formule|methode|"
            r"stappenplan|procedure)?\s*uit|"
            r"\bleg\b[^.?!]{0,60}?\b(uitleg|uit|verklaar)\b|"
            r"\buitleg\b[^.?!]{0,40}?\b(voor|aan|over)\b|"
            r"uitleg\s+(van|over|voor)|"
            r"hoe\s+(leg\s+ik|verklaar\s+ik|uitleg\s+ik)|"
            r"uitleggen\s+aan|"
            r"explain\s+(this|the|how|why)|"
            r"hoe\s+werkt\s+(deze|dit|de|het)|"
            r"wat\s+betekent\s+(deze|dit|de|het)|"
            r"beschrijf\s+de\s+(methode|werkwijze|"
            r"oplossingsmethode)|"
            r"stap\s*[-–]?\s*voor\s*[-–]?\s*stap\s+uitleg"), 3.5),
        (_rx(
            r"uitleg|verklaring|explanation|explain|"
            r"begrip|concept|theorie|formule|methode|"
            r"stappenplan|procedure|walkthrough|"
            r"hoe\s+(werkt|doe\s+ik|los\s+ik)",
            ), 2.0),
        (_rx(
            r"\b(explain|uitleg|uitleggen|verklaar\w*|"
            r"beschrijf|describe|uitleggen)\b"), 2.0),
        (_rx(
            r"aan\s+(een\s+)?(leerling|klas|groep|"
            r"havo|vwo|mbo|vmbo|basisschool|"
            r"klas|leerjaar)|"
            r"to\s+(a|the)\s+(student|pupil|class|"
            r"grade|year)"), 1.5),
    ],
    "math_assessment": [
        (_rx(
            r"maak\s+(een\s+)?(toets|examen|tentamen|"
            r"proefwerk|assessment|quiz|test)\b|"
            r"ontwerp\s+(een\s+)?(toets|examen|tentamen|"
            r"assessment|quiz)\b|"
            r"stel\s+(een\s+)?toets\s+op|"
            r"toets\s+(over|van|voor)|"
            r"examen\s+(over|van|voor)|"
            r"tentamen\s+(over|van|voor)|"
            r"create\s+(a\s+)?(test|quiz|exam|assessment)|"
            r"make\s+(a\s+)?(test|quiz|exam|worksheet)|"
            r"design\s+(a\s+)?(test|quiz|exam)"), 4.0),
        (_rx(
            r"toets|examen|tentamen|proefwerk|assessment|"
            r"quiz|test|exam|cijfer|beoordeling|"
            r"markering|grading|marking|cijferlijst"), 2.0),
        (_rx(
            r"vraag|opgave|opdracht|vraagstuk|"
            r"question|problem|task|item"), 1.2),
    ],
    "math_exercise_generation": [
        (_rx(
            r"maak\s+(een\s+|wat\s+|voor\s+mij\s+)?(oefening\w*|"
            r"oefenopdracht\w*|oefenopgaven\w*|opgave\w*|"
            r"werkblad\w*|opdracht\w*|exercises?|practice)\b|"
            r"genereer\s+(oefening\w*|opdracht\w*|opgave\w*|"
            r"oefenopgaven\w*|werkbladen|exercises)|"
            r"stel\s+(oefenopgaven\w*|opdrachten\w*|"
            r"exercises)\s+(op|samen)|"
            r"create\s+(exercises|practice\s+problems|"
            r"worksheets)|"
            r"practice\s+problems\s+for"), 4.0),
        (_rx(
            r"oefening\w*|oefenopdracht\w*|werkblad\w*|"
            r"exercises?|practice|"
            r"worksheet|drill"), 2.0),
        # Dutch compounds embed the noun ("tellingenopdrachten",
        # "verhuisopdracht") — \b cannot see inside them, so this
        # group matches the stem anywhere in the message.
        (re.compile(r"opdracht\w*|opgave\w*|oefening\w*",
                    re.IGNORECASE), 2.0),
    ],
    "math_differentiation": [
        (_rx(
            r"differenti\w+\s+(?:deze\s+|dit\s+|de\s+|het\s+|"
            r"mijn\s+)?(naar|per|op|voor|"
            r"opdrachten\w*|les|leerling\w*|niveau\w*|"
            r"opgave\w*|toets)|"
            r"op\s+verschillende\s+niveaus|"
            r"verschillende\s+(moeilijkheids)?niveaus|"
            r"eenvoudiger\s+(en|of)\s+moeilijker|"
            r"extra\s+(oefening|uitdaging|opdrachten)|"
            r"remediering|verdieping|verdiepingsopdrachten|"
            r"passend\s+bij\s+(het\s+)?niveau|"
            r"aangepaste\s+(opdrachten|opgaven|"
            r"leerstof)|"
            r"differentiat\w+|tiered\s+(tasks|"
            r"assignments|problems)|"
            r"easier\s+(and|or)\s+harder"), 4.5),
        # "extra remotiveringsopdrachten", "verdiepingsopdrachten"
        # etc. — compounds between 'extra' and 'opdrachten'.
        (_rx(
            r"extra\s+(?:\w+\s+){0,3}opdracht\w*|"
            r"verdiepingsopdrachten\w*|remotiveringsopdrachten\w*|"
            r"remediale\s+opdrachten"), 4.0),
        (_rx(
            r"niveau\w*|moeilijkheid\w*|eenvoudig|"
            r"eenvoudiger|moeilijker|uitdaging|"
            r"differentieer\w*|gedifferentieerd\w*|"
            r"gedifferentieerde|"
            r"advanced|beginner|intermediate|"
            r"sterk|zwak| Niveau|difficulty"), 1.8),
        (_rx(
            r"leerling|leerlingen|student|pupil|"
            r"klas|leerjaar|docent|leraar|"
            r"klascontext"), 1.2),
    ],
    "math_lesson_design": [
        (_rx(
            r"ontwerp\s+(een\s+|de\s+|het\s+)?(les|lesuur|lesblok|"
            r"lesactiviteit|lesmoment|lesopzet|lesopbouw|"
            r"lessenreeks|lesreeks)\b|"
            r"les\s+(over|van|voor|op\s+onderwerp)|"
            r"lesontwerp|lesplan|lesidee|lesopzet|lesopbouw|"
            r"lessenreeks|lesreeks|reeks\s+van\s+lessen|"
            r"lesvoorbereiding|prepare\s+(a\s+)?lesson|"
            r"design\s+(a\s+)?lesson|"
            r"plan\s+(a\s+)?lesson|"
            r"lesson\s+(plan|design|about)"), 4.0),
        (_rx(
            r"les\b|lesuur|lesblok|lesactiviteit|"
            r"lesmethode|lesstof|lesdoelen|"
            r"lesson|class\s+session|teaching\s+unit"), 2.0),
        (_rx(
            r"ontwerp|design|plan|prepare|structure|"
            r"opbouw|verloop|didactisch"), 1.5),
    ],
    "math_didactics": [
        (_rx(
            r"werkvorm\w*|didactiek|lesmethode|"
            r"activerende\s+werkvorm|"
            r"pedagogische\s+(aanpak|strategie)|"
            r"lesstrategie|lesdidactiek|"
            r"welke\s+(werkvorm|didactische\s+aanpak|"
            r"lesmethode)\s+past|"
            r"onderwijskundige\s+(aanpak|strategie)|"
            r"teaching\s+(method|strategy|approach)|"
            r"which\s+(teaching\s+method|activity|"
            r"approach)\s+(fits|suits|works)"), 4.0),
        (_rx(
            r"didactiek|pedagogiek|lesmethode|"
            r"werkvorm|lesstrategie|lesactiviteit|"
            r"activerend|samenwerkend|individualisering|"
            r"group\s+work|pair\s+work|discussion|"
            r"socra|inquiry|project\s+based"), 2.0),
        (_rx(
            r"onderwerp|topic|subject|thema|theme|"
            r"doel|goal|objective|leerdoel"), 1.2),
    ],
    "math_visualization": [
        (_rx(
            r"visualiseer\s+(deze|dit|de|het|"
            r"functie|grafiek|vergelijking|"
            r"meetkundige\s+figuur)?|"
            r"teken\s+(deze|dit|de|het|"
            r"functie|grafiek|figuur|"
            r"meetkundige\s+constructie)?|"
            r"plot\s+(deze|dit|de|het|functie|"
            r"grafiek|vergelijking)|"
            r"grafiek\s+(van|voor|over)|"
            r"grafische\s+(weergave|voorstelling)|"
            r"interactieve\s+grafiek|"
            r"visualize\s+(this|the|a)|"
            r"plot\s+(this|the|a)\s+(function|graph)|"
            r"graph\s+(this|the|a)\s+function|"
            r"draw\s+(this|the|a)\s+(function|graph|"
            r"figure)"), 4.0),
        (_rx(
            r"visualisatie|visualization|grafiek|"
            r"graph|plot|diagram|schets|tekening|"
            r"drawing|figure|chart|axes|asymptoot|"
            r"parabool|hyperbool| sinus|cosinus"), 2.0),
        (_rx(
            r"functie|function|vergelijking|equation|"
            r"formule|formula|uitdrukking|expression"), 1.5),
    ],
    "math_geometry": [
        (_rx(
            r"meetkundige\s+(constructie|figuur|"
            r"eigenschap|bewijs|relatie)|"
            r"analyseer\s+(deze|dit|de|het)\s+"
            r"(meetkundige|geometrische)\s+(constructie|"
            r"figuur|vorm)|"
            r"pythagoras|stelling\s+van|"
            r"constructie\s+(van|voor|met)|"
            r"meetkundige\s+bewijzen|\bbewijs\w*\b|"
            r"geometric\s+(proof|construction|figure|"
            r"property)|"
            r"prove\s+(this|the)\s+geometric|"
            r"construct\s+(this|the)\s+geometric"), 4.0),
        (_rx(
            r"meetkunde|geometry|geometrie|"
            r"cirkel|circle|driehoek|triangle|"
            r"vierkant|square|rechthoek|rectangle|"
            r"hoek|angle|oppervlakte|area|"
            r"volume|inhoud|omtrek|perimeter|"
            r"straal|radius|diameter| Doorsnede|"
            r"congruent|gelijkvormig|similar"), 2.0),
        (_rx(
            r"figuur|figure|vorm|shape|constructie|"
            r"construction|punt|point|lijn|line|"
            r"segment|vlak|plane"), 1.2),
    ],
    "math_statistics": [
        (_rx(
            r"analyseer\s+(deze|dit)\s+"
            r"(data|gegevens|dataset|cijfers|resultaten|"
            r"statistieken|tabel|meting\w*)|"
            r"analyseer\s+(deze|dit|de|het)\s+"
            r"(statistisch\w*|wiskundig\w*)\s+"
            r"(data|gegevens|cijfers|resultaten|verdeling)|"
            r"statistische\s+(analyse|gegevens|data|"
            r"verdeling)|"
            r"bereken\s+(het\s+)?(gemiddelde|mediaan|"
            r"modus|standaarddeviatie|variantie)|"
            r"wat\s+is\s+(het\s+)?(gemiddelde|mediaan|"
            r"modus|standaarddeviatie)|"
            r"analyse\s+(this|the|these)\s+"
            r"(statistical\s+)?(data|dataset|"
            r"measurements)|"
            r"interpret\s+(these|this|the)\s+"
            r"statistics"), 4.0),
        (_rx(
            r"statistiek|statistics|statistisch|"
            r"gemiddelde|mean|average|mediaan|median|"
            r"modus|mode|standaarddeviatie|"
            r"standard\s+deviation|variantie|variance|"
            r"correlatie|correlation|regressie|"
            r"kans|probability|verdeling|distribution|"
            r"boxplot|staafdiagram|histogram|"
            r"dataset|data\s+set|gegevens|data\b"), 2.0),
        (_rx(
            r"analyse|analyze|interpret|verklaar|"
            r"uitleg|explain|beschrijf|describe|"
            r"resultaat|result|uitkomst"), 1.2),
    ],
    "math_curriculum": [
        (_rx(
            r"welke\s+(voorkennis|leerdoelen|kerndoelen|"
            r"eindtermen|basisvaardigheden)\s+(is|zijn|"
            r"nodig|vereist|belangrijk)|"
            r"voorkennis\s+(voor|van|om|die\s+nodig)|"
            r"leerdoelen\s+(voor|van|over|bij)|"
            r"kerndoelen\s+(voor|van|over|bij)|"
            r"eindtermen\s+(voor|van|over|bij)|"
            r"wat\s+(moet|moeten)\s+(een\s+|de\s+)?leerling\w*\s+"
            r"(al\s+|al\s+eerst\s+)?(kunnen|weten|beheersen|"
            r"verwerken)|"
            r"welke\s+basis\s+(wiskunde)?vaardigheden|"
            r"what\s+(prior\s+knowledge|learning\s+"
            r"objectives|end\s+terms|core\s+skills)|"
            r"prerequisites\s+for|"
            r"which\s+(skills|objectives|knowledge)\s+"
            r"(are\s+)?(needed|required)"), 4.0),
        (_rx(
            r"voorkennis|prior\s+knowledge|"
            r"leerdoelen|learning\s+objectives|"
            r"kerndoelen|core\s+competencies|"
            r"eindtermen|end\s+terms|attainment|"
            r"curriculum|lesmethode|lesplan|"
            r"leerplan|basisvaardigheden|"
            r"fundamental\s+skills"), 2.0),
        (_rx(
            r"onderwerp|topic|subject|thema|theme|"
            r"doel|goal|objective|niveau|level|"
            r"jaar|year|grade|klas|class"), 1.2),
    ],
}

# ---------------------------------------------------------------------
# Education-context extraction (explicit mentions only — never invented)
# ---------------------------------------------------------------------

_LEVEL_RE = re.compile(
    r"\b(havo|havo\s*\d|vwo|vwo\s*\d|vmbo|vmbo\s*\w*|"
    r"mbo|mbo\s*\d|basisschool|voortgezet|"
    r"brugklas|klas\s*\d|leerjaar\s*\d|"
    r"grade\s*\d|year\s*\d|primary\s+school|"
    r"secondary\s+school|high\s+school|"
    r"college|university)\b", re.IGNORECASE)

_TOPIC_RE = re.compile(
    r"\b(onderwerp|topic|subject|thema|theme|vak|"
    r"onderdeel|module|hoofdstuk|chapter|unit)\s+"
    r"[:\-]?\s*([a-zA-Zà-ÿ0-9 _\-]{2,60})", re.IGNORECASE)


def _education_context(norm: str) -> dict:
    ctx = {}
    m = _LEVEL_RE.search(norm)
    if m:
        ctx["level"] = m.group(0).strip()
    m = _TOPIC_RE.search(norm)
    if m:
        ctx["topic"] = m.group(2).strip().rstrip(".")
    return ctx


def _ambiguous(norm: str, top_score: float) -> bool:
    """Weak-signal guard: deictic/vague phrasing without a concrete
    math object lowers confidence and flags ambiguity."""
    vague = re.search(
        r"\b(dit|deze|dat|hier|daar|het|"
        r"maak|verander|pas\s+aan|verbeter|help|doe|"
        r"regeln|fix|change|improve|this|that|it)\b",
        norm)
    return bool(vague) and top_score < 5.0


def classify_math_task(message: str, *,
                       understanding=None,
                       attachments: list | None = None,
                       ) -> MathTaskProfile:
    """Classify the mathematics-teaching subtask of a message.

    ``understanding`` is an optional ``TaskUnderstanding`` (G4.1) —
    when omitted, ``classify_task`` is invoked internally so the
    function is self-contained.
    """
    from core.task_understanding import classify_task
    understanding = understanding or classify_task(message)
    norm = _norm(message or "")
    if not norm:
        return MathTaskProfile(None, 0.0, (), True, education_context={})

    if not _has_math_context(norm, understanding) \
            and not _has_edu_context(norm, understanding):
        return MathTaskProfile(
            None, 0.0, (), False,
            education_context=_education_context(norm))

    # Pedagogy-shaped tasks may fire on education context alone;
    # content-math tasks require genuine math context.
    math_ctx = _has_math_context(norm, understanding)
    edu_ctx = _has_edu_context(norm, understanding)
    if not math_ctx and not edu_ctx:
        return MathTaskProfile(
            None, 0.0, (), False,
            education_context=_education_context(norm))

    scores: dict[str, float] = {}
    signals: list[str] = []
    for task, groups in _PATTERNS.items():
        if not math_ctx and task not in _EDU_TASKS \
                and not (edu_ctx and task in _SELF_CTX_TASKS):
            continue
        total = 0.0
        for i, (rx, weight) in enumerate(groups):
            if rx.search(norm):
                total += weight
                signals.append(f"{task}:{i}")
        if total:
            scores[task] = total

    att = [str(a).lower() for a in (attachments or [])]
    has_image = any(
        a.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"))
        for a in att)

    def _default_solving(signal: str) -> MathTaskProfile:
        # Math context exists but no specific subtask signal: the
        # generic solving profile is the safe default — sharpened to
        # error-analysis when the user attached an image (pupil work
        # on a photo is the canonical case).
        task = ("math_error_analysis" if has_image
                else "math_problem_solving")
        sig = (signal, "attachment:image->error_analysis") \
            if has_image else (signal,)
        return MathTaskProfile(
            task, 0.45, sig, True,
            education_context=_education_context(norm))

    if not scores:
        if not math_ctx:
            return MathTaskProfile(
                None, 0.0, (), False,
                education_context=_education_context(norm))
        return _default_solving("math_context_only")

    top = max(scores.values())
    if top < _MIN_TASK_SCORE:
        # Only weak support-group signals fired (e.g. a lone "functie"
        # mention) — that is not enough to crown a subtask.
        if not math_ctx:
            return MathTaskProfile(
                None, 0.0, (), False,
                education_context=_education_context(norm))
        return _default_solving("weak_signals_only")
    winners = [t for t, s in scores.items() if s == top]
    if len(winners) > 1:
        winner = min(winners, key=lambda t: _PRIORITY[t])
    else:
        winner = winners[0]

    # Confidence: bounded heuristic, capped when the top two tasks are
    # close (genuine overlap, e.g. exercise vs assessment).
    ranked = sorted(scores.values(), reverse=True)
    margin = (ranked[0] - ranked[1]) if len(ranked) > 1 else ranked[0]
    confidence = min(0.95, 0.45 + 0.12 * top + min(margin, 3.0) * 0.08)
    ambiguous = _ambiguous(norm, top)
    if ambiguous:
        confidence = min(confidence, 0.6)

    # Attachments can sharpen the profile: an image of pupil work is
    # error-analysis territory.
    if winner == "math_problem_solving" and has_image:
        winner = "math_error_analysis"
        signals.append("attachment:image->error_analysis")

    return MathTaskProfile(
        winner, round(confidence, 3), tuple(signals),
        ambiguous, education_context=_education_context(norm))


__all__ = [
    "MATH_TASKS", "MathTaskProfile", "classify_math_task",
    "CLASSIFIER_VERSION",
]
