"""G4.1 — Deterministic task understanding for MarwanAI.

Classifies WHAT the user is trying to do BEFORE model/provider
selection. Pure, offline, fast (<5 ms target): normalization +
weighted keyword/phrase patterns + attachment metadata. No LLM call,
no network, no file access, no config writes, no provider decisions.

The result feeds G4.2 (intelligent router). It NEVER overrides the
G3 privacy/budget/consent gates — it is router input only.

Contract: ``classify_task(message, attachments=...) ->
TaskUnderstanding`` — deterministic, side-effect free, and the
``signals``/``secondary_tasks`` fields carry only pattern NAMES,
never prompt content.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

CLASSIFIER_VERSION = "1.1"

TASKS = frozenset({
    "general_knowledge", "mathematics", "programming",
    "document_analysis", "vision", "education", "reasoning",
    "creative", "system_task", "general_chat", "unknown",
})

# Priority order for tie-breaking equal scores (lower = wins).
# Vision and system_task lead because they are the most
# action-defining signals; general_chat/unknown trail.
_PRIORITY = {
    "vision": 0, "system_task": 1, "mathematics": 2,
    "programming": 3, "document_analysis": 4, "education": 5,
    "reasoning": 6, "creative": 7, "general_knowledge": 8,
    "general_chat": 9, "unknown": 10,
}

_DOC_EXTS = {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt",
             ".csv", ".json", ".xml", ".html", ".log"}
_CODE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c",
              ".cpp", ".h", ".cs", ".go", ".rs", ".rb", ".php",
              ".sh", ".ps1", ".sql", ".html", ".css", ".json",
              ".yaml", ".yml", ".toml", ".ini", ".cfg"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
               ".svg"}


@dataclass(frozen=True)
class TaskUnderstanding:
    """Stable classification result.

    ``signals`` holds matched pattern-group names only (e.g.
    ``"math_equation"``) — never message text. ``confidence`` is a
    heuristic score in [0, 1], not a calibrated probability.
    """
    primary_task: str = "unknown"
    confidence: float = 0.0
    secondary_tasks: tuple = ()
    signals: tuple = ()
    is_ambiguous: bool = False
    classifier_version: str = CLASSIFIER_VERSION


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().lower()


def _attachment_kinds(attachments) -> dict:
    """Reduce attachment metadata to {'images':n,'docs':n,'code':n}."""
    kinds = {"images": 0, "docs": 0, "code": 0}
    for att in attachments or []:
        ext = ""
        if isinstance(att, dict):
            ext = str(att.get("ext") or att.get("suffix")
                      or att.get("name") or "")
        else:
            ext = str(att)
        ext = ext[ext.rfind("."):].lower() if "." in ext else ext.lower()
        if ext in _IMAGE_EXTS:
            kinds["images"] += 1
        elif ext in _CODE_EXTS:
            kinds["code"] += 1
        elif ext in _DOC_EXTS:
            kinds["docs"] += 1
    return kinds


# ---------------------------------------------------------------------
# Pattern groups: task -> [(signal_name, compiled_regex, weight)]
# A pattern may fire at most once per message.
# ---------------------------------------------------------------------

def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in parts))


_PATTERNS = {
    "mathematics": [
        ("math_equation", _rx(
            r"\b\d+\s*[\+\-\*/\^]\s*\d+",
            r"\b\d+\s*[x×]\s*\d*",          # 3x, 2x+5, 4×y
            r"\b[a-z]\s*=\s*-?\d",          # x = 5
            r"\b\d+\s*=\s*\d+\s*[x×a-z]",   # 20 = 4x
            r"\b[xyz]\s*=",
            r"\b\d+\s*[x×]\s*\d+",
            r"\b\d+%\s*(van|of)\b",
            r"\bwortel\b", r"\bsqrt\b", r"\bpi\b"), 3.0),
        ("math_solve", _rx(
            r"\b(los op|oplossen|solve|bereken|berekenen|reken uit|"
            r"evaluatie|differentieer|integreer|afgeleide|"
            r"primitieve|integraal|snijpunt|asymptoot|"
            r"vereenvoudig|ontbind|kwadratische formule|"
            r"stelsel van vergelijkingen)\b",
            r"\blos\b[^.?!]{0,60}?\bop\b",   # "los 3x+5=20 op"
            r"\bop\s+te\s+stellen\b"
            r"|\b(gedeeld door|delen door|quotiënt|"
            r"product van|som van|verschil van)\b"), 2.0),
        ("math_domain", _rx(
            r"\b(wiskunde|wiskundig|algebra|calculus|meetkunde|"
            r"trigonometrie|statistiek|kansrekening|lineaire algebra|"
            r"matrix|vector|eigenwaarde|polynoom|vergelijking|"
            r"ongelijkheid|logaritme|exponent|breuk|"
            r"grafiek|chart|plot)\b"), 1.5),
    ],
    "programming": [
        ("code_keywords", _rx(
            r"\b(python|javascript|typescript|java|c\+\+|rust|go|"
            r"golang|ruby|php|swift|kotlin|html|css|sql|regex|"
            r"api|sdk|framework|library|pip|npm|git|github|"
            r"docker|kubernetes|terminal|shell|powershell|bash|"
            r"json|yaml|xml|sql|database|query|endpoint|http|"
            r"rest|graphql|websocket|oauth|jwt|cookie|"
            r"debug|stack ?trace|traceback|exception|segfault|"
            r"syntax error|type error|null pointer|index ?out of)\b"), 2.5),
        ("code_actions", _rx(
            r"\b(functie|function|class|methode|method|variabele|"
            r"variable|loop|array|list|dict|object|interface|"
            r"import|require|def |return|lambda|async|await|"
            r"compileer|compileren|deploy|implement|refactor|"
            r"\bscript\b|\bprogrammeer\b|"
            r"unit test|pytest|recursie|recursion|algoritme|"
            r"datastructuur|data structure|big ?o|complexity)\b"), 2.0),
        ("code_fix", _rx(
            r"\b(werkt niet|doesn'?t work|fout in|error in|"
            r"bug in|crasht|hangt|vastloopt|segfault|"
            r"waarom (werkt|doet|gebeurt)|hoe (los|fix|debug))\b"), 1.5),
    ],
    "document_analysis": [
        ("doc_request", _rx(
            r"\b(samenvat|samenvatting|samenvatten|summary|"
            r"vat samen|vat dit|vat de|analyseer|analyseren|analyze|"
            r"analyseren|bekijk dit|lees dit|categoriseer\w*|"
            r"extract|extraheer|haal|noteer|noem de|"
            r"wat staat er in|inhoud van|kernpunten|"
            r"main points|key points|tldr|abstract)\b"), 2.5),
        ("doc_nouns", _rx(
            r"\b(document|pdf|rapport|verslag|tekst|article|"
            r"paper|essay|brief|email|notitie|memo|contract|"
            r"overeenkomst|presentatie|slides|spreadsheet|"
            r"csv|json bestand|logbestand|transcript|"
            r"dataset|data set|spreadsheet|"
            r"bijlage|attachment|file|bestand|documenten)\b"), 2.0),
    ],
    "education": [
        ("edu_request", _rx(
            r"\b(lesvoorbereiding|lesplan|lesidee|lesontwerp|"
            r"didactiek|didactic|pedagog|lesgeven|lesgeven over|"
            r"oefening\w*|oefenopdracht\w*|opdracht\w*|"
            r"toets|tentamen|examen|cijfer|"
            r"beoordeling|feedback op|leerdoel|leerdoelen|"
            r"leerplan|curriculum|studie|studiegids|"
            r"uitleg voor|mbo|hbo|universiteit|basisschool|"
            r"voortgezet|basisonderwijs|klas|leerling|leerlingen|"
            r"docent|leraar|school|lesuur|lesuur|"
            r"lesmethode|brugklas\w*|leerjaar\w*|vak|onderwerp|"
            r"lesmethode|lesstof|lesdoelen|huiswerk|"
            r"huiswerkopdracht|studieopdracht|"
            r"lesson plan|lesson design|teaching|pedagogy|"
            r"worksheet|quiz|exam|grade|rubric|student|"
            r"classroom|curriculum|homework|assignment)\b"), 2.5),
        ("edu_domain", _rx(
            r"\b(breuk|procent|verhouding|meetkunde|"
            r"taal|grammatica|spelling|leesvaardigheid|"
"rekenen|wiskunde les|natuurkunde|scheikunde|"
            r"biologie|aardrijkskunde|geschiedenis|maatschappij|"
            r"economie|filosofie|psychologie| Frans |Duits |"
            r"Engels |Nederlands |Latin)\b"), 1.5),
    ],
    "reasoning": [
        ("reason_compare", _rx(
            r"\b(vergelijk|vergelijken|comparison|compare|"
            r"contrast|tegenover|versus|vs\.?|"
            r"voor\W*en\W*nadeel|voordelen en nadelen|"
            r"pros and cons|nadelen|voordelen|"
            r"verschillen tussen|difference between)\b"), 2.0),
        ("reason_logic", _rx(
            r"\b(bewijs|proof|logica|logical|argument|"
            r"redenering|reasoning|deduct|induct|"
            r"conclusie|inference|afleiding|gevolgtrekking|"
            r"hypothese|analyseer de situatie|"
            r"wat als|what if|trade-?off|dilemma|"
            r"optimale?|beste|meest efficiente|"
            r"strategisch|strategy|strategie|aanpak|"
            r"plan van aanpak)\b"), 1.8),
        ("reason_multi", _rx(
            r"\b(meerdere|verschillende|alternatieven|"
            r"opties|keuzes|afwegen|weegen|evalueren|"
            r"multiple|several|various|options|choices|"
            r"evaluate|assess|afwegen)\b"), 1.2),
    ],
    "creative": [
        ("creativity", _rx(
            r"\b(bedenk|bedenk een|bedenk het|creeer|creëer|"
            r"creatie|creatief|creative|story|verhaal|"
            r"gedicht|poem|dicht|roman|novel|"
            r"marketing| slogan|tagline|merk|branding|"
            r"naam voor|bedrijfsnaam|projectnaam|"
            r"ideeën|ideas|concept|concepten|"
            r"brainstorm|inspiratie|inspireer|"
            r"schets|flow|wireframe|user.?flow|journey|"
            r"schrijf een|write a|compose|componeer|"
            r"ontwerp een|design a|mockup|"
            r"humor|grap|joke|mop)\b"), 2.5),
        ("creative_write", _rx(
            r"\b(schrijf|write|compose|componeer|draft|"
            r"formuleer)\s+(?:een\s+|het\s+|een\s+nieuw\s+|"
            r"opwindend\s+|interessant\s+)?"
            r"(verhaal|story|gedicht|poem|roman|novel|"
            r"blog|essay|recensie|review|slogan|tagline|"
            r"brief|tekst|song|lied|script|toespraak|"
            r"pitch|concept|idee)\b"), 2.0),
    ],
    "system_task": [
        ("system_verb", _rx(
            r"\b(open|start|launch|opstarten|draaien|run|"
            r"ga naar|navigate|toon|show|display|"
            r"sluit|close|verberg|minimaliseer|"
            r"wissel naar|switch to|activeer|enable|"
            r"open applicatie|open app|"
            r"herstart|restart|opstarten)\b"), 2.0),
        ("system_noun", _rx(
            r"\b(instellingen|settings|preferences|configuratie|"
            r"dashboard|whiteboard|bord|calculator|rekenmachine|"
            r"notities|notes|agenda|calendar|mail|"
            r"bestanden|files|verkenner|explorer|"
            r"system monitor|monitor|taakbeheer|task manager|"
            r"back-up|backup|update|upgrade|"
            r"account|login|logout|wachtwoord|password|"
            r"thema|theme|taal|language|donker|light|"
            r"marwanaos|marwanos|applicatie|application|"
            r"program|software)\b"), 1.5),
    ],
    "general_knowledge": [
        ("knowledge_q", _rx(
            r"\b(wat is|wat zijn|wat betekent|wat houdt|"
            r"wie is|wie was|wie waren|wie he|wieonk|"
            r"who is|who was|who were|what is|what are|what does|"
            r"uitleg|explain|describe|beschrijf|"
            r"hoe werkt|how does|hoe kom|why is|waarom is|"
            r"history|geschiedenis|wetenschap|science|"
            r"definitie|definition|betekenis|meaning|"
            r"verschil tussen|difference|"
            r"uitleggen|leg uit|explain| clarify|"
            r"feit|fact|weet je|do you know|"
            r"info over|information about|"
            r"uitleg van|explanation of)\b"), 2.0),
        ("knowledge_domain", _rx(
            r"\b(fotosynthese|photosynthesis|biologie|"
            r"scheikunde|chemie|natuurkunde|physics|"
            r"aarde|planeet|klimaat|weather|"
            r"dier|animal|plant|mens|human|"
            r"land|country|stad|city|hoofdstad|"
            r"taal|language|cultuur|culture|"
            r"economie|economy|politiek|politics|"
            r"sport|music|muziek|film|movie|"
            r"religie|philosophy|filosofie|"
            r"encyclopedie|encyclopedia|wetenschappelijk)\b"), 1.5),
    ],
    "general_chat": [
        ("social", _rx(
            r"\b(hallo|hoi|hey|goedemorgen|goeiemorgen|"
            r"goedemiddag|goeiemiddag|goedenavond|goenavond|"
            r"dag|daag|doei|tot ziens|bye|goodbye|"
            r"bedankt|thanks|dankjewel|dank u|thank you|"
            r"alsjeblieft|please|sorry|pardon|"
            r"oké|oke|okay|prima|goed|fine|"
            r"ja|nee|yes|no|jij|jullie|we|ik|"
            r"hoe gaat het|how are you|"
            r"leuk|fijn|knap|mooi|top|super|"
            r"hè|hé|wow|ooh|ah|hmm|"
            r"laterr|later|succes|success)\b"), 2.0),
    ],
    "vision": [
        # Image references WITHOUT an attachment — the task still
        # centres on seeing/reading an image (e.g. follow-up about a
        # previously attached picture, or "deze afbeelding").
        ("vision_noun", _rx(
            r"\b(afbeelding|afbeeldingen|foto|foto's|photo|"
            r"picture|prent|plaatje|illustratie|image|images|"
            r"screenshot| schermafbeelding|diagram|"
            r"grafische weergave)\b"), 2.0),
        ("vision_action", _rx(
            r"\b(zien|zie|see|kijk|look|bekijk|view|"
            r"identificeer|identify|herken|recognize|"
            r"wat staat er op|what is (in|on)|"
            r"wat is dit|what is this|"
            r"beschrijf (deze|dit|de|het)|"
            r"describe (this|the|these))\b"), 1.5),
    ],
}

# ---------------------------------------------------------------------
# Ambiguity / weak-signal detection
# ---------------------------------------------------------------------

_DEICTIC_RE = re.compile(
    r"\b(dit|deze|dat|die|hier|daar|het|deze|"
    r" aforementioned|this|that|these|those|it)\b")
_VAGUE_VERBS = _rx(
    r"\b(maak|verander|pas aan|verbeter|fix|oplos|los op|"
    r"help|help me|ondersteun|assisteer|doe|regeln|"
    r"analyseer|analyze|bekijk|inspecteer|"
    r"improve|fix|solve|help|assist|do|handle|"
    r"behandel|beheers|manage|deal with)\b")
_SHORT_MAX_WORDS = 4


def classify_task(message: str, *, attachments=None) -> TaskUnderstanding:
    """Classify one user message into a task category.

    ``attachments``: optional iterable of attachment metadata —
    strings (filename/extension) or dicts with ``ext``/``suffix``/
    ``name`` keys. Only metadata is used; files are never opened.
    """
    msg = (message or "").strip()
    norm = _norm(msg)
    kinds = _attachment_kinds(attachments)

    scores: dict[str, float] = {}
    signals: dict[str, list] = {}

    # ---- text signals -------------------------------------------------
    for task, patterns in _PATTERNS.items():
        score = 0.0
        hits = []
        for name, rx, weight in patterns:
            if rx.search(norm):
                score += weight
                hits.append(name)
        if score > 0:
            scores[task] = score
            signals[task] = hits

    # ---- attachment signals -------------------------------------------
    has_images = kinds["images"] > 0
    if has_images:
        scores["vision"] = scores.get("vision", 0) + 3.0
        signals.setdefault("vision", []).append("image_attachment")
    if kinds["docs"] > 0:
        # Only counts as document_analysis when a doc-related verb
        # or explicit document noun is present — a random .txt file
        # alone does not make the task a document task.
        if signals.get("document_analysis") or _rx(
                r"\b(dit|deze|het|document|pdf|rapport|"
                r"bestand|file|bijlage|attachment|"
                r"samenvat|analyseer|bekijk|lees|"
                r"extract|noteer|noem)\b").search(norm):
            scores["document_analysis"] = \
                scores.get("document_analysis", 0) + 1.5
            signals.setdefault("document_analysis", []).append(
                "document_attachment")
    if kinds["code"] > 0 and not signals.get("programming"):
        # A code file attached but no explicit code signal — still
        # weakly suggest programming so G4.2 can consider it.
        scores["programming"] = scores.get("programming", 0) + 0.8
        signals.setdefault("programming", []).append(
            "code_attachment")

    # ---- ambiguity detection ------------------------------------------
    words = [w for w in re.split(r"\W+", norm) if w]
    is_short = len(words) <= _SHORT_MAX_WORDS
    is_empty = not norm
    is_emoji_only = bool(norm) and not re.search(r"[a-z0-9]", norm)
    has_deictic = bool(_DEICTIC_RE.search(norm))
    has_vague_verb = bool(_VAGUE_VERBS.search(norm))

    ambiguous = False
    reason = ""

    if is_empty and not any(kinds.values()):
        return TaskUnderstanding(
            primary_task="unknown", confidence=0.0,
            secondary_tasks=(), signals=(), is_ambiguous=True,
            classifier_version=CLASSIFIER_VERSION)
    if is_emoji_only:
        return TaskUnderstanding(
            primary_task="general_chat", confidence=0.3,
            secondary_tasks=(), signals=("emoji_only",),
            is_ambiguous=True,
            classifier_version=CLASSIFIER_VERSION)

    # ---- score resolution ----------------------------------------------
    if not scores:
        # No keyword signal at all.
        if is_short or (has_deictic and has_vague_verb):
            return TaskUnderstanding(
                primary_task="unknown", confidence=0.25,
                secondary_tasks=(), signals=(),
                is_ambiguous=True,
                classifier_version=CLASSIFIER_VERSION)
        return TaskUnderstanding(
            primary_task="general_chat" if is_short
            else "general_knowledge",
            confidence=0.35 if is_short else 0.45,
            secondary_tasks=(), signals=(),
            is_ambiguous=is_short,
            classifier_version=CLASSIFIER_VERSION)

    ranked = sorted(scores.items(),
                    key=lambda kv: (-kv[1], _PRIORITY[kv[0]]))
    top_task, top_score = ranked[0]
    second_task = ranked[1][0] if len(ranked) > 1 else None
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0

    # Ambiguity: top two within 25% of each other AND both meaningful.
    if second_task and second_score > 0 and \
            top_score - second_score < max(0.5, top_score * 0.25):
        ambiguous = True
        reason = "close_scores"

    # Deictic + vague verb with no strong signal → still ambiguous.
    if has_deictic and has_vague_verb and top_score < 3.0:
        ambiguous = True
        if not reason:
            reason = "vague_deictic"

    # Vision override: explicit image + content question → vision
    # even when text patterns suggest another task (the task IS
    # seeing the image).
    if has_images and (signals.get("vision") or
                       _rx(r"\b(wat|what|beschrijf|describe|"
                           r"zie|see|identificeer|identify|"
                           r"lees|read|uitleg|explain)\b"
                           ).search(norm)):
        if top_task != "vision":
            # Demote previous top to secondary.
            second_task = top_task
            second_score = top_score
            ranked = [("vision", scores.get("vision", 0) + 3.0)] + \
                     [(t, s) for t, s in ranked if t != "vision"]
            top_task, top_score = "vision", ranked[0][1]
            ambiguous = ambiguous or (second_score > 0 and
                                      top_score - second_score < 1.0)

    # Confidence heuristic: base on score + margin + signal count.
    margin = top_score - second_score
    base = min(0.95, 0.45 + 0.12 * len(signals.get(top_task, []))
               + 0.08 * min(top_score, 6.0))
    if ambiguous:
        base = min(base, 0.55)
    if is_short and not has_images:
        base = min(base, 0.60)
    confidence = round(max(0.0, min(1.0, base)), 3)

    secondary = []
    if second_task and second_task != top_task and second_score > 0:
        secondary.append(second_task)
    # Any remaining tasks with meaningful scores become secondaries.
    for task, _score in ranked[2:]:
        if task not in secondary and _score >= top_score * 0.4:
            secondary.append(task)
        if len(secondary) >= 2:
            break

    all_signals = tuple(
        s for task in (top_task,) + tuple(secondary)
        for s in signals.get(task, ()))

    return TaskUnderstanding(
        primary_task=top_task,
        confidence=confidence,
        secondary_tasks=tuple(secondary),
        signals=all_signals,
        is_ambiguous=ambiguous,
        classifier_version=CLASSIFIER_VERSION)


__all__ = [
    "TASKS", "TaskUnderstanding", "classify_task",
    "CLASSIFIER_VERSION",
]
