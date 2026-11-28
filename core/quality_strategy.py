"""Quality Strategy Engine — which checks apply to intent × response.

Fase 6.3. Deterministic combinator: takes a TaskIntent (Fase 6.1) and a
ResponseType (Fase 6.2) and produces a *plan* of check decisions.

This module NEVER executes checks and NEVER emits passed/failed — those
statuses are reserved for the actual Quality Engine (frozen, Fase 5B).
Output statuses here are only ``applies`` / ``skipped``.

Three concepts stay separate:
  intent        — what the user asked      (task_intent.py)
  response_type — what was produced        (response_classifier.py)
  strategy      — which checks are relevant (this module)

Unknown or low-confidence inputs degrade to conservative ``skipped`` +
warnings — never to a hidden failure status.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.task_intent import INTENTS as _INTENTS
from core.response_classifier import RESPONSE_TYPES as _RTYPES


# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------

CHECK_STATUSES = frozenset({"applies", "skipped", "passed", "failed"})
_STRATEGY_STATUSES = frozenset({"applies", "skipped"})  # 6.3 emits only these

# full check catalog (extensible)
CHECK_CATALOG = frozenset({
    # general
    "task_alignment", "response_completeness", "response_consistency",
    # lesson plan
    "lesson_structure", "lesson_timing", "lesson_goal_quality",
    "differentiation", "assessment_alignment", "didactic_review",
    # math — claim DETECTION and VERIFICATION are distinct checks
    "math_claim_detection", "math_verification",
    # grading
    "grade_justification", "grade_consistency",
    # improvement
    "improvement_traceability", "source_preservation",
    "regression_check",
})

LESSON_CHECKS = frozenset({
    "lesson_structure", "lesson_timing", "lesson_goal_quality",
    "differentiation", "assessment_alignment",
})
MATH_CHECKS = frozenset({"math_claim_detection", "math_verification"})
GRADE_CHECKS = frozenset({"grade_justification", "grade_consistency"})
IMPROVE_CHECKS = frozenset({
    "improvement_traceability", "source_preservation", "regression_check"})
BASE_CHECKS = frozenset({
    "task_alignment", "response_completeness", "response_consistency"})


@dataclass(frozen=True)
class CheckDecision:
    check_id: str
    status: str = "skipped"
    reason: str = ""

    def to_dict(self) -> dict:
        return {"check_id": self.check_id, "status": self.status,
                "reason": self.reason}


@dataclass(frozen=True)
class QualityStrategy:
    """Plan of check decisions for one intent × response combination."""

    checks: tuple = field(default_factory=tuple)  # CheckDecision
    intent: str = "general_question"
    response_type: str = "general_explanation"
    secondary_types: tuple = field(default_factory=tuple)
    confidence: str = "low"
    reason: str = ""
    warnings: tuple = field(default_factory=tuple)

    # -- helpers ---------------------------------------------------------
    def applicable(self) -> tuple:
        return tuple(c.check_id for c in self.checks
                     if c.status == "applies")

    def skipped(self) -> tuple:
        return tuple(c.check_id for c in self.checks
                     if c.status == "skipped")

    def status_of(self, check_id: str) -> str:
        for c in self.checks:
            if c.check_id == check_id:
                return c.status
        return "skipped"

    def to_dict(self) -> dict:
        return {
            "checks": [c.to_dict() for c in self.checks],
            "intent": self.intent,
            "response_type": self.response_type,
            "secondary_types": list(self.secondary_types),
            "confidence": self.confidence,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


# ---------------------------------------------------------------------------
# Expected response per intent (for mismatch detection only — the intent
# itself is NEVER overwritten by the produced response type)
# ---------------------------------------------------------------------------

_EXPECTED_RESPONSE = {
    "lesson_plan_create": {"lesson_plan"},
    "lesson_plan_review": {"didactic_review"},
    "lesson_plan_grade": {"grade_report"},
    "lesson_plan_improve": {"improvement_proposal"},
    "math_calculation": {"worked_math"},
    "math_explanation": {"general_explanation", "worked_math"},
    "general_question": set(_RTYPES),   # anything is acceptable
}

# secondary intent actions recorded by TaskIntent (combined requests)
_SECONDARY_INTENT_CHECKS = {
    # e.g. "beoordeel en verbeter" -> review primary + improve secondary:
    # improvement checks apply alongside the review checks.
    "lesson_plan_improve": IMPROVE_CHECKS,
    "lesson_plan_review": frozenset({"didactic_review"}),
    "lesson_plan_grade": GRADE_CHECKS,
}


# ---------------------------------------------------------------------------
# Input normalization (accept objects or serialized dicts; never mutate)
# ---------------------------------------------------------------------------

def _as_intent(task_intent) -> tuple:
    """Return (intent_name, confidence, reason, secondary, referent,
    was_unknown)."""
    if task_intent is None:
        return ("general_question", "low", "missing_intent", (), None,
                True)
    if isinstance(task_intent, str):
        name = task_intent if task_intent in _INTENTS else "general_question"
        return (name, "low", "raw_intent_string", (), None,
                name != task_intent)
    get = task_intent.get if isinstance(task_intent, dict) \
        else lambda k, d=None: getattr(task_intent, k, d)
    raw = get("intent")
    was_unknown = raw is not None and raw not in _INTENTS
    name = raw if raw in _INTENTS else "general_question"
    conf = get("confidence", "low")
    reason = str(get("reason", "") or "")[:200]
    sec = get("secondary", ()) or ()
    sec = tuple(s for s in sec if s in _INTENTS)
    ref = get("referent")
    return (name, conf if conf in {"high", "medium", "low"} else "low",
            reason, sec, ref, was_unknown)


def _as_response(response_type) -> tuple:
    """Return (primary, confidence, secondary, signals, was_unknown)."""
    if response_type is None:
        return ("general_explanation", "low", (), {}, True)
    if isinstance(response_type, str):
        name = response_type if response_type in _RTYPES \
            else "general_explanation"
        return (name, "low", (), {}, name != response_type)
    get = response_type.get if isinstance(response_type, dict) \
        else lambda k, d=None: getattr(response_type, k, d)
    raw = get("primary_type", get("intent", "general_explanation"))
    was_unknown = raw is not None and raw not in _RTYPES
    name = raw if raw in _RTYPES else "general_explanation"
    conf = get("confidence", "low")
    sec = get("secondary_types", ()) or ()
    sec = tuple(s for s in sec if s in _RTYPES)
    sig = get("signals", {}) or {}
    if not isinstance(sig, dict):
        sig = {}
    return (name, conf if conf in {"high", "medium", "low"} else "low",
            sec, sig, was_unknown)


# ---------------------------------------------------------------------------
# Strategy builder
# ---------------------------------------------------------------------------

def build_quality_strategy(task_intent=None, response_type=None,
                           ) -> QualityStrategy:
    """Combine intent + response type into a check plan.

    Only ``applies`` / ``skipped`` decisions are emitted. Checks listed in
    the catalog but not selected are still reported as ``skipped`` so the
    plan is complete and auditable.
    """
    intent, i_conf, i_reason, i_secondary, referent, unknown_intent = \
        _as_intent(task_intent)
    rtype, r_conf, r_secondary, signals, unknown_response = \
        _as_response(response_type)

    warnings: list[str] = []
    reasons: list[str] = []

    if unknown_intent:
        warnings.append("unknown_intent")
    if unknown_response:
        warnings.append("unknown_response_type")

    # --- warnings from uncertainty -------------------------------------
    if i_conf == "low":
        warnings.append("low_intent_confidence")
    if r_conf == "low":
        warnings.append("low_response_confidence")
    if referent is None and intent in {
            "lesson_plan_review", "lesson_plan_grade",
            "lesson_plan_improve"}:
        warnings.append("missing_referent")
    if isinstance(referent, dict) and referent.get("kind") in {
            "didactic_review", "grade_report"}:
        warnings.append("fallback_referent_kind")
    if i_secondary:
        warnings.append("combined_intent")
        reasons.append("secondary_intents:" + ",".join(i_secondary))

    # --- response_type_mismatch ----------------------------------------
    expected = _EXPECTED_RESPONSE.get(intent, set(_RTYPES))
    mismatch = rtype not in expected
    if mismatch and intent != "general_question":
        warnings.append("response_type_mismatch")
        reasons.append(f"expected_one_of:{','.join(sorted(expected))}")

    # --- applicable check set -------------------------------------------
    applies: set[str] = set(BASE_CHECKS)

    # lesson suite follows the RESPONSE (a produced plan gets plan checks
    # even when the user asked for a review — scenario 1 of Fase 6.3)
    if rtype == "lesson_plan":
        applies |= LESSON_CHECKS
        reasons.append("response_is_lesson_plan")
    elif rtype == "didactic_review":
        applies.add("didactic_review")
        reasons.append("response_is_didactic_review")
    elif rtype == "grade_report":
        applies |= GRADE_CHECKS
        reasons.append("response_is_grade_report")
    elif rtype == "improvement_proposal":
        applies |= IMPROVE_CHECKS
        reasons.append("response_is_improvement_proposal")

    # math: every substantive document type can embed claims (spec A–E);
    # general_explanation needs explicit math signals. claim DETECTION and
    # VERIFICATION are separate checks — both apply together.
    math_relevant = (
        rtype in {"lesson_plan", "didactic_review", "grade_report",
                  "improvement_proposal", "worked_math"}
        or "worked_math" in r_secondary
        or (rtype == "general_explanation"
            and "worked_math" in signals))
    if math_relevant:
        applies |= MATH_CHECKS
        if rtype != "worked_math":
            reasons.append("math_via_secondary_or_signals")

    # grade checks also apply when grade was the INTENT but response failed
    # to produce a grade report? No — grade_justification evaluates the
    # produced grade; without a grade_report there is nothing to justify.
    # (task_alignment + mismatch warning carry that signal instead.)

    # combined intents: secondary actions add their domain checks when the
    # response can support them (e.g. review+improve on an improvement
    # proposal already covered; review+grade needs a grade report).
    for sec_intent in i_secondary:
        extra = _SECONDARY_INTENT_CHECKS.get(sec_intent, frozenset())
        # only add checks whose domain matches the produced response
        if sec_intent == "lesson_plan_improve" and \
                rtype == "improvement_proposal":
            applies |= IMPROVE_CHECKS
        elif sec_intent == "lesson_plan_grade" and \
                rtype == "grade_report":
            applies |= GRADE_CHECKS
        elif sec_intent == "lesson_plan_review" and \
                rtype == "didactic_review":
            applies.add("didactic_review")

    # didactic_review for review-intent even when response mismatched?
    # Spec B: review × didactic_review -> didactic_review applies.
    # Spec scenario 1: review × lesson_plan -> didactic_review SKIPPED
    # (structure checks of a NEW plan apply instead). So didactic_review
    # follows the response type only — already handled above.

    # --- emit full catalog as decisions ---------------------------------
    catalog = sorted(CHECK_CATALOG)
    decisions = []
    for cid in catalog:
        if cid in applies:
            decisions.append(CheckDecision(
                cid, "applies",
                next((r for r in reasons if r), "selected")))
        else:
            decisions.append(CheckDecision(
                cid, "skipped",
                "not_applicable_for_intent_response"))

    # --- strategy confidence: the weaker of the two inputs -------------
    order = {"high": 2, "medium": 1, "low": 0}
    conf = i_conf if order.get(i_conf, 0) <= order.get(r_conf, 0) \
        else r_conf
    if "response_type_mismatch" in warnings and conf == "high":
        conf = "medium"

    reason = ";".join(reasons) if reasons else "default_strategy"
    if mismatch:
        reason = f"mismatch;{reason}"

    return QualityStrategy(
        checks=tuple(decisions),
        intent=intent,
        response_type=rtype,
        secondary_types=tuple(r_secondary),
        confidence=conf,
        reason=reason[:300],
        warnings=tuple(warnings))


def task_metadata(task_intent=None, response_type=None,
                  strategy=None) -> dict:
    """Assemble the compact QualityReport.task dict (Fase 6.4 shape).

    Accepts the Fase 6.1/6.2/6.3 result objects (or their dict forms).
    Stores ONLY primitives — never message text. Referent keeps just
    {kind, role, index}; no excerpt/source material.
    """
    get = lambda o, k, d=None: (
        o.get(k, d) if isinstance(o, dict)
        else getattr(o, k, d)) if o is not None else d

    intent, i_conf, _r, i_sec, ref, _u = _as_intent(task_intent)
    rtype, r_conf, r_sec, _s, _ur = _as_response(response_type)
    s_conf = str(get(strategy, "confidence", "low") or "low")[:20]
    s_warn = get(strategy, "warnings", ()) or ()
    if isinstance(s_warn, str):
        s_warn = (s_warn,)

    referent = None
    if isinstance(ref, dict):
        referent = {"kind": str(ref.get("kind") or "")[:40],
                    "role": str(ref.get("role") or "")[:20],
                    "index": int(ref.get("index") or 0)}

    return {
        "intent": intent,
        "intent_confidence": i_conf,
        "response_type": rtype,
        "response_confidence": r_conf,
        "secondary_intents": [str(s)[:80] for s in i_sec][:12],
        "secondary_response_types": [str(s)[:80] for s in r_sec][:12],
        "strategy_confidence": s_conf
        if s_conf in {"high", "medium", "low"} else "low",
        "strategy_warnings": [str(w)[:80] for w in s_warn][:12],
        "referent": referent,
    }


def strategy_for(message: str, context=None, answer: str = "",
                 ) -> QualityStrategy:
    """Convenience: classify intent + response, then build strategy.

    Uses the Fase 6.1 and 6.2 engines. Deterministic; no I/O.
    """
    from core.task_intent import classify_task_intent
    from core.response_classifier import classify_response
    ti = classify_task_intent(message, context)
    rt = classify_response(answer)
    return build_quality_strategy(ti, rt)


__all__ = ["CHECK_CATALOG", "CHECK_STATUSES", "LESSON_CHECKS",
           "MATH_CHECKS", "GRADE_CHECKS", "IMPROVE_CHECKS", "BASE_CHECKS",
           "CheckDecision", "QualityStrategy", "build_quality_strategy",
           "strategy_for", "task_metadata"]
