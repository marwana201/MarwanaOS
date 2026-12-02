"""G4.2 — intelligent, capability-based routing advisory.

Sits between ``core.task_understanding`` (G4.1) /
``core.math_task_profile`` (G4.2) and the EXISTING provider
architecture. It answers two questions per request:

1. Which capabilities does this task require? (``required_capabilities``)
2. Which *actually available* model best satisfies them, honouring the
   user's provider mode? (``plan_intelligent_route``)

Hard rule: this layer ADVISES. It never bypasses the G3 gates —
consent, budget, free-tier-only, cloud_vision and provider_mode are
evaluated by ``ai_providers.router``/``chat_bridge`` exactly as before.
The result is explainable metadata (``IntelligentRoutingResult``), not
a hidden decision.

Capabilities describe what a task NEEDS; they never invent model
properties. Unknown model attributes stay ``None``/unknown and are
reported as such — never assumed.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from core.config import load_config
from core.task_understanding import TASKS, classify_task
from core.math_task_profile import MATH_TASKS, classify_math_task

# ---------------------------------------------------------------------
# Capability vocabulary (G4.2 §5)
# ---------------------------------------------------------------------

CAPABILITIES = (
    "general_chat", "reasoning", "mathematics", "math_verification",
    "code", "vision", "document_analysis", "long_context",
    "education", "structured_generation", "tool_use",
)

# Language-level capabilities every instruct/chat model is assumed to
# have. They are ASSUMPTIONS (recorded in ``assumed_capabilities``),
# not verified facts — only vision/code/context are treated as
# verified attributes of a specific model. ``math_verification`` is
# satisfied pipeline-side by the deterministic Math Verifier (G3),
# not by the model itself — that is noted in the result.
_BASE_CAPS = frozenset((
    "general_chat", "reasoning", "mathematics", "education",
    "document_analysis", "structured_generation",
    "math_verification"))

# Capabilities that must be VERIFIED on the model — an assumption is
# not acceptable for these.
_HARD_CAPS = frozenset(("vision", "code", "long_context"))

_DOC_EXTS = {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt",
             ".csv", ".json", ".xml", ".html", ".log"}
_CODE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c",
              ".cpp", ".h", ".cs", ".go", ".rs", ".rb", ".php",
              ".sh", ".ps1", ".sql", ".css", ".yaml", ".yml",
              ".toml", ".ini", ".cfg"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
               ".svg"}

# Rough prompt-size guard for the long_context capability. Deliberately
# conservative: it flags BIG inputs, it does not measure tokens.
_LONG_MESSAGE_CHARS = 12000
_LONG_ATTACHMENTS = 8


# ---------------------------------------------------------------------
# Result contracts
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class RequestIntelligence:
    """Lightweight per-request intelligence — no model catalog access.

    Cheap enough (<1 ms) to run on every chat message; used for
    diagnostics metadata and as input to ``plan_intelligent_route``.
    """
    understanding: object          # TaskUnderstanding (G4.1)
    math_profile: object           # MathTaskProfile or None-result
    capabilities: tuple            # required_capabilities(...)
    difficulty: object = None      # DifficultyEstimate (G4.3)
    educational_context: object = None  # EducationalContext (G4.4)


_UNSET = object()


@dataclass(frozen=True)
class ModelCandidate:
    """One actually-available model option.

    ``vision``/``code``/``context_tokens`` are verified attributes;
    ``None`` means UNKNOWN — never invented. ``installed`` is False
    for configured-but-not-verified cloud entries.
    """
    provider: str                  # "ollama" | "gemini"
    model: str
    vision: bool = False
    code: bool = False
    context_tokens: int | None = None
    free_tier: str | None = None   # "free" | "paid" | "unknown" | None
    installed: bool = True
    source: str = ""               # "local_catalog" | "config"


@dataclass(frozen=True)
class RejectedCandidate:
    provider: str
    model: str
    reason: str                    # short, user-safe why-not


@dataclass(frozen=True)
class IntelligentRoutingResult:
    """Explainable advisory routing outcome (G4.2 §9)."""
    task_type: str
    math_task: str | None
    required_capabilities: tuple
    selected_provider: str | None
    selected_model: str | None
    selection_reason: str
    confidence: float
    alternatives: tuple = ()       # RejectedCandidate tuples/strings
    gates: dict = field(default_factory=dict)
    notes: tuple = ()              # capability caveats, no secrets


# ---------------------------------------------------------------------
# Capability mapping
# ---------------------------------------------------------------------

_TASK_BASE_CAPS = {
    "general_knowledge": ("reasoning",),
    "mathematics": ("mathematics", "reasoning"),
    "programming": ("code", "reasoning"),
    "document_analysis": ("document_analysis", "reasoning"),
    "vision": ("vision", "reasoning"),
    "education": ("education", "structured_generation", "reasoning"),
    "reasoning": ("reasoning",),
    "creative": ("general_chat", "structured_generation"),
    "system_task": ("tool_use", "general_chat"),
    "general_chat": ("general_chat",),
    "unknown": ("general_chat", "reasoning"),
}

# Math subtask → extra capabilities on top of the base task caps.
_MATH_TASK_CAPS = {
    "math_explanation": ("education", "structured_generation"),
    "math_problem_solving": ("mathematics", "reasoning"),
    "math_verification": ("mathematics", "math_verification",
                          "reasoning"),
    "math_error_analysis": ("mathematics", "education",
                            "reasoning"),
    "math_misconception": ("mathematics", "education",
                           "reasoning"),
    "math_exercise_generation": ("education", "structured_generation"),
    "math_assessment": ("education", "structured_generation"),
    "math_differentiation": ("education", "structured_generation"),
    "math_lesson_design": ("education", "structured_generation"),
    "math_didactics": ("education", "reasoning"),
    "math_visualization": ("mathematics", "code", "vision"),
    "math_geometry": ("mathematics", "reasoning"),
    "math_statistics": ("mathematics", "document_analysis",
                        "reasoning"),
    "math_curriculum": ("education", "reasoning"),
}


def _attachment_kinds(attachments) -> tuple:
    """Classify attachment names/paths by extension only — contents
    are never read."""
    kinds = set()
    for a in attachments or []:
        ext = os.path.splitext(str(a))[1].lower()
        if ext in _IMAGE_EXTS:
            kinds.add("image")
        elif ext in _DOC_EXTS:
            kinds.add("doc")
        elif ext in _CODE_EXTS:
            kinds.add("code")
        else:
            kinds.add("other")
    return tuple(sorted(kinds))


def required_capabilities(task_type: str,
                          math_task: str | None = None,
                          *, attachments=None,
                          has_images: bool = False,
                          message: str = "") -> tuple:
    """Capabilities a request needs — deterministic, explainable."""
    caps = set(_TASK_BASE_CAPS.get(task_type, ("general_chat",)))
    if task_type == "mathematics":
        caps.add("mathematics")
    if task_type in ("education", "mathematics"):
        caps.update(("education", "reasoning"))

    if math_task and math_task in _MATH_TASK_CAPS:
        caps.update(_MATH_TASK_CAPS[math_task])
    if math_task:
        # A recognised math_* profile always implies mathematics —
        # even pedagogy-shaped tasks (lesson/didactics) are
        # math-teaching work by definition of the profile.
        caps.update(("mathematics", "reasoning"))

    kinds = _attachment_kinds(attachments)
    if has_images or "image" in kinds:
        caps.add("vision")
    if "doc" in kinds:
        caps.add("document_analysis")
    if "code" in kinds:
        caps.add("code")

    long_input = len(message or "") > _LONG_MESSAGE_CHARS \
        or len(list(attachments or [])) > _LONG_ATTACHMENTS
    if long_input or "long_context" in caps:
        caps.add("long_context")

    # Unknown ordering must never affect the result.
    return tuple(sorted(caps))


# ---------------------------------------------------------------------
# Lightweight analysis (no model catalog — safe per message)
# ---------------------------------------------------------------------

def analyze_request(message: str, *,
                    attachments: list | None = None,
                    has_images: bool = False,
                    understanding=None,
                    math_profile=None,
                    conversation=None,
                    app_context=None) -> RequestIntelligence:
    """G4.1–G4.4 classification + capability set. Pure CPU."""
    understanding = understanding or classify_task(
        message, attachments=attachments)
    math_profile = math_profile or classify_math_task(
        message, understanding=understanding, attachments=attachments)
    math_task = getattr(math_profile, "math_task", None)
    caps = required_capabilities(
        understanding.primary_task, math_task,
        attachments=attachments, has_images=has_images,
        message=message)
    difficulty = None
    try:
        from core.difficulty_estimator import estimate_difficulty
        difficulty = estimate_difficulty(
            message, understanding=understanding,
            math_profile=math_profile,
            education_context=getattr(
                math_profile, "education_context", None))
    except Exception:
        difficulty = None
    edu_context = None
    try:
        from core.context_intelligence import analyze_context
        edu_context = analyze_context(
            message, conversation=conversation,
            app_context=app_context,
            understanding=understanding, math_profile=math_profile)
    except Exception:
        edu_context = None
    return RequestIntelligence(
        understanding, math_profile, caps, difficulty,
        edu_context)


# ---------------------------------------------------------------------
# Candidate collection (verified facts only)
# ---------------------------------------------------------------------

def _local_candidates() -> list:
    """Installed Ollama models with VERIFIED attributes only.

    ``context_tokens`` stays None — Ollama /api/tags does not report
    it (ai_catalog documents this). ``code`` uses the same name-hint
    heuristic as ``ai_catalog`` (coder/code/deepseek-coder...).
    """
    try:
        from core.ai_lab import ollama_models_detailed
        models = ollama_models_detailed()
    except Exception:
        models = None
    if models is None:
        return []
    out = []
    for m in models or []:
        name = (m or {}).get("name") or ""
        if not name:
            continue
        caps = set((m or {}).get("capabilities") or [])
        lname = name.lower()
        code = ("code" in caps
                or any(h in lname for h in (
                    "coder", "code", "deepseek-coder", "codellama",
                    "starcoder", "qwen2.5-coder")))
        out.append(ModelCandidate(
            provider="ollama", model=name,
            vision="vision" in caps or "vl" in lname,
            code=code,
            context_tokens=None,          # unknown — not reported
            free_tier=None,
            installed=True,
            source="local_catalog"))
    return out


def _cloud_candidate(config: dict | None) -> ModelCandidate | None:
    """The configured Gemini model — attributes from verified tables
    and recorded discovery metadata only."""
    ai = (config or {}).get("ai", {}) if isinstance(config, dict) \
        else {}
    if not ai:
        try:
            ai = load_config().get("ai", {}) or {}
        except Exception:
            ai = {}
    model = (ai.get("cloud_model") or "").strip()
    if not model:
        return None
    try:
        from core.ai_catalog import gemini_free_tier
        free = gemini_free_tier(model)
    except Exception:
        free = "unknown"
    try:
        from core.ai_providers.gemini import model_supports_vision
        vision = bool(model_supports_vision(model, ai))
    except Exception:
        vision = False
    ctx = ai.get("cloud_model_context")
    try:
        ctx = int(ctx) if ctx else None
    except (TypeError, ValueError):
        ctx = None
    return ModelCandidate(
        provider="gemini", model=model,
        vision=vision and bool(ai.get("cloud_vision")),
        code=False,                    # not verified for Gemini chat
        context_tokens=ctx,
        free_tier=free,
        installed=True,
        source="config")


def _provider_mode(config: dict | None) -> str:
    try:
        ai = (config or {}).get("ai", {}) if isinstance(config, dict) \
            else load_config().get("ai", {})
    except Exception:
        ai = {}
    mode = (ai or {}).get("provider_mode", "local_only")
    return mode if mode in ("local_only", "hybrid_auto", "cloud_only") \
        else "local_only"


def _ai_cfg(config: dict | None) -> dict:
    if isinstance(config, dict) and config.get("ai") is not None:
        return config.get("ai") or {}
    try:
        return load_config().get("ai", {}) or {}
    except Exception:
        return {}


# ---------------------------------------------------------------------
# Capability matching
# ---------------------------------------------------------------------

def _model_caps(c: ModelCandidate) -> set:
    caps = set(_BASE_CAPS)
    if c.vision:
        caps.add("vision")
    if c.code:
        caps.add("code")
    if c.context_tokens is None or c.context_tokens >= 32000:
        # Unknown context is NOT a blocker — recorded as a note.
        caps.add("long_context")
    return caps


def _missing(caps: set, required: tuple) -> tuple:
    return tuple(sorted(set(required) - caps))


def _gate_snapshot(config: dict | None,
                   required: tuple) -> dict:
    """Provider-gate facts for transparency — never secrets."""
    ai = _ai_cfg(config)
    mode = _provider_mode(config)
    gates = {
        "provider_mode": mode,
        "cloud_enabled": bool(ai.get("cloud_enabled")),
        "cloud_vision": bool(ai.get("cloud_vision")),
        "cloud_free_tier_only": bool(ai.get("cloud_free_tier_only")),
        "cloud_consent_persistent": bool(
            ai.get("cloud_consent_persistent")),
        "consent": None,      # per-request consent is a runtime fact
        "budget_ok": None,
    }
    if "vision" in required:
        gates["vision_required"] = True
    if mode != "local_only":
        try:
            from core.ai_providers import budget
            ok, _ = budget.check_request()
            gates["budget_ok"] = bool(ok)
        except Exception:
            gates["budget_ok"] = None
    try:
        from core.ai_providers import secrets
        gates["cloud_key"] = (secrets.key_status() == "connected")
    except Exception:
        gates["cloud_key"] = None
    return gates


# ---------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------

def _local_preference(config: dict | None) -> str | None:
    """Model name of the user's configured last_mode, if known."""
    try:
        from core.ai_lab import MODEL_MODES
        ai = _ai_cfg(config)
        last = ai.get("last_mode")
        if last in MODEL_MODES:
            return MODEL_MODES[last].get("model")
    except Exception:
        pass
    return None


def plan_intelligent_route(message: str, *,
                           attachments: list | None = None,
                           has_images: bool = False,
                           config: dict | None = None,
                           understanding=None,
                           math_profile=None,
                           local_models: list | None = None,
                           cloud_model: ModelCandidate | None = _UNSET,
                           ) -> IntelligentRoutingResult:
    """Advisory capability-based route for one request.

    ``local_models``/``cloud_model`` are injectable for tests; the
    defaults use the real catalogs (no network beyond the existing
    localhost Ollama probe used by the G3 router anyway).
    """
    understanding = understanding or classify_task(
        message, attachments=attachments)
    math_profile = math_profile or classify_math_task(
        message, understanding=understanding, attachments=attachments)
    math_task = getattr(math_profile, "math_task", None)
    caps = required_capabilities(
        understanding.primary_task, math_task,
        attachments=attachments, has_images=has_images,
        message=message)
    mode = _provider_mode(config)
    gates = _gate_snapshot(config, caps)

    notes = []
    if "tool_use" in caps:
        notes.append("tool_use: nog geen tool-laag (G4.6) — "
                     "adviseren kan dit niet afdwingen")
    if "long_context" in caps:
        notes.append("long_context: contextlengte van lokale "
                     "modellen is onbekend (Ollama rapporteert die "
                     "niet) — niet-blockerend")
    if "math_verification" in caps:
        notes.append("math_verification: uitgeoefend door de "
                     "deterministische Math Verifier (bestaande "
                     "G3-laag), niet door het model zelf")

    # --- candidates -------------------------------------------------
    locals_ = (_local_candidates() if local_models is None
               else list(local_models))
    cloud = (_cloud_candidate(config) if cloud_model is _UNSET
             else cloud_model)

    eligible = []
    rejected = []
    if mode == "local_only":
        pool = [("ollama", c) for c in locals_]
    elif mode == "cloud_only":
        pool = ([("gemini", cloud)] if cloud is not None else [])
    else:  # hybrid_auto — both, local preferred (G3 parity)
        pool = ([("ollama", c) for c in locals_]
                + ([("gemini", cloud)] if cloud is not None else []))

    for provider, c in pool:
        if not isinstance(c, ModelCandidate):
            continue
        if not c.installed:
            rejected.append(RejectedCandidate(
                provider, c.model, "model niet geïnstalleerd"))
            continue
        missing = _missing(_model_caps(c), caps)
        # tool_use can never be satisfied by a chat model — it is a
        # note, not a blocker (advisory only).
        hard_missing = tuple(m for m in missing
                             if m != "tool_use")
        if hard_missing:
            rejected.append(RejectedCandidate(
                provider, c.model,
                "mist capability: " + ", ".join(hard_missing)))
            continue
        eligible.append((provider, c, missing))

    # --- pick --------------------------------------------------------
    selected = None
    reason = ""
    if eligible:
        pref_model = _local_preference(config)
        # Deterministic order: provider preference first (local in
        # local_only/hybrid_auto, cloud in cloud_only), then the
        # user's configured model, then catalog order.
        def _key(item):
            provider, c, _miss = item
            prov_rank = 0 if (
                (mode == "cloud_only") == (provider == "gemini")) \
                else 1
            pref_rank = 0 if (provider == "ollama"
                              and c.model == pref_model) else 1
            return (prov_rank, pref_rank)
        eligible.sort(key=_key)
        provider, c, missing = eligible[0]
        selected = (provider, c)
        bits = [f"Taak '{understanding.primary_task}'"
                + (f"/{math_task}" if math_task else "")]
        bits.append("vereist: " + ", ".join(caps))
        if missing:
            bits.append("onbekend/niet-verifieerbaar: "
                        + ", ".join(missing))
        bits.append("mode: " + mode)
        reason = "; ".join(bits)
    else:
        reason = ("Geen beschikbaar model voldoet aan de "
                  "vereiste capabilities.")
        if not locals_ and cloud is None:
            reason = "Geen models beschikbaar (Ollama offline, "\
                     "geen cloudmodel geconfigureerd)."

    conf = float(getattr(understanding, "confidence", 0.0) or 0.0)
    if math_task:
        mconf = float(getattr(math_profile, "confidence", 0.0) or 0.0)
        conf = round(0.6 * conf + 0.4 * mconf, 3)

    return IntelligentRoutingResult(
        task_type=understanding.primary_task,
        math_task=math_task,
        required_capabilities=caps,
        selected_provider=selected[0] if selected else None,
        selected_model=selected[1].model if selected else None,
        selection_reason=reason,
        confidence=conf,
        alternatives=tuple(rejected[:4]),
        gates=gates,
        notes=tuple(notes))


__all__ = [
    "CAPABILITIES", "RequestIntelligence", "ModelCandidate",
    "RejectedCandidate", "IntelligentRoutingResult",
    "required_capabilities", "analyze_request",
    "plan_intelligent_route",
]
