"""Declarative tutorial catalog (Tk-free).

Registries for TutorialDefinition / TourDefinition /
ReleaseLearningDefinition with strict validation.  Lazy: nothing is
imported or registered until ``get_catalog()``/``load_builtin()`` is
called, so importing the tutorial core never initializes apps.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

from core.logger import get_logger
from core.tutorials import models

logger = get_logger("TutorialCatalog")


class CatalogError(ValueError):
    pass


class TutorialCatalog:
    def __init__(self) -> None:
        self._tutorials: dict[str, models.TutorialDefinition] = {}
        self._tours: dict[str, models.TourDefinition] = {}
        self._releases: dict[str, models.ReleaseLearningDefinition] = {}
        self._builtin_loaded = False

    # -- registration -----------------------------------------------------
    def register_tutorial(self, definition: models.TutorialDefinition
                          ) -> models.TutorialDefinition:
        definition.validate()
        tid = definition.tutorial_id
        if tid in self._tutorials:
            raise CatalogError(f"duplicate tutorial id '{tid}'")
        self._tutorials[tid] = definition
        return definition

    def register_tour(self, definition: models.TourDefinition
                      ) -> models.TourDefinition:
        definition.validate()
        tid = definition.tour_id
        if tid in self._tours:
            raise CatalogError(f"duplicate tour id '{tid}'")
        self._tours[tid] = definition
        return definition

    def register_release(self,
                         definition: models.ReleaseLearningDefinition
                         ) -> models.ReleaseLearningDefinition:
        definition.validate()
        ver = definition.version
        if ver in self._releases:
            raise CatalogError(f"duplicate release version '{ver}'")
        self._releases[ver] = definition
        return definition

    # -- validation of cross references ------------------------------------
    def validate(self, current_version: str | None = None) -> list[str]:
        """Return a list of problems (empty = healthy)."""
        problems: list[str] = []
        for tour in self._tours.values():
            for tid in tour.tutorial_ids:
                if tid not in self._tutorials:
                    problems.append(
                        f"tour '{tour.tour_id}' references unknown "
                        f"tutorial '{tid}'")
        for rel in self._releases.values():
            for tid in rel.tutorial_ids:
                if tid not in self._tutorials:
                    problems.append(
                        f"release '{rel.version}' references unknown "
                        f"tutorial '{tid}'")
        if current_version:
            for t in self._tutorials.values():
                if not t.is_compatible(current_version):
                    problems.append(
                        f"tutorial '{t.tutorial_id}' min_version "
                        f"{t.min_version} > current {current_version}")
        return problems

    # -- queries ------------------------------------------------------------
    def tutorial(self, tutorial_id: str
                 ) -> models.TutorialDefinition | None:
        return self._tutorials.get(tutorial_id)

    def tour(self, tour_id: str) -> models.TourDefinition | None:
        return self._tours.get(tour_id)

    def release(self, version: str
                ) -> models.ReleaseLearningDefinition | None:
        return self._releases.get(version)

    def all_tutorials(self) -> list[models.TutorialDefinition]:
        return list(self._tutorials.values())

    def all_tours(self) -> list[models.TourDefinition]:
        return list(self._tours.values())

    def all_releases(self) -> list[models.ReleaseLearningDefinition]:
        return sorted(self._releases.values(),
                      key=lambda r: _semver_key(r.version))

    def tutorials_for_app(self, app_id: str
                          ) -> list[models.TutorialDefinition]:
        return [t for t in self._tutorials.values() if t.app_id == app_id]

    def tutorials_for_category(self, category: str
                               ) -> list[models.TutorialDefinition]:
        return [t for t in self._tutorials.values()
                if t.category == category]

    def available_tutorials(
            self,
            is_available: Callable[[models.TutorialDefinition], bool]
            | None = None,
            current_version: str | None = None,
            ) -> list[models.TutorialDefinition]:
        """Tutorials passing version-compat + optional availability probe.

        ``is_available`` is injected (capabilities.py) so the catalog
        stays free of app/auth dependencies.
        """
        out = []
        for t in self._tutorials.values():
            if not t.is_compatible(current_version):
                continue
            if is_available is not None and not is_available(t):
                continue
            out.append(t)
        return out

    # -- builtin lazy loading ----------------------------------------------
    def load_builtin(self) -> None:
        """Discover bundled tutorial packages.  Currently a no-op stub:
        Phase 8 authors the real catalog; the hook exists so the engine
        never needs restructuring when content lands."""
        if self._builtin_loaded:
            return
        self._builtin_loaded = True
        try:
            from core.tutorials import builtin
            builtin.register_builtin()
        except Exception as exc:  # never let catalog content break boot
            logger.warning("builtin tutorial registration failed: %s", exc)


_CATALOG: TutorialCatalog | None = None


def get_catalog() -> TutorialCatalog:
    """Process-wide catalog singleton (lazy)."""
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = TutorialCatalog()
        _CATALOG.load_builtin()
    return _CATALOG


def reset_catalog_for_tests() -> None:
    """Test hook: drop the singleton so suites can build isolated catalogs."""
    global _CATALOG
    _CATALOG = None


def _semver_key(version: str):
    from core.version import parse_semver
    try:
        return parse_semver(version)
    except Exception:
        return parse_semver("0.0.0")
