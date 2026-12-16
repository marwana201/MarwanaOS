"""Tutorial Core — declarative data models (Tk-free).

Immutable dataclasses describing tutorials, tours and release-learning
content.  ``validate()`` raises ``ValueError`` on malformed definitions;
the catalog calls it at registration time so bad data fails fast.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.version import is_strict_semver, parse_semver


class ModelError(ValueError):
    """Raised when a tutorial model fails validation."""


def _require(value: Any, name: str, owner: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ModelError(f"{owner}: '{name}' must be a non-empty string")


@dataclass(frozen=True)
class TutorialStep:
    """One guided step inside a tutorial.

    ``action`` describes the interaction the *user* performs — the engine
    never performs actions itself:
      "navigate" | "click" | "read" | "input" | "wait"
    """
    step_id: str
    title_key: str
    body_key: str
    target_id: str | None = None
    action: str = "read"
    detail: str = ""           # extra i18n key for longer help text
    requires: tuple[str, ...] = ()   # capability/feature flags
    optional: bool = False
    wait_event: str | None = None    # event-bus topic to await (Phase 4+)

    VALID_ACTIONS = frozenset(
        {"navigate", "click", "read", "input", "wait"})

    def validate(self, owner: str) -> None:
        _require(self.step_id, "step_id", owner)
        _require(self.title_key, "title_key", owner)
        _require(self.body_key, "body_key", owner)
        if self.action not in self.VALID_ACTIONS:
            raise ModelError(
                f"{owner}: step '{self.step_id}' has invalid action "
                f"'{self.action}'")
        if self.action in ("click", "navigate") and not self.target_id:
            raise ModelError(
                f"{owner}: step '{self.step_id}' action '{self.action}' "
                "requires a target_id")


@dataclass(frozen=True)
class TutorialDefinition:
    """A single interactive tutorial bound to an app or system surface."""
    tutorial_id: str
    app_id: str                    # registry app id, "desktop", "settings"...
    category: str                  # e.g. "basics", "productivity"
    title_key: str
    body_key: str
    steps: tuple[TutorialStep, ...]
    min_version: str | None = None        # SemVer; tutorial hidden below it
    requires_auth: bool = False           # needs signed-in Connected account
    availability: tuple[str, ...] = ()    # capability probe names (capabilities.py)
    release: str | None = None            # release version that introduced it
    tour_eligible: bool = True            # may appear inside tours
    estimated_minutes: int = 3

    def validate(self) -> None:
        _require(self.tutorial_id, "tutorial_id", "TutorialDefinition")
        _require(self.app_id, "app_id", self.tutorial_id)
        _require(self.category, "category", self.tutorial_id)
        _require(self.title_key, "title_key", self.tutorial_id)
        _require(self.body_key, "body_key", self.tutorial_id)
        if not self.steps:
            raise ModelError(
                f"{self.tutorial_id}: at least one step is required")
        seen: set[str] = set()
        for step in self.steps:
            step.validate(self.tutorial_id)
            if step.step_id in seen:
                raise ModelError(
                    f"{self.tutorial_id}: duplicate step_id "
                    f"'{step.step_id}'")
            seen.add(step.step_id)
        if self.min_version is not None and not is_strict_semver(
                self.min_version):
            raise ModelError(
                f"{self.tutorial_id}: min_version '{self.min_version}' "
                "is not strict SemVer")

    def is_compatible(self, version: str | None) -> bool:
        """True when ``version`` satisfies ``min_version`` (inclusive)."""
        if not self.min_version:
            return True
        if not version:
            return False
        try:
            return parse_semver(version) >= parse_semver(self.min_version)
        except Exception:
            return False


@dataclass(frozen=True)
class TourDefinition:
    """An ordered sequence of tutorials presented as one journey."""
    tour_id: str                    # "full" | "short" | custom
    kind: str                       # "full" | "short"
    title_key: str
    description_key: str
    tutorial_ids: tuple[str, ...]
    min_version: str | None = None

    VALID_KINDS = frozenset({"full", "short"})

    def validate(self) -> None:
        _require(self.tour_id, "tour_id", "TourDefinition")
        _require(self.title_key, "title_key", self.tour_id)
        _require(self.description_key, "description_key", self.tour_id)
        if self.kind not in self.VALID_KINDS:
            raise ModelError(
                f"{self.tour_id}: invalid kind '{self.kind}'")
        if not self.tutorial_ids:
            raise ModelError(f"{self.tour_id}: tutorial_ids is empty")
        if len(set(self.tutorial_ids)) != len(self.tutorial_ids):
            raise ModelError(f"{self.tour_id}: duplicate tutorial ids")
        if self.min_version is not None and not is_strict_semver(
                self.min_version):
            raise ModelError(
                f"{self.tour_id}: min_version '{self.min_version}' "
                "is not strict SemVer")


@dataclass(frozen=True)
class ReleaseLearningDefinition:
    """Bundled per-release intro metadata (tutorials/releases/*.json)."""
    version: str                    # strict SemVer of the release
    title_key: str
    intro_key: str                  # short intro body
    kind: str = "update"            # "update" | "debut"
    tutorial_ids: tuple[str, ...] = ()
    highlights: tuple[str, ...] = ()    # i18n keys, bullet list
    min_version: str | None = None

    VALID_KINDS = frozenset({"update", "debut"})

    def validate(self) -> None:
        _require(self.version, "version", "ReleaseLearningDefinition")
        if not is_strict_semver(self.version):
            raise ModelError(
                f"ReleaseLearningDefinition: version '{self.version}' "
                "is not strict SemVer")
        _require(self.title_key, "title_key", self.version)
        _require(self.intro_key, "intro_key", self.version)
        if self.kind not in self.VALID_KINDS:
            raise ModelError(
                f"{self.version}: invalid kind '{self.kind}'")
        if self.min_version is not None and not is_strict_semver(
                self.min_version):
            raise ModelError(
                f"{self.version}: min_version '{self.min_version}' "
                "is not strict SemVer")
