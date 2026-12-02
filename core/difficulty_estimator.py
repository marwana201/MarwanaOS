"""G4.3 — adaptive difficulty estimation.

Sits ON TOP of G4.1 (``task_understanding``) and G4.2
(``math_task_profile`` + ``intelligent_routing``). For every request
it estimates HOW complex the task is — on three levels — using four
SEPARATE dimensions that are never conflated:

* ``task_difficulty``      — complexity of the ask itself
* ``math_complexity``      — mathematical concepts/steps needed
                             (``None`` when no math context)
* ``pedagogy_complexity``  — didactic complexity of the assignment
                             (``None`` when not pedagogical)
* ``education_level``      — detected school level; stored as
                             information, NEVER as a difficulty score

Fully deterministic: normalisation + weighted regex signal groups.
No network, no models, no LLM call, no state. Conservative by design:
level 3 requires multiple independent signals or one explicit strong
signal; weak evidence stays at level 1 with ``is_uncertain=True``.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

ESTIMATOR_VERSION = "1.0"

LEVELS = (1, 2, 3)
LEVEL_LABELS = {1: "basis", 2: "gemiddeld", 3: "gevorderd"}


@dataclass(frozen=True)
class DifficultyEstimate:
    """Stable difficulty result.

    ``difficulty_signals`` holds signal-group names only — never
    message content. ``confidence`` is a heuristic score in [0, 1].
    ``dimensions`` keeps the four sub-scores separate for auditability.
    """
    difficulty_level: int            # 1 | 2 | 3
    difficulty_label: str
    difficulty_confidence: float
    difficulty_signals: tuple = ()
    is_uncertain: bool = False
    estimation_version: str = ESTIMATOR_VERSION
    dimensions: dict = field(default_factory=dict)
    adaptive: dict = field(default_factory=dict)


_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return _WS_RE.sub(" ", text.lower()).strip()


def _rx(*alts: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(alts) + r")\b", re.IGNORECASE)


# ---------------------------------------------------------------------
# Dimension bases — a task TYPE alone is never "hard"
# ---------------------------------------------------------------------

# How demanding the ASK itself is, before content signals. Chat and
# plain knowledge questions are inherently light; reasoning and
# system tasks start one notch up but still need content signals.
_TASK_BASE = {
    "general_chat": 1.0, "general_knowledge": 1.0, "creative": 1.0,
    "unknown": 1.0, "system_task": 1.0,
    "mathematics": 1.5, "programming": 1.5,
    "document_analysis": 1.5, "vision": 1.5,
    "education": 1.5, "reasoning": 2.0,
}

# Base mathematical complexity per G4.2 math task. Pure mechanics
# (solve/explain/verify a single item) start low; analysis,
# design and multi-concept work start higher — signals can still
# push any of them up or confirm them.
_MATH_BASE = {
    "math_problem_solving": 1.0,
    "math_explanation": 1.0,
    "math_verification": 1.5,
    "math_exercise_generation": 1.5,
    "math_visualization": 1.5,
    "math_geometry": 2.0,
    "math_statistics": 2.0,
    "math_error_analysis": 2.0,
    "math_misconception": 2.0,
    "math_assessment": 2.0,
    "math_lesson_design": 2.0,
    "math_didactics": 2.0,
    "math_differentiation": 2.0,
    "math_curriculum": 2.0,
}

# Tasks that are inherently pedagogical even without a math_task.
_PEDAGOGY_TASKS = _rx(
    r"lesplan|lesontwerp|lesidee|lesvoorbereiding|didactiek|"
    r"werkvorm|lesmethode|lesdoelen|lesstof|differentiatie|"
    r"lesgeven|lesuur|toets|examen|tentamen|beoordeling|"
    r"lesactiviteit|leerling\w*|student|pupil|"
    r"lesson plan|teaching|classroom|worksheet|homework")

# ---------------------------------------------------------------------
# Signal groups — each returns a bounded contribution
# ---------------------------------------------------------------------

# Distinct mathematical concept families present in the text.
_CONCEPT_GROUPS = {
    "vergelijking": _rx(r"vergelijking\w*|equation|ongelijkheid"),
    "functie": _rx(r"functie\w*|function|grafiek|graph|"
                   r"parabool|hyperbool|asymptoot"),
    "algebra": _rx(r"algebra|breuk\w*|wortel|kwadraat\w*|"
                   r"machtsverheffing|logaritme|exp\(|ln\(|"
                   r"stelsels?|onbekend\w*|variabele"),
    "calculus": _rx(r"afgeleide|integraal|differentiaal|"
                    r"calculus|limiet|lim\b|afgeleide"),
    "meetkunde": _rx(r"meetkunde|meetkundige|geometry|"
                     r"cirkel|driehoek|pythagoras|oppervlakte|"
                     r"inhoud|omtrek|constructie"),
    "statistiek": _rx(r"statistiek|statistisch|gemiddelde|"
                      r"mediaan|modus|standaarddeviatie|"
                      r"variantie|correlatie|kans|verdeling|"
                      r"dataset|data\b"),
    "bewijs": _rx(r"bewijs|bewijzen|stelling|theorem|axioma|"
                   r"deductie|inductie"),
    "trigonometrie": _rx(r"trigonometrie|sin\b|cos\b|tan\b|"
                         r"goniometrie"),
    "lineair": _rx(r"lineair|lineaire|matrix|vector|"
                   r"eigenwaarde|lineair programmeren"),
}

# Explicit multi-step / process signals.
_STEP_SIGNALS = _rx(
    r"stap\s*[-–]?\s*voor\s*[-–]?\s*stap|alle\s+tussenstappen|"
    r"stapsgewijs|step\s+by\s+step|alle\s+stappen|"
    r"volledige\s+uitwerking|uitgebreide\s+uitwerking")

# Structurally complex expressions.
_COMPLEX_MATH = _rx(
    r"\^\s*[23]\b|\b\w+\s*\^\s*\d|\[\[|matrix|vector|"
    r"eigenwaarde|logaritme|\bln\b|\bsin\b|\bcos\b|\btan\b|"
    r"∑|∫|afb|"
    r"stelsel\s+van|drie\s+onbekenden|meerdere\s+onbekenden|"
    r"tweetermig\w*|drietermig\w*|meervoudig\w*|"
    r"kwadratische\s+formule|abc-formule|"
    r"complexe\s+getallen|imaginary|complex\s+number")

# Multiple sub-requests / comparisons / chained instructions.
_MULTI_SUBTASK = _rx(
    r"\ben\s+ook\b|\bdaarnaast\b|\bevenals\b|\bplus\b|"
    r"enerzijds|anderzijds|"
    r"voor-\s?en-?nadelen|voordelen\s+en\s+nadelen|"
    r"pros\s+and\s+cons|"
    r"vergelijk\s+(twee|meerdere|verschillende)|"
    r"multiple\s+(approaches|methods|strategies|"
    r"solutions|ways)|"
    r"verschillende\s+(methodes|aanpakken|strategieën|"
    r"oplossingen|manieren)")

# Count of distinct request verbs — many imperatives = compound ask.
_REQUEST_VERBS = _rx(
    r"\b(maak|ontwerp|bedenk|schrijf|leg\s+uit|uitleg|"
    r"analyseer|analyseren|bereken|reken|los\s+op|oplos|"
    r"controleer|verifieer|vergelijk|beoordeel|grade|"
    r"genereer|stel\s+op|beschrijf|verklaar|toon|"
    r"visualiseer|teken|plot|onderstel|beargumenteer|"
    r"bediscussieer|evalueren|evalueer|help|"
    r"explain|describe|analyze|calculate|solve|compare|"
    r"verify|check|create|make|design|write|generate|"
    r"evaluate|discuss|prove|show|draw|plot|list|"
    r"summarize|summarise)\b")

# Didactic-design signals (only meaningful with pedagogy context).
_PEDAGOGY_SIGNALS = {
    "lesreeks": _rx(r"lesreeks|lessenreeks|reeks\s+van\s+lessen|"
                    r"meerdere\s+lessen|lesson\s+series|"
                    r"unit\s+plan"),
    "differentiatie": _rx(r"gedifferentieerd\w*|differentiatie|"
                          r"verschillende\s+niveaus|"
                          r"op\s+verschillende\s+niveaus|"
                          r"tiered|differentiat\w+"),
    "meerdere_misconcepties": _rx(
        r"meerdere\s+misconcepties|verschillende\s+misconcepties|"
        r"common\s+misconceptions|typische\s+fouten|"
        r"verschillende\s+leerlingfouten"),
    "interventie": _rx(r"interventie\w*|remediëring|remediering|"
                       r"verbeterstrategie|aanpak\s+voor\s+"
                       r"zwakke\s+leerlingen|support\s+plan"),
    "evaluatie": _rx(r"evaluatie|toets|examen|tentamen|"
                     r"beoordelingsrubriek|cijfer|"
                     r"assessment|rubric|grading"),
    "werkvormen": _rx(r"werkvorm\w*|lesactiviteit\w*|"
                      r"groepswerk|individualisering|"
                      r"activerende\s+werkvorm"),
    "leerdoelen": _rx(r"leerdoelen|kerndoelen|eindtermen|"
                      r"learning\s+objectives|curriculum|"
                      r"lesdoelen"),
    "volledige_les": _rx(r"volledige\s+lesvoorbereiding|"
                         r"lesplan\s+met|complete\s+lesson|"
                         r"uitgebreide\s+lesopzet|"
                         r"lesuur\s+met\s+introductie"),
}

# Distinct statistical-method terms — several in one ask means real
# analytical work, not a single lookup.
_STAT_TERMS = (
    "correlatie", "correlation", "regressie", "regression",
    "standaarddeviatie", "standard deviation", "variantie",
    "variance", "mediaan", "median", "gemiddelde", "mean",
    "modus", "mode", "kans", "probability", "verdeling",
    "distribution", "betrouwbaarheid", "significantie",
    "confidence interval", "hypothesetoets",
)

# Distinct measurable quantities asked for in one go — "oppervlakte
# EN volume" is two computations, not one.
_QUANTITY_TERMS = (
    "oppervlakte", "area", "volume", "inhoud", "omtrek",
    "perimeter", "lengte", "length", "breedte", "width",
    "hoogte", "height", "snelheid", "speed", "prijs", "price",
    "kans", "probability", "gemiddelde", "mean", "mediaan",
    "median", "standaarddeviatie", "standard deviation",
    "variantie", "variance", "correlatie", "correlation",
    "hoek", "angle", "straal", "radius", "diameter",
)

# Explicit "keep it simple" signals — dampen over-estimation.
_SIMPLE_SIGNALS = _rx(
    r"kort\s+antwoord|even\s+kort|in\s+het\s+kort|"
    r"one\s+word|kort\s+samengevat|"
    r"simpel|eenvoudig|basic|simple")


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

_LEVEL_ORDINAL = {
    "basisonderwijs": 1, "basisschool": 1, "primary": 1,
    "vmbo": 2, "mbo": 3, "vmbo-t": 2, "vmbo-b": 2, "vmbo-k": 2,
    "havo": 4, "vwo": 5, "hbo": 6, "wo": 7, "universiteit": 7,
    "college": 6,
}


def _education_level(education_context: dict | None) -> tuple:
    """(level_label, ordinal) — informational only, never a score."""
    level = ((education_context or {}).get("level") or "").lower()
    if not level:
        return None, None
    for key, ordinal in sorted(_LEVEL_ORDINAL.items(),
                               key=lambda kv: -len(kv[0])):
        if key in level:
            return level, ordinal
    return level, None


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _adaptive(level: int) -> dict:
    """Advisory answer-strategy hints per level (G4.3 §9)."""
    if level >= 3:
        return {
            "reasoning_depth": "deep",
            "answer_structure": "multi_strategy",
            "verification": "explicit",
            "explanation_detail": "uitgebreid",
        }
    if level == 2:
        return {
            "reasoning_depth": "guided",
            "answer_structure": "steps",
            "verification": "check_intermediate",
            "explanation_detail": "gestructureerd",
        }
    return {
        "reasoning_depth": "direct",
        "answer_structure": "compact",
        "verification": "light",
        "explanation_detail": "bondig",
    }


# ---------------------------------------------------------------------
# Estimation
# ---------------------------------------------------------------------

def estimate_difficulty(message: str = "",
                        understanding=None,
                        math_profile=None,
                        education_context: dict | None = None,
                        ) -> DifficultyEstimate:
    """Estimate task difficulty — deterministic, conservative.

    ``understanding``/``math_profile`` are optional G4.1/G4.2 results;
    when omitted the corresponding classifiers run internally so the
    function stays self-contained (still cheap, still offline).
    """
    from core.task_understanding import classify_task
    from core.math_task_profile import classify_math_task

    understanding = understanding or classify_task(message)
    math_profile = math_profile or classify_math_task(
        message, understanding=understanding)
    norm = _norm(message or "")

    task_type = getattr(understanding, "primary_task", "unknown")
    math_task = getattr(math_profile, "math_task", None)
    edu_ctx = education_context
    if edu_ctx is None:
        edu_ctx = getattr(math_profile, "education_context", {}) or {}

    signals: list[str] = []
    ambiguous_inputs = bool(
        getattr(understanding, "is_ambiguous", False)
        or getattr(math_profile, "is_ambiguous", False))

    # ----- Dimension A: task difficulty ------------------------------
    task_score = _TASK_BASE.get(task_type, 1.0)
    verb_hits = len(set(_REQUEST_VERBS.findall(norm)))
    if verb_hits >= 4:
        task_score += 0.6
        signals.append("task:many_request_verbs")
    elif verb_hits >= 3:
        task_score += 0.3
        signals.append("task:several_request_verbs")
    if _MULTI_SUBTASK.search(norm):
        task_score += 0.5
        signals.append("task:multi_subtask")
    if _STEP_SIGNALS.search(norm):
        task_score += 0.5
        signals.append("task:explicit_steps")
    if task_type == "reasoning":
        task_score += 0.3
        signals.append("task:reasoning_base")
    # Any recognised math_* profile means the ask is math-teaching
    # work — never score it as a trivial chat question just because
    # G4.1 labelled the surface intent differently. Pedagogy-design
    # tasks go one notch higher still.
    if math_task:
        task_score = max(task_score, 1.5)
        signals.append("task:math_profile")
    if math_task in ("math_lesson_design", "math_didactics",
                     "math_assessment", "math_curriculum",
                     "math_differentiation", "math_error_analysis",
                     "math_misconception"):
        task_score = max(task_score, 2.0)
        signals.append("task:pedagogy_design")
    task_score = min(task_score, 3.0)

    # ----- Dimension B: mathematical complexity ----------------------
    math_score = None
    if math_task or _has_mathish(norm, understanding):
        math_score = _MATH_BASE.get(math_task or "", 1.0)
        if math_task in ("math_error_analysis", "math_misconception",
                         "math_differentiation"):
            math_score += 0.3     # pupil-work analysis is multi-step
        concept_hits = sum(
            1 for rx in _CONCEPT_GROUPS.values() if rx.search(norm))
        if concept_hits >= 3:
            math_score += 0.6
            signals.append("math:many_concepts")
        elif concept_hits == 2:
            math_score += 0.3
            signals.append("math:two_concepts")
        if _COMPLEX_MATH.search(norm):
            math_score += 0.8
            signals.append("math:complex_expressions")
        # Within-domain richness the concept count misses: several
        # distinct statistical methods in one ask.
        stat_terms = sum(
            1 for t in _STAT_TERMS if re.search(
                r"\b" + re.escape(t) + r"\w*\b", norm))
        if stat_terms >= 3:
            math_score += 0.8
            signals.append("math:many_stat_methods")
        qty_terms = sum(
            1 for t in _QUANTITY_TERMS if re.search(
                r"\b" + re.escape(t) + r"\w*\b", norm))
        if qty_terms >= 2:
            math_score += 0.5
            signals.append("math:multiple_quantities")
        if _STEP_SIGNALS.search(norm):
            math_score += 0.5
        # "simple" explicit dampener
        if _SIMPLE_SIGNALS.search(norm):
            math_score -= 0.3
            signals.append("math:explicit_simple")
        math_score = min(max(math_score, 1.0), 3.0)

    # ----- Dimension C: pedagogical complexity -----------------------
    ped_score = None
    ped_hits = 0
    pedagogy_active = bool(math_task) and math_task.startswith("math_") \
        and math_task not in ("math_problem_solving",
                              "math_explanation",
                              "math_verification",
                              "math_visualization",
                              "math_geometry",
                              "math_statistics") \
        or task_type == "education" or _PEDAGOGY_TASKS.search(norm)
    if pedagogy_active:
        ped_score = 1.5 if (task_type == "education"
                            or math_task == "math_exercise_generation") \
            else 1.0
        if math_task in ("math_lesson_design", "math_didactics",
                         "math_assessment", "math_curriculum"):
            ped_score = 2.0
        if math_task in ("math_error_analysis", "math_misconception",
                         "math_differentiation"):
            ped_score = 2.5
        # Explicit differentiation language lifts any pedagogy ask —
        # "gedifferentieerde lessenreeks" is differentiation work
        # even when the profile crowned lesson_design.
        if _PEDAGOGY_SIGNALS["differentiatie"].search(norm):
            ped_score = max(ped_score, 2.5)
            signals.append("pedagogy:differentiation")
        ped_hits = sum(
            1 for rx in _PEDAGOGY_SIGNALS.values() if rx.search(norm))
        # (kept on the outer scope for the strong-signal check)
        if ped_hits >= 3:
            ped_score += 0.7
            signals.append("pedagogy:many_design_signals")
        elif ped_hits == 2:
            ped_score += 0.3
            signals.append("pedagogy:design_signals")
        if verb_hits >= 3:
            ped_score += 0.2
        if _MULTI_SUBTASK.search(norm):
            ped_score += 0.2
        if _SIMPLE_SIGNALS.search(norm):
            ped_score -= 0.3
            signals.append("pedagogy:explicit_simple")
        # Pedagogy-design tasks are level-2 work by nature; an
        # "eenvoudige lesopzet" is still a lesson-design task.
        if math_task in ("math_lesson_design", "math_didactics",
                         "math_assessment", "math_curriculum",
                         "math_differentiation", "math_error_analysis",
                         "math_misconception"):
            ped_score = max(ped_score, 2.0)
        ped_score = min(max(ped_score, 1.0), 3.0)

    # ----- Dimension D: education level (informational ONLY) ---------
    level_label, level_ordinal = _education_level(edu_ctx)

    # ----- Aggregate --------------------------------------------------
    parts = [("task", task_score, 0.40)]
    if math_score is not None:
        parts.append(("math", math_score, 0.35))
    if ped_score is not None:
        parts.append(("pedagogy", ped_score, 0.25))
    # Renormalise weights over present dimensions.
    wsum = sum(w for _n, _s, w in parts)
    combined = sum(s * w for _n, s, w in parts) / wsum

    # Map to levels: conservative thresholds.
    if combined >= 2.40:
        level = 3
    elif combined >= 1.45:
        level = 2
    else:
        level = 1

    # Strong-signal upgrade: one explicit level-3 signal can justify
    # level 3 even when the weighted mean sits lower.
    strong3 = (
        (math_score is not None and math_score >= 2.8)
        or (ped_score is not None and ped_score >= 2.8)
        or (ped_score is not None and ped_score >= 2.6
            and ped_hits >= 3)
        or ("math:many_concepts" in signals
            and "task:multi_subtask" in signals)
    )
    if strong3 and level < 3:
        level = 3
        signals.append("aggregate:strong_signal_upgrade")

    # Conservative downgrade: ambiguous input never exceeds level 2
    # unless a strong signal fired.
    is_uncertain = ambiguous_inputs or level == 1 and not signals \
        or (level == 1 and len(signals) <= 1)
    if ambiguous_inputs and level == 3 and not strong3:
        level = 2
        signals.append("aggregate:ambiguity_downgrade")

    # Confidence: more independent signals → higher confidence;
    # ambiguity and absent dimensions → lower.
    n_signals = len(signals)
    confidence = 0.45 + min(n_signals, 5) * 0.09
    if math_score is None and ped_score is None:
        confidence -= 0.15
    if ambiguous_inputs:
        confidence -= 0.2
    if task_type == "unknown":
        confidence = min(confidence, 0.4)
    confidence = round(_clamp01(confidence), 3)
    if is_uncertain:
        confidence = min(confidence, 0.55)

    dimensions = {
        "task_difficulty": round(task_score, 2),
        "math_complexity": (round(math_score, 2)
                            if math_score is not None else None),
        "pedagogy_complexity": (round(ped_score, 2)
                                if ped_score is not None else None),
        "education_level": level_label,
        "education_level_ordinal": level_ordinal,
    }

    return DifficultyEstimate(
        difficulty_level=level,
        difficulty_label=LEVEL_LABELS[level],
        difficulty_confidence=confidence,
        difficulty_signals=tuple(signals),
        is_uncertain=is_uncertain,
        dimensions=dimensions,
        adaptive=_adaptive(level))


def _has_mathish(norm: str, understanding) -> bool:
    """Math relevance without a full math_task — mirrors the G4.2
    gate cheaply (equation or domain stem or mathematics primary)."""
    try:
        from core.math_task_profile import _has_math_context
        return _has_math_context(norm, understanding)
    except Exception:
        return getattr(understanding, "primary_task", None) == \
            "mathematics"


__all__ = [
    "LEVELS", "LEVEL_LABELS", "DifficultyEstimate",
    "estimate_difficulty", "ESTIMATOR_VERSION",
]
