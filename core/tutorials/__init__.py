"""Tutorial Core — Tk-free foundation (Phase 2).

Public surface: models, progress, catalog, capabilities, onboarding,
release_learning.  Importing this package must never initialize apps,
GUI or services — every heavy dependency is lazy.
"""
from core.tutorials import capabilities, catalog, models, onboarding  # noqa: F401
from core.tutorials import progress, release_learning  # noqa: F401
