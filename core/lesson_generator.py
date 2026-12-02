"""G4.7.2 — deterministic lesson planner for MarwanAI.

Turns a natural-language lesson request ("Maak een wiskundeles over
lineaire verbanden voor havo 2, …") into a structured :class:`LessonPlan`:
an ordered tuple of didactic sections with time budgets, difficulty
hints and teacher-facing notes.

Fully deterministic — no LLM call, no network, no state. It *consumes*
the existing intelligence layers rather than duplicating them:

* ``core.context_intelligence.analyze_context``  → topic, level,
  year group, prior knowledge, lesson phase,
  differentiation target, clarification needs.
* ``core.difficulty_estimator.estimate_difficulty`` → task difficulty
  (1–3) used to scale worked examples and practice load.
* ``core.task_understanding.classify_task`` /
  ``core.math_task_profile.classify_math_task`` → task typing.

The plan is *data only*: it describes WHAT a lesson should contain.
Content generation (G4.7.3) and Whiteboard delivery (G4.7.4) build on
top of this structure. Nothing here touches the Whiteboard, the tool
registry, or any provider.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

GENERATOR_VERSION = "1.0"
DEFAULT_DURATION_MIN = 50

# Canonical section kinds — the didactic arc from the G4.7.1 spec.
# Order here is the canonical teaching order; ``_select_sections``
# emits a subset in this order.
SECTION_KINDS = (
    "title_goal",          # titel + leerdoel (altijd eerste sectie)
    "prior_knowledge",     # voorkennis activeren
    "intro_context",       # introductie / contextoefening
    "explanation",         # uitleg van de nieuwe stof
    "worked_example",      # uitgewerkte voorbeelden (aantal via difficulty)
    "guided_practice",     # begeleide oefeningen
    "independent_practice",# zelfstandige verwerking
    "differentiation",     # verdiepings-/herhaulingsopdracht
    "summary",             # samenvatting + afsluiting (altijd laatste)
)

# Time-share per kind when the lesson has the full arc. Sections that
# are dropped redistribute their share proportionally over the rest.
_BASE_SHARE = {
    "title_goal": 0.06,
    "prior_knowledge": 0.10,
    "intro_context": 0.10,
    "explanation": 0.24,
    "worked_example": 0.16,
    "guided_practice": 0.14,
    "independent_practice": 0.12,
    "differentiation": 0.05,
    "summary": 0.03,
}

_MIN_SECTION_MINUTES = 3

# School-level ordinals — mirrors difficulty_estimator._LEVEL_ORDINAL
# (kept local so this module has no private-import dependency).
_LEVEL_ORDINAL = {
    "basisonderwijs": 1, "basisschool": 1, "primary": 1,
    "vmbo": 2, "mbo": 3, "vmbo-t": 2, "vmbo-b": 2, "vmbo-k": 2,
    "havo": 4, "vwo": 5, "hbo": 6, "wo": 7, "universiteit": 7,
    "college": 6,
}

# Track label used in titles/notes; longest keys first.
_TRACK_LABELS = (
    ("vmbo-t", "vmbo-t"), ("vmbo-b", "vmbo-b"), ("vmbo-k", "vmbo-k"),
    ("vmbo", "vmbo"), ("basisonderwijs", "basisonderwijs"),
    ("basisschool", "basisonderwijs"), ("primary", "basisonderwijs"),
    ("havo", "havo"), ("vwo", "vwo"), ("mbo", "mbo"),
    ("hbo", "hbo"), ("wo", "wo"), ("universiteit", "wo"),
    ("college", "hbo"),
)

# Lesson-request detector — a lesson plan is only produced for actual
# lesson-design asks, not for "hoe maak ik een grafiek" questions.
_LESSON_RE = re.compile(
    r"\b(les\s+over|les\s+bije|lesopdracht|lesontwerp|"
    r"wiskundeles|werkles|introductieles|afdels\w*les|"
    r"lesvoorbereiding|lesopzet|leerdoel\w*|"
    r"maak\s+een\s+les|ontwerp\s+een\s+les|"
    r"stel\s+een\s+les\s+op|samengestelde?\s+les|"
    r"les\s+met\s+oefeningen|bladzijde\w*\s+les)\b", re.IGNORECASE)

_NUM_WORDS = {
    "een": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6,
    "zeven": 7, "acht": 8, "negen": 9, "tien": 10,
}

# "drie pagina's met uitleg en oefeningen over breuken" — a page-count
# content ask is also a lesson-design request for our purposes.
_CONTENT_RE = re.compile(
    r"\b(\d+|een|twee|drie|vier|vijf|zes|zeven|acht|negen|tien)\s*"
    r"(?:pagina'?s?|bladzijden?)\b[^.]*"
    r"\b(uitleg|oefeningen|opdrachten|les|werkblad)\b", re.IGNORECASE)

# Explicit topic after "les over/vom/bij …" — gives concrete titles
# ("Pythagoras") where the G4.4 topic field only knows categories.
_TOPIC_RE = re.compile(
    r"\b\w*les(?:opdracht|ontwerp|voorbereiding)?\s+"
    r"(?:over|van|bij|rond)\s+"
    r"(.+?)(?=\s+(?:voor|aan|met|in|op|gedurende|tijdens|"
    r"aansluitend|incl\.?|inclusief)|[,.;]|$)", re.IGNORECASE)

_DURATION_RE = re.compile(
    r"(\d{1,3}|" + "|".join(_NUM_WORDS) + r")\s*"
    r"(?:\s*-\s*\d{1,3})?\s*"
    r"(minuten|min|minuut|uur|uren|lessen)\b", re.IGNORECASE)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def is_lesson_request(message: str) -> bool:
    """Deterministic detector: does this ask for a lesson design?"""
    norm = _norm(message)
    return bool(_LESSON_RE.search(norm) or _CONTENT_RE.search(norm))


def _level_ordinal(level: str | None) -> int | None:
    lvl = (level or "").lower()
    if not lvl:
        return None
    for key in sorted(_LEVEL_ORDINAL, key=len, reverse=True):
        if key in lvl:
            return _LEVEL_ORDINAL[key]
    return None


def _track_label(level: str | None) -> str:
    lvl = (level or "").lower()
    for key, label in _TRACK_LABELS:
        if key in lvl:
            return label
    return ""


def _explicit_topic(message: str) -> str | None:
    """Concrete topic phrase from 'les over X …' — None when absent."""
    m = _TOPIC_RE.search(_norm(message))
    if not m:
        return None
    text = re.sub(r"\s+", " ", m.group(1)).strip(" ,.;")
    # drop trailing request filler that survived the lookahead
    text = re.sub(r"\s+(met|en|plus)\s+(een|twee|drie|vier|vijf|zes|"
                  r"introductie|uitleg|voorbeelden|oefeningen|opdrachten|"
                  r"opdracht|afronding|afsluiting|slot|slotopdracht)\b.*$",
                  "", text)
    text = text.strip(" ,.;")
    return text[:60] if 2 <= len(text) <= 60 else None


def _target_pages(message: str) -> int | None:
    """Explicit page-count ask ('drie pagina's', '5 bladzijden')."""
    m = re.search(
        r"\b(\d+|" + "|".join(_NUM_WORDS) + r")\s*"
        r"(?:pagina'?s?|bladzijden?|sheets?)\b", _norm(message))
    if not m:
        return None
    tok = m.group(1)
    n = int(tok) if tok.isdigit() else _NUM_WORDS.get(tok)
    return n if n and 1 <= n <= 30 else None


def _parse_duration(message: str) -> tuple[int | None, bool]:
    """(minutes, explicit?) — 'uur' counts as 60, 'lessen' as 1 lesson
    slot of 50 min is NOT assumed: 'lessen' maps to None so a count of
    lessons does not silently become minutes."""
    m = _DURATION_RE.search(_norm(message))
    if not m:
        return None, False
    tok = m.group(1)
    n = int(tok) if tok.isdigit() else _NUM_WORDS.get(tok, 0)
    unit = m.group(2).lower()
    if unit.startswith("uur"):
        return n * 60, True
    if unit.startswith("les"):
        return None, True  # “3 lessen” → caller may multiply later
    return n, True


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class LessonSection:
    """One didactic building block of a lesson.

    ``kind`` is a canonical SECTION_KINDS value. ``title``/``intent``
    are Dutch, teacher-facing. ``minutes`` is the time budget share.
    ``difficulty`` mirrors the estimate (1–3) so content generation
    (G4.7.3) knows how deep to go. ``examples`` is the suggested number
    of worked examples (0 for non-example kinds).
    """
    section_id: str
    kind: str
    title: str
    intent: str
    minutes: int
    difficulty: int = 2
    examples: int = 0
    page_hint: str = ""
    notes: tuple = ()

    def to_dict(self) -> dict:
        return {
            "section_id": self.section_id,
            "kind": self.kind,
            "title": self.title,
            "intent": self.intent,
            "minutes": self.minutes,
            "difficulty": self.difficulty,
            "examples": self.examples,
            "page_hint": self.page_hint,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class LessonPlan:
    """Structured lesson design — data only, no content yet."""
    topic: str
    education_level: str | None
    year_group: str | None
    goal: str | None
    duration_min: int
    sections: tuple
    difficulty_level: int
    differentiation: bool
    needs_clarification: bool
    clarification: str | None
    warnings: tuple = ()
    target_pages: int | None = None
    plan_version: str = GENERATOR_VERSION
    generator: str = "core.lesson_generator"

    def to_dict(self) -> dict:
        return {
            "topic": self.topic,
            "education_level": self.education_level,
            "year_group": self.year_group,
            "goal": self.goal,
            "duration_min": self.duration_min,
            "difficulty_level": self.difficulty_level,
            "differentiation": self.differentiation,
            "needs_clarification": self.needs_clarification,
            "clarification": self.clarification,
            "warnings": list(self.warnings),
            "target_pages": self.target_pages,
            "plan_version": self.plan_version,
            "generator": self.generator,
            "sections": [s.to_dict() for s in self.sections],
        }

    @property
    def total_minutes(self) -> int:
        return sum(s.minutes for s in self.sections)

    @property
    def page_count_hint(self) -> int:
        """Rough whiteboard-page estimate for previews (G4.7.3+)."""
        return len(self.sections)


# ---------------------------------------------------------------------
# Section construction
# ---------------------------------------------------------------------

_TOPIC_FALLBACK = "wiskunde"


def _topic_label(topic) -> str:
    """topic may be a str or a ContextField-like object; keep it short."""
    if topic is None:
        return _TOPIC_FALLBACK
    text = str(getattr(topic, "value", topic) or "").strip()
    return text[:60] if text else _TOPIC_FALLBACK


def _worked_examples(difficulty: int, ordinal: int | None) -> int:
    """How many worked examples the arc should contain."""
    if difficulty >= 3:
        return 2
    if difficulty == 2:
        return 2 if (ordinal or 0) >= 4 else 1
    return 1


def _select_kinds(ctx, difficulty: int, ordinal: int | None,
                  duration_min: int) -> list[str]:
    """Pick the didactic arc subset for this lesson.

    Rules (deterministic, conservative):
    * title_goal + summary always present.
    * prior_knowledge when the teacher supplied prior knowledge OR the
      lesson is long enough to afford activation.
    * differentiation for explicit differentiation targets, for
      onderbouw levels (ordinal <= 3), or as a light 'verdieping' for
      longer lessons.
    * guided + independent practice merge into guided_practice alone
      when the lesson is short (< 35 min).
    """
    kinds = ["title_goal"]
    pk = getattr(ctx, "prior_knowledge", ()) or ()
    if pk or duration_min >= 45:
        kinds.append("prior_knowledge")
    kinds.append("intro_context")
    kinds.append("explanation")
    kinds.append("worked_example")
    if duration_min >= 35:
        kinds += ["guided_practice", "independent_practice"]
    else:
        kinds.append("guided_practice")
    diff_target = getattr(ctx, "differentiation_target", None)
    if diff_target or (ordinal is not None and ordinal <= 3) \
            or duration_min >= 60:
        kinds.append("differentiation")
    kinds.append("summary")
    return kinds


def _minutes_for(kinds: list[str], duration_min: int) -> dict[str, int]:
    """Distribute duration_min over selected kinds via base shares,
    largest-remainder rounding, minimum 3 min per section."""
    weights = {k: _BASE_SHARE[k] for k in kinds}
    total_w = sum(weights.values())
    raw = {k: duration_min * w / total_w for k, w in weights.items()}
    mins = {k: max(_MIN_SECTION_MINUTES, int(raw[k])) for k in kinds}
    # fix rounding drift on the largest sections
    drift = duration_min - sum(mins.values())
    order = sorted(kinds, key=lambda k: -raw[k])
    i = 0
    while drift != 0 and order:
        k = order[i % len(order)]
        if drift > 0:
            mins[k] += 1
            drift -= 1
        elif mins[k] > _MIN_SECTION_MINUTES:
            mins[k] -= 1
            drift += 1
        i += 1
        if i > 10000:
            break
    return mins


def _section_for(kind: str, idx: int, topic: str, track: str,
                 difficulty: int, ordinal: int | None,
                 minutes: int, goal, ctx) -> LessonSection:
    sid = f"sec-{idx + 1:02d}-{kind}"
    hint = ""
    notes: list[str] = []
    examples = 0

    if kind == "title_goal":
        title = f"Les: {topic}"
        if track:
            title += f" ({track})"
        intent = (goal or f"Leerlingen kunnen de basisprincipes van "
                  f"{topic} toepassen en toelichten.")
        notes.append("Eerste pagina: titel + leerdoel + evt. tijdsindeling.")
    elif kind == "prior_knowledge":
        title = "Voorkennis activeren"
        pk = getattr(ctx, "prior_knowledge", ()) or ()
        intent = ("Activeer wat leerlingen al weten over "
                  f"{topic} zodat de nieuwe stof aansluit.")
        if pk:
            intent += " Bekende voorkennis: " + ", ".join(
                str(p)[:60] for p in pk[:3]) + "."
        notes.append("Korte openingsvraag of denk-opdracht, geen herhaling.")
    elif kind == "intro_context":
        title = "Introductie"
        intent = (f"Geef een herkenbare context of vraagstuk over "
                  f"{topic} dat de leerdoelen activeert.")
        notes.append("Eén concrete, bij voorkeur eigentijdse context — "
                     "geen lange verhaallijn.")
    elif kind == "explanation":
        title = "Uitleg"
        intent = (f"Leg de kernbegrippen en werkwijze van {topic} "
                  "stap voor stap uit, van eenvoudig naar complex.")
        notes.append("Korte alinea's + formules/grafieken; niet alles "
                     "tegelijk op één pagina.")
    elif kind == "worked_example":
        examples = _worked_examples(difficulty, ordinal)
        title = "Uitgewerkte voorbeelden"
        intent = (f"Werk {examples} voorbeeld{'en' if examples != 1 else ''} "
                  f"van {topic} volledig uit met tussenstappen.")
        notes.append("Eerste voorbeeld klassikaal, tweede evt. in tweetallen.")
    elif kind == "guided_practice":
        title = "Begeleide oefeningen"
        intent = (f"Leerlingen oefenen {topic} toe met stapsgewijze "
                  "begeleiding van de docent.")
        notes.append("3–5 opgaven oplopend in moeilijkheidsgraad.")
    elif kind == "independent_practice":
        title = "Zelfstandige verwerking"
        intent = (f"Leerlingen werken {topic} zelfstandig op; de docent "
                  "loopt rond voor feedback.")
        notes.append("Mix van repetitie- en uitdagingsopgaven; let op "
                     "de zwakkere leerlingen.")
    elif kind == "differentiation":
        title = "Verdieping / differentiatie"
        intent = (f"Extra uitdaging of herhaling voor {topic}, "
                  "aansluitend bij het niveau van de klas.")
        notes.append("Klaarliggend materiaal voor beide richtingen: "
                     "verdieping én remediëring.")
    elif kind == "summary":
        title = "Samenvatting & afsluiting"
        intent = (f"Vat de hoofdlijnen van {topic} samen en sluit aan "
                  "op de volgende les.")
        notes.append("Leerdoelen + evt. exit-ticket vraag.")
    else:
        title = kind.replace("_", " ").title()
        intent = f"Sectie {kind} voor {topic}."

    return LessonSection(
        section_id=sid, kind=kind, title=title, intent=intent,
        minutes=minutes, difficulty=difficulty, examples=examples,
        page_hint=title, notes=tuple(notes))


# ---------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------

def plan_lesson(message: str, *,
                conversation: list | None = None,
                app_context: dict | None = None,
                duration_min: int | None = None,
                ) -> LessonPlan:
    """Build a deterministic LessonPlan from a lesson request.

    ``conversation``/``app_context`` mirror the G4.4 analyze_context
    contract so prior turns ("voor havo 2", earlier topic) carry over.
    ``duration_min`` overrides the parsed/default duration.

    Never raises for ordinary input; unknown context stays unknown
    (``needs_clarification`` + ``warnings`` instead of invention).
    """
    from core.context_intelligence import analyze_context
    from core.difficulty_estimator import estimate_difficulty
    from core.math_task_profile import classify_math_task
    from core.task_understanding import classify_task

    understanding = classify_task(message)
    math_profile = classify_math_task(message, understanding=understanding)
    ctx = analyze_context(
        message, conversation=conversation, app_context=app_context,
        understanding=understanding, math_profile=math_profile)
    diff = estimate_difficulty(
        message, understanding=understanding, math_profile=math_profile,
        education_context={
            "level": getattr(ctx, "education_level", None) or ""})

    # --- duration -------------------------------------------------
    parsed_min, explicit_duration = _parse_duration(message)
    dur = duration_min or parsed_min or DEFAULT_DURATION_MIN
    dur = max(15, min(240, int(dur)))  # one lesson .. four hours
    lesson_count_explicit = explicit_duration and parsed_min is None
    target_pages = _target_pages(message)

    warnings: list[str] = []
    if lesson_count_explicit:
        warnings.append(
            "Aantal lessen herkend; plan gaat uit van één lesuur.")
    if target_pages:
        warnings.append(
            f"Docent vraagt {target_pages} pagina's; secties worden "
            "in G4.7.3 over pagina's verdeeld.")

    explicit = _explicit_topic(message)
    topic = explicit or _topic_label(getattr(ctx, "topic", None))
    level = getattr(ctx, "education_level", None)
    year_group = getattr(ctx, "year_group", None)
    goal = getattr(ctx, "learning_objective", None)
    if goal is not None:
        goal = str(goal)[:160]
    ordinal = _level_ordinal(level)
    track = _track_label(level)

    needs_clar = bool(getattr(ctx, "clarification", None))
    clarification = getattr(ctx, "clarification", None)
    if not needs_clar and topic == _TOPIC_FALLBACK:
        # No topic and no clarification rule fired: still usable, but
        # warn the teacher rather than invent a subject.
        warnings.append("Geen expliciet onderwerp herkend; "
                        "plan is generiek voor 'wiskunde'.")

    diff_level = int(getattr(diff, "difficulty_level", 2) or 2)
    difficulty = max(1, min(3, diff_level))

    kinds = _select_kinds(ctx, difficulty, ordinal, dur)
    minutes = _minutes_for(kinds, dur)
    sections = tuple(
        _section_for(k, i, topic, track, difficulty, ordinal,
                     minutes[k], goal, ctx)
        for i, k in enumerate(kinds))

    differentiation = any(s.kind == "differentiation"
                          for s in sections) or \
        bool(getattr(ctx, "differentiation_target", None))

    return LessonPlan(
        topic=topic,
        education_level=level,
        year_group=year_group,
        goal=goal,
        duration_min=dur,
        sections=sections,
        difficulty_level=difficulty,
        differentiation=differentiation,
        needs_clarification=needs_clar,
        clarification=clarification,
        warnings=tuple(warnings),
        target_pages=target_pages,
    )


__all__ = [
    "GENERATOR_VERSION", "DEFAULT_DURATION_MIN", "SECTION_KINDS",
    "LessonPlan", "LessonSection", "is_lesson_request", "plan_lesson",
]
