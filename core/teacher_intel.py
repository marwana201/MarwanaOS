"""Teacher Intelligence & Quality Assurance layer for MarwanAI.

Sits on top of the existing Ollama integration and the deterministic
``core.math_verifier`` engine.  It never blocks the UI: callers run
``run_quality_pipeline`` on a background thread after an answer is shown.

Design rules (from the Teacher Intelligence spec):
- The original answer is never overwritten by this module; the caller decides
  adoption and keeps the original recoverable (e.g. as a variant).
- A failed check is reported as failed — never as passed.
- At most ``max_rounds`` improvement rounds (default 1).
- Deterministic math checks reuse ``verify_math_response``; no duplicate AI
  review is spent on what Python can verify exactly.
"""
from __future__ import annotations

import difflib
import json
import re
import time
from dataclasses import dataclass, field

from core.math_verifier import VerificationStatus, verify_math_response


# ---------------------------------------------------------------------------
# Status model
# ---------------------------------------------------------------------------

# Per-dimension check states.  "not_checked" is honest: it means the check
# was never run, which is different from "approved".
MATH_STATES = {"not_checked", "verified", "incorrect", "unsupported", "failed"}
DIDACTIC_STATES = {"not_checked", "approved", "attention", "insufficient", "failed"}

# Fase 5 status semantics (strict synthesis):
#   approved      — every applicable mandatory check demonstrably passed
#   attention     — concrete didactic problems found, content usable
#   insufficient  — not enough reliable information to judge (unknown-heavy)
#   failed        — a check ran and failed, or technically could not complete
#   not_checked   — the check never ran
# 'unknown' is NEVER counted as pass.

# Ordering used to decide whether an improved answer is "not worse".
_MATH_RANK = {"incorrect": 0, "unsupported": 1, "not_checked": 1, "failed": 0,
              "verified": 2}
_DIDACTIC_RANK = {"failed": 0, "insufficient": 0, "attention": 1,
                  "not_checked": 1, "approved": 2}

# Fase 5B.8D: cap for a persisted REJECTED improvement proposal. Accepted
# texts are never duplicated here (they live in msg["variants"]).
_MAX_IMPROVEMENT_TEXT = 12000


def _sanitize_improvement(value) -> dict:
    """Tolerant reader/writer for the improvement transparency record."""
    if not isinstance(value, dict):
        return {}
    decision = str(value.get("decision") or "")
    if decision not in {"accepted", "rejected", "failed"}:
        return {}
    out = {"decision": decision,
           "reason": str(value.get("reason") or "")[:400],
           "rounds": int(value.get("rounds") or 0),
           "truncated": bool(value.get("truncated")),
           "text": None}
    text = value.get("text")
    if isinstance(text, str) and text:
        out["text"] = text[:_MAX_IMPROVEMENT_TEXT]
        out["truncated"] = out["truncated"] or len(text) > _MAX_IMPROVEMENT_TEXT
    return out


def _record_improvement(report: "QualityReport", decision: str,
                        reason: str, text: str | None = None) -> None:
    """Store ONE improvement-attempt outcome on the report (5B.8D)."""
    report.improvement = _sanitize_improvement({
        "decision": decision, "reason": reason,
        "rounds": int(report.rounds or 0),
        "text": text if decision == "rejected" else None})


# Fase 6.4: optional task metadata (Task Intent + Response Type +
# Quality Strategy). Compact primitives only — never source text.
_TASK_STR_FIELDS = ("intent", "intent_confidence", "response_type",
                    "response_confidence", "strategy_confidence")
_TASK_LIST_FIELDS = ("secondary_intents", "secondary_response_types",
                     "strategy_warnings")
_CONFIDENCE_VALUES = {"high", "medium", "low"}


def _sanitize_task(value):
    """Tolerant reader/writer for the optional task-metadata dict.

    Returns a normalized dict, or ``None`` when the input carries no
    usable task information. Referent metadata is limited to
    {kind, role, index} — never message text.
    """
    if not isinstance(value, dict):
        return None
    has_any = any(k in value for k in
                  _TASK_STR_FIELDS + _TASK_LIST_FIELDS + ("referent",))
    if not has_any:
        return None
    out = {}
    for key in _TASK_STR_FIELDS:
        v = value.get(key)
        if v is None:
            continue
        s = str(v)[:80]
        if key.endswith("confidence") and s not in _CONFIDENCE_VALUES:
            s = "low"
        out[key] = s
    for key in _TASK_LIST_FIELDS:
        v = value.get(key)
        if not isinstance(v, (list, tuple)):
            continue
        out[key] = [str(x)[:80] for x in v[:12]]
    ref = value.get("referent")
    if isinstance(ref, dict):
        out["referent"] = {
            "kind": str(ref.get("kind") or "")[:40],
            "role": str(ref.get("role") or "")[:20],
            "index": int(ref.get("index") or 0),
        }
    elif ref is not None:
        out["referent"] = None
    return out


@dataclass
class QualityReport:
    """Outcome of the QA pipeline for one assistant answer."""
    math_status: str = "not_checked"
    math_note: str = ""
    # Fase 5B.8C: per-claim results of _embedded_math_claims on the
    # answer that the report finally describes (original or adopted
    # improved). Entries: {"claim","status","detail"}.
    math_claims: list = field(default_factory=list)
    didactic_status: str = "not_checked"
    didactic_notes: list[str] = field(default_factory=list)
    improved: bool = False
    improved_text: str | None = None
    improvement_note: str = ""
    # Fase 5B.8D: transparency record for ONE improvement attempt.
    # {"decision": "accepted"|"rejected"|"failed", "reason": str,
    #  "text": str|None, "rounds": int, "truncated": bool}
    # 'text' is ONLY stored for rejected proposals (the accepted text
    # already lives in msg["variants"]). Capped at _MAX_IMPROVEMENT_TEXT.
    improvement: dict = field(default_factory=dict)
    rounds: int = 0
    error: str | None = None
    cancelled: bool = False
    # Fase 4: structured review detail + assessment history + timings.
    didactic_criteria: dict = field(default_factory=dict)
    didactic_confidence: float = 0.0
    review_history: list = field(default_factory=list)
    timings: dict = field(default_factory=dict)
    # Fase 5: hybrid deterministic layers + synthesis dimensions.
    structure_checks: dict = field(default_factory=dict)
    didactic_checks: dict = field(default_factory=dict)
    ai_review: dict = field(default_factory=dict)
    overall_status: str = ""
    technical_ok: bool = True
    coverage: float = 0.0
    confidence: float = 0.0
    # Fase 5B.3: deterministic answer-type classification.
    answer_type: str = ""   # lesson_plan | worked_math | explanation | general
    # Fase 6.4: optional task metadata {intent, intent_confidence,
    # response_type, response_confidence, secondary_intents,
    # secondary_response_types, strategy_confidence, strategy_warnings,
    # referent{kind,role,index}}. None on all pre-6.4 reports.
    task: dict | None = None

    def to_dict(self) -> dict:
        return {
            "math_status": self.math_status,
            "math_note": self.math_note,
            "math_claims": [dict(c) for c in self.math_claims
                            if isinstance(c, dict)],
            "didactic_status": self.didactic_status,
            "didactic_notes": list(self.didactic_notes),
            "improved": self.improved,
            "improved_text": None,  # never persist the full improved text twice
            "improvement_note": self.improvement_note,
            "improvement": _sanitize_improvement(self.improvement),
            "rounds": self.rounds,
            "error": self.error,
            "cancelled": self.cancelled,
            "didactic_criteria": dict(self.didactic_criteria),
            "didactic_confidence": self.didactic_confidence,
            "review_history": [dict(h) for h in self.review_history],
            "timings": dict(self.timings),
            "structure_checks": {k: dict(v) for k, v in self.structure_checks.items()},
            "didactic_checks": {k: dict(v) for k, v in self.didactic_checks.items()},
            "ai_review": dict(self.ai_review),
            "overall_status": self.overall_status,
            "technical_ok": self.technical_ok,
            "coverage": self.coverage,
            "confidence": self.confidence,
            "answer_type": self.answer_type,
            "task": _sanitize_task(self.task),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "QualityReport":
        if not isinstance(data, dict):
            return cls()
        # Fase 5B.9: every container field is read tolerantly — legacy or
        # hand-edited sessions may carry strings/None where a dict/list
        # is expected; a malformed report must never crash the chat UI.
        def _dict(v):
            return dict(v) if isinstance(v, dict) else {}
        def _dictmap(v):
            return {str(k): dict(x) for k, x in v.items()
                    if isinstance(x, dict)} if isinstance(v, dict) else {}
        def _list(v):
            return list(v) if isinstance(v, list) else []
        def _num(v, default=0.0):
            # Fase 5B.9.1: corrupt persisted numbers must not crash the
            # report loader; semantics unchanged (no clamping).
            try:
                return float(v)
            except (TypeError, ValueError):
                return default
        def _int(v, default=0):
            try:
                return int(v)
            except (TypeError, ValueError):
                return default
        history = [dict(h) for h in _list(data.get("review_history"))
                   if isinstance(h, dict)][:4]
        return cls(
            math_status=str(data.get("math_status", "not_checked")),
            math_note=str(data.get("math_note", "")),
            math_claims=[{"claim": str(c.get("claim") or ""),
                          "status": str(c.get("status") or ""),
                          "detail": str(c.get("detail") or "")}
                         for c in _list(data.get("math_claims"))
                         if isinstance(c, dict)],
            didactic_status=str(data.get("didactic_status", "not_checked")),
            didactic_notes=[str(n) for n in _list(data.get("didactic_notes"))][:5],
            improved=bool(data.get("improved", False)),
            improved_text=None,
            improvement_note=str(data.get("improvement_note", "")),
            improvement=_sanitize_improvement(data.get("improvement")),
            rounds=_int(data.get("rounds", 0)),
            error=data.get("error"),
            cancelled=bool(data.get("cancelled", False)),
            didactic_criteria=_dict(data.get("didactic_criteria")),
            didactic_confidence=_num(data.get("didactic_confidence")),
            review_history=history,
            timings=_dict(data.get("timings")),
            structure_checks=_dictmap(data.get("structure_checks")),
            didactic_checks=_dictmap(data.get("didactic_checks")),
            ai_review=_dict(data.get("ai_review")),
            overall_status=str(data.get("overall_status", "")),
            technical_ok=bool(data.get("technical_ok", True)),
            coverage=_num(data.get("coverage")),
            confidence=_num(data.get("confidence")),
            answer_type=str(data.get("answer_type", "") or ""),
            task=_sanitize_task(data.get("task")),
        )

    @property
    def has_attention(self) -> bool:
        return (self.math_status == "incorrect"
                or self.didactic_status in {"attention", "failed"}
                or self.error is not None)


# ---------------------------------------------------------------------------
# Educational-query detection
# ---------------------------------------------------------------------------

def is_educational_query(message: str) -> bool:
    """Whether the turn warrants the didactic reviewer.

    Reuses the teaching regex from ai_lab (les/docent/wiskunde/toets/...),
    so casual chat never triggers the reviewer.
    """
    if not message or len(message) > 2000:
        return False
    try:
        from core.ai_lab import _TEACHING_RE
        return bool(_TEACHING_RE.search(message))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Fase 5B.3 — answer-type classification (deterministic, no model call)
# ---------------------------------------------------------------------------

_LESSON_Q_RE = re.compile(
    r"(?i)\b(lesplan|lesontwerp|lesopzet|leerplan|lesproposal|"
    r"beoordeel\s+(dit|een|de)\s+les|didactische?\s+"
    r"(beoordeling|review|analyse|kwaliteitscontrole|toets))\b")
_MATH_TASK_RE = re.compile(
    r"(?i)\b(differentieer\w*|leid\w*(?:\s+[\w'-]+){1,4}\s+af|bereken\w*|"
    r"werk\w*(?:\s+[\w'-]+){0,6}\s+uit|herleid\w*|vereenvoudig\w*|"
    r"los\s+(?:de\s+|het\s+|deze\s+|die\s+)?(?:opgave|vergelijking|"
    r"stelsel|integrale?|afgeleide|breuk|som|machtsvergelijking|"
    r"ongelijkheid)\b|los\s+op\b|"
    r"bepaal\s+(?:de\s+|het\s+)?afgeleide\w*|integrale?|"
    r"reken\s+(?:de\s+|dit\s+)?(?:som|opgave|vergelijking)\s+(?:uit|na)|"
    r"toon\s+de\s+uitwerking|werk\s+uit\b)\b")
# Fase 5B.7.1 D1: math task with a bare expression as object —
# 'Los 3x+5=2x-7 op.', 'Werk 3x+5=2x-7 uit.' The expression must appear
# between verb and terminator (uit|op|na) inside one sentence; the
# _MATH_EXPR_RE guard in _classify_answer_type still applies.
_MATH_TASK_DIRECT_RE = re.compile(
    r"(?i)\b(?:los|werk\w*)\s+(?=[^.?!]{0,60}?(?:=|\^|f\(x\)|\\frac|"
    r"\d+\s*[+\-*/]\s*\d+|\b\w+\s*\^))[^.?!]{0,60}?\b(?:uit|op|na)\b")
_MATH_EXPR_RE = re.compile(
    r"[=^]|f\(x\)|\\frac|\\sqrt|\d+\s*[+\-*/]\s*\d+|\b\w+\s*\^")
_EXPLAIN_Q_RE = re.compile(
    r"(?i)\b(uitleg|leg\s+uit|leg\w*\s+[^.?!]{0,30}?\s+uit|hoe\s+werkt|"
    r"verklaar|leer\s+mij|"
    r"begrip|theorie|uitleggen|-assistent|noem\s+de\s+verschillen|"
    r"wanneer\s+gebruikt|wat\s+betekent|leg\s+mij\s+uit|"
    r"uitleg\s+(geef|van|over))\b|"
    r"wat\s+is\s+[^?]{0,40}(?:regel|theorie|concept|beginsel|methode|"
    r"differenti\w*|integral\w*|breuk\w*|vergelijking\w*|functie\w*|"
    r"formule\w*|algoritme\w*|differentieer\w*)\b")


def _classify_answer_type(question: str, answer: str) -> str:
    """Classify the turn into lesson_plan | worked_math | explanation |
    general — deterministic, uses BOTH question and answer shape.

    A question about teaching/math alone never triggers the lesson-plan
    layer; the answer must actually look like a plan (goal + timed phases)
    or the question must explicitly ask for a plan/review.
    """
    q = question or ""
    a = answer or ""
    if _LESSON_Q_RE.search(q):
        return "lesson_plan"
    # Answer-side plan signal: explicit goal + several phase/time lines.
    if _GOAL_RE.search(a):
        buckets = _line_buckets(a)
        if len(buckets.get("phase", [])) >= 3 or len(buckets.get("time", [])) >= 3:
            return "lesson_plan"
    if (_MATH_TASK_RE.search(q) or _MATH_TASK_DIRECT_RE.search(q)) and (
            _MATH_EXPR_RE.search(q) or _MATH_EXPR_RE.search(a[:2500])):
        return "worked_math"
    if _EXPLAIN_Q_RE.search(q):
        return "explanation"
    # Answer fallback: a worked solution is mostly steps/equations.
    if a and len(re.findall(r"(?m)^\s*(?:\d+[.)]|[-*•])", a)) >= 4 \
            and len(re.findall(r"=", a)) >= 4:
        return "worked_math"
    return "general"


# ---------------------------------------------------------------------------
# Deterministic math check (no AI call)
# ---------------------------------------------------------------------------

def deterministic_math_check(question: str, answer: str) -> tuple[str, str]:
    """Return (math_status, math_note) using the exact verifier only."""
    try:
        result = verify_math_response(question, answer)
    except Exception as exc:  # verifier itself failed — report honestly
        return "failed", f"Verificatie mislukt: {exc}"
    if result is None:
        return "not_checked", "Geen deterministisch te verifieren wiskunde gevonden."
    if result.status == VerificationStatus.VERIFIED:
        return "verified", result.summary
    if result.status == VerificationStatus.INCORRECT:
        return "incorrect", f"{result.summary} {result.details}".strip()
    return "unsupported", result.summary or "Buiten het bereik van de deterministische controle."


# ---------------------------------------------------------------------------
# Didactic reviewer — structured JSON assessment (Fase 4)
# ---------------------------------------------------------------------------

CRITERIA = [
    "doel_toetsbaar",        # toetsbaar, concret lesdoel
    "doel_activiteit",       # aansluiting doel <-> leeractiviteiten
    "lesopbouw",             # logische opbouw van de les
    "werkvormen",            # geschiktheid van werk-/leervormen
    "differentiering",       # ondersteuning/basis/verdieping
    "formatieve_evaluatie",  # feedback tijdens het leerproces
    "summatieve_evaluatie",  # passende afronding/afsluiting
    "tijdsindeling",         # realistische tijdsindeling
]

_CRITERION_VALUES = {"pass", "warn", "fail", "unknown"}


@dataclass
class DidacticReview:
    """Structured reviewer output; ``ok`` is False on unparseable JSON."""
    verdict: str = "insufficient"   # approved | attention | insufficient
    criteria: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    confidence: float = 0.0
    raw: str = ""
    ok: bool = False

    def to_dict(self) -> dict:
        # Fase 5B.8C: explicit ok-flag — success and technical failure now
        # share one shape; old reports without 'ok' stay readable.
        return {"verdict": self.verdict, "criteria": dict(self.criteria),
                "issues": list(self.issues), "suggestions": list(self.suggestions),
                "confidence": self.confidence, "ok": self.ok}


_REVIEW_SYSTEM = """Je bent een strenge vakdidactische reviewer voor voortgezet
onderwijs (vmbo/havo/vwo). Beoordeel de onderwijskundige inhoud op
bruikbaarheid in een echte klas. Verzin nooit ontbrekende lescontext: als
niveau, leerjaar of duur niet Given is, scoor het criterium "unknown" in
plaats van "fail". Onderscheid ontbrekende informatie van echte fouten.

Antwoord ALLEEN met een JSON-object, geen andere tekst:
{"verdict":"approved|attention|insufficient",
 "criteria":{"doel_toetsbaar":"pass|warn|fail|unknown",
   "doel_activiteit":"pass|warn|fail|unknown","lesopbouw":"pass|warn|fail|unknown",
   "werkvormen":"pass|warn|fail|unknown","differentiering":"pass|warn|fail|unknown",
   "formatieve_evaluatie":"pass|warn|fail|unknown",
   "summatieve_evaluatie":"pass|warn|fail|unknown",
   "tijdsindeling":"pass|warn|fail|unknown"},
 "issues":["concreet probleem, max 3"],
 "suggestions":["concrete verbetering, max 3"],
 "confidence":0.0}
""".replace("Given", "gegeven")


def _extract_lesson_context(question: str) -> dict:
    """Pull level/grade/duration hints out of the user question."""
    ctx: dict = {}
    m = re.search(r"\b(vmbo|havo|vwo|mbo|basisschool|universiteit)\b", question, re.I)
    if m:
        ctx["niveau"] = m.group(1).lower()
    m = re.search(r"\b([1-6])\s*(?:e?|de)?\s*(?:leerjaar|lj|havo|vwo|vmbo|klas)\b", question, re.I)
    if m:
        ctx["leerjaar"] = int(m.group(1))
    m = re.search(r"(\d{1,3})\s*(?:min|minuten|minute)\b", question, re.I)
    if m:
        ctx["lesduur_min"] = int(m.group(1))
    return ctx


def _review_prompt(question: str, answer: str) -> str:
    ctx = _extract_lesson_context(question)
    ctx_json = json.dumps(ctx, ensure_ascii=False) if ctx else "{}"
    return (f"Context uit de vraag: {ctx_json}\n\n"
            f"Gebruikersvraag:\n{question[:1500]}\n\n"
            f"Te beoordelen antwoord:\n{answer[:6000]}\n\n"
            "Geef nu ALLEEN het JSON-beoordelingsobject.")


def _parse_review_json(raw: str) -> DidacticReview:
    """Parse and validate the reviewer JSON. Anything unparseable or
    incomplete yields ok=False -> the caller reports 'failed', never
    'approved'."""
    review = DidacticReview(raw=(raw or "")[:2000])
    text = (raw or "").strip()
    # Strip markdown fences and isolate the JSON object.
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return review
    try:
        data = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, ValueError):
        return review
    if not isinstance(data, dict):
        return review

    verdict = str(data.get("verdict", "")).lower()
    if verdict not in {"approved", "attention", "insufficient"}:
        verdict = "insufficient"

    criteria: dict = {}
    raw_criteria = data.get("criteria")
    if isinstance(raw_criteria, dict):
        for key in CRITERIA:
            val = str(raw_criteria.get(key, "unknown")).lower()
            criteria[key] = val if val in _CRITERION_VALUES else "unknown"
    # Missing criteria stay absent -> treated as unknown downstream.

    def _strlist(value, cap=3):
        if not isinstance(value, list):
            return []
        return [str(v)[:300] for v in value if str(v).strip()][:cap]

    try:
        confidence = max(0.0, min(1.0, float(data.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0

    review.verdict = verdict
    review.criteria = criteria
    review.issues = _strlist(data.get("issues"))
    review.suggestions = _strlist(data.get("suggestions"))
    review.confidence = confidence
    review.ok = True
    return review


def review_verdict_status(review: DidacticReview) -> tuple[str, list[str]]:
    """Map a DidacticReview onto the legacy (status, notes) contract.

    Strict approval rule: 'approved' requires verdict=approved AND every
    one of the 8 criteria == 'pass'. warn/fail/unknown/missing all block
    approval. 'insufficient' or unparseable output -> 'failed', never
    silently approved. Confidence alone never approves.
    """
    if not review.ok:
        return "failed", ["Reviewer gaf geen geldige JSON-beoordeling."]
    if review.verdict == "insufficient":
        return "failed", review.issues or ["Beoordeling onvolledig — insufficient."]
    # Incomplete assessment (model skipped criteria entirely) is not a
    # reliable review — report failed, never attention/approved.
    if len(review.criteria) < len(CRITERIA):
        return "failed", ["Beoordeling onvolledig — niet alle criteria aanwezig."]
    all_pass = all(review.criteria.get(c) == "pass" for c in CRITERIA)
    if review.verdict == "approved" and all_pass:
        return "approved", []
    notes = review.issues or [
        f"Criterium '{c}': {review.criteria.get(c, 'unknown')}"
        for c in CRITERIA
        if review.criteria.get(c, "unknown") != "pass"
    ][:3]
    return "attention", notes


def review_answer(model: str, question: str, answer: str,
                  timeout: int = 90) -> DidacticReview:
    """Run the structured didactic reviewer; raises on transport failure."""
    from core.ai_lab import ollama_chat
    raw = ollama_chat(model, [{"role": "system", "content": _REVIEW_SYSTEM}],
                      _review_prompt(question, answer), check_intent=False,
                      timeout=timeout)
    return _parse_review_json(raw)


def didactic_review(model: str, question: str, answer: str) -> tuple[str, list[str]]:
    """Backward-compatible wrapper around review_answer."""
    return review_verdict_status(review_answer(model, question, answer))


# ---------------------------------------------------------------------------
# Fase 5 — deterministic structure & didactic rule checks (no AI needed)
# ---------------------------------------------------------------------------

_STRUCTURE_STATES = {"present", "missing", "insufficient", "not_applicable", "unknown"}
_RULE_RESULTS = {"pass", "fail", "unknown"}

# Central time tolerance (eis 4): declared-vs-planned deviation allowed.
TIME_TOLERANCE_RATIO = 0.15   # ±15%
TIME_TOLERANCE_MIN = 5        # ...or ±5 minutes, whichever is larger
PAUSE_ALLOWANCE_RATIO = 0.10  # pauses/breaks may add ~10% on top

# Fase 5B.6C: 'doel' needs a boundary — 'Doelgroepenverklaring:' is a
# target-group section, NOT a lesson goal.  Plural 'doelen' allowed.
_GOAL_LABEL_RE = re.compile(
    r"(?i)^(?:les|leer)?doel(?:en)?(?=[\s:;\-–—*]|$)")
_GOAL_RE = re.compile(
    r"(?im)^\s*[#*_>\s]*(?:les|leer)?doel(?:en)?(?=[\s:;\-–—*]|$)"
    r"\s*[:;\-–—]?\s*(.+)$")
_MD_LEAD_RE = re.compile(r"^[#*_>\s\-•]+")
_GOAL_FALLBACK_RE = re.compile(r"(?i)(leerling\w*\s+(?:kan|zal|gaat)\s+[^.\n]{10,120})")
_OBSERVABLE_RE = re.compile(
    r"(?i)\b(kan|berekent|rekent\s+uit|lost\s+op|noteert|tekent|noemt|"
    r"toont|gebruikt|past\s+toe|implementeert|verklaart\s+met|identificeert|"
    r"werkt\s+uit|vult\s+in|maakt|schrijft|leest\s+af|bepaalt|vindt)\b")
_ABSTRACT_RE = re.compile(r"(?i)\b(begrijpt|inzicht|bevordert|stimuleert|"
                          r"bewustzijn|waardering|interesse)\b")
# Fase 5B.6C: differentiation may also be expressed as question tiers
# (Instapvraag/Kernvraag/Daagvraag) — real support levels, not just
# Aufgaben-Blöcke.  'kern' stays narrow so 'kerndoel' never matches.
_LEVEL_LABEL_ALT = (r"ondersteuning|basis|verdieping|instap\w*|"
                    r"kern(?:\w*vraag)?|daag\w*|extra|uitdaging")

_LEVEL_LABEL_RE = re.compile(
    r"(?i)\b(ondersteuning|basis|verdieping|instap|kern\b|daag\w*|"
    r"extra|uitdaging)\b")
# 'zelfstandig'/'hulp' are didactic terms, NOT differentiation levels —
# they only count when real level labels are present (Bug 5).
_DIFF_LEVEL_LABELS = ("ondersteuning", "basis", "verdieping", "instap",
                      "kern", "daag", "extra", "uitdaging")
_DIFF_KEYWORDS = ("differentieer", "differentiatie", "niveau", "instap",
                  "verdieping", "ondersteuning", "daag", "extra")
_FORMATIVE_RE = re.compile(r"(?i)\b(formatief|exit[- ]?ticket|doejong|"
                           r"tussentijd|tijdens\s+de\s+les|denk[- ]?hardop|"
                           r"mini[- ]?check|observatie|peiling|feedback)\b")
_SUMMATIVE_RE = re.compile(r"(?i)\b(summatief|toets|proefwerk|examen|"
                           r"eind assessing|beoordeling|cijfer|rapportcijfer|"
                           r"tussentijdse\s+toets)\b")
_TIME_RE = re.compile(
    r"(\d{1,3})\s*(minuten|min|minute|uur|u\.)\b", re.I)
_TIME_INTERVAL_RE = re.compile(
    r"(\d{1,3})\s*[-–]\s*(\d{1,3})\s*(minuten|min|minute|uur|u\.)\b", re.I)
_TOTAL_TIME_RE = re.compile(
    r"(?i)(?:totaal|tijdsindeling|lesduur|duur|som)\b[^\n]{0,60}?"
    r"(\d{1,3})\s*(minuten|min|minute)\b|=\s*(\d{1,3})\s*"
    r"(minuten|min|minute)\b[^\n]{0,30}(?:lesduur|totaal|minuten)?")
_MATERIAL_RE = re.compile(r"(?i)\b(materiaal|benodigd|voorkennis|werktuigen|"
                          r"rekenmachine|rooster|digitaal|papier|kaarten|"
                          r"stroken|bord)\b")

_STOPWORDS = {"de","het","een","en","of","te","in","op","met","voor","van",
              "aan","is","zijn","dat","dit","je","je","we","om","als",
              "wordt","worden","kan","kunnen","leerling","leerlingen",
              "les","klassikaal","opgave","opgaven","uitvoeren","starten"}

# Fase 5B: related-term normalisation for didactic overlap checks.
# Maps surface variants onto shared concept tokens — conservative: only
# clear synonyms/domain terms, never fuzzy matching.
_TERM_SYNONYMS = {
    "optellen": "som", "optelt": "som", "sommen": "som", "som": "som",
    "aftrekken": "som", "vermenigvuldigen": "product", "delen": "quotiënt",
    "breuken": "breuk", "breuk": "breuk", "noemers": "breuk", "noemer": "breuk",
    "tellers": "breuk", "teller": "breuk",
    "vereenvoudigen": "herleiden", "vereenvoudig": "herleiden",
    "herleiden": "herleiden", "uitwerken": "herleiden",
    "differentiëren": "differentieer", "differentiëren": "differentieer",
    "differentieer": "differentieer", "afgeleide": "differentieer",
    "differentiaal": "differentieer", "integreren": "integraal",
    "integralen": "integraal", "integrale": "integraal",
    "vergelijkingen": "vergelijking", "vergelijking": "vergelijking",
    "oplossen": "oplossing", "oplossing": "oplossing", "opgave": "opdracht",
    "opdrachten": "opdracht", "toets": "toetsing", "toetsen": "toetsing",
    "beoordelen": "beoordeling", "beoordeling": "beoordeling",
    "uitleggen": "uitleg", "uitleg": "uitleg", "demo": "uitleg",
    "voorbeeld": "voorbeeld", "voorbeelden": "voorbeeld",
    "klassikaal": "plenair", "frontaal": "plenair",
    "groepswerk": "samenwerking", "samenwerken": "samenwerking",
    "tweede": "tweede", "derde": "derde",
}


def _norm_term(word: str) -> str:
    """Normalise a content word: lowercase, strip plural, map synonyms."""
    w = word.casefold()
    if w in _TERM_SYNONYMS:
        return _TERM_SYNONYMS[w]
    # crude plural strip for Dutch (-en, -s, -e)
    for suf in ("eren", "en", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            cand = w[:-len(suf)]
            if cand in _TERM_SYNONYMS:
                return _TERM_SYNONYMS[cand]
            w = cand
            break
    return _TERM_SYNONYMS.get(w, w)


def _content_words(text: str, min_len: int = 4) -> set:
    words = re.findall(r"[a-zA-Zà-ÿ]{%d,}" % min_len, text.casefold())
    return {_norm_term(w) for w in words if w not in _STOPWORDS}


# Generic evaluation/didactic vocabulary — describes the CHECK, not the
# subject being tested. Stored raw, normalised once through _norm_term so
# stems match _content_words output ('peilen'->'peil', 'vragen'->'vrag').
_GENERIC_EVAL_TERMS = {
    "evaluatie", "toetsing", "toetsen", "toets", "toetsje", "exit",
    "ticket", "formatief", "formele", "summatieve", "sluiptoets",
    "vraag", "vragen", "leerling", "leerlingen", "opdracht", "opdrachten",
    "beoordeling", "beoordeel", "cijfer", "cijfers", "afsluiting",
    "bespreken", "bespreking", "besproken", "fouten", "fout", "natoets",
    "diagnostisch", "quiz", "twee", "drie", "vier", "vijf", "zes", "tien",
    "stappen", "peilen", "peiling", "begrip", "swaluwstaartje",
    "swaluwstaartjes", "veelgemaakte", "observatie", "observeer",
    "reflectie", "reflecteer", "notitie", "aantekening", "aantekeningen",
    "terugkoppeling", "betrokkenheid", "involvement", "presentatie",
    "presentaties", "beslissing", "beslis", "feedback", "docent",
    "geeft", "loopt", "rond",
}
_GENERIC_EVAL_NORM = {_norm_term(w) for w in _GENERIC_EVAL_TERMS}


_PHASE_START_RE = re.compile(
    r"(?i)^\s*(?:\d{1,2}[.)]\s+|[-*•]\s+)?\s*"
    r"(voorkennis|activer\w+|uitleg|instructie|begeleid\w*\s+(?:oefen|werk|verwerk)|"
    r"zelfstandig\s+(?:oefen|werk|verwerk|opdrachten)|gezamenlijk\w*\s+"
    r"(?:oefen|werk|voorbeelden|opdrachten)|begeleide\s+inoefening|"
    r"zelfstandige\s+(?:inoefening|verwerking)|oefening\w*|opdracht\w*|"
    r"bespreking|bespreek|feedback|exit[- ]?ticket|evaluatie|toets\w*|"
    r"afronding|afsluiting|intro\w*|start|slot|kern\b|verdieping\b|"
    r"extra\s+uitdaging|hulp\b)")


def _line_buckets(text: str) -> dict:
    """Classify non-empty lines into didactic buckets.

    Bug 1 fix: explicit lesson phases (numbered steps, phase keywords,
    time-carrying activity lines) are recognised FIRST and always land in
    ``phase`` + their content bucket — they can no longer vanish into the
    generic ``time``/``materials`` buckets and leave activities empty.
    """
    buckets = {"goal": [], "structure": [], "activity": [], "phase": [],
               "diff": [], "formative": [], "summative": [], "time": [],
               "materials": [], "other": []}
    for raw in (text or "").splitlines():
        line = _MD_LEAD_RE.sub("", raw.strip()).strip()
        if not line or len(line) < 4:
            continue
        low = line.casefold()
        numbered = bool(re.match(r"^\d{1,2}[.)]\s", raw.strip()))
        is_phase = bool(_PHASE_START_RE.match(line)) or (
            numbered and _TIME_RE.search(line))

        # Phase lines: record as phase AND content-classify below.
        if is_phase:
            buckets["phase"].append(line)
            buckets["structure"].append(line)

        if _GOAL_RE.match(line) or _GOAL_LABEL_RE.match(low):
            buckets["goal"].append(line)
        elif is_phase:
            # Phase content classification — a phase can feed several
            # didactic buckets (e.g. exit-ticket phase = formative eval).
            if _FORMATIVE_RE.search(line):
                buckets["formative"].append(line)
            if _SUMMATIVE_RE.search(line):
                buckets["summative"].append(line)
            if _MATERIAL_RE.search(line):
                buckets["materials"].append(line)
            if _LEVEL_LABEL_RE.search(line) and any(
                    k in low for k in _DIFF_KEYWORDS):
                buckets["diff"].append(line)
            buckets["activity"].append(line)
            if _TIME_RE.search(line):
                buckets["time"].append(line)
        elif any(k in low for k in _DIFF_KEYWORDS) or _LEVEL_LABEL_RE.search(line):
            buckets["diff"].append(line)
        elif _FORMATIVE_RE.search(line):
            buckets["formative"].append(line)
        elif _SUMMATIVE_RE.search(line):
            buckets["summative"].append(line)
        elif _MATERIAL_RE.search(line):
            buckets["materials"].append(line)
        elif _TIME_RE.search(line) or re.match(r"(?i)\d+\s*min", low):
            buckets["time"].append(line)
        elif re.match(r"(?i)(stap|fase|activiteit|opbouw|instructie|"
                      r"activering|oefening|bespreking|afsluiting|intro)", low):
            buckets["structure"].append(line)
        elif re.search(r"(?i)\b(oefen\w*|opdracht\w*|werkvorm\w*|leeractiviteit|"
                       r"leerling\w*\s+(?:werkt|doet|rekent|lost|maakt)|"
                       r"klassikaal|in tweetallen|individueel|groepswerk|"
                       r"stille\s+werk|denkraam|think-pair|carousel|"
                       r"stations|quiz|gesprek|discussie|presentatie)\b", line):
            buckets["activity"].append(line)
        else:
            buckets["other"].append(line)
    return buckets


def _extract_goal_text(text: str) -> str:
    lines = (text or "").splitlines()
    for i, raw in enumerate(lines):
        norm = _MD_LEAD_RE.sub("", raw.strip()).strip()
        if _GOAL_RE.match(norm) or _GOAL_LABEL_RE.match(
                norm.casefold()):
            parts = [norm]
            # absorb following non-empty lines until a heading-ish break
            for nxt in lines[i + 1:i + 4]:
                s = nxt.strip()
                if not s:
                    break
                if re.match(r"(?i)^(stap|fase|opbouw|werkvorm|evaluatie|"
                            r"differentiat|tij|materiaal|voorkennis|#|\d+\.)", s):
                    break
                parts.append(s)
            return " ".join(parts)
    m = _GOAL_FALLBACK_RE.search(text or "")
    return m.group(1) if m else ""


def _structure_check(answer: str, question: str, ctx: dict) -> dict:
    """Deterministic presence/substance checks. Never keyword-only."""
    checks: dict[str, dict] = {}

    def put(cid, state, detail=""):
        checks[cid] = {"state": state, "detail": detail[:240]}

    goal_text = _extract_goal_text(answer)
    buckets = _line_buckets(answer)

    # --- goal presence & testability ---
    if not goal_text:
        put("has_lesson_goal", "missing", "Geen doel-sectie of leerdoelzin gevonden.")
        put("goal_testable", "missing", "Geen doel om te toetsen.")
    else:
        put("has_lesson_goal", "present", goal_text[:160])
        has_observable = bool(_OBSERVABLE_RE.search(goal_text))
        has_numbers = bool(re.search(r"\d", goal_text)) or "exit" in goal_text.casefold()
        abstract_only = bool(_ABSTRACT_RE.search(goal_text)) and not has_observable
        if has_observable or has_numbers:
            put("goal_testable", "present",
                "Doel bevat observeerbaar gedrag of concrete uitkomst.")
        elif abstract_only:
            put("goal_testable", "insufficient",
                "Doel is abstract ('begrijpt/inziet') — niet directe toetsbaar.")
        else:
            put("goal_testable", "unknown",
                "Doel gevonden maar toetsbaarheid niet betrouwbaar vast te stellen.")

    # --- lesson structure ---
    phase_lines = buckets["structure"] + buckets["activity"]
    n_time_mentions = len(buckets["time"])
    if len(phase_lines) >= 2 or n_time_mentions >= 2:
        put("has_lesson_structure", "present",
            f"{len(phase_lines)} fase-/activiteitsregels, {n_time_mentions} tijdsaanduidingen.")
    elif phase_lines or n_time_mentions:
        put("has_lesson_structure", "insufficient",
            "Enkele structuur_elementen, maar onvolledige lesopbouw.")
    else:
        put("has_lesson_structure", "missing",
            "Geen herkenbare lesopbouw (activering/instructie/oefening/evaluatie).")

    # --- goal <-> activity link (weak heuristic -> unknown on doubt) ---
    # Fase 5B.6C: 'other' carries unclassified exercise/example content —
    # excluding it made real plans look disconnected from their goal.
    activity_text = " ".join(buckets["activity"] + buckets["structure"]
                             + buckets["other"])
    if goal_text and activity_text:
        g_words = _content_words(goal_text)
        a_words = _content_words(activity_text)
        if g_words and a_words:
            overlap = len(g_words & a_words) / max(1, len(g_words))
            if overlap >= 0.3:
                put("goal_activity_link", "present",
                    f"{round(overlap*100)}% van doelbegrippen keert terug in activiteiten.")
            elif overlap > 0:
                put("goal_activity_link", "unknown",
                    f"Lage overlap ({round(overlap*100)}%) — doel-activiteit-aansluiting onzeker.")
            else:
                put("goal_activity_link", "unknown",
                    "Geen gemeenschappelijke kernbegrippen gevonden — doel-activiteit-koppeling niet vast te stellen.")
        else:
            put("goal_activity_link", "unknown", "Te weinig inhoudswoorden voor vergelijking.")
    else:
        put("goal_activity_link", "unknown", "Doel of activiteiten niet te isoleren.")

    # --- differentiation: labels AND distinct substance ---
    diff_lines = buckets["diff"]
    level_blocks = _level_blocks(answer)
    if len(level_blocks) >= 2:
        texts = [t for _, t in level_blocks]
        distinct = _blocks_distinct(texts)
        if distinct:
            put("has_differentiation", "present",
                f"{len(level_blocks)} niveaus met van elkaar verschillende opdrachten.")
        else:
            put("has_differentiation", "insufficient",
                "Meerdere niveaulabels, maar opdrachten zijn (vrijwel) identiek.")
    elif diff_lines:
        put("has_differentiation", "insufficient",
            "Differentiatiesectie aanwezig maar geen twee uitgewerkte niveaus.")
    else:
        put("has_differentiation", "missing",
            "Geen differentiatie herkend.")

    # --- formative evaluation ---
    if buckets["formative"]:
        put("has_formative_evaluation", "present",
            buckets["formative"][0][:160])
    else:
        put("has_formative_evaluation", "missing",
            "Geen formatieve evaluatie (exit-ticket, doejong, observatie) gevonden.")

    # --- summative evaluation (only when relevant) ---
    wants_summative = bool(_SUMMATIVE_RE.search(question or "")) or \
        any("toets" in l.casefold() or "examen" in l.casefold()
            for l in buckets["summative"])
    if buckets["summative"] and len(" ".join(buckets["summative"])) > 15:
        put("has_summative_evaluation", "present",
            buckets["summative"][0][:160])
    elif wants_summative:
        put("has_summative_evaluation", "missing",
            "Toets/evaluatie gevraagd of beloofd maar niet uitgewerkt.")
    else:
        put("has_summative_evaluation", "not_applicable",
            "Geen summatieve evaluatie vereist voor deze vraag.")

    # --- time planning: ONE central tolerance rule ---
    declared = ctx.get("lesduur_min") or _declared_duration(answer)
    planned = _planned_minutes(answer)
    pauses = _pause_minutes(answer)
    if planned is None and not declared:
        put("time_planning", "unknown", "Geen tijdsaanduidingen gevonden.")
    elif planned is None:
        put("time_planning", "unknown",
            f"Lesduur {declared} min opgegeven maar geen fase-tijden gevonden.")
    elif declared:
        tolerance = max(TIME_TOLERANCE_MIN, declared * TIME_TOLERANCE_RATIO)
        allowed = declared * (1 + TIME_TOLERANCE_RATIO + PAUSE_ALLOWANCE_RATIO)
        total = planned + pauses
        if total <= allowed and planned >= declared - tolerance:
            put("time_planning", "present",
                f"Gepland {planned}+{pauses} pauze min vs. {declared} min (tolerantie ±{round(tolerance)}).")
        elif total > allowed:
            put("time_planning", "insufficient",
                f"Geplande tijd {total} min overschrijdt lesduur {declared} min "
                f"(toegestaan tot ~{round(allowed)}).")
        else:
            put("time_planning", "insufficient",
                f"Geplande tijd {total} min is (ruim) onder de lesduur {declared} min.")
    else:
        put("time_planning", "present",
            f"{planned} min fase-tijd + {pauses} min pauze finding, geen referentieduur.")

    # --- materials / prerequisites ---
    if _MATERIAL_RE.search(question or "") or buckets["materials"]:
        if buckets["materials"] and len(" ".join(buckets["materials"])) > 10:
            put("materials_prerequisites", "present",
                buckets["materials"][0][:160])
        elif _MATERIAL_RE.search(question or ""):
            put("materials_prerequisites", "missing",
                "Materialen/voorkennis gevraagd of beloofd maar niet ingevuld.")
        else:
            put("materials_prerequisites", "unknown",
                "Materialensectie te summier om te beoordelen.")
    else:
        put("materials_prerequisites", "not_applicable",
            "Geen/voorkennisvereiste voor deze vraag.")

    return checks


def _level_blocks(text: str) -> list[tuple[str, str]]:
    """Extract (label, block_text) pairs for differentiation levels."""
    lines = (text or "").splitlines()
    blocks: list[tuple[str, str]] = []
    current_label: str | None = None
    buf: list[str] = []

    def flush():
        nonlocal current_label, buf
        if current_label and buf:
            blocks.append((current_label, " ".join(buf).strip()))
        buf = []

    for raw in lines:
        # Bug 5: 'hulp'/'zelfstandig' are didactic terms, not level labels.
        # Fase 5B.6C: strip markdown lead ('- **Instapvraag:**') before
        # matching — bold markers broke the label anchor.
        line = _MD_LEAD_RE.sub("", raw.strip()).strip()
        m = re.match(r"(?i)^\s*(?:[-*•]|\d+[.)])?\s*"
                     r"(?:differ\w+|niveaus?)?\s*[:\-–]?\s*"
                     r"(" + _LEVEL_LABEL_ALT + r")\b\s*[:=\-–]?\s*(.*)$", line)
        if m and (m.group(2) or line.casefold().startswith(
                ("ondersteuning", "basis", "verdieping", "instap", "kern",
                 "daag", "extra", "uitdaging"))):
            flush()
            current_label = m.group(1).lower()
            rest = m.group(2).strip()
            # Inline lists: "Basis = xxx; Verdieping = yyy" on one line.
            parts = re.split(
                r";\s*(?=(?:" + _LEVEL_LABEL_ALT + r")\b\s*[:=])",
                rest, flags=re.I)
            if parts:
                buf.append(parts[0].strip())
                for extra in parts[1:]:
                    em = re.match(
                        r"(?i)(" + _LEVEL_LABEL_ALT + r")\b\s*[:=]?\s*(.*)",
                        extra.strip())
                    if em:
                        flush()
                        current_label = em.group(1).lower()
                        if em.group(2).strip():
                            buf.append(em.group(2).strip())
            elif rest:
                buf.append(rest)
        elif current_label:
            buf.append(raw.strip())
    flush()
    return [(l, t) for l, t in blocks if len(t) >= 10]


def _blocks_distinct(texts: list[str]) -> bool:
    """True when level blocks differ meaningfully (not identical copy)."""
    if len(texts) < 2:
        return False
    word_sets = [_content_words(t, 3) for t in texts]
    # Pairwise Jaccard — all pairs too similar => not real differentiation.
    for i in range(len(word_sets)):
        for j in range(i + 1, len(word_sets)):
            a, b = word_sets[i], word_sets[j]
            if not a or not b:
                continue
            sim = len(a & b) / len(a | b)
            if sim > 0.85:
                return False
    return True


def _declared_duration(text: str) -> int | None:
    """Find a lesson-duration declaration inside the answer itself."""
    for m in re.finditer(r"(?i)(\d{1,3})\s*(?:min|minuten)\b[^\n]{0,40}", text or ""):
        pass
    # Prefer explicit 'lesuur/45 min'-style declarations near the top.
    head = "\n".join((text or "").splitlines()[:6])
    m = re.search(r"(\d{1,3})\s*(?:min|minuten)\b", head)
    return int(m.group(1)) if m else None


def _explicit_total_minutes(text: str) -> int | None:
    """Detect an explicitly stated total lesson time ('Totaal: 50 min',
    'Tijdsindeling: 5+10+10+15+5+5 = 50 minuten', 'lesduur 50 min')."""
    for line in (text or "").splitlines():
        low = line.casefold()
        if not re.search(r"\b(totaal|tijdsindeling|lesduur|som|totaalduur)\b", low):
            continue
        if re.search(r"\d\s*min[^\n]*[+\-–]\s*\d\s*min", low):
            # Time-listing line: only trust an explicit '= N min' result.
            m = re.search(r"=\s*(\d{1,3})\s*(minuten|min|minute)\b", line)
            if m:
                return int(m.group(1))
            continue
        m = re.search(r"(\d{1,3})\s*(minuten|min|minute)\b", line)
        if m:
            return int(m.group(1))
    return None


def _minutes_value(val: int, unit: str) -> int:
    """'uur'/'u.' -> x60; anything else is already minutes."""
    return val * 60 if re.match(r"(?i)uur|u\.$", unit) else val


def _planned_minutes(text: str) -> int | None:
    """Total planned minutes.

    Bug 2 fix: an explicit total ('Totaal: 50 min', '= 50 minuten') is
    authoritative — phase mentions are NOT added on top (no double
    counting). Identical phase entries dedupe; intervals '5–10 min'
    count the upper bound; only explicit 'uur'/'u.' multiplies by 60.
    """
    text = text or ""
    explicit = _explicit_total_minutes(text)
    if explicit is not None:
        return explicit

    total = 0
    found = False
    seen: list[tuple[str, int]] = []
    for line in text.splitlines():
        low = line.casefold()
        n_times = len(re.findall(r"\d+\s*(?:minuten|min|minute|uur|u\.)", low))
        # Skip pure summary/declaration lines (single time + duration word).
        if n_times <= 1 and re.search(
                r"(?i)\b(totaal|tijdsindeling|lesduur|duur|lesuur|"
                r"lesplan|les\b|klas\b|uur)\b", low):
            continue
        label = re.sub(r"\W+", "",
                       re.split(r"[(\.:]", low, maxsplit=1)[0])[:25]
        line_total = 0
        consumed: list[tuple[int, int]] = []
        for m in _TIME_INTERVAL_RE.finditer(line):
            line_total += _minutes_value(int(m.group(2)), m.group(3))
            consumed.append(m.span())
            found = True
        for m in _TIME_RE.finditer(line):
            if any(s <= m.start() < e or s < m.end() <= e for s, e in consumed):
                continue
            line_total += _minutes_value(int(m.group(1)), m.group(2))
            found = True
        if line_total:
            # Fase 5B.6C: lesson plans repeat each phase in summary AND
            # detail sections — dedupe on (total, phase label). Exact
            # label matches always dedupe; fuzzy matching (typos like
            # 'Zelfstandige'/'Selfstandige') requires a sufficiently
            # distinctive label (>=10 chars) so short labels like
            # 'Fase A'/'Fase B' are never merged (Fase 5B.7.1 D2).
            dup = any(t == line_total and (
                        label == lab0 or
                        (len(label) >= 10 and len(lab0) >= 10 and
                         difflib.SequenceMatcher(None, label, lab0).ratio() >= 0.8))
                      for lab0, t in seen)
            if not dup:
                seen.append((label, line_total))
                total += line_total
    return total if found else None


def _pause_minutes(text: str) -> int:
    total = 0
    for line in (text or "").splitlines():
        if re.search(r"(?i)\b(pauze|break|uitblazen| bewegen|beweging)\b", line):
            m = _TIME_RE.search(line)
            if m:
                total += int(m.group(1))
    return total


def didactic_rules_check(answer: str, question: str, ctx: dict) -> dict:
    """Content-relationship rules. Each returns pass|fail|unknown + evidence."""
    rules: dict[str, dict] = {}
    goal_text = _extract_goal_text(answer)
    buckets = _line_buckets(answer)

    def put(rid, result, evidence=""):
        rules[rid] = {"result": result, "evidence": evidence[:240]}

    # goal_observability — mirror of structure goal_testable but rule-level
    if not goal_text:
        put("goal_observability", "unknown", "Geen doel-tekst te isoleren.")
    elif _OBSERVABLE_RE.search(goal_text) or re.search(r"\d", goal_text):
        put("goal_observability", "pass", "Doel bevat observeerbaar element.")
    elif _ABSTRACT_RE.search(goal_text):
        put("goal_observability", "fail",
            "Doel niet observeerbaar ('begrijpt/inziet' zonder concreet resultaat).")
    else:
        put("goal_observability", "unknown", "Toetsbaarheid doel onzeker.")

    # activity_goal_overlap
    # Fase 5B.6C: include 'other' — worked examples and exercises often land
    # there; without them a real plan shows zero goal overlap.
    activity_text = " ".join(buckets["activity"] + buckets["structure"]
                             + buckets["other"])
    if goal_text and activity_text:
        g, a = _content_words(goal_text), _content_words(activity_text)
        if g and a:
            overlap = len(g & a) / len(g)
            if overlap >= 0.3:
                put("activity_goal_overlap", "pass",
                    f"{round(overlap*100)}% doelbegrippen in activiteiten.")
            else:
                # Same conservatism as eval_matches_goal: low lexical
                # overlap is not proof of mismatch. Fail only when the
                # activities have substance yet share NO meaningful term
                # (len>=5) with the goal; otherwise unknown.
                meaningful = {w for w in (g & a) if len(w) >= 5}
                if not meaningful and len(a) >= 5:
                    put("activity_goal_overlap", "fail",
                        "Activiteiten noemen een ander onderwerp dan het doel — "
                        "waarschijnlijk geen doel-activiteit-aansluiting.")
                else:
                    put("activity_goal_overlap", "unknown",
                        f"Lage lexicale overlap ({round(overlap*100)}%) — "
                        "doel-activiteit-aansluiting onzeker.")
        else:
            put("activity_goal_overlap", "unknown", "Onvoldoende woorden voor overlap.")
    else:
        put("activity_goal_overlap", "unknown", "Doel of activiteiten niet te isoleren.")

    # eval_matches_goal: does the summative/formative eval share goal terms?
    eval_text = " ".join(buckets["summative"] + buckets["formative"])
    if goal_text and eval_text:
        # Compare against goal words UNION question subject words — the
        # evaluation must measure the lesson topic, however phrased.
        g = _content_words(goal_text) | _content_words(question or "")
        e = _content_words(eval_text)
        if g and e:
            overlap = len(g & e) / len(g)
            # Fase 5B: lexical overlap is a weak signal. Pass on real overlap,
            # fail ONLY on confident total mismatch (eval has substance but
            # shares nothing with goal+subject); everything else is unknown.
            if overlap >= 0.2:
                put("eval_matches_goal", "pass",
                    f"{round(overlap*100)}% doel/subject-begrippen in evaluatie.")
            else:
                # Bug 3: zero lexical overlap is NOT proof of mismatch.
                # Fail only on a concrete mismatch — the eval must contain
                # at least two substantive subject words (stem-normalised,
                # non-generic) while sharing NO meaningful term with
                # goal+subject. Otherwise the honest verdict is unknown.
                generic_eval = _GENERIC_EVAL_NORM
                substantive = {w for w in e
                               if len(w) >= 5 and w not in generic_eval}
                # Only meaningful shared terms (len>=5, non-generic) count
                # as overlap — 'som'/'toets' alone must not block a fail.
                meaningful = {w for w in (g & e)
                              if len(w) >= 5 and w not in generic_eval}
                # A concrete mismatch needs a real alternative subject:
                # >=2 substantive words sharing nothing with goal+subject.
                # A vague eval ('exit-ticket om begrip te peilen') has
                # insufficient evidence -> unknown, never a forced fail.
                if not meaningful and len(substantive) >= 2:
                    put("eval_matches_goal", "fail",
                        "Evaluatie noemt een ander onderwerp dan doel/lesstof — "
                        "metende waarschijnlijk niet het lesdoel.")
                else:
                    put("eval_matches_goal", "unknown",
                        "Onvoldoende evidentie voor evaluatie-doelkoppeling.")
        else:
            put("eval_matches_goal", "unknown", "Onvoldoende woorden voor vergelijking.")
    else:
        put("eval_matches_goal", "unknown", "Evaluatie of doel niet te isoleren.")

    # differentiation_substance
    blocks = _level_blocks(answer)
    if len(blocks) >= 2:
        if _blocks_distinct([t for _, t in blocks]):
            put("differentiation_substance", "pass",
                f"{len(blocks)} niveaus met inhoudelijk verschillende opdrachten.")
        else:
            put("differentiation_substance", "fail",
                "Niveaus bevatten (vrijwel) identieke opdrachten.")
    elif blocks:
        put("differentiation_substance", "unknown", "Slechts één niveau uitgewerkt.")
    else:
        put("differentiation_substance", "unknown", "Geen niveaustructuur herkend.")

    # time_realism (same central tolerance as structure check)
    declared = ctx.get("lesduur_min") or _declared_duration(answer)
    planned = _planned_minutes(answer)
    pauses = _pause_minutes(answer)
    if planned and declared:
        allowed = declared * (1 + TIME_TOLERANCE_RATIO + PAUSE_ALLOWANCE_RATIO)
        if planned + pauses > allowed:
            put("time_realism", "fail",
                f"Totale planning {planned + pauses} min > allowed ~{round(allowed)} min.")
        else:
            put("time_realism", "pass", "Tijdsindeling binnen tolerantie.")
    else:
        put("time_realism", "unknown", "Tijden of referentieduur ontbreken.")

    # contradiction_check — conservative negation detection
    low = (answer or "").casefold()
    contradictions = []
    if re.search(r"geen\s+(werkelijke\s+)?differentiat", low) and _level_blocks(answer):
        contradictions.append("'Geen differentiatie' differentiatieblokken aanwezig")
    # Fase 5B.6C: reuse the validated goal_text (was: loose 'doel' regex that
    # matched 'Doelgroepenverklaring' and produced garbage goal objects).
    goal_obj = _content_words(goal_text)
    if goal_obj:
        eval_lines = " ".join(buckets["summative"])
        eval_obj = _content_words(eval_lines)
        # Fase 5B.6C: an empty/one-word eval stub ('Toets:') is not evidence
        # of contradiction — require >=2 content words like eval_matches_goal.
        if len(eval_obj) >= 2 and not (goal_obj & eval_obj):
            contradictions.append("Doelobject en evaluatieobject delen geen begrippen")
    if contradictions:
        put("contradiction_check", "fail", "; ".join(contradictions))
    else:
        put("contradiction_check", "unknown", "Geen expliciete tegenstrijdigheid herkend.")

    return rules


_UNI_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _norm_poly_expr(expr: str) -> str:
    """Normalise math text for parse_polynomial: unicode super/subscripts,
    implicit multiplication, unicode minus, caret power."""
    s = expr or ""
    # Unicode superscripts -> ^{n}  (x² -> x^{2}, x¹² -> x^{12})
    s = re.sub(r"([x\d\)\]])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
               lambda m: m.group(1) + "^{" + m.group(2).translate(_UNI_SUP) + "}",
               s)
    s = s.replace("−", "-").replace("×", "*").replace("·", "*")
    s = re.sub(r"\)\s*\(", ")*(", s)
    s = re.sub(r"(\d)\s*x\b", r"\1*x", s)
    s = re.sub(r"\)\s*(\d)", r")*\1", s)
    s = re.sub(r"\s+", "", s)
    return s


def _derivative_claims(text: str) -> list[dict]:
    """Verify explicit derivative claims f'(x) = g(x) against the function
    definition f(x) = expr found in the SAME text.

    Only fires when the function body parses as a polynomial AND the
    claimed derivative parses — anything else is skipped silently
    (unverifiable is never reported as wrong).
    """
    from core.math_verifier import parse_polynomial
    results = []
    # Pass 1: collect function definitions  f(x) = <expr>
    funcs: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        lhs_part = line.split("=", 1)[0]
        if "'" in lhs_part or "′" in lhs_part or "d/dx" in lhs_part.casefold():
            continue
        m = re.search(r"(?i)\b([a-zA-Z])\s*\(\s*x\s*\)\s*=\s*(.+?)\s*$", line)
        if m:
            expr = re.sub(r"[.,;:]+\s*$", "", m.group(2)).strip()
            funcs.setdefault(m.group(1).lower(), expr)
    if not funcs:
        return results
    # Pass 2: check derivative claims  f'(x) = ... / f′(x) = ...
    for raw in (text or "").splitlines():
        line = raw.strip()
        m = re.search(r"(?i)\b([a-zA-Z])\s*['′]\s*\(\s*x\s*\)\s*=\s*(.+?)\s*$", line)
        if not m:
            continue
        fname = m.group(1).lower()
        claimed = re.sub(r"[.,;:]+\s*$", "", m.group(2)).strip()
        fexpr = funcs.get(fname)
        if not fexpr:
            continue
        try:
            dpoly = parse_polynomial(_norm_poly_expr(fexpr)).derivative()
            cpoly = parse_polynomial(_norm_poly_expr(claimed))
        except Exception:
            continue  # not polynomial-verifiable — skip silently
        if dpoly == cpoly:
            results.append({"claim": line[:120], "status": "verified",
                            "detail": ""})
        else:
            results.append({"claim": line[:120], "status": "incorrect",
                            "detail": "Afgeleide klopt niet met de "
                                      "functiedefinitie (exact nagerekend)."})
    return results


def _embedded_math_claims(text: str) -> list[dict]:
    """Verify ONLY explicit, parseable math claims (eis 6).

    A 'claim' is a line containing '=' where BOTH sides parse as rational
    expressions. Opgaven/voorbeelden zonder '=' are never checked.
    Returns [{claim, status, detail}] — status in verified|incorrect|unverifiable.
    """
    from core.math_verifier import parse_rational_expression, rational_expressions_equal
    results = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        m = re.search(r"(.+?)\s*=\s*(.+?)\s*$", line)
        if not m or not re.search(r"[\d/=+\-*/^x]", line):
            continue
        lhs, rhs = m.group(1), m.group(2)
        # strip surrounding prose markers
        lhs = re.sub(r"^[^\w\d(]*", "", lhs).strip()
        rhs = re.sub(r"[.,;:]?\s*(?:min|minuten|eur|km|kg)?\s*$", "", rhs).strip()
        if len(lhs) > 120 or len(rhs) > 120:
            continue
        try:
            ln, ld = parse_rational_expression(lhs)
            rn, rd = parse_rational_expression(rhs)
        except Exception:
            continue  # not an explicit verifiable claim — skip silently
        if rational_expressions_equal((ln, ld), (rn, rd)):
            results.append({"claim": line[:120], "status": "verified", "detail": ""})
        else:
            results.append({"claim": line[:120], "status": "incorrect",
                            "detail": f"{lhs} = {rhs} (exact nagerekend: niet equivalent)"})
    # Derivative claims (f'(x) = ...) — explanations of differentiation.
    results.extend(_derivative_claims(text))
    return results


def _synthesize_overall(structure: dict, rules: dict, math_status: str,
                        ai_review: dict | None) -> tuple[str, float, float, bool]:
    """Combine layers into (overall_status, coverage, confidence, technical_ok).

    coverage = fraction of applicable checks with a determinate result
    (present/missing/insufficient/not_applicable count; unknown does not).
    confidence = coverage adjusted by fail/unknown density — deterministic
    layers only; AI confidence is tracked separately and never overrides.
    """
    check_states = [c.get("state", "unknown") for c in structure.values()]
    rule_results = [r.get("result", "unknown") for r in rules.values()]
    all_results = check_states + rule_results
    if not all_results:
        return "not_checked", 0.0, 0.0, True

    determinate = sum(1 for s in all_results
                      if s in {"present", "missing", "insufficient",
                               "not_applicable", "pass", "fail"})
    coverage = determinate / len(all_results)

    essential_ids = {"has_lesson_goal", "goal_testable", "has_lesson_structure",
                     "time_planning"}
    essential_fail = any(
        structure.get(c, {}).get("state") in {"missing", "insufficient"}
        for c in essential_ids
    ) or any(
        rules.get(r, {}).get("result") == "fail"
        for r in ("goal_observability", "eval_matches_goal",
                  "differentiation_substance", "time_realism")
    )

    any_fail = any(s in {"missing", "insufficient"} for s in check_states) or \
        any(r == "fail" for r in rule_results)
    any_unknown_essential = any(
        structure.get(c, {}).get("state") == "unknown" for c in essential_ids)

    # Technical dimension is always OK here (no exception path reached).
    technical_ok = True

    if math_status == "incorrect":
        overall = "attention"   # concrete fixable math problem
    elif not technical_ok:
        overall = "failed"
    elif essential_fail or (any_fail and coverage >= 0.5):
        overall = "attention"
    elif any_unknown_essential or coverage < 0.5:
        overall = "insufficient"
    elif any_fail:
        overall = "attention"
    elif coverage >= 0.7:
        overall = "approved"
    else:
        overall = "insufficient"

    # Confidence: coverage minus penalty for fails/unknowns on non-essential.
    penalty = sum(1 for s in all_results if s in {"unknown", "fail"}) / len(all_results)
    confidence = max(0.0, min(1.0, coverage * (1 - 0.5 * penalty)))
    return overall, round(coverage, 3), round(confidence, 3), technical_ok


# Models that already proved technically unsuitable for the JSON review —
# skip the call instead of paying a 90s timeout per message.
_UNSUITABLE_REVIEW_MODELS: set[str] = set()


def review_model_suitable(model: str) -> bool:
    return model not in _UNSUITABLE_REVIEW_MODELS


def mark_review_model(model: str, suitable: bool) -> None:
    if suitable:
        _UNSUITABLE_REVIEW_MODELS.discard(model)
    else:
        _UNSUITABLE_REVIEW_MODELS.add(model)


# Same idea for the improvement round: a model that timed out / errored on
# improve_answer is skipped next time instead of paying another 180s.
_IMPROVE_UNSUITABLE_MODELS: set[str] = set()


def improve_model_suitable(model: str) -> bool:
    return model not in _IMPROVE_UNSUITABLE_MODELS


def mark_improve_model(model: str, suitable: bool) -> None:
    if suitable:
        _IMPROVE_UNSUITABLE_MODELS.discard(model)
    else:
        _IMPROVE_UNSUITABLE_MODELS.add(model)


# ---------------------------------------------------------------------------
# Improvement round (max one by default)
# ---------------------------------------------------------------------------

def improve_answer(model: str, question: str, answer: str,
                   problems: list[str], timeout: int = 120) -> str:
    """Ask the model to fix ONLY the listed problems, preserving correct content."""
    from core.ai_lab import ollama_chat
    problem_text = "\n".join(f"- {p}" for p in problems[:5])
    prompt = (
        "Hieronder staat een onderwijskundig antwoord met vastgestelde "
        "problemen. Verbeter UITSLUITEND deze problemen.\n"
        "Behoud alle correctie inhoud, examples, LaTeX-notatie en de "
        "bestaande stijl. Verzin geen nieuwe context.\n"
        "Antwoord ALLEEN met de volledige verbeterde tekst — geen "
        "toelichting, geen commentaar.\n\n"
        f"Gebruikersvraag:\n{question[:1200]}\n\n"
        f"Origineel antwoord:\n{answer[:9000]}\n\n"
        f"Te verbeteren:\n{problem_text}\n\n"
        "Verbeterde versie:"
    )
    return ollama_chat(model, [], prompt, check_intent=False,
                       timeout=timeout).strip()


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def _claim_signature(claim_line: str) -> str:
    """Normalised 'what is being claimed' key — the LHS of the '=' claim,
    stripped of prose/markdown. Used to match an originally-wrong claim
    with its corrected successor in the improved answer."""
    lhs = (claim_line or "").split("=", 1)[0]
    lhs = re.sub(r"^[^\w\d('′fgh]*", "", lhs)
    return re.sub(r"\s+", "", lhs.casefold())[:60]


def _worse(new: str, old: str, ranks: dict) -> bool:
    return ranks.get(new, 1) < ranks.get(old, 1)


def run_quality_pipeline(model: str, question: str, answer: str,
                         max_rounds: int = 1,
                         educational: bool | None = None,
                         review_model: str | None = None,
                         cancel_event=None,
                         review_timeout: int = 90,
                         improve_timeout: int = 120) -> QualityReport:
    """Hybrid QA: deterministic math + structure/rules + optional AI review.

    ``review_model`` overrides the model used for the JSON review only;
    the improver always uses ``model``. Pass review_model="" to disable
    the AI review entirely.
    """
    report = QualityReport()
    report.rounds = 0
    # Fase 5B.3: classify FIRST — only lesson plans get the didactic layer.
    answer_type = _classify_answer_type(question, answer)
    report.answer_type = answer_type
    lesson_plan = answer_type == "lesson_plan"
    educational = is_educational_query(question) if educational is None else educational
    educational = bool(educational) and lesson_plan
    t_start = time.perf_counter()

    # ---- Layer A: deterministic math check (always, no AI) ----
    t = time.perf_counter()
    report.math_status, report.math_note = deterministic_math_check(question, answer)
    report.timings["math_s"] = round(time.perf_counter() - t, 3)

    # Embedded explicit math claims inside the answer (lesson-plan examples,
    # worked solutions AND explanations with concrete claims).
    embedded_fails: list[str] = []
    embedded_results: list[dict] = []
    if answer_type in {"lesson_plan", "worked_math", "explanation"}:
        embedded_results = _embedded_math_claims(answer)
        for claim in embedded_results:
            if claim["status"] == "incorrect":
                embedded_fails.append(f"Onjuiste rekenclaim: {claim['claim']} — {claim['detail']}")
            elif claim["status"] == "verified":
                pass  # could be logged; keep silent to avoid noise
        # A wrong embedded claim IS a math error — surface it as incorrect
        # even when the top-level verifier found nothing to check.
        if embedded_fails and report.math_status in {"not_checked", "unsupported"}:
            report.math_status = "incorrect"
            report.math_note = embedded_fails[0][:250]
        # Fase 5B.8C: persist per-claim results for the report UI.
        # These describe the ORIGINAL answer at this point; adoption
        # below replaces them with the rechecked improved claims.
        report.math_claims = [dict(c) for c in embedded_results]

    # ---- Layers B: deterministic structure + didactic rules ----
    ctx = _extract_lesson_context(question)
    structure: dict = {}
    rules: dict = {}
    problems: list[str] = []
    if educational:
        t = time.perf_counter()
        try:
            structure = _structure_check(answer, question, ctx)
        except Exception as exc:
            report.technical_ok = False
            structure = {"_error": {"state": "unknown", "detail": str(exc)}}
        try:
            rules = didactic_rules_check(answer, question, ctx)
        except Exception as exc:
            report.technical_ok = False
            rules = {"_error": {"result": "unknown", "evidence": str(exc)}}
        report.timings["deterministic_s"] = round(time.perf_counter() - t, 3)
        report.structure_checks = structure
        report.didactic_checks = rules

        # Translate determinate findings into concrete problems for the
        # improver — 'unknown' never becomes a problem (no false claims).
        # Bug 4: 'insufficient' is borderline/parser-suspect — it may inform
        # the report but must not by itself trigger a costly improve round.
        for cid, c in structure.items():
            if c.get("state") == "missing":
                problems.append(f"Structuur '{cid}': {c.get('detail', '')}")
        for rid, r in rules.items():
            if r.get("result") == "fail":
                problems.append(f"Didactiek '{rid}': {r.get('evidence', '')}")
        problems.extend(embedded_fails)

    # ---- Layer C: optional AI review (lesson plans only) ----
    if cancel_event is not None and cancel_event.is_set():
        report.error = "Kwaliteitscontrole geannuleerd."
        report.cancelled = True
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        return report
    effective_review_model = review_model if review_model is not None else model
    ai_review: DidacticReview | None = None
    ai_review_failed = False
    if educational and effective_review_model and review_model_suitable(effective_review_model):
        t = time.perf_counter()
        try:
            ai_review = review_answer(effective_review_model, question, answer,
                                      timeout=review_timeout)
            report.timings["review_s"] = round(time.perf_counter() - t, 3)
            report.ai_review = ai_review.to_dict()
            report.review_history.append({
                "round": 0, "source": "ai",
                "verdict": ai_review.verdict, "ok": ai_review.ok,
                "confidence": ai_review.confidence,
                "criteria": dict(ai_review.criteria),
            })
            # AI findings are advisory: concrete issues join the improver,
            # but an unreliable review (!ok) marks the model unsuitable.
            if not ai_review.ok:
                ai_review_failed = True
                mark_review_model(effective_review_model, suitable=False)
            else:
                problems.extend(ai_review.issues)
                # Content-weak review (valid JSON, wrong verdict vs. hard
                # deterministic fails) is a quality problem, not a technical
                # one — record it, never let it override deterministic fails.
                det_fails = [r for r in rules.values() if r.get("result") == "fail"]
                if det_fails and ai_review.verdict == "approved":
                    report.didactic_notes.append(
                        "AI-review keurde goed ondanks deterministische fouten — "
                        "alleen deterministische bevindingen tellen mee.")
        except Exception as exc:
            # Technical failure (timeout, transport, HTTP) -> unsuitable mark.
            ai_review_failed = True
            mark_review_model(effective_review_model, suitable=False)
            report.timings["review_s"] = round(time.perf_counter() - t, 3)
            report.ai_review = {"ok": False, "error": str(exc)[:200]}
            report.review_history.append({"round": 0, "source": "ai",
                                          "verdict": "error", "ok": False})

    # Deterministic review history entry (always present for educational).
    if educational:
        report.review_history.insert(0, {
            "round": "deterministic",
            "structure": {k: v.get("state") for k, v in structure.items()},
            "rules": {k: v.get("result") for k, v in rules.items()},
        })

    # ---- Synthesis ----
    # Legacy didactic_status mirrors the deterministic+AI blend.
    legacy_status, legacy_notes = _legacy_didactic_status(structure, rules, ai_review)
    report.didactic_status = legacy_status
    report.didactic_notes = legacy_notes[:5]
    overall, coverage, confidence, technical_ok = _synthesize_overall(
        structure, rules, report.math_status, report.ai_review or None)
    report.overall_status = overall
    report.coverage = coverage
    report.confidence = confidence
    report.technical_ok = technical_ok
    # Non-lesson types: synthesis is driven by the math check alone —
    # didactic layers were not applicable, not failed.
    if not lesson_plan:
        _OM = {"verified": ("approved", 1.0, 0.9),
               "incorrect": ("attention", 1.0, 0.9),
               "failed": ("insufficient", 0.0, 0.0)}
        report.overall_status, report.coverage, report.confidence = \
            _OM.get(report.math_status, ("not_checked", 0.0, 0.0))
    if ai_review is not None and ai_review.ok:
        report.didactic_criteria = dict(ai_review.criteria)
        report.didactic_confidence = ai_review.confidence

    if report.math_status == "incorrect" and not any(
            p.startswith("Wiskundige fout") for p in problems):
        problems.insert(0, f"Wiskundige fout in het antwoord: {report.math_note[:250]}")
    elif report.math_status == "failed" and not any(
            p.startswith("Wiskundige verificatie") for p in problems):
        problems.append(f"Wiskundige verificatie mislukt: {report.math_note[:200]}")

    if not problems or max_rounds <= 0:
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        return report

    # 3) One improvement round, then re-verify.
    # Bug 4: skip entirely when the model already failed improve technically
    # (timeout/transport) — a technical failure is not a content verdict.
    # Fase 5B.3: a technical AI-review failure must NEVER auto-start an
    # improvement round — the review could not produce a content verdict.
    if ai_review_failed:
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        report.improvement_note = ("Verbetering overgeslagen: AI-review "
                                   "technisch mislukt.")
        return report
    if cancel_event is not None and cancel_event.is_set():
        report.error = "Kwaliteitscontrole geannuleerd."
        report.cancelled = True
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        return report
    if not improve_model_suitable(model):
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        report.error = ("Verbetering overgeslagen: model technisch ongeschikt "
                        "(eerdere timeout/fout).")
        return report
    report.rounds = 1
    t = time.perf_counter()
    try:
        improved = improve_answer(model, question, answer, problems,
                                  timeout=improve_timeout)
    except Exception as exc:
        mark_improve_model(model, suitable=False)
        report.error = f"Verbetering mislukt: {exc}"
        report.timings["improve_s"] = round(time.perf_counter() - t, 3)
        _record_improvement(report, "failed", report.error)
        return report
    report.timings["improve_s"] = round(time.perf_counter() - t, 3)
    if not improved or len(improved) < max(40, len(answer) // 4):
        report.error = "Verbeterde versie te kort of leeg — origineel behouden."
        _record_improvement(report, "rejected", report.error,
                            improved or None)
        return report

    # Re-check the improved version: deterministic always (cheap); the AI
    # review only when the original review was technically reliable.
    t = time.perf_counter()
    new_math_status, new_math_note = deterministic_math_check(question, improved)
    new_structure = _structure_check(improved, question, ctx) if educational else {}
    new_rules = didactic_rules_check(improved, question, ctx) if educational else {}
    new_overall, new_cov, new_conf, _ = _synthesize_overall(
        new_structure, new_rules, new_math_status, None)
    new_didactic_status, new_didactic_notes = _legacy_didactic_status(
        new_structure, new_rules, ai_review if (ai_review and ai_review.ok) else None)
    new_criteria, new_confidence = report.didactic_criteria, report.didactic_confidence
    if educational and ai_review is not None and ai_review.ok \
            and review_model_suitable(effective_review_model):
        try:
            recheck = review_answer(effective_review_model, question, improved,
                                    timeout=review_timeout)
            st, nt = review_verdict_status(recheck)
            if st in {"approved", "attention"}:
                new_didactic_status, new_didactic_notes = st, nt
            new_criteria, new_confidence = dict(recheck.criteria), recheck.confidence
            report.review_history.append({
                "round": 1, "source": "ai", "verdict": recheck.verdict,
                "criteria": dict(recheck.criteria),
                "confidence": recheck.confidence, "ok": recheck.ok,
            })
            if not recheck.ok:
                mark_review_model(effective_review_model, suitable=False)
        except Exception:
            pass
    report.timings["recheck_s"] = round(time.perf_counter() - t, 3)

    # ---- Fase 5B.6A: embedded-claim safety gate ----
    # An incorrect embedded claim may NEVER become 'not_checked' by
    # adoption. Every originally-wrong claim needs a VERIFIED successor
    # with the same signature; a vanished claim is not proof of repair;
    # a NEW incorrect claim in the improved text also blocks adoption.
    claims_blocked = False
    claims_note = ""
    try:
        new_embedded = (_embedded_math_claims(improved)
                        if answer_type in {"lesson_plan", "worked_math",
                                           "explanation"} else [])
        new_bad = [c for c in new_embedded if c["status"] == "incorrect"]
        orig_bad = [c for c in embedded_results if c["status"] == "incorrect"]
        new_good_sigs = {_claim_signature(c["claim"])
                         for c in new_embedded if c["status"] == "verified"}
        if new_bad:
            claims_blocked = True
            claims_note = ("Verbeterde versie introduceert of behoudt een "
                           "foutieve wiskundige claim — origineel behouden.")
        elif orig_bad:
            missing = [c for c in orig_bad
                       if _claim_signature(c["claim"]) not in new_good_sigs]
            if missing:
                claims_blocked = True
                claims_note = ("Foutieve claim(s) niet aantoonbaar hersteld "
                               "in de verbeterde versie — origineel behouden.")
    except Exception:
        # Recheck itself failed — doubt always keeps the original.
        claims_blocked = True
        claims_note = ("Hercontrole van wiskundige claims mislukt — "
                       "origineel antwoord behouden.")
    if claims_blocked:
        report.improvement_note = claims_note
        _record_improvement(report, "rejected", claims_note, improved)
        # math_status keeps the ORIGINAL verdict — 'incorrect' is never
        # laundered into 'not_checked' through adoption.
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        return report

    # Adopt only when the improved version is not worse on any axis and is
    # strictly better on at least one.
    math_regressed = _worse(new_math_status, report.math_status, _MATH_RANK)
    didactic_regressed = _worse(new_didactic_status, report.didactic_status, _DIDACTIC_RANK)
    math_better = _MATH_RANK.get(new_math_status, 0) > _MATH_RANK.get(report.math_status, 0)
    didactic_better = _DIDACTIC_RANK.get(new_didactic_status, 0) > _DIDACTIC_RANK.get(report.didactic_status, 0)

    if math_regressed or didactic_regressed or not (math_better or didactic_better):
        report.improvement_note = ("Verbeterde versie violates de hercontrole "
                                   "— origineel antwoord behouden.")
        _record_improvement(report, "rejected", report.improvement_note,
                            improved)
        report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
        return report

    report.improved = True
    report.improved_text = improved
    report.math_status, report.math_note = new_math_status, new_math_note
    # Fase 5B.8C: claims now describe the ADOPTED improved answer — they
    # were rechecked above; a claim that could not be rechecked is never
    # stored as verified.
    report.math_claims = [dict(c) for c in new_embedded]
    report.didactic_status, report.didactic_notes = new_didactic_status, new_didactic_notes
    report.didactic_criteria, report.didactic_confidence = new_criteria, new_confidence
    if educational:
        report.structure_checks = new_structure
        report.didactic_checks = new_rules
        report.overall_status = new_overall
        report.coverage = new_cov
        report.confidence = new_conf
    report.improvement_note = "Antwoord verbeterd na kwaliteitscontrole."
    # Fase 5B.8D: accepted proposal is NOT duplicated — the chat layer
    # already stores it in msg["variants"]; we keep decision + reason only.
    _record_improvement(report, "accepted", report.improvement_note)
    report.timings["total_s"] = round(time.perf_counter() - t_start, 3)
    return report


def _legacy_didactic_status(structure: dict, rules: dict,
                            ai_review: "DidacticReview | None") -> tuple[str, list[str]]:
    """Map hybrid findings onto the legacy (didactic_status, notes) contract.

    Deterministic fails dominate; the AI verdict can only downgrade further,
    never upgrade past a deterministic fail/insufficient.
    """
    notes: list[str] = []
    worst = "approved"
    rank = {"approved": 3, "attention": 2, "insufficient": 1, "failed": 0,
            "not_checked": -1}

    def consider(status: str, note_list: list[str]):
        nonlocal worst
        if rank.get(status, -1) < rank.get(worst, -1):
            worst = status
        notes.extend(note_list)

    det_fails = [f"{rid}: {r.get('evidence','')}" for rid, r in rules.items()
                 if r.get("result") == "fail"]
    det_unknowns = sum(1 for r in rules.values() if r.get("result") == "unknown")
    struct_bad = [f"{cid}: {c.get('detail','')}" for cid, c in structure.items()
                  if c.get("state") in {"missing", "insufficient"}]
    struct_unknown = sum(1 for c in structure.values() if c.get("state") == "unknown")

    if det_fails or struct_bad:
        consider("attention", (det_fails + struct_bad)[:3])
    elif det_unknowns + struct_unknown > len(rules) + len(structure):
        consider("insufficient", ["Onvoldoende betrouwbare controle mogelijk."])
    elif not rules and not structure:
        return "not_checked", []
    else:
        consider("approved", [])

    if ai_review is not None and ai_review.ok:
        st, nt = review_verdict_status(ai_review)
        consider(st, nt[:2])
    elif ai_review is not None and not ai_review.ok:
        consider("insufficient", ["AI-review onbetrouwbaar — alleen deterministische basis."])

    # 'insufficient' legacy-maps to attention-with-caveat unless nothing
    # determinate exists at all.
    if worst == "insufficient":
        worst = "attention" if (det_fails or struct_bad) else "insufficient"
    return worst, notes
