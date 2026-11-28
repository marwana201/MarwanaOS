"""Response Type Classifier — what MARWANA AI actually produced.

Fase 6.2. Independent deterministic component: analyzes ONLY the
assistant output text. It never sees the user question, never infers
intent, never selects referents. Task Intent (Fase 6.1) stays a separate
component; the Quality Strategy (Fase 6.3) combines them later.

Design: each response type accumulates evidence "signals". The type with
the highest score becomes ``primary_type``; types scoring at least half
the primary score (and above the evidence floor) become
``secondary_types`` — so a lesson plan containing a worked math example
keeps ``worked_math`` visible instead of being flattened.

Confidence is honest: contradictory signals or thin evidence lower it;
insufficient evidence falls back to ``general_explanation`` — never a
guessed specialist type.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


RESPONSE_TYPES = frozenset({
    "lesson_plan", "didactic_review", "grade_report",
    "improvement_proposal", "worked_math", "general_explanation",
})

CONFIDENCES = frozenset({"high", "medium", "low"})

# Evidence floor: a non-fallback type needs at least this score to be
# eligible as primary. Secondary types need >= half the primary score.
_MIN_SCORE = 4
_MIN_LEN = 60  # shorter outputs can only be general_explanation/other-weak


@dataclass(frozen=True)
class ResponseType:
    """Classification of one assistant answer.

    ``signals`` maps type -> list of matched signal descriptions (capped).
    ``secondary_types`` preserves additional content kinds so the Quality
    Strategy does not lose e.g. math inside a lesson plan.
    """

    primary_type: str = "general_explanation"
    confidence: str = "low"
    reason: str = ""
    signals: dict = field(default_factory=dict)
    secondary_types: tuple = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "primary_type": self.primary_type,
            "confidence": self.confidence,
            "reason": self.reason,
            "signals": {k: list(v) for k, v in (self.signals or {}).items()},
            "secondary_types": list(self.secondary_types),
        }

    @classmethod
    def from_dict(cls, data) -> "ResponseType":
        if not isinstance(data, dict):
            return cls()
        pt = data.get("primary_type", "")
        conf = data.get("confidence", "")
        sig = data.get("signals")
        sec = data.get("secondary_types") or []
        signals = {}
        if isinstance(sig, dict):
            for k, v in sig.items():
                if k in RESPONSE_TYPES and isinstance(v, list):
                    signals[k] = [str(x)[:80] for x in v[:12]]
        return cls(
            primary_type=pt if pt in RESPONSE_TYPES else "general_explanation",
            confidence=conf if conf in CONFIDENCES else "low",
            reason=str(data.get("reason", "") or "")[:300],
            signals=signals,
            secondary_types=tuple(
                s for s in sec if s in RESPONSE_TYPES and s != pt),
        )


# ---------------------------------------------------------------------------
# Signal patterns (all deterministic, Dutch-first)
# ---------------------------------------------------------------------------

def _lines(text: str):
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line:
            yield line


# --- lesson_plan -------------------------------------------------------------
_LESSON_HEAD_RE = re.compile(
    r"(?i)^(lesdoel|leerdoel|lesopbouw|lesopzet|lesplanning|lesverloop|"
    r"lesstof|lesmateriaal|werkvorm\w*|evaluatie|toets\w*|"
    r"differentiat\w*|tijdsindeling|tijdschema|materialen|"
    r"benodigdheden|voorkennis|afronding|introductie|presentatie|"
    r"opdrachten|didactische?|klasmanagement|opbouw|inhoud|doel|"
    r"activiteit\w*|uitdaging|leerlingen|fase\w*|stap\w*)\b")

_TIME_RE = re.compile(r"(?i)\b\d+\s*(min|minuten|uur|min\.)\b|"
                      r"\b\d+:\d{2}\b")
_DIFF_RE = re.compile(r"(?i)\b(basis|uitdaging|verdieping|"
                      r"gedifferentieerd|niveaus?|"
                      r"extra\s+uitdaging|adaptatie|"
                      r"zwakkere\s+leerlingen|snellere\s+leerlingen)\b")
_EVAL_RE = re.compile(r"(?i)\b(evaluatie|toets|exit-?ticket|"
                      r"|reflectie|feedbackmoment|nabespreking|"
                      r"beoordelingsmoment|formatieve|summatieve|"
                      r"succescriteria|leerdoelentoets)\b")

# --- didactic_review ---------------------------------------------------------
_REVIEW_STRONG_RE = re.compile(
    r"(?i)\b(beoordeling|beoordeel\w*|didactische?\s+"
    r"(beoordeling|review|analyse|kwaliteitscontrole)|"
    r"sterke\s+punten|zwakke\s+punten|aandachtspunt\w*|"
    r"verbeterpunt\w*|conclusie|eindoordeel|"
    r"didactisch\s+oordeel|onderbouwing|criteri\w+|"
    r"sterk\s+punt|zwak\s+punt|pluspunt\w*|minpunt\w*|"
    r"op\s+10|score|cijfer|beoordelingsmatrix)\b")

# --- grade_report ------------------------------------------------------------
_CIJFER_RE = re.compile(
    r"(?i)\bcijfer\b|\bcijfernota\b|\b\d{1,2}([.,]\d)?\s*"
    r"(/|van\s+de|op\s+de)\s*10\b|\bscore\s*[:=]?\s*\d|"
    r"\b\d{1,2}([.,]\d)?\s*/\s*10\b")
_CRITERIA_RE = re.compile(
    r"(?i)\b(lesdoel|werkvorm\w*|differentiat\w*|evaluatie|"
    r"didactisch\w*|criteria|beoordelingscriteri\w*|"
    r"sterk\w*|zwak\w*|onderbouwing|motivering|"
    r"cijfer\s*[:=]|/10|op\s+10)\b")

# --- improvement_proposal ----------------------------------------------------
_IMPROVE_DOC_RE = re.compile(
    r"(?i)\b(verbeterd|verbetering|alternatief\b|alternatieve|"
    r"wijzigingen\s+ten\s+opzichte|aangepast\s+lesplan|"
    r"verbeterd\s+lesplan|nieuw\s+lesplan|"
    r"concrete\s+verbeteringen?|voorstellen\s+ter\s+verbetering|"
    r"scherper\s+geformuleerd|herzien\s+versie|"
    r"wijziging\s+1|wijziging\s*:)\b")

# --- worked_math -------------------------------------------------------------
_MATH_CLAIM_RE = re.compile(
    r"(?<![\w/])\d+\s*(?:[+\-*/×÷^]|\s*=\s*)\s*\d|"
    r"=\s*\d|\d\s*=\s*\d|\b\d+\s*/\s*\d+\b|"
    r"\b\d+\s*%\b|\b\d+\s*,\d+\b")
_STEP_RE = re.compile(
    r"(?i)\b(stap\s*\d|eerst|vervolgens|daarna|daarna|"
    r"ten\s+slotte|dus|daarom|hieruit\s+volgt|"
    r"we\s+zien|bereken\w*|uitwerking|tussenstap\w*|"
    r"formule|vergelijking|oplossing|ant\w*\s*:)\b")


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def _score_lesson_plan(text: str, lines: list) -> tuple:
    score, signals = 0, []
    heads = 0
    for line in lines:
        # strip markdown markers before heading test
        stripped = re.sub(r"^#{1,6}\s*", "", line)
        stripped = re.sub(r"^[-*•+]\s+", "", stripped).strip()
        # label before ':' e.g. "**Lesdoel:** text"
        m = re.match(r"^\*{0,2}([A-Za-zÀ-ÿ' -]{2,40}?)\*{0,2}\s*:",
                     stripped)
        cand = m.group(1).strip() if m else (
            stripped if len(stripped.split()) <= 3
            and not stripped.endswith((".", "!", "?")) else "")
        if cand and _LESSON_HEAD_RE.match(cand.casefold()):
            heads += 1
    if heads >= 4:
        score += 4; signals.append(f"lesson_headings:{heads}")
    elif heads >= 2:
        score += 2; signals.append(f"lesson_headings:{heads}")
    phases = sum(1 for l in lines if re.match(r"(?i)^\d{1,2}[.)]\s", l)
                 or _TIME_RE.search(l))
    if phases >= 3:
        score += 2; signals.append(f"phases_or_time:{phases}")
    if _DIFF_RE.search(text):
        score += 2; signals.append("differentiation")
    if len(_EVAL_RE.findall(text)) >= 2:
        score += 2; signals.append("evaluation")
    if re.search(r"(?i)\b(lesplan|lesontwerp|leerplan|lesopzet)\b",
                 text[:300]):
        score += 1; signals.append("self_label")
    if len(text) > 1500:
        score += 1; signals.append("long_form")
    return score, signals


def _score_didactic_review(text: str, lines: list) -> tuple:
    score, signals = 0, []
    hits = [m.group(0) for m in _REVIEW_STRONG_RE.finditer(text)]
    uniq = {h.casefold() for h in hits}
    if len(uniq) >= 4:
        score += 4; signals.append(f"review_markers:{len(uniq)}")
    elif len(uniq) >= 2:
        score += 2; signals.append(f"review_markers:{len(uniq)}")
    for pat, name in ((r"(?i)sterke\s+punten", "sterke_punten"),
                      (r"(?i)zwakke\s+punten|aandachtspunt", "zwakke_punten"),
                      (r"(?i)conclusie|eindoordeel", "conclusion"),
                      (r"(?i)onderbouwing|criteri", "criteria_basis")):
        if re.search(pat, text):
            score += 1; signals.append(name)
    return score, signals


def _score_grade_report(text: str, lines: list) -> tuple:
    score, signals = 0, []
    slash = re.findall(r"\d{1,2}(?:[.,]\d)?\s*/\s*10", text)
    cijfer = bool(re.search(r"(?i)\bcijfer", text))
    score_word = bool(re.search(r"(?i)\bscore\b", text))
    if cijfer:
        score += 4; signals.append("cijfer_word")
    elif slash:
        score += 2; signals.append(f"slash_scores:{len(slash)}")
    elif score_word and re.search(r"\d", text):
        score += 1; signals.append("score_weak")
    crit = len(_CRITERIA_RE.findall(text))
    if crit >= 3:
        score += 3; signals.append(f"criteria:{crit}")
    elif crit >= 1:
        score += 1; signals.append(f"criteria:{crit}")
    # a bare "/10" with no motivation is NOT a grade report
    if not (cijfer or crit >= 2 or len(slash) >= 2):
        score = min(score, 1)
        signals.append("insufficient_motivation")
    return score, signals


def _score_improvement(text: str, lines: list) -> tuple:
    score, signals = 0, []
    doc_hits = _IMPROVE_DOC_RE.findall(text)
    if doc_hits:
        score += 4; signals.append(f"improve_markers:{len(doc_hits)}")
    diff_markers = len(re.findall(
        r"(?i)(wijziging|veranderd|aangepast|herzien|"
        r"ten\s+opzichte\s+van|oorspronkelijk| origineel|"
        r"was\s*:|werd\s*:|→|->|⇒)", text))
    if diff_markers >= 3:
        score += 3; signals.append(f"diff_markers:{diff_markers}")
    elif diff_markers >= 1:
        score += 1; signals.append(f"diff_markers:{diff_markers}")
    # concrete rewritten content: multiple heading-like lines + length
    heads = sum(1 for l in lines
                if re.match(r"(?i)^#{1,6}\s|\*\*[^*]+\*\*|^\d+[.)]\s",
                            l))
    if heads >= 4 and len(text) > 600:
        score += 2; signals.append("rewritten_structure")
    # signature combo: change-framing markers AND a rewritten plan body —
    # this is what distinguishes a proposal from a plain review.
    if doc_hits and heads >= 2 and (
            diff_markers >= 1 or re.search(
                r"(?i)\b(verbeterd|aangepast|herzien|alternatief)\b",
                text[:600])):
        score += 5; signals.append("plan_plus_changes")
    # distinguish from plain review: needs change-language, not just tips
    if not (doc_hits or diff_markers >= 2):
        score = min(score, 2)
        signals.append("weak_improvement_evidence")
    return score, signals


def _score_worked_math(text: str, lines: list) -> tuple:
    score, signals = 0, []
    claims = _MATH_CLAIM_RE.findall(text)
    if len(claims) >= 3:
        score += 3; signals.append(f"math_tokens:{len(claims)}")
    elif len(claims) >= 1:
        score += 1; signals.append(f"math_tokens:{len(claims)}")
    steps = len(_STEP_RE.findall(text))
    if steps >= 3:
        score += 2; signals.append(f"steps:{steps}")
    eq_lines = sum(1 for l in lines if "=" in l and re.search(r"\d", l))
    if eq_lines >= 2:
        score += 2; signals.append(f"equation_lines:{eq_lines}")
    # bare numbers in prose/time are not math
    if not (eq_lines or steps >= 2 or len(claims) >= 3):
        score = min(score, 1)
        signals.append("insufficient_math_evidence")
    return score, signals


_SCORERS = {
    "lesson_plan": _score_lesson_plan,
    "didactic_review": _score_didactic_review,
    "grade_report": _score_grade_report,
    "improvement_proposal": _score_improvement,
    "worked_math": _score_worked_math,
}

# deterministic tie-break priority when scores are equal
_TIE_PRIORITY = ("lesson_plan", "didactic_review", "grade_report",
                 "improvement_proposal", "worked_math")


def classify_response(text: str) -> ResponseType:
    """Classify an assistant answer. Output-only; no question/context."""
    t = text or ""
    stripped = t.strip()
    if not stripped:
        return ResponseType(reason="empty_input")

    lines = list(_lines(t))
    scores: dict[str, int] = {}
    signals: dict[str, list] = {}
    for rtype, scorer in _SCORERS.items():
        s, sig = scorer(t, lines)
        if s > 0:
            scores[rtype] = s
            signals[rtype] = sig

    eligible = {k: v for k, v in scores.items() if v >= _MIN_SCORE}
    if not eligible or len(stripped) < _MIN_LEN:
        # thin/contradictory evidence -> honest fallback
        best = max(scores.items(), key=lambda kv: kv[1], default=(None, 0))
        return ResponseType(
            primary_type="general_explanation",
            confidence="low",
            reason=("insufficient_evidence" if not eligible
                    else f"below_min_len:{len(stripped)}"),
            signals=signals,
            secondary_types=())

    # primary = highest score; ties -> fixed priority order
    top = max(eligible.values())
    tied = [k for k, v in eligible.items() if v == top]
    primary = min(tied, key=lambda k: _TIE_PRIORITY.index(k)) \
        if len(tied) > 1 else tied[0]

    secondary = tuple(sorted(
        k for k, v in eligible.items()
        if k != primary and v >= max(_MIN_SCORE, top // 2)))

    # confidence: margin between top and runner-up + absolute score
    runner = max((v for k, v in eligible.items() if k != primary),
                 default=0)
    if top >= 8 and top - runner >= 3:
        conf = "high"
    elif top >= 5:
        conf = "medium"
    else:
        conf = "low"
    reason = f"score:{top}" + (f"+{len(secondary)}secondary"
                               if secondary else "")
    if len(eligible) > 2 and top - runner <= 1:
        conf = "low"  # contradictory structure -> honest uncertainty
        reason = "contradictory_signals"
    elif len(eligible) >= 3 and runner >= top * 0.6:
        # several strong competing types: dominant signal exists but the
        # document is genuinely mixed -> never claim high confidence
        if conf == "high":
            conf = "medium"
        reason += "+mixed_types"

    return ResponseType(
        primary_type=primary, confidence=conf, reason=reason,
        signals=signals, secondary_types=secondary)


__all__ = ["RESPONSE_TYPES", "CONFIDENCES", "ResponseType",
           "classify_response"]
