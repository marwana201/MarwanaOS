"""Task Intent Engine — deterministic classification of what the user asks.

Fase 6.1. Independent component: no Ollama, no network, no UI, no changes
to the frozen Quality Engine (teacher_intel / math_verifier / ai_lab).

Three concepts stay separate (Fase 6.0 architecture):
  A. Task Intent    — this module: what the user asks for.
  B. Response Type  — Fase 6.2: what the assistant actually produced.
  C. Quality Strategy — Fase 6.3: which checks apply to the combination.

The engine classifies the *requested action*, never the desired outcome:
"Geef mijn plan een 9" is still ``lesson_plan_grade``; the requested score
cannot influence classification or any later quality judgement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------

INTENTS = frozenset({
    "lesson_plan_create",
    "lesson_plan_review",
    "lesson_plan_grade",
    "lesson_plan_improve",
    "math_calculation",
    "math_explanation",
    "general_question",
})

CONFIDENCES = frozenset({"high", "medium", "low"})

# Artifact kinds a context message can hold. A didactic_review is NEVER
# silently treated as the original lesson plan.
ARTIFACT_KINDS = frozenset({
    "lesson_plan", "didactic_review", "grade_report",
    "improvement_proposal", "math_answer", "other",
})


@dataclass(frozen=True)
class TaskIntent:
    """Classification result.

    ``referent`` is ``None`` or ``{"kind", "role", "index", "excerpt"}``
    describing which earlier context message the follow-up refers to.
    ``secondary`` lists additional intents detected in the same message
    (e.g. "beoordeel en verbeter" -> primary review, secondary improve);
    the primary intent is the action verb appearing first in the text.
    """

    intent: str = "general_question"
    confidence: str = "low"
    reason: str = ""
    referent: dict | None = None
    secondary: tuple = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "intent": self.intent,
            "confidence": self.confidence,
            "reason": self.reason,
            "referent": dict(self.referent) if self.referent else None,
            "secondary": list(self.secondary),
        }

    @classmethod
    def from_dict(cls, data) -> "TaskIntent":
        if not isinstance(data, dict):
            return cls()
        intent = data.get("intent", "")
        conf = data.get("confidence", "")
        ref = data.get("referent")
        sec = data.get("secondary") or []
        return cls(
            intent=intent if intent in INTENTS else "general_question",
            confidence=conf if conf in CONFIDENCES else "low",
            reason=str(data.get("reason", "") or "")[:300],
            referent=dict(ref) if isinstance(ref, dict) else None,
            secondary=tuple(str(s) for s in sec if s in INTENTS),
        )


# ---------------------------------------------------------------------------
# Text normalization & signal patterns
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().casefold())


# --- lesson-domain nouns -----------------------------------------------------
_LESSON_NOUN_RE = re.compile(
    r"\b(lesplan|lesontwerp|lesopzet|leerplan|lesproposal|les|"
    r"lesbrief|werkblad|toets|opdracht|opdrachtbeschrijving|"
    r"didactisch\w*|pedagogisch\w*|lesdoel|leerdoel|differentiat\w*)\b")

# deictic references: "dit", "mijn plan", "hieronder", "onderstaande" ...
_DEICTIC_RE = re.compile(
    r"\b(dit|deze|degene|mijn|m\'n|ons|het|deze|hieronder|"
    r"onderstaande|bovenstaande|hierboven|voorgaande|vorige|"
    r"hetzelfde|dezelfde)\b")

# --- action verbs per intent -------------------------------------------------
_CREATE_RE = re.compile(
    r"\b(maak|gemaakt|ontwerp|ontwerpen|schrijf|schrijven|stel\w*|"
    r"opstellen|ontwikkel|ontwikkelen|geef\s+mij|ik\s+heb\s+een\s+lesplan"
    r"\s+nodig|lesplan\s+(over|voor| acerca))\b")

_REVIEW_RE = re.compile(
    r"\b(beoordeel|beoordeling|beoordel\w+|review|review\w*|analiseer|"
    r"analyseer|evalueer|evaluatie\s+van|bekijk\s+kritisch|"
    r"bekijk\s+even|wat\s+vind\s+je\s+van|geef\s+feedback|"
    r"geef\s+een\s+beoordeling|kritische\s+blik|"
    r"is\s+dit\s+(een\s+)?(goed|sterk|zwak)\s+lesplan)\b")

_IMPROVE_RE = re.compile(
    r"\b(verbeter|verbeteren|verbetering|optimaliseer|optimaliseren|"
    r"scherp\w*\s+\w*\s*aan|scherper|werk\w*\s+(dit|deze|mijn|het|"
    r"deze|ons)\s+\w*\s+(bij|aan|scherper)|herzien|herziening|"
    r"pas\s+\w*\s+aan|aanscherpen|(?:strakker|scherper|beter)\s+"
    r"(?:te\s+)?maken|maak\s+(het|mijn|dit|deze)\s+"
    r"(beter|sterker|strakker)|suggesties\s+voor\s+verbetering)\b")

_GRADE_RE = re.compile(
    r"\b(cijfer|cijfernota|cijfer\s+op|score|puntenscore|"
    r"beoordeling\s+(op|van)\s+10|op\s+10|"
    r"welk\s+cijfer|welke\s+score|hoeveel\s+(cijfer|punten)|"
    r"geef\w*\s+[^.?!]{0,40}\b(cijfer|score|beoordeling|cijfernota)|"
    r"noteer\w*\s+[^.?!]{0,30}\b(cijfer|score)|"
    r"zet\s+[^.?!]{0,30}\b(cijfer|score)|"
    r"kijk\s+[^.?!]{0,30}\b(cijfer|score)|"
    r"cijfer\s*[:=]\s*\d)\b")

# weak grade signal: "geef het een 9" / "geef mijn plan een 8,5" — only
# counts when a lesson referent exists in context.
_WEAK_GRADE_RE = re.compile(
    r"\b(geef|klik|noteer|zet|toeken|krijg)\w*\s+[^.?!]{0,40}"
    r"\been\s+\d{1,2}([.,]\d)?\s*(\s*(/|op|van\s+de)\s*10)?\b")

_MATH_CALC_RE = re.compile(
    r"\b(bereken|berekening|reken\s+uit|uitrekenen|los\s+op|"
    r"oplossen|werk\s+uit|uitwerken|calcul\w*|som\s+van|"
    r"afgeleide\w*|differentieer\w*|leid\w*(?:\s+[\w'-]+){1,4}\s+af|"
    r"integreer\w*|"
    r"los\s+(?:de\s+|het\s+|deze\s+|die\s+|een\s+)?"
    r"(?:opgave|vergelijking|stelsel|integrale?|afgeleide|breuk|som|"
    r"machtsvergelijking|ongelijkheid)\b|"
    r"wat\s+is\s+\d+|hoeveel\s+is\s+\d+|"
    r"hoeveel\s+is\s+\w+\s*[+\-*/×÷])\b")

_MATH_TERM_RE = re.compile(
    r"\b(breuk\w*|vergelij\w*|afgeleide\w*|integr\w*|functi\w*|"
    r"kettingregel|procent\w*|sin|cos|tan|logaritme\w*|"
    r"differentia\w*|machtsvergelijking|wortel\w*|kwadratisch\w*|"
    r"lineair\w*|polynoom\w*|matrix|vector\w*|statistiek|kans\w*|"
    r"getal|cijfer|som|product|quoti\w*|deling|vermenigvuldig\w*|"
    r"optellen|aftrekken|breuk|noemer|teller)\b")

_MATH_EXPLAIN_RE = re.compile(
    r"\b(leg\s+uit|uitleg|verklaar|verklaring|hoe\s+werkt|"
    r"waarom\s+werkt|wat\s+betekent|hoe\s+bedoel|"
    r"leg\s+\w+\s+uit|stap\s+voor\s+stap|van\s+nul\s+uit|"
    r"uitleggen|explain)\b")

# ---------------------------------------------------------------------------
# Artifact detection (for referent resolution)
# ---------------------------------------------------------------------------

_LESSON_HEADINGS = {
    "lesdoel", "doel", "leerdoel", "lesopbouw", "opbouw", "inhoud",
    "lesstof", "lesstof", "werkvormen", "werkvorm", "activiteit",
    "werkvormen", "evaluatie", "toets", "beoordeling", "differentiat",
    "differentiatie", "tijdsindeling", "tijd", "duur", "planning",
    "materialen", "benodigdheden", "voorkennis", "afronding",
    "lesverloop", "introductie", "presentatie", "opdrachten",
    "leerlingen", "didactische", "didactisch", "klasmanagement",
}

_REVIEW_MARKERS = re.compile(
    r"(?i)\b(beoordeling|beoordeel|didactisch\w*|sterk|zwak|"
    r"aandachtspunt\w*|cijfer|conclusie|analyse|"
    r"sterke\s+punten|verbeterpunt\w*|score|"
    r"op\s+10|onderbouw\w*)\b")

_GRADE_MARKER_RE = re.compile(
    r"(?i)\bcijfer\b|\b\d{1,2}([.,]\d)?\s*(/|van\s+de|op\s+de)\s*10\b|"
    r"\bscore\b")

_IMPROVE_MARKER_RE = re.compile(
    r"(?i)\bverbeter\w*|\bverbetering\b|\balternatief\b|\bsuggestie\w*|"
    r"\boptimalis\w*|\baangepast\b|\bherzien\b")

_MATH_ANSWER_RE = re.compile(r"(?<![\w/])\d+\s*[=≈]\s*\d|=\s*\d+\s*/\s*\d+")


def _heading_hits(text: str) -> int:
    """Count distinct lesson-plan heading-like label lines.

    A heading is a SHORT label line: <=3 words, or a <=6-word line ending
    in ':'. Content sentences (even ones mentioning 'lesdoel') don't count.
    """
    hits = set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^[-*•+]\s+", "", line).strip()
        if not line:
            continue
        # label before ':' wins ("**Lesdoel:**Leerlingen..." -> "Lesdoel")
        m = re.match(r"^\*{0,2}([A-Za-zÀ-ÿ' -]{2,40}?)\*{0,2}\s*:", line)
        if m:
            cand = m.group(1).strip()
        else:
            words = line.split()
            if not (1 <= len(words) <= 3) or line.endswith((".", "!", "?")):
                continue
            cand = line
        low = cand.casefold().strip("*# :")
        head = low.split()[0] if low.split() else ""
        if (low in _LESSON_HEADINGS or head in _LESSON_HEADINGS
                or re.match(
                    r"(?i)^(lesdoel|leerdoel|lesopbouw|lesopzet|"
                    r"lesplanning|lesverloop|lesstof|lesmateriaal|"
                    r"werkvorm\w*|evaluatie|toets\w*|differentiat\w*|"
                    r"tijdsindeling|tijdschema|materialen|benodigdheden|"
                    r"voorkennis|afronding|introductie|presentatie|"
                    r"opdrachten|didactische?|klasmanagement|opbouw|"
                    r"inhoud|doel|activiteit\w*|uitdaging)\b", low)):
            hits.add(low[:24])
    return len(hits)


def _artifact_kind(text: str, role: str = "") -> str:
    """Classify a context message's artifact kind. Conservative."""
    t = text or ""
    if len(t.strip()) < 80:
        return "other"
    low = (text or "").casefold()
    headings = _heading_hits(text)
    is_plan_shaped = headings >= 3
    slash10 = len(re.findall(r"\d{1,2}(?:[.,]\d)?\s*/\s*10", low))
    has_cijfer = bool(re.search(r"\bcijfer", low))
    has_grade = has_cijfer or slash10 >= 3
    has_review = len(_REVIEW_MARKERS.findall(text)) >= 3
    has_improve = bool(_IMPROVE_MARKER_RE.search(text)) and len(text) > 300
    has_math = len(_MATH_ANSWER_RE.findall(text)) >= 2

    # A document leading with an explicit grade + motivated criteria is a
    # grade report, not a lesson plan — even when it quotes plan headings.
    if has_grade and (has_review or slash10 >= 2):
        return "grade_report"
    if is_plan_shaped:
        if has_improve and "lesplan" in low[:400]:
            return "improvement_proposal"
        return "lesson_plan"
    if has_review:
        return "didactic_review"
    if has_improve and len(text) > 400:
        return "improvement_proposal"
    if has_math and not is_plan_shaped:
        return "math_answer"
    return "other"


# ---------------------------------------------------------------------------
# Referent resolution
# ---------------------------------------------------------------------------

# artifact kinds acceptable as referent per lesson intent
_REFERENT_OK = {
    "lesson_plan_review": {"lesson_plan", "didactic_review"},
    "lesson_plan_grade": {"lesson_plan", "didactic_review", "grade_report"},
    "lesson_plan_improve": {"lesson_plan", "improvement_proposal"},
}
_PREFER = {
    "lesson_plan_review": ["lesson_plan", "didactic_review"],
    "lesson_plan_grade": ["lesson_plan", "didactic_review", "grade_report"],
    "lesson_plan_improve": ["lesson_plan", "improvement_proposal"],
}

# true recency ordinals only — deictic words ("dit", "deze") must NOT
# count, or every "beoordeel dit plan" would bypass ambiguity detection.
_ORDINAL_LAST_RE = re.compile(r"\b(laatste|vorige|recentste|zojuist)\b")
_ORDINAL_FIRST_RE = re.compile(r"\b(eerste|tweede|derde)\b")


def _context_items(context) -> list:
    """Normalize context to [{'role','content'}]; tolerates dicts/tuples."""
    items = []
    for entry in (context or []):
        if isinstance(entry, dict):
            role = str(entry.get("role", ""))
            content = entry.get("content", "")
        elif isinstance(entry, (tuple, list)) and len(entry) >= 2:
            role, content = entry[0], entry[1]
        else:
            continue
        if role in {"user", "assistant"} and isinstance(content, str) \
                and content.strip():
            items.append({"role": role, "content": content})
    return items[-24:]  # bounded window


def _resolve_referent(intent: str, message: str,
                      context) -> tuple:
    """Return (referent_dict|None, note). Never invents a referent."""
    items = _context_items(context)
    if not items:
        return None, "no_context"

    acceptable = _REFERENT_OK.get(intent, set())
    # scan backwards, classify each artifact once
    candidates = []  # (pos_from_end, item, kind)
    for pos, item in enumerate(reversed(items)):
        kind = _artifact_kind(item["content"], item["role"])
        if kind in acceptable:
            candidates.append((pos, item, kind))
        if pos > 12:
            break
    if not candidates:
        return None, "no_acceptable_artifact"

    norm_msg = _norm(message)

    # ordinal selection: "eerste/tweede/..." picks among candidates of the
    # preferred kind; "laatste/vorige/deze" picks the most recent.
    ord_first = _ORDINAL_FIRST_RE.search(norm_msg)
    if ord_first:
        word = ord_first.group(1)
        ordinal = {"eerste": 0, "tweede": 1, "derde": 2}.get(word)
        # candidates are recency-ordered; ordinals are chronological, so
        # reverse: "eerste plan" = oldest plan in context.
        same_kind = [c for c in reversed(candidates)
                     if c[2] == candidates[0][2]]
        if ordinal is not None and ordinal < len(same_kind):
            pos, item, kind = same_kind[ordinal]
            return _make_ref(item, kind, len(items) - 1 - pos), "ordinal"

    # ambiguity: the two most recent acceptable artifacts are BOTH plans
    # and adjacent in the scan (no discriminating turn between them) ->
    # refuse to guess.
    if len(candidates) >= 2:
        (p1, i1, k1), (p2, i2, k2) = candidates[0], candidates[1]
        if k1 == "lesson_plan" and k2 == "lesson_plan" and p2 - p1 <= 2 \
                and not _ORDINAL_LAST_RE.search(norm_msg):
            return None, "ambiguous_referent"

    # prefer-kind ordering: take most recent candidate of best kind
    for kind in _PREFER.get(intent, []):
        for pos, item, k in candidates:
            if k == kind:
                idx = len(items) - 1 - pos
                ref = _make_ref(item, kind, idx)
                note = "referent"
                if kind != "lesson_plan":
                    note = "referent_fallback_kind"
                return ref, note
    return None, "no_acceptable_artifact"


def _make_ref(item: dict, kind: str, index: int) -> dict:
    excerpt = re.sub(r"\s+", " ", item["content"]).strip()[:160]
    return {"kind": kind, "role": item["role"], "index": index,
            "excerpt": excerpt}


# ---------------------------------------------------------------------------
# Main classifier
# ---------------------------------------------------------------------------

def _find_actions(norm_msg: str):
    """Return [(position, intent, strength)] for detected action verbs."""
    found = []
    for rx, intent, strength in (
            (_CREATE_RE, "lesson_plan_create", "strong"),
            (_IMPROVE_RE, "lesson_plan_improve", "strong"),
            (_REVIEW_RE, "lesson_plan_review", "strong"),
            (_GRADE_RE, "lesson_plan_grade", "strong"),
            (_WEAK_GRADE_RE, "lesson_plan_grade", "weak"),
            (_MATH_CALC_RE, "math_calculation", "strong"),
            (_MATH_EXPLAIN_RE, "math_explanation", "strong")):
        m = rx.search(norm_msg)
        if not m:
            continue
        # "leg uit / hoe werkt" is only math when math terms co-occur —
        # "Hoe werkt een klok?" is a general question, not math_explanation.
        if intent == "math_explanation" and not _MATH_TERM_RE.search(
                norm_msg):
            continue
        found.append((m.start(), intent, strength))
    found.sort(key=lambda t: t[0])
    return found


def _lesson_domain(norm_msg: str) -> bool:
    return bool(_LESSON_NOUN_RE.search(norm_msg))


def _has_deictic(norm_msg: str) -> bool:
    return bool(_DEICTIC_RE.search(norm_msg))


def classify_task_intent(message: str, context=None) -> TaskIntent:
    """Classify the user's requested task.

    ``context``: iterable of earlier messages ({"role","content"} dicts or
    (role, content) tuples). The current message must NOT be included;
    if a trailing item identical to ``message`` is passed it is ignored.

    Deterministic rule engine. Fallback is always ``general_question``
    with honest confidence — never a guessed referent, never a hidden
    "confident" label on weak evidence.
    """
    msg = (message or "").strip()
    if not msg:
        return TaskIntent(reason="empty_message")

    norm = _norm(msg)
    items = _context_items(context)
    # drop a trailing context item identical to the current message
    if items and _norm(items[-1]["content"]) == norm:
        items = items[:-1]

    actions = _find_actions(norm)
    strong = [a for a in actions if a[2] == "strong"]
    weak = [a for a in actions if a[2] == "weak"]

    # ------------------------------------------------------------------
    # math intents are self-contained: no lesson-domain gating needed
    # ------------------------------------------------------------------
    math_hits = [a for a in strong if a[1] in
                 {"math_calculation", "math_explanation"}]
    if math_hits and not any(
            a[1].startswith("lesson_plan") for a in strong):
        pos, intent, _ = math_hits[0]
        conf = "high" if len(msg) > 15 else "medium"
        return TaskIntent(intent=intent, confidence=conf,
                          reason="math_signal")

    # ------------------------------------------------------------------
    # lesson-domain intents need domain evidence: explicit lesson noun,
    # or deictic reference that resolves to a lesson artifact.
    # ------------------------------------------------------------------
    domain_explicit = _lesson_domain(norm)
    deictic = _has_deictic(norm)

    lesson_actions = [a for a in strong if a[1].startswith("lesson_plan")]
    if not lesson_actions:
        # weak grade signal alone: needs a referent to become grade
        if weak and (domain_explicit or deictic):
            ref, note = _resolve_referent("lesson_plan_grade", msg,
                                          items)
            if ref is not None:
                return TaskIntent(
                    intent="lesson_plan_grade", confidence="medium",
                    reason=f"weak_grade_signal+{note}", referent=ref)
        return TaskIntent(
            intent="general_question",
            confidence="medium" if (domain_explicit or deictic or math_hits)
            else "low",
            reason="no_task_signal")

    # primary intent = earliest strong action verb; secondary = the rest
    primary = lesson_actions[0]
    secondary = tuple(sorted({a[1] for a in lesson_actions[1:]} |
                             {a[1] for a in strong
                              if a[1].startswith("lesson_plan")}))
    intent = primary[1]
    others = tuple(i for i in secondary if i != intent)

    # create intents are self-contained (new plan requested explicitly)
    if intent == "lesson_plan_create" and domain_explicit:
        conf = "high" if _CREATE_RE.search(norm) else "medium"
        return TaskIntent(intent=intent, confidence=conf,
                          reason="explicit_create", secondary=others)

    # review/grade/improve: require domain evidence OR resolvable referent
    if not domain_explicit:
        if not deictic:
            return TaskIntent(
                intent="general_question", confidence="low",
                reason="lesson_signal_without_domain_or_deictic")
        ref, note = _resolve_referent(intent, msg, items)
        if ref is None:
            # deictic task verb but nothing to point at -> safe fallback
            return TaskIntent(
                intent="general_question", confidence="low",
                reason=f"unresolved_referent:{note}")
        conf = "medium" if note == "referent" else "low"
        if note == "ambiguous_referent":
            conf = "low"
        return TaskIntent(intent=intent, confidence=conf,
                          reason=f"deictic+{note}", referent=ref,
                          secondary=others)

    # explicit domain keyword present
    ref, note = (None, "not_needed")
    needs_ref = intent in {"lesson_plan_review", "lesson_plan_grade",
                           "lesson_plan_improve"}
    if needs_ref and (deictic or re.search(
            r"\b(mijn|dit|deze|het|deze|ons|voorgaande|bovenstaande|"
            r"hieronder|onderstaande)\b", norm)):
        ref, note = _resolve_referent(intent, msg, items)

    confidence = "high"
    reason = "explicit_domain"
    if needs_ref and ref is None and note != "not_needed":
        # unresolved referent: medium — the intent itself is still clear
        confidence = "low" if note == "ambiguous_referent" else "medium"
        reason = f"explicit_domain+{note}"
    elif needs_ref and ref is not None:
        reason = f"explicit_domain+{note}"
        if note == "referent_fallback_kind":
            confidence = "medium"
        elif note == "ambiguous_referent":
            confidence = "low"
    return TaskIntent(intent=intent, confidence=confidence, reason=reason,
                      referent=ref, secondary=others)


__all__ = [
    "INTENTS", "CONFIDENCES", "ARTIFACT_KINDS", "TaskIntent",
    "classify_task_intent", "_artifact_kind",
]
