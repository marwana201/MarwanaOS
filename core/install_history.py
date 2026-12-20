"""Installation & usage history for MarwanaOS — Architecture v2.1/v2.2.

Owns ``%LOCALAPPDATA%\\MarwanaOS\\data\\install_history.json``: profile
classification, first proven desktop-ready timestamps, successful boot
counters and the update-detection version watermark.

Fully independent of ``marwanaos.json`` (settings, ``core.config``) and
``data/tutorial_progress.json`` (tutorial state).  This module is Tk-free
and safe to call from any thread, but ``record_boot()`` is designed to be
invoked once per process at the desktop-ready moment (the same signal the
boot marker uses — see ``main._write_boot_marker_once``).

Invariants:

* ``profile_class`` is write-once.  Once recorded it is NEVER
  re-derived — a missing/corrupt tutorial-progress file can never
  reclassify a returning user as ``new``.
* ``first_seen_*`` fields are write-once.  For pre-existing installs they
  are backfilled only from demonstrable evidence and marked
  ``first_seen_source="backfilled"``; unknown history stays ``null`` —
  no fabricated dates.
* ``unknown`` profiles behave as ``existing`` for automatic onboarding.
* Corrupt files are quarantined (never silently overwritten) and the
  profile is re-classified from on-disk evidence — which still cannot
  yield ``new`` while usage evidence survives.
* A future ``schema_version`` is never overwritten: ``record_boot``
  refuses to write rather than destroy unknown data.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import time
from typing import Any

from core.config import data_root
from core.data_store import data_dir
from core.logger import get_logger
from core.storage import read_json as _read_json_file, write_json as _write_json_file
from core.version import get_version, is_strict_semver, parse_semver

logger = get_logger("InstallHistory")

SCHEMA_VERSION = 1
HISTORY_NAME = "install_history.json"
_QUARANTINE_PREFIX = "install_history.corrupt-"

# Evidence freshness margin: files created within this window of process
# start are treated as belonging to THIS session, not prior usage.
_SESSION_EPSILON_SECONDS = 2.0

PROFILE_NEW = "new"
PROFILE_EXISTING = "existing"
PROFILE_UNKNOWN = "unknown"

FIRST_SEEN_OBSERVED = "observed"
FIRST_SEEN_BACKFILLED = "backfilled"
FIRST_SEEN_UNKNOWN = "unknown"


def _history_path() -> Path:
    return data_dir("data") / HISTORY_NAME


def _process_start_time() -> float:
    """Process creation time (epoch seconds) — the boundary between
    'existed before this session' and 'created during this session'.

    psutil is already a project dependency; fall back to import time
    (module is imported lazily at first record_boot, i.e. seconds into
    the session — a slightly late boundary only makes classification
    more conservative, never less).
    """
    try:
        import psutil
        return float(psutil.Process().create_time())
    except Exception:
        return time.time()


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _empty_install() -> dict[str, Any]:
    return {
        "first_seen_at": None,
        "first_seen_version": None,
        "first_seen_source": None,
        "first_successful_boot_at": None,
        "last_successful_boot_at": None,
        "successful_boot_count": 0,
        "previous_boot_version": None,
        "current_version": None,
        "last_counted_boot_id": None,
        "profile_class": None,
        "classified_at": None,
        "classification_evidence": [],
        "pending_release_range": None,
    }


def _default_state() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "install": _empty_install()}


# ---------------------------------------------------------------------------
# Evidence collection (files that PREDATE this process)
# ---------------------------------------------------------------------------

def _predates(path: Path, proc_start: float) -> bool:
    try:
        return path.stat().st_ctime < proc_start - _SESSION_EPSILON_SECONDS
    except OSError:
        return False


def _config_has_user_values() -> list[str]:
    """Non-default config values that imply prior interactive use."""
    try:
        from core.config import DEFAULT_CONFIG, load_config
        config = load_config()
    except Exception:
        return []
    evidence: list[str] = []
    try:
        if config.get("recent_apps") or config.get("recent_apps_ts"):
            evidence.append("recent_apps_present")
        if config.get("favorites"):
            evidence.append("favorites_present")
        if (config.get("personalization", {}) or {}).get("wallpaper_path"):
            evidence.append("custom_wallpaper_configured")
    except Exception:
        pass
    return evidence


def _collect_evidence(proc_start: float | None = None) -> list[str]:
    """Return evidence strings for prior use.  Only files whose creation
    time predates this process count — anything generated during THIS
    startup (config rewrite, fresh log, current boot marker) is ignored.
    """
    if proc_start is None:
        proc_start = _process_start_time()
    evidence: list[str] = []
    root = data_root()
    if not root.is_dir():
        return evidence

    # Rotating log files (marwanaos.log + .1/.2/.3 rotations).
    log_dir = root / "logs"
    if log_dir.is_dir():
        for path in log_dir.glob("marwanaos.log*"):
            if _predates(path, proc_start):
                evidence.append("log_file_present")
                break

    # User data files written by apps via core.data_store.
    data_path = root / "data"
    if data_path.is_dir():
        skip = {HISTORY_NAME, "tutorial_progress.json"}
        for path in data_path.glob("*.json"):
            if path.name in skip:
                continue
            if _predates(path, proc_start):
                evidence.append("user_data_present")
                break

    # Notification history lives at the profile root.
    if _predates(root / "notifications.json", proc_start):
        evidence.append("notification_history_present")

    # Custom wallpapers copied via data_store.copy_wallpaper.
    wallpapers = root / "wallpapers"
    if wallpapers.is_dir():
        try:
            if any(_predates(p, proc_start) for p in wallpapers.iterdir()):
                evidence.append("wallpaper_files_present")
        except OSError:
            pass

    # Update rollback backups are only ever created by real update runs.
    backups = root / "update-backups"
    if backups.is_dir():
        try:
            if any(_predates(p, proc_start) for p in backups.iterdir()):
                evidence.append("update_backup_present")
        except OSError:
            pass

    # Boot markers from earlier processes (current pid excluded — the
    # marker for THIS boot may already exist when record_boot runs).
    markers = root / "boot-markers"
    if markers.is_dir():
        try:
            for path in markers.glob("boot-ok-*.json"):
                stem = path.stem  # boot-ok-<pid>
                try:
                    marker_pid = int(stem.rsplit("-", 1)[-1])
                except (ValueError, IndexError):
                    marker_pid = -1
                if marker_pid != os.getpid() and _predates(path, proc_start):
                    evidence.append("prior_boot_marker")
                    break
        except OSError:
            pass

    # Staged updater runtimes imply a previous update hand-off.
    runtimes = root / "updater-runtime"
    if runtimes.is_dir():
        try:
            if any(_predates(p, proc_start) for p in runtimes.iterdir()):
                evidence.append("updater_runtime_present")
        except OSError:
            pass

    # Config file itself: pre-existing means the profile ran before, even
    # if it never produced other artifacts.  Its CONTENT is checked
    # separately for non-default user values.
    config_path = root / "marwanaos.json"
    config_preexisting = _predates(config_path, proc_start)
    if config_preexisting:
        evidence.append("config_preexisting")
    evidence.extend(_config_has_user_values())
    return sorted(set(evidence))


def classify_profile(proc_start: float | None = None) -> tuple[str, list[str]]:
    """Classify the local profile: ``new`` | ``existing`` | ``unknown``.

    Strong usage evidence -> ``existing``.  A pre-existing but
    content-default config with no other traces -> ``unknown`` (treated
    as ``existing`` for automatic onboarding).  Nothing predating this
    session -> ``new``.  Default-deny: doubt never yields ``new``.
    """
    evidence = _collect_evidence(proc_start)
    strong = {
        "log_file_present", "user_data_present",
        "notification_history_present", "wallpaper_files_present",
        "update_backup_present", "prior_boot_marker",
        "recent_apps_present", "favorites_present",
        "custom_wallpaper_configured",
    }
    if any(item in strong for item in evidence):
        return PROFILE_EXISTING, evidence
    if "config_preexisting" in evidence:
        return PROFILE_UNKNOWN, evidence
    return PROFILE_NEW, evidence


# ---------------------------------------------------------------------------
# Backfill — demonstrable history only, never fabricated
# ---------------------------------------------------------------------------

def _earliest_evidence_timestamp(proc_start: float) -> float | None:
    """Oldest demonstrable usage timestamp (epoch) under APP_DATA_DIR.

    Considers log/data/notification/wallpaper/backup/marker file
    creation times and ``recent_apps_ts`` ISO values — everything
    strictly predating this process.  Returns None when nothing is
    demonstrable; callers must then keep ``first_seen_at`` null.
    """
    candidates: list[float] = []
    root = data_root()
    dirs_files = [
        root / "logs",
        root / "data",
        root / "wallpapers",
        root / "update-backups",
        root / "boot-markers",
    ]
    names = {HISTORY_NAME, "tutorial_progress.json"}
    for folder in dirs_files:
        if not folder.is_dir():
            continue
        try:
            for path in folder.rglob("*"):
                if not path.is_file() or path.name in names:
                    continue
                if path.suffix == ".json" and ".corrupt-" in path.name:
                    continue
                try:
                    ctime = path.stat().st_ctime
                except OSError:
                    continue
                if ctime < proc_start - _SESSION_EPSILON_SECONDS:
                    candidates.append(ctime)
        except OSError:
            continue
    for single in (root / "notifications.json", root / "marwanaos.json"):
        try:
            ctime = single.stat().st_ctime
            if ctime < proc_start - _SESSION_EPSILON_SECONDS:
                candidates.append(ctime)
        except OSError:
            continue
    # recent_apps_ts holds real ISO usage timestamps — the strongest
    # "actually used" signal for app launches.
    try:
        from core.config import load_config
        ts_map = load_config().get("recent_apps_ts", {}) or {}
        for value in ts_map.values():
            try:
                candidates.append(datetime.fromisoformat(str(value)).timestamp())
            except (ValueError, TypeError):
                continue
    except Exception:
        pass
    return min(candidates) if candidates else None


# ---------------------------------------------------------------------------
# Load / save / migration
# ---------------------------------------------------------------------------

def _merge_install(raw: Any) -> dict[str, Any]:
    """Merge stored install fields over defaults without losing unknown
    keys and without overwriting present write-once values."""
    install = _empty_install()
    if isinstance(raw, dict):
        for key, value in raw.items():
            install[key] = value
    return install


def _quarantine(path: Path) -> None:
    try:
        target = path.with_name(
            f"{_QUARANTINE_PREFIX}{time.time_ns()}.json")
        path.replace(target)
        logger.warning("Corrupt install history quarantined to %s",
                       target.name)
    except OSError as err:
        logger.error("Install history quarantine failed: %s", err)


def load_history() -> dict[str, Any]:
    """Load install history, tolerating missing/corrupt/partial data.

    * missing file      -> fresh default state (classification deferred
                           to first record_boot)
    * corrupt JSON      -> quarantine once, return fresh defaults
    * partial fields    -> merged over defaults; write-once values that
                           exist are preserved verbatim
    * future schema     -> defaults merged, ``schema_version`` keeps the
                           stored (higher) value so record_boot refuses
                           to write and cannot destroy unknown data
    """
    path = _history_path()
    if not path.is_file():
        return _default_state()

    stored = _read_json_file(path, default=None)
    if stored is None:
        _quarantine(path)
        return _default_state()
    if not isinstance(stored, dict):
        _quarantine(path)
        return _default_state()

    state = _default_state()
    try:
        version = int(stored.get("schema_version", 0) or 0)
    except (TypeError, ValueError):
        version = 0
    state["schema_version"] = version if version > 0 else SCHEMA_VERSION
    state["install"] = _merge_install(stored.get("install"))
    # Preserve unknown top-level keys verbatim (forward compatibility).
    for key, value in stored.items():
        if key not in state:
            state[key] = value
    return state


def _save_history(state: dict[str, Any]) -> bool:
    state["schema_version"] = SCHEMA_VERSION
    return _write_json_file(_history_path(), state, indent=2)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_history() -> dict[str, Any]:
    """Read-only snapshot of install history (fresh dict each call)."""
    return load_history()


def profile_class() -> str:
    """Current profile classification, or ``unknown`` when unrecorded.

    Callers (onboarding gating) must treat ``unknown`` exactly like
    ``existing`` — automatic first-use onboarding is never shown.
    """
    install = load_history().get("install", {})
    value = install.get("profile_class")
    return value if value in (PROFILE_NEW, PROFILE_EXISTING,
                              PROFILE_UNKNOWN) else PROFILE_UNKNOWN


def is_new_profile() -> bool:
    """True ONLY for a confidently new profile.  ``unknown`` -> False."""
    return profile_class() == PROFILE_NEW


def get_pending_release_range() -> dict[str, Any] | None:
    """Pending update range awaiting release-intro decisions, or None."""
    value = load_history().get("install", {}).get("pending_release_range")
    return value if isinstance(value, dict) else None


def clear_pending_release_range() -> bool:
    """Acknowledge that all releases inside the pending range have been
    durably decided in tutorial progress.  Safe to call when no range is
    pending (no-op write avoided)."""
    from core.data_lock import data_lock
    with data_lock():
        state = load_history()
        install = state.get("install", {})
        if not install.get("pending_release_range"):
            return True
        install["pending_release_range"] = None
        return _save_history(state)


def compare_versions(a: str | None, b: str | None) -> int | None:
    """SemVer comparison: -1/0/1, or None when either side is unparseable.

    Uses ``core.version.parse_semver`` — prerelease-aware, never a plain
    string comparison.  ``None`` means 'incomparable', not 'equal'.
    """
    if not a or not b:
        return None
    # Strict SemVer only: parse_semver's lenient fallback maps garbage
    # like "bogus" to 0.0.0, which would silently look like a downgrade.
    if not (is_strict_semver(str(a)) and is_strict_semver(str(b))):
        return None
    try:
        va, vb = parse_semver(str(a)), parse_semver(str(b))
    except Exception:
        return None
    if va == vb:
        return 0
    return -1 if va < vb else 1


def _boot_id(proc_start: float) -> str:
    """Unique-per-process boot identity: pid + process creation time.

    ``proc_start`` is already the psutil ``create_time()`` (or the
    documented fallback) resolved by the caller — pid reuse across
    reboots cannot collide because create_time differs.
    """
    return f"{os.getpid()}:{int(proc_start)}"


def record_boot(version: str | None = None,
                now: datetime | None = None,
                proc_start: float | None = None) -> dict[str, Any]:
    """Record one successful desktop-ready boot.  Idempotent per process.

    Must only be called from the desktop-ready moment (same contract as
    ``core.boot_marker.write_boot_marker``).  Never raises; returns a
    summary dict describing what happened.
    """
    result = {"recorded": False, "reason": None}
    try:
        if proc_start is None:
            proc_start = _process_start_time()
        from core.data_lock import data_lock
        with data_lock():
            return _record_boot_locked(version, now, proc_start, result)
    except Exception as err:  # history must never break startup
        logger.error("record_boot failed: %s", err, exc_info=True)
        result["reason"] = "exception"
        return result


def _record_boot_locked(version: str | None, now, proc_start: float,
                        result: dict[str, Any]) -> dict[str, Any]:
    """record_boot transaction body — caller MUST hold ``data_lock()``."""
    state = load_history()
    install = state["install"]

    # Never overwrite a newer schema — unknown future data wins.
    if int(state.get("schema_version") or 0) > SCHEMA_VERSION:
        logger.warning(
            "Install history schema v%s is newer than supported v%s; "
            "skipping record_boot to avoid data loss.",
            state.get("schema_version"), SCHEMA_VERSION)
        result["reason"] = "future_schema"
        return result

    current_version = version or get_version()
    boot_id = _boot_id(proc_start)
    if install.get("last_counted_boot_id") == boot_id:
        result["reason"] = "duplicate_boot_id"
        return result

    timestamp = (now or datetime.now()).isoformat(timespec="seconds")

    # --- one-time classification -------------------------------------
    if not install.get("profile_class"):
        profile, evidence = classify_profile(proc_start)
        install["profile_class"] = profile
        install["classified_at"] = timestamp
        install["classification_evidence"] = evidence

    # --- write-once first-seen fields --------------------------------
    if install.get("first_seen_at") is None:
        if install["profile_class"] == PROFILE_NEW:
            install["first_seen_at"] = timestamp
            install["first_seen_version"] = current_version
            install["first_seen_source"] = FIRST_SEEN_OBSERVED
        else:
            earliest = _earliest_evidence_timestamp(proc_start)
            if earliest is not None:
                install["first_seen_at"] = datetime.fromtimestamp(
                    earliest).isoformat(timespec="seconds")
                install["first_seen_source"] = FIRST_SEEN_BACKFILLED
            else:
                install["first_seen_source"] = FIRST_SEEN_UNKNOWN
            # first_seen_version stays None — unknowable for installs
            # that predate instrumentation.  Never guessed.
    if install.get("first_successful_boot_at") is None:
        install["first_successful_boot_at"] = timestamp

    # --- mutable counters ---------------------------------------------
    install["last_successful_boot_at"] = timestamp
    try:
        install["successful_boot_count"] = (
            int(install.get("successful_boot_count") or 0) + 1)
    except (TypeError, ValueError):
        install["successful_boot_count"] = 1
    previous_version = install.get("current_version")
    install["previous_boot_version"] = previous_version
    install["current_version"] = current_version
    install["last_counted_boot_id"] = boot_id

    # Update detection watermark (Phase 5): a strictly newer boot
    # version opens a pending release range for release-learning.
    # Debut (no previous version), same-version and downgrades never
    # create a range.  Cleared only by clear_pending_release_range()
    # after user decisions are durably stored in tutorial progress.
    if previous_version:
        ordering = compare_versions(current_version, previous_version)
        if ordering is not None and ordering > 0:
            install["pending_release_range"] = {
                "from": previous_version, "to": current_version,
                "detected_at": timestamp,
            }
        elif ordering is not None and ordering < 0:
            # Downgrade/rollback: close any stale pending range — the
            # rolled-back version must not inherit an intro debt.
            install["pending_release_range"] = None

    if _save_history(state):
        result["recorded"] = True
        result["boot_id"] = boot_id
        result["profile_class"] = install["profile_class"]
        result["boot_count"] = install["successful_boot_count"]
    else:
        result["reason"] = "write_failed"
        logger.error("install_history write failed; boot not recorded.")
    return result
