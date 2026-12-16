"""WP-DESKTOP-I18N-05 regression: structured quality-cancel detection.

Cancellation must be detected via the persisted ``cancelled`` flag,
never via display text. The string-sniffing fallback only covers
reports persisted before the flag existed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.teacher_intel import QualityReport, run_quality_pipeline  # noqa: E402
import threading  # noqa: E402


def _cancelled_report() -> QualityReport:
    ev = threading.Event()
    ev.set()
    # educational path needs a suitable model; simplest deterministic
    # cancel point is inside run_quality_pipeline — pass empty model so
    # the AI layers are skipped and the cancel check still fires.
    return run_quality_pipeline("", "q", "a", cancel_event=ev)


def test_cancel_flag_persisted():
    rep = _cancelled_report()
    d = rep.to_dict()
    assert d.get("cancelled") is True, "cancelled flag must serialize"
    # round-trip via the real deserializer
    restored = QualityReport.from_dict(d)
    assert restored.cancelled is True, "cancelled flag must round-trip"


def test_cancel_is_language_independent():
    # The flag exists regardless of error-text language.
    rep = QualityReport(error="some english error")
    assert rep.cancelled is False
    rep.cancelled = True
    assert rep.to_dict()["cancelled"] is True


def test_genuine_error_not_cancelled():
    rep = QualityReport(error="Kwaliteitscontrole mislukt: boom")
    assert rep.cancelled is False


def test_default_not_cancelled():
    rep = QualityReport()
    assert rep.cancelled is False
    assert rep.to_dict()["cancelled"] is False
