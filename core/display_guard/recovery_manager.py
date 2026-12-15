"""Recovery *state* management for Display Guard (Fase 1.1).

This module ONLY reads, validates and stores recovery state. It never
applies a restore — that is deliberately deferred to a later phase
which must re-detect the live topology, diff it against the snapshot,
and ask the user for explicit consent first.

State file: ``APP_DATA_DIR/display_guard/recovery.json``.
"""
from __future__ import annotations

import enum
import threading
from datetime import datetime, timezone
from typing import Any

from core.display_guard import snapshot as snap
from core.display_guard.models import SCHEMA_VERSION
from core.storage import read_json, write_json

try:
    from core.logger import get_logger
    _log = get_logger("display_guard.recovery")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("display_guard.recovery")

RECOVERY_SCHEMA_VERSION = 1


class RecoveryState(str, enum.Enum):
    """Lifecycle of a potential restore operation.

    In Fase 1.1 only IDLE/ARMED/COMMITTED are produced. FAILED and
    NEEDS_MANUAL exist so future apply-logic has defined states.
    """

    IDLE = "idle"                    # nothing pending
    ARMED = "armed"                  # snapshot taken, awaiting apply (future)
    APPLYING = "applying"            # apply in progress (future)
    VERIFYING = "verifying"          # post-apply verification (future)
    COMMITTED = "committed"          # apply verified OK (future)
    FAILED = "failed"                # apply failed, rollback attempted (future)
    RESTORE_PENDING = "restore_pending"  # crash/unclean state found at boot
    NEEDS_MANUAL = "needs_manual"    # automatic recovery impossible


_TERMINAL_STATES = {RecoveryState.IDLE, RecoveryState.COMMITTED}
_ACTIVE_STATES = {RecoveryState.ARMED, RecoveryState.APPLYING,
                  RecoveryState.VERIFYING}

# Fase 3: explicit transition table. Until the (future) apply path
# exists only IDLE→ARMED is reachable in production via
# prepare_for_future_apply(); the remaining edges document the intended
# machine so set_state() can no longer persist arbitrary jumps.
_TRANSITIONS: dict[RecoveryState, set[RecoveryState]] = {
    RecoveryState.IDLE: {RecoveryState.ARMED},
    RecoveryState.ARMED: {RecoveryState.APPLYING, RecoveryState.IDLE,
                          RecoveryState.NEEDS_MANUAL},
    RecoveryState.APPLYING: {RecoveryState.VERIFYING,
                             RecoveryState.FAILED,
                             RecoveryState.NEEDS_MANUAL},
    RecoveryState.VERIFYING: {RecoveryState.COMMITTED,
                              RecoveryState.FAILED,
                              RecoveryState.NEEDS_MANUAL},
    RecoveryState.COMMITTED: {RecoveryState.IDLE},
    RecoveryState.FAILED: {RecoveryState.ARMED, RecoveryState.IDLE,
                           RecoveryState.NEEDS_MANUAL},
    RecoveryState.RESTORE_PENDING: {RecoveryState.ARMED,
                                    RecoveryState.NEEDS_MANUAL,
                                    RecoveryState.IDLE},
    RecoveryState.NEEDS_MANUAL: {RecoveryState.IDLE,
                                 RecoveryState.ARMED},
}

_lock = threading.Lock()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_state() -> dict[str, Any]:
    return {
        "schema_version": RECOVERY_SCHEMA_VERSION,
        "state": RecoveryState.IDLE.value,
        "snapshot_id": None,
        "armed_at": None,
        "updated_at": _utcnow(),
        "last_error": None,
    }


def get_state() -> dict[str, Any]:
    """Read recovery.json; returns a valid default when absent/corrupt."""
    data = read_json(snap.recovery_path())
    if not isinstance(data, dict):
        return default_state()
    if data.get("schema_version") != RECOVERY_SCHEMA_VERSION:
        _log.warning("recovery.json has unsupported schema %r — "
                     "treating as idle", data.get("schema_version"))
        return default_state()
    state = data.get("state")
    if state not in {s.value for s in RecoveryState}:
        _log.warning("recovery.json has unknown state %r — idle", state)
        return default_state()
    merged = default_state()
    merged.update({k: v for k, v in data.items() if k in merged})
    return merged


def set_state(state: RecoveryState | str, *, snapshot_id: str | None = None,
              last_error: str | None = None) -> bool:
    """Persist a new recovery state (atomic write).

    Transitions are validated against ``_TRANSITIONS`` — an illegal jump
    is rejected (returns False, file untouched) instead of persisting a
    meaningless state. Re-setting the current state is an idempotent
    no-op success. ``clear_to_idle`` remains the sanctioned reset edge.
    """
    target = RecoveryState(state)
    with _lock:
        data = get_state()
        current = RecoveryState(data["state"])
        if target != current and target not in _TRANSITIONS.get(
                current, set()):
            _log.warning("rejected recovery transition %s -> %s",
                         current.value, target.value)
            return False
        data["state"] = target.value
        if snapshot_id is not None:
            data["snapshot_id"] = snapshot_id
        data["last_error"] = last_error
        data["updated_at"] = _utcnow()
        if target == RecoveryState.ARMED:
            data["armed_at"] = _utcnow()
        return write_json(snap.recovery_path(), data)


def needs_attention() -> bool:
    """True when the persisted state suggests an interrupted operation."""
    state = RecoveryState(get_state()["state"])
    return state in _ACTIVE_STATES or state in (
        RecoveryState.FAILED, RecoveryState.RESTORE_PENDING,
        RecoveryState.NEEDS_MANUAL)


def is_idle() -> bool:
    return RecoveryState(get_state()["state"]) in _TERMINAL_STATES


def referenced_snapshot_usable() -> bool:
    """Check whether the snapshot referenced by recovery state exists
    and passes schema validation. Does NOT verify applicability to the
    current hardware — that requires a live re-detection (future phase).
    """
    data = get_state()
    snapshot_id = data.get("snapshot_id")
    if not snapshot_id:
        return False
    snap_obj = snap.load_snapshot_by_id(str(snapshot_id))
    if snap_obj is None:
        return False
    return snap_obj.schema_version == SCHEMA_VERSION


def prepare_for_future_apply(snapshot_id: str) -> bool:
    """Mark state ARMED against a stored snapshot — preparation only.

    This performs NO display change; it only records intent so a later
    phase can distinguish 'snapshot exists' from 'restore requested'.
    """
    if snap.load_snapshot_by_id(snapshot_id) is None:
        _log.warning("cannot arm recovery: snapshot %s missing/invalid",
                     snapshot_id)
        return False
    return set_state(RecoveryState.ARMED, snapshot_id=snapshot_id)


def clear_to_idle(last_error: str | None = None) -> bool:
    """Return the state machine to IDLE (keeps snapshot_id for audit)."""
    with _lock:
        data = get_state()
        data["state"] = RecoveryState.IDLE.value
        data["updated_at"] = _utcnow()
        data["last_error"] = last_error
        return write_json(snap.recovery_path(), data)


def describe() -> dict[str, Any]:
    """Human-readable summary for UI/status surfaces."""
    data = get_state()
    state = RecoveryState(data["state"])
    return {
        "state": state.value,
        "needs_attention": needs_attention(),
        "snapshot_usable": referenced_snapshot_usable(),
        "snapshot_id": data.get("snapshot_id"),
        "updated_at": data.get("updated_at"),
        "last_error": data.get("last_error"),
    }
