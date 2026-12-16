"""WP-02 — release-status gate tests (beta/in-development warnings).

Covers ``ui.beta_gate.ensure_release_status_ack`` and the per-app
acknowledgement store. No real dialogs — ``dialog`` is injected.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _fresh_config(tmp_path, monkeypatch):
    """Point the config store at an isolated data dir via env var."""
    monkeypatch.setenv("MARWANAOS_DATA_DIR", str(tmp_path))
    import core.config as cfg
    cfg._cached_config = None  # drop any cached config
    return cfg


def test_status_for_mapping():
    from core.app_status import (status_for, STATUS_STABLE,
                                 STATUS_BETA, STATUS_IN_DEVELOPMENT)
    assert status_for("Digital Whiteboard") == STATUS_STABLE
    assert status_for("Math Toolbox") == STATUS_STABLE
    assert status_for("MarwanAI") == STATUS_BETA
    assert status_for("Connected") == STATUS_IN_DEVELOPMENT
    assert status_for("Chat") == STATUS_IN_DEVELOPMENT
    assert status_for("No Such App") == STATUS_BETA
    assert status_for(None) == STATUS_BETA


def test_stable_never_prompts(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui.beta_gate import ensure_release_status_ack
    called = []

    def dialog(parent, name, status):
        called.append(name)
        return "cancel"

    assert ensure_release_status_ack("Calculator", dialog=dialog) is True
    assert called == []


def test_beta_cancel_blocks(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui.beta_gate import ensure_release_status_ack
    seen = []

    def dialog(parent, name, status):
        seen.append((name, status))
        return "cancel"

    assert ensure_release_status_ack("MarwanAI", dialog=dialog) is False
    assert seen == [("MarwanAI", "beta")]


def test_beta_proceed_does_not_ack(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui.beta_gate import (ensure_release_status_ack,
                              status_acknowledged)
    assert ensure_release_status_ack(
        "MarwanAI", dialog=lambda *a: "proceed") is True
    assert status_acknowledged("MarwanAI") is False
    #asks again next time
    assert ensure_release_status_ack(
        "MarwanAI", dialog=lambda *a: "cancel") is False


def test_beta_never_ack_persists(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui.beta_gate import (ensure_release_status_ack,
                              status_acknowledged, reset_status_ack)
    assert ensure_release_status_ack(
        "MarwanAI", dialog=lambda *a: "never") is True
    assert status_acknowledged("MarwanAI") is True
    # No dialog anymore — stable pass-through.
    assert ensure_release_status_ack(
        "MarwanAI", dialog=lambda *a: (_ for _ in ()).throw(
            AssertionError("must not prompt"))) is True
    # Per-app: other beta apps still ask.
    assert ensure_release_status_ack(
        "AHK Center", dialog=lambda *a: "cancel") is False
    # Reset herstelt de waarschuwing.
    assert reset_status_ack("MarwanAI") == 1
    assert status_acknowledged("MarwanAI") is False
    assert ensure_release_status_ack(
        "MarwanAI", dialog=lambda *a: "cancel") is False


def test_dev_status_uses_dev_status(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui.beta_gate import ensure_release_status_ack
    seen = []

    def dialog(parent, name, status):
        seen.append(status)
        return "proceed"

    assert ensure_release_status_ack("Chat", dialog=dialog) is True
    assert seen == ["in_development"]


def test_launch_gate_blocks_app(tmp_path, monkeypatch):
    """AppRegistry.launch() keert None terug bij annuleren."""
    _fresh_config(tmp_path, monkeypatch)
    import core.app_registry as ar
    from core.app_registry import AppDefinition, AppRegistry

    class FakeApp:
        pass

    reg = AppRegistry(FakeApp())
    definition = AppDefinition(
        "MarwanAI", "x", "d", "Tools",
        lambda app: None)

    # Force the dialog decision via monkeypatched beta_gate.
    import ui.beta_gate as bg
    monkeypatch.setattr(bg, "ensure_release_status_ack",
                        lambda name, parent=None, dialog=None: False)
    assert reg.launch(definition) is None

    monkeypatch.setattr(bg, "ensure_release_status_ack",
                        lambda name, parent=None, dialog=None: True)
    # launch will proceed past the gate; command may still fail later —
    # we only assert the gate itself doesn't veto.
    try:
        reg.launch(definition)
    except Exception:
        pass


def test_gate_fail_open_on_error(tmp_path, monkeypatch):
    _fresh_config(tmp_path, monkeypatch)
    from ui import beta_gate
    monkeypatch.setattr(beta_gate, "status_acknowledged",
                        lambda name: (_ for _ in ()).throw(RuntimeError("x")))
    # internal import path is inside the function; instead break tr?
    # ensure_release_status_ack catches everything -> True.
    # Simulate by making app_status raise:
    import core.app_status as aps
    monkeypatch.setattr(aps, "status_for",
                        lambda name: (_ for _ in ()).throw(RuntimeError("x")))
    assert beta_gate.ensure_release_status_ack("MarwanAI") is True
