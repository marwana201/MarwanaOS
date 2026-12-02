"""Adaptive Recommendations — deterministic, rule-based advisor.

Fase 2.2: combines DisplayContext + LessonState + teacher preferences
into advisory ``Recommendation`` objects. NO LLM, no second AI engine,
no cloud calls, no automatic actions. Accepting a recommendation only
records the teacher's choice — it never executes the suggestion.

Dedup/expiry: recommendations are keyed by ``(type, target)``. An
identical open recommendation is not recreated; dismissed ones stay
suppressed until the underlying context materially changes (tracked
via a context fingerprint). Expired recommendations are marked, never
deleted silently.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

from core.lesson_controller.models import (
    EnvironmentMode,
    LessonMode,
    Recommendation,
)

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller.recommendations")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller.recommendations")

DEFAULT_TTL_MINUTES = 30

# Reliability levels that may ground an environment recommendation.
_RELIABLE_ENOUGH = {"reliable", "partial"}

# Fase 2.5 — deterministic priority model (higher = more relevant).
# Environment actions outrank lesson tips; informational status notes
# sit at the bottom. Ordering is unit-testable via open_items().
PRIORITY_ENVIRONMENT = 100     # presentation / interactive board
PRIORITY_LESSON_TIP = 40       # e.g. geometry on a single screen
PRIORITY_STATUS_INFO = 10      # degraded/unreliable notices

_ENV_SUGGEST_MODES = {"idle", "preparing", "active"}
_INFO_ALLOWED_MODES = {"idle", "preparing", "active", "paused"}

# Fase 2.9 — lesson phases where switching the presentation
# environment is disruptive or pointless: students work independently
# or a test/evaluation is running. Informational lesson tips remain
# allowed; only environment-switch suggestions are withheld.
_ENV_SUPPRESS_PHASES = {"zelfstandige_verwerking", "evaluatie"}


def _is_geometry_topic(topic: str | None) -> bool:
    """Deterministic geometry check — same rule as the fused signals."""
    if not topic:
        return False
    t = topic.lower()
    return "meet" in t or "geom" in t


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _context_fingerprint(ctx: Any) -> str:
    """Cheap signature of the display situation for dedup decisions."""
    return (f"{ctx.monitor_count}|{ctx.gdi_count}|"
            f"{int(ctx.external_available)}|"
            f"{int(ctx.interactive_board_likely)}|"
            f"{ctx.reliability.value}|{ctx.topology_kind}")


class RecommendationEngine:
    """Generates + tracks recommendation lifecycle for one controller.

    Owned by ``LessonController``; tests may instantiate directly with
    fake contexts/states.
    """

    def __init__(self, *, ttl_minutes: int = DEFAULT_TTL_MINUTES):
        self._lock = threading.RLock()
        self._items: dict[str, Recommendation] = {}
        self._order: list[str] = []
        # dedup_key -> suppression fingerprint. Fase 2.8: BOTH
        # dismissal AND acceptance suppress identical proposals while
        # the rule-relevant context is unchanged; a material context
        # change re-enables them. The stored value is the relevance
        # fingerprint when known (falls back to the full fingerprint).
        self._suppressed: dict[str, str] = {}
        self._last_fingerprint = ""
        self._last_relevance: str | None = None
        self._ttl = timedelta(minutes=ttl_minutes)

    # ---------------------------------------------------------------
    # Generation — pure rules over (context, state, prefs)
    # ---------------------------------------------------------------

    def generate(self, ctx: Any, state: Any,
                 prefs: dict[str, Any] | None = None) -> list[Recommendation]:
        """Evaluate rules A–F and return *new or still-open* items.

        Does not mutate stored lifecycle; call ``collect()`` to merge.
        """
        prefs = prefs or {}
        proposals: list[Recommendation] = []
        now = _utcnow()
        expires = _iso(now + self._ttl)

        auto = bool(prefs.get("auto_suggest_environments", True))
        if not auto:
            return proposals

        reliable = ctx.reliability.value in _RELIABLE_ENOUGH
        confidence_ok = ctx.confidence.value in ("high", "medium", "low")

        # --- Rule D: degraded detection → informational note only ---
        if ctx.reliability.value in ("degraded", "unknown"):
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="display.degraded",
                title="Scherminformatie beperkt beschikbaar",
                description=(
                    "De schermconfiguratie kon niet volledig worden "
                    "vastgesteld. Daardoor zijn sommige "
                    "omgevingsadviezen mogelijk niet beschikbaar."),
                source_context="display_guard",
                confidence="low",
                requires_consent=False,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_STATUS_INFO,
                category="status",
            ))
            return proposals

        # --- Rule C: single screen → never suggest external modes ---
        if ctx.monitor_count <= 1 and not ctx.external_available:
            return proposals

        # Below this point we need at least a sane detection.
        if not (reliable and confidence_ok):
            return proposals

        # Teacher-configured confidence floor (Rule: minimum_display_
        # confidence). "low" accepts everything detected.
        rank = {"low": 0, "medium": 1, "high": 2}
        min_rank = rank.get(str(prefs.get(
            "minimum_display_confidence", "low")).lower(), 0)
        if rank.get(ctx.confidence.value, 0) < min_rank:
            return proposals

        active_env = state.environment
        mode = state.mode

        # --- Rule B: interactive board likely -------------------------
        if (ctx.interactive_board_likely
                and prefs.get("suggest_interactive_board", True)
                and active_env != EnvironmentMode.INTERACTIVE_BOARD
                and mode in (LessonMode.ACTIVE, LessonMode.PAUSED,
                             LessonMode.IDLE, LessonMode.PREPARING)):
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="environment.interactive_board",
                title="Interactief bord overwogen",
                description=(
                    "Er is mogelijk een interactief bord aangesloten. "
                    "Met de bordomgeving werk je direct op het bord. "
                    "(de classificatie is een inschatting)"),
                source_context="display_guard",
                confidence="medium",
                requires_consent=True,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_ENVIRONMENT - 10,
                category="environment",
            ))

        # --- Rule A: external screen → presentation -------------------
        if (ctx.external_available
                and prefs.get("suggest_presentation", True)
                and active_env != EnvironmentMode.PRESENTATION
                and mode in (LessonMode.ACTIVE, LessonMode.PAUSED,
                             LessonMode.IDLE, LessonMode.PREPARING)):
            desc = ("Er is een extern scherm beschikbaar. Met "
                    "Presentiemodus deel je de lesstof overzichtelijk "
                    "met de klas.")
            if ctx.projector_likely:
                desc = ("Er is mogelijk een projector of extern "
                        "presentatiescherm aangesloten. Met "
                        "Presentiemodus deel je de lesstof "
                        "overzichtelijk met de klas.")
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="environment.presentation",
                title="Presentiemodus overwogen",
                description=desc,
                source_context="display_guard",
                confidence=("high" if ctx.projector_likely
                            else "medium"),
                requires_consent=True,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_ENVIRONMENT,
                category="environment",
            ))

        return proposals

    # ---------------------------------------------------------------
    # Fase 2.5 — context-aware rules over CombinedLessonContext
    # ---------------------------------------------------------------

    def generate_combined(self, combined: Any,
                          prefs: dict[str, Any] | None = None
                          ) -> list[Recommendation]:
        """Deterministic rules A–F evaluated on the FUSED context.

        Reads ONLY the already-combined snapshot — never the detector,
        never the math pipeline, never the lesson state machine. All
        rules are advisory: ``requires_consent`` marks teacher-gated
        suggestions; informational notes never ask for consent.
        """
        prefs = prefs or {}
        if not prefs.get("auto_suggest_environments", True):
            return []
        if not prefs.get("context_aware_recommendations", True):
            return []

        mode = str(getattr(combined, "lesson_mode", "idle"))
        env = str(getattr(combined, "environment_mode", "laptop"))
        if mode == "ending":
            return []
        informational_only = mode not in _ENV_SUGGEST_MODES
        if mode not in _INFO_ALLOWED_MODES:
            return []

        now = _utcnow()
        expires = _iso(now + self._ttl)
        fp = combined.fingerprint()
        show_info = bool(prefs.get(
            "show_informational_recommendations", True))
        min_prio = _safe_int(prefs.get("minimum_recommendation_priority",
                                       0))

        def _prio_ok(priority: int) -> bool:
            return priority >= min_prio

        display_rel = str(getattr(combined, "display_reliability",
                                  "unknown"))
        math_rel = str(getattr(combined, "math_reliability",
                               "unknown"))
        display_ok = display_rel in _RELIABLE_ENOUGH
        math_ok = (bool(getattr(combined, "is_mathematical", False))
                   and math_rel in _RELIABLE_ENOUGH)
        geometry = _is_geometry_topic(
            getattr(combined, "topic", None))

        proposals: list[Recommendation] = []

        # --- Rule E: unreliable context → ONE informational note -----
        # Hardware-dependent suggestions are suppressed whenever the
        # display source cannot be trusted; a degraded math source gets
        # its own note. Never more than one status recommendation.
        if show_info and _prio_ok(PRIORITY_STATUS_INFO):
            if display_rel in ("unknown", "degraded"):
                proposals.append(Recommendation(
                    recommendation_id=uuid.uuid4().hex[:10],
                    type="display.degraded",
                    title="Scherminformatie beperkt beschikbaar",
                    description=(
                        "De schermconfiguratie kon niet volledig "
                        "worden vastgesteld. Daardoor zijn sommige "
                        "omgevingsadviezen mogelijk niet "
                        "beschikbaar."),
                    source_context="combined_context",
                    confidence="low",
                    requires_consent=False,
                    expires_at=expires,
                    created_at=_iso(now),
                    priority=PRIORITY_STATUS_INFO,
                    category="status",
                    context_fingerprint=fp))
            elif (math_rel == "degraded"
                    and getattr(combined, "is_mathematical", False)):
                proposals.append(Recommendation(
                    recommendation_id=uuid.uuid4().hex[:10],
                    type="math.degraded",
                    title="Wiskundige lesinformatie beperkt",
                    description=(
                        "De wiskundige lesinhoud kon niet betrouwbaar "
                        "worden herkend. Daardoor zijn inhoudelijke "
                        "adviezen mogelijk beperkt."),
                    source_context="combined_context",
                    confidence="low",
                    requires_consent=False,
                    expires_at=expires,
                    created_at=_iso(now),
                    priority=PRIORITY_STATUS_INFO,
                    category="status",
                    context_fingerprint=fp))

        # Below this point hardware/math facts must be trustworthy.
        if not display_ok and not math_ok:
            return proposals
        if informational_only:
            return proposals

        # --- Rule F helpers: per-mode relevance ----------------------
        # Fase 2.9: environment-switch advice is also withheld during
        # independent-work / evaluation lesson phases — the teacher is
        # not fronting the class, so a mode switch adds noise, not
        # value. lesson_phase comes from the lesson plan; absent or
        # unrecognized values never suppress (fail-open to advise).
        lesson_phase = str(getattr(combined, "lesson_phase", "")
                           or "")
        env_suggest_ok = (mode in _ENV_SUGGEST_MODES
                          and lesson_phase not in _ENV_SUPPRESS_PHASES)

        # --- Rules A + C: external screen → ONE presentation rec ----
        # A: bare external display. C: math visualization + external.
        # Both target PRESENTATION → merged into a single proposal
        # with the richest applicable explanation (no duplicates).
        external = bool(getattr(combined, "external_available",
                                False))
        viz = bool(getattr(combined, "visualization_available",
                           False))
        if (env_suggest_ok and display_ok and external
                and env != EnvironmentMode.PRESENTATION.value
                # already on the interactive board → a presentation
                # switch is noise, not advice (Fase 2.9)
                and env != EnvironmentMode.INTERACTIVE_BOARD.value
                and prefs.get("suggest_presentation", True)
                and _prio_ok(PRIORITY_ENVIRONMENT)):
            if math_ok and viz:
                desc = ("Er is een extern scherm beschikbaar en de "
                        "les gebruikt een wiskundige visualisatie. "
                        "Met Presentiemodus toon je die overzichtelijk "
                        "aan de klas.")
            elif getattr(combined, "projector_likely", False):
                desc = ("Er is mogelijk een projector of extern "
                        "presentatiescherm aangesloten. Met "
                        "Presentiemodus deel je de lesstof "
                        "overzichtelijk met de klas.")
            else:
                desc = ("Er is een extern scherm beschikbaar. Met "
                        "Presentiemodus deel je de lesstof "
                        "overzichtelijk met de klas.")
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="environment.presentation",
                title="Presentiemodus overwogen",
                description=desc,
                source_context="combined_context",
                confidence=("high" if getattr(
                    combined, "projector_likely", False)
                    else "medium"),
                requires_consent=True,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_ENVIRONMENT,
                category="environment",
                context_fingerprint=fp))

        # --- Rule B: interactive board + geometry --------------------
        board = bool(getattr(combined, "interactive_board_likely",
                             False))
        if (env_suggest_ok and display_ok and board and geometry
                and math_ok
                and env != EnvironmentMode.INTERACTIVE_BOARD.value
                # already presenting → suggesting the board is noise
                and env != EnvironmentMode.PRESENTATION.value
                and prefs.get("suggest_interactive_board", True)
                and _prio_ok(PRIORITY_ENVIRONMENT - 10)):
            uncertain = (" De bordclassificatie is een inschatting"
                         + (" en de detectie is gedeeltelijk"
                            if display_rel == "partial" else "")
                         + ".")
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="environment.interactive_board",
                title="Interactief bord overwogen",
                description=(
                    "Er is mogelijk een interactief bord beschikbaar "
                    "en de les behandelt meetkunde. Met de "
                    "bordomgeving werk je direct op het bord."
                    + uncertain),
                source_context="combined_context",
                confidence="medium",
                requires_consent=True,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_ENVIRONMENT - 10,
                category="environment",
                context_fingerprint=fp))

        # --- Rule D: geometry lesson on a single screen -------------
        monitor_count = int(getattr(combined, "monitor_count", 0)
                            or 0)
        if (show_info and math_ok and geometry and display_ok
                and monitor_count <= 1 and not external
                and _prio_ok(PRIORITY_LESSON_TIP)):
            proposals.append(Recommendation(
                recommendation_id=uuid.uuid4().hex[:10],
                type="lesson.geometry_workspace",
                title="Meetkunde op één scherm",
                description=(
                    "Je werkt aan meetkunde op één scherm. "
                    "meetkundige figuren en formules vragen betrekkelijk "
                    "veel schermruimte."),
                source_context="combined_context",
                confidence="medium",
                requires_consent=False,
                expires_at=expires,
                created_at=_iso(now),
                priority=PRIORITY_LESSON_TIP,
                category="lesson",
                context_fingerprint=fp))

        return proposals

    # ---------------------------------------------------------------
    # Lifecycle: collect / dedup / expiry / respond
    # ---------------------------------------------------------------

    @staticmethod
    def _key(rec: Recommendation) -> str:
        return f"{rec.type}|{rec.recommendation_id}"

    @staticmethod
    def _dedup_key(rec: Recommendation) -> str:
        # type + implied environment target — identical suggestions
        # collapse even if a new uuid was generated.
        target = {
            "environment.presentation": "presentation",
            "environment.interactive_board": "interactive_board",
            "display.degraded": "degraded",
            "math.degraded": "math_degraded",
            "lesson.geometry_workspace": "geometry_workspace",
        }.get(rec.type, rec.type)
        return f"{rec.type}|{target}"

    def collect(self, proposals: list[Recommendation],
                ctx_fingerprint: str) -> list[Recommendation]:
        """Merge fresh proposals into stored lifecycle.

        - Open (new/shown) items matching a proposal are refreshed.
        - Dismissed items stay suppressed while the fingerprint is
          unchanged; a materially different context re-enables them.
        - Accepted/expired items are terminal for this fingerprint.
        """
        now = _utcnow()
        created: list[Recommendation] = []
        with self._lock:
            expired = self._expire_locked(now)

            by_dedup = {self._dedup_key(r): r
                        for r in self._items.values()
                        if r.status in ("new", "shown")}

            matched: set[str] = set()
            for proposal in proposals:
                dk = self._dedup_key(proposal)
                existing = by_dedup.get(dk)
                if existing is not None:
                    # refresh expiry/description but keep identity+status
                    matched.add(self._key(existing))
                    continue
                # suppressed (dismissed OR accepted) while the
                # rule-relevant context fingerprint is unchanged?
                if self._suppressed.get(dk) == \
                        self._suppression_fp(ctx_fingerprint):
                    continue
                self._items[self._key(proposal)] = proposal
                self._order.append(self._key(proposal))
                by_dedup[dk] = proposal   # same-batch dedup (A+C merge)
                created.append(proposal)

            # Fase 2.11: an open item whose context fingerprint no
            # longer matches AND which was not re-proposed this round
            # is stale — the lesson situation changed (phase switch,
            # display loss, math context gone) so the advice no longer
            # applies. Expire it instead of letting it linger until
            # TTL. Items still justified by a proposal keep their
            # identity; items under an UNCHANGED fingerprint are left
            # to TTL (transient proposal gaps must not churn).
            for key, rec in list(self._items.items()):
                if (rec.status in ("new", "shown")
                        and key not in matched
                        and rec.context_fingerprint
                        and rec.context_fingerprint != ctx_fingerprint):
                    updated = replace(rec, status="expired")
                    self._items[key] = updated
                    expired.append(updated)

        # Events are published AFTER the state lock is released.
        for rec in expired:
            self._emit_expired(rec)
        for rec in created:
            self._emit_created(rec)
        return self.open_items()

    def open_items(self) -> list[Recommendation]:
        """All non-terminal recommendations, highest priority first.

        Stable sort: equal priorities keep insertion (oldest) order.
        """
        now = _utcnow()
        out = []
        with self._lock:
            expired = self._expire_locked(now)
            for key in self._order:
                rec = self._items.get(key)
                if rec and rec.status in ("new", "shown"):
                    out.append(rec)
        for rec in expired:
            self._emit_expired(rec)
        out.sort(key=lambda r: -r.priority)
        return out

    def mark_shown(self, recommendation_id: str) -> bool:
        with self._lock:
            rec = self._find(recommendation_id)
            if rec is None or rec.status != "new":
                return False
            self._items[self._key(rec)] = replace(
                rec, status="shown")
            return True

    def respond(self, recommendation_id: str,
                accepted: bool) -> Recommendation | None:
        """Record the teacher's choice — NEVER executes the action."""
        with self._lock:
            rec = self._find(recommendation_id)
            if rec is None or rec.status in ("accepted", "dismissed",
                                             "expired"):
                return rec
            new_status = "accepted" if accepted else "dismissed"
            updated = replace(
                rec, status=new_status, responded_at=_iso(_utcnow()))
            self._items[self._key(rec)] = updated
            dk = self._dedup_key(rec)
            # Fase 2.8: acceptance suppresses the identical proposal
            # just like dismissal does — the teacher already saw this
            # advice; MarwanaOS performs no automatic action, so the
            # underlying condition may persist, but the SAME advice
            # must not immediately reappear under a fresh UUID.
            # Re-evaluation happens automatically when the
            # rule-relevant context fingerprint changes.
            self._suppressed[dk] = self._suppression_fp(
                self._last_fingerprint)
        # Publish outside the lock: accepted → dedicated event,
        # dismissed → dismissed event. Acceptance NEVER triggers an
        # environment/display transition.
        if accepted:
            self._emit_accepted(updated)
        else:
            self._emit_dismissed(updated)
        return updated

    def set_context_fingerprint(self, fp: str) -> None:
        """Called by the owner before collect(); used for suppression."""
        self._last_fingerprint = fp

    def set_relevance_fingerprint(self, fp: str) -> None:
        """Fase 2.8: rule-relevant context signature for suppression.

        When set, suppression compares THIS fingerprint instead of
        the full context fingerprint — irrelevant metadata changes
        (revision bumps, warning lists, difficulty drift) no longer
        silently re-arm suppressed recommendations.
        """
        self._last_relevance = fp

    def _suppression_fp(self, ctx_fingerprint: str) -> str:
        """Fingerprint space used for suppression comparisons."""
        return (self._last_relevance
                if self._last_relevance is not None
                else ctx_fingerprint)

    def _find(self, recommendation_id: str) -> Recommendation | None:
        for rec in self._items.values():
            if rec.recommendation_id == recommendation_id:
                return rec
        return None

    def _expire_locked(self, now: datetime) -> list[Recommendation]:
        """Mark expired items; caller publishes events post-lock."""
        expired: list[Recommendation] = []
        for key, rec in list(self._items.items()):
            if rec.status not in ("new", "shown"):
                continue
            exp = _parse_ts(rec.expires_at)
            if exp is not None and exp <= now:
                updated = replace(rec, status="expired")
                self._items[key] = updated
                expired.append(updated)
        return expired

    # ---------------------------------------------------------------
    # Events (best-effort, outside caller locks where possible)
    # ---------------------------------------------------------------

    def _emit_created(self, rec: Recommendation) -> None:
        try:
            from core.event_catalog import LessonEvents
            from core.event_bus import event_bus
            event_bus.publish(
                LessonEvents.RECOMMENDATION_CREATED,
                data=rec.to_dict(), publisher="lesson_controller")
        except Exception:
            pass

    def _emit_expired(self, rec: Recommendation) -> None:
        try:
            from core.event_catalog import LessonEvents
            from core.event_bus import event_bus
            event_bus.publish(
                LessonEvents.RECOMMENDATION_EXPIRED,
                data={"recommendation_id": rec.recommendation_id,
                      "type": rec.type},
                publisher="lesson_controller")
        except Exception:
            pass

    def _emit_accepted(self, rec: Recommendation) -> None:
        try:
            from core.event_catalog import LessonEvents
            from core.event_bus import event_bus
            event_bus.publish(
                LessonEvents.RECOMMENDATION_ACCEPTED,
                data={"recommendation_id": rec.recommendation_id,
                      "type": rec.type,
                      "priority": rec.priority},
                publisher="lesson_controller")
        except Exception:
            pass

    def _emit_dismissed(self, rec: Recommendation) -> None:
        try:
            from core.event_catalog import LessonEvents
            from core.event_bus import event_bus
            event_bus.publish(
                LessonEvents.RECOMMENDATION_DISMISSED,
                data={"recommendation_id": rec.recommendation_id,
                      "type": rec.type,
                      "response": "dismissed"},
                publisher="lesson_controller")
        except Exception:
            pass
