"""Release-learning logic (Tk-free, Phase 2).

Reads bundled release metadata (tutorials/releases/index.json +
<version>.json via resource_path), validates SemVer, resolves which
releases are relevant and records user choices through progress.py.

``pending_release_range`` detection is deliberately NOT implemented —
that lands with the install_history/boot integration in a later phase.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.config import resource_path
from core.logger import get_logger
from core.tutorials import models, progress
from core.version import is_strict_semver, parse_semver

logger = get_logger("ReleaseLearning")

RELEASES_DIR = "tutorials/releases"


def _releases_root() -> Path:
    return Path(resource_path(RELEASES_DIR))


def load_release_index() -> list[str]:
    """Versions listed in index.json (validated, sorted ascending)."""
    index = _releases_root() / "index.json"
    if not index.is_file():
        return []
    try:
        data = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        logger.warning("release index unreadable: %s", err)
        return []
    versions = data.get("versions", data if isinstance(data, list) else [])
    out = []
    for v in versions or []:
        v = str(v)
        if is_strict_semver(v):
            out.append(v)
        else:
            logger.warning("release index: skipping invalid version %r", v)
    return sorted(set(out), key=lambda v: parse_semver(v))


def load_release_definition(version: str
                            ) -> models.ReleaseLearningDefinition | None:
    """Load + validate one bundled release file; None when absent/invalid."""
    if not is_strict_semver(version):
        return None
    path = _releases_root() / f"{version}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        logger.warning("release %s metadata unreadable: %s", version, err)
        return None
    try:
        definition = models.ReleaseLearningDefinition(
            version=str(data.get("version", version)),
            title_key=str(data.get("title_key", "")),
            intro_key=str(data.get("intro_key", "")),
            kind=str(data.get("kind", "update")),
            tutorial_ids=tuple(data.get("tutorial_ids", ()) or ()),
            highlights=tuple(data.get("highlights", ()) or ()),
            min_version=data.get("min_version"),
        )
        definition.validate()
        if definition.version != version:
            logger.warning("release %s file declares version %s — mismatch",
                           version, definition.version)
            return None
        return definition
    except (models.ModelError, TypeError) as err:
        logger.warning("release %s metadata invalid: %s", version, err)
        return None


def relevant_releases(current_version: str,
                      previous_version: str | None = None
                      ) -> list[models.ReleaseLearningDefinition]:
    """Bundled releases strictly newer than previous_version and not
    newer than current_version.  SemVer ordering — never lexicographic."""
    try:
        cur = parse_semver(current_version)
    except Exception:
        return []
    prev = None
    if previous_version:
        try:
            prev = parse_semver(previous_version)
        except Exception:
            prev = None
    out = []
    for version in load_release_index():
        try:
            v = parse_semver(version)
        except Exception:
            continue
        if v > cur:
            continue
        if prev is not None and v <= prev:
            continue
        definition = load_release_definition(version)
        if definition is not None:
            out.append(definition)
    return out


def pending_releases(current_version: str,
                     previous_version: str | None = None
                     ) -> list[models.ReleaseLearningDefinition]:
    """Relevant releases that still need a user decision (no recorded
    choice yet).  Skipped/completed releases are never re-offered."""
    out = []
    for definition in relevant_releases(current_version, previous_version):
        status = progress.get_release_status(definition.version)
        if status.get("choice") is None and status.get("status") in (
                progress.REL_ELIGIBLE, progress.REL_SHOWN):
            out.append(definition)
    return out


def choose_intro(version: str, choice: str) -> dict[str, Any]:
    """Record full/short/skip via the progress API.  The release counts
    as decided ONLY after this durable write."""
    if choice not in (progress.CHOICE_FULL, progress.CHOICE_SHORT,
                      progress.CHOICE_SKIP):
        raise ValueError(f"invalid intro choice '{choice}'")
    return progress.save_release_choice(version, choice)


def intro_content(version: str,
                  kind: str = "short") -> dict[str, Any] | None:
    """Return {'title_key','body_key','highlights','tutorial_ids','kind'}
    for the requested intro variant, or None when unavailable/undecided."""
    definition = load_release_definition(version)
    if definition is None:
        return None
    body_key = (definition.intro_key if kind == "short"
                else definition.title_key)
    return {
        "version": definition.version,
        "release_kind": definition.kind,   # 'update' | 'debut'
        "title_key": definition.title_key,
        "body_key": body_key,
        "highlights": list(definition.highlights),
        "tutorial_ids": list(definition.tutorial_ids),
        "min_version": definition.min_version,
    }
