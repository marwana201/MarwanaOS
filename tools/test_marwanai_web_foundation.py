"""R4a tests — Bridge Contract v1 skeleton + design-token parity.

Covers: envelope validation, request ids, typed errors, unknown ops,
OP_NOT_AVAILABLE gating, read-only ops, cancellation, version checks,
config allowlist (security boundary), token presence in both themes.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from apps.marwanai_web.bridge import (  # noqa: E402
    BRIDGE_VERSION, Bridge, BridgeError,
    E_BAD_ENVELOPE, E_CANCELLED, E_INTERNAL, E_OP_NOT_AVAILABLE,
    E_UNKNOWN_OP, E_VALIDATION, E_VERSION_UNSUPPORTED)

STATIC = REPO / "apps" / "marwanai_web" / "static"


def env(op, payload=None, rid="r1", session=None, v=BRIDGE_VERSION):
    return {"v": v, "id": rid, "op": op, "session": session,
            "payload": payload or {}}


@pytest.fixture
def bridge():
    events = []
    b = Bridge(event_sink=events.append)
    b._test_events = events
    return b


# ---------- envelope validation --------------------------------------

def test_ping_ok(bridge):
    r = bridge.dispatch(env("lifecycle.ping"))
    assert r["ok"] is True and r["v"] == BRIDGE_VERSION
    assert r["data"]["pong"] is True
    assert r["id"] == "r1"


def test_bad_envelope_not_dict(bridge):
    r = bridge.dispatch(["nope"])
    assert r["ok"] is False
    assert r["error"]["code"] == E_BAD_ENVELOPE


def test_missing_id(bridge):
    r = bridge.dispatch({"v": 1, "op": "lifecycle.ping", "payload": {}})
    assert r["error"]["code"] == E_BAD_ENVELOPE


def test_missing_op(bridge):
    r = bridge.dispatch({"v": 1, "id": "x", "payload": {}})
    assert r["error"]["code"] == E_BAD_ENVELOPE


def test_payload_must_be_dict(bridge):
    r = bridge.dispatch(env("lifecycle.ping", payload=[1, 2]))
    assert r["error"]["code"] == E_BAD_ENVELOPE


def test_version_rejected(bridge):
    r = bridge.dispatch(env("lifecycle.ping", v=99))
    assert r["error"]["code"] == E_VERSION_UNSUPPORTED


def test_version_missing(bridge):
    r = bridge.dispatch({"id": "x", "op": "lifecycle.ping"})
    assert r["error"]["code"] == E_VERSION_UNSUPPORTED


def test_oversized_op_rejected(bridge):
    r = bridge.dispatch(env("x" * 100))
    assert r["error"]["code"] in (E_BAD_ENVELOPE, E_UNKNOWN_OP)


# ---------- op routing ------------------------------------------------

def test_unknown_op(bridge):
    r = bridge.dispatch(env("bogus.op"))
    assert r["ok"] is False
    assert r["error"]["code"] == E_UNKNOWN_OP


def test_contract_op_not_available(bridge):
    # R4c went live: chat.send, session.*, consent.respond and
    # tool.confirm.respond are real ops now. R4d went live:
    # chat.regenerate, chat.variant, session.export, attachments.*,
    # provider.set_mode/set_model/discover_models and lab.* — only the
    # not-yet-built contract surface stays gated.
    for op in ("lesson.propose", "worksheet.confirm",
               "session.import", "i18n.set", "config.set",
               "quality.report", "memory.list", "math.validate"):
        r = bridge.dispatch(env(op, {"x": 1}))
        assert r["ok"] is False, op
        assert r["error"]["code"] == E_OP_NOT_AVAILABLE, op
        assert "v1" in r["error"]["message"]


def test_session_list_shape(bridge):
    r = bridge.dispatch(env("session.list", {"query": ""}))
    assert r["ok"] is True
    sessions = r["data"]["sessions"]
    assert isinstance(sessions, list)
    for s in sessions[:5]:
        assert set(s) <= {"id", "title", "pinned", "favorite",
                          "archived", "updated_at", "message_count"}
        assert "messages" not in s  # bodies never cross the bridge


def test_i18n_get_en(bridge):
    r = bridge.dispatch(env("i18n.get", {"lang": "en"}))
    assert r["ok"] is True
    assert r["data"]["language"] == "en"
    assert "translations" in r["data"]


def test_i18n_get_invalid_prefixes(bridge):
    r = bridge.dispatch(env("i18n.get",
                            {"lang": "nl", "prefixes": "notalist"}))
    assert r["ok"] is False
    assert r["error"]["code"] == E_VALIDATION


def test_provider_state_readonly(bridge):
    r = bridge.dispatch(env("provider.state"))
    assert r["ok"] is True
    d = r["data"]
    assert d["provider_mode"] in (
        "local_only", "hybrid_auto", "cloud_only")
    assert "consent" in d


def test_config_get_allowlisted(bridge):
    r = bridge.dispatch(env("config.get",
                            {"key": "ai.chat_font_size"}))
    assert r["ok"] is True
    assert "value" in r["data"]


def test_config_get_secret_blocked(bridge):
    """Security boundary: non-allowlisted keys must never read."""
    for key in ("ai.cloud_api_key", "ai.ollama_path",
                "secrets.token", "ai", "nonexistent.deep.key"):
        r = bridge.dispatch(env("config.get", {"key": key}))
        assert r["ok"] is False, key
        assert r["error"]["code"] in (E_VALIDATION,), key


def test_config_get_requires_key(bridge):
    r = bridge.dispatch(env("config.get", {}))
    assert r["ok"] is False
    assert r["error"]["code"] == E_VALIDATION


# ---------- cancellation ------------------------------------------------

def test_cancel_unknown_is_noop(bridge):
    r = bridge.dispatch(env("chat.cancel",
                            {"request_id": "does-not-exist"}))
    assert r["ok"] is True
    assert r["data"]["cancelled"] == "does-not-exist"


def test_cancel_requires_target(bridge):
    r = bridge.dispatch(env("chat.cancel", {}))
    assert r["ok"] is False
    assert r["error"]["code"] == E_VALIDATION


def test_cancel_sets_event(bridge):
    captured = {}

    def slow(ctx, payload):
        captured["ctx"] = ctx
        ctx.cancel_event.wait(0.2)
        ctx.check_cancelled()
        return {}

    bridge.register("test.slow", slow)
    import threading
    result = {}
    t = threading.Thread(
        target=lambda: result.setdefault(
            "r", bridge.dispatch(env("test.slow", rid="slow1"))))
    t.start()
    import time
    time.sleep(0.05)
    bridge.dispatch(env("chat.cancel", {"request_id": "slow1"}))
    t.join(2)
    assert result["r"]["ok"] is False
    assert result["r"]["error"]["code"] == E_CANCELLED


def test_cancel_all_lifecycle(bridge):
    bridge._requests["x"] = __import__(
        "apps.marwanai_web.bridge", fromlist=["RequestContext"]
    ).RequestContext("x", None)
    bridge.cancel_all()
    assert bridge._requests["x"].cancelled()


# ---------- events ------------------------------------------------------

def test_emit_event_envelope(bridge):
    env_out = bridge.emit("stream.chunk", {"text": "h"}, session="s1")
    assert env_out["v"] == BRIDGE_VERSION
    assert env_out["type"] == "stream.chunk"
    assert env_out["seq"] >= 1
    assert env_out["session"] == "s1"
    assert bridge._test_events and bridge._test_events[-1] is env_out


def test_event_seq_monotonic(bridge):
    a = bridge.emit("x.y")
    b = bridge.emit("x.y")
    assert b["seq"] == a["seq"] + 1


# ---------- internal error never leaks ---------------------------------

def test_internal_error_sanitized(bridge):
    def boom(ctx, payload):
        raise RuntimeError("secret internals xyz")
    bridge.register("test.boom", boom)
    r = bridge.dispatch(env("test.boom"))
    assert r["ok"] is False
    assert r["error"]["code"] == E_INTERNAL


# ---------- design tokens ------------------------------------------------

TOKENS_CSS = STATIC / "tokens.css"

# Theme-varying tokens must exist in BOTH dark and light blocks.
THEME_TOKENS = [
    "--bg", "--bg-subtle", "--surface", "--surface-raised",
    "--surface-hover", "--border", "--border-strong",
    "--text", "--text-secondary", "--text-muted",
    "--accent", "--accent-strong", "--accent-soft", "--accent-border",
    "--success", "--warning", "--danger", "--danger-soft", "--ai-tint",
    "--on-accent", "--overlay",
    "--shadow-popover", "--shadow-dialog", "--shadow-composer",
]
# Theme-invariant tokens (type/space/radius/motion) live once in :root.
SHARED_TOKENS = [
    "--font-ui", "--font-mono", "--font-math",
    "--fs-display", "--fs-title", "--fs-body", "--fs-small",
    "--fs-micro", "--fs-mono",
    "--s1", "--s2", "--s3", "--s4", "--s6", "--s8",
    "--r-sm", "--r-md", "--r-lg", "--r-pill",
    "--dur-fast", "--dur-base", "--dur-slow", "--ease",
]
REQUIRED_TOKENS = THEME_TOKENS + SHARED_TOKENS


def _theme_blocks():
    css = TOKENS_CSS.read_text(encoding="utf-8")
    dark = re.search(r':root,\s*\[data-theme="dark"\]\s*\{(.*?)\n\}',
                     css, re.S)
    light = re.search(r'\[data-theme="light"\]\s*\{(.*?)\n\}',
                      css, re.S)
    return dark.group(1), light.group(1)


def test_tokens_css_exists():
    assert TOKENS_CSS.is_file()


def test_all_required_tokens_dark():
    dark, _ = _theme_blocks()
    for tok in REQUIRED_TOKENS:
        assert re.search(rf"{re.escape(tok)}\s*:", dark), tok


def test_all_required_tokens_light():
    _, light = _theme_blocks()
    for tok in THEME_TOKENS:
        assert re.search(rf"{re.escape(tok)}\s*:", light), tok


def test_shared_tokens_in_root():
    dark, _ = _theme_blocks()
    for tok in SHARED_TOKENS:
        assert re.search(rf"{re.escape(tok)}\s*:", dark), tok


def test_dark_is_default():
    css = TOKENS_CSS.read_text(encoding="utf-8")
    assert ':root' in css  # un-themed = dark values
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'data-theme="dark"' in html


def test_no_raw_hex_in_components():
    """app.css must consume var(--…) — raw hex only inside tokens.css."""
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    # allow hex inside data-uri svg payloads only
    stripped = re.sub(r'url\("data:image/svg\+xml[^)]*"\)', '', css)
    hexes = re.findall(r'#[0-9a-fA-F]{3,8}\b', stripped)
    assert not hexes, f"raw colors in app.css: {hexes[:5]}"


def test_i18n_key_parity_locales():
    """Every marwanai_f.* key exists in both nl.json and en.json."""
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    keys = {k for k in re.findall(r"'(marwanai_f\.[^']+)'", js)
            if not k.endswith("_")}   # skip 'g_'/'gd_' concat prefixes
    assert len(keys) >= 30
    nl = json.loads((REPO / "locales" / "nl.json")
                    .read_text(encoding="utf-8"))
    en = json.loads((REPO / "locales" / "en.json")
                    .read_text(encoding="utf-8"))
    missing_nl = keys - set(nl)
    missing_en = keys - set(en)
    assert not missing_nl, f"missing nl: {sorted(missing_nl)[:5]}"
    assert not missing_en, f"missing en: {sorted(missing_en)[:5]}"


def test_feature_flag_hook():
    """open_marwana_chat must route through the launcher state machine;
    the marwanai_ui_engine preference lives in launcher.PREF_KEY."""
    src = (REPO / "apps" / "marwana_chat.py").read_text(encoding="utf-8")
    assert "start_web_workspace" in src
    assert "ui_engine_pref" in src
    assert "notify_fallback" in src
    lsrc = (REPO / "apps" / "marwanai_web" / "launcher.py") \
        .read_text(encoding="utf-8")
    assert "marwanai_ui_engine" in lsrc


def test_bridge_version_constant():
    assert BRIDGE_VERSION == 1


# ================= R4b — workspace ops & static assets =================

def test_session_get_requires_id(bridge):
    for payload in ({}, {"id": ""}, {"id": 42}, {"id": "x" * 100}):
        r = bridge.dispatch(env("session.get", payload))
        assert r["ok"] is False, payload
        assert r["error"]["code"] == E_VALIDATION


def test_session_get_unknown_id(bridge):
    r = bridge.dispatch(env("session.get", {"id": "no-such-session"}))
    assert r["ok"] is False
    assert r["error"]["code"] == E_VALIDATION


def test_session_get_readonly_shape(bridge, monkeypatch):
    """session.get returns sanitized messages; never mutates."""
    fake = {"id": "s1", "title": "T", "pinned": False, "favorite": False,
            "updated_at": "2024-01-01", "messages": [
                {"id": "m1", "role": "user", "content": "hallo",
                 "at": "2024-01-01T10:00:00"},
                {"id": "m2", "role": "assistant",
                 "content": "antwoord $\\frac{1}{2}$",
                 "at": "2024-01-01T10:01:00",
                 "quality": {"verified": True, "extra": "dropped?"}},
                {"role": "system", "content": "dropped"},
                "not-a-dict"]}
    import core.chat_sessions as cs
    monkeypatch.setattr(cs, "get_session", lambda _id: fake)
    r = bridge.dispatch(env("session.get", {"id": "s1"}))
    assert r["ok"] is True
    d = r["data"]
    assert d["id"] == "s1" and d["title"] == "T"
    msgs = d["messages"]
    assert len(msgs) == 2                      # invalid entries dropped
    assert msgs[0]["role"] == "user"
    assert msgs[1]["quality"] == {"verified": True}  # whitelisted fields
    assert "content" in msgs[1]


def test_session_get_never_exposes_bodies_in_list(bridge):
    """session.list stays metadata-only even though session.get exists."""
    r = bridge.dispatch(env("session.list", {}))
    assert r["ok"] is True
    for s in r["data"]["sessions"]:
        assert "messages" not in s


def test_lab_ops_readonly_available(bridge):
    cat = bridge.dispatch(env("lab.catalog"))
    assert cat["ok"] is True and isinstance(cat["data"]["candidates"], list)
    hp = bridge.dispatch(env("lab.host_profile"))
    assert hp["ok"] is True and "architecture" in hp["data"]
    oll = bridge.dispatch(env("lab.ollama_status"))
    assert oll["ok"] is True
    assert "available" in oll["data"] and "models" in oll["data"]


def test_lab_mutating_ops_still_gated(bridge):
    # R4d: lab.search/readme/releases/action are real ops now (they
    # validate payloads -> VALIDATION, and mutations round-trip through
    # lab.confirm.request). lab.approve/lab.stage never existed as ops.
    r = bridge.dispatch(env("lab.search", {}))
    assert r["ok"] is False
    assert r["error"]["code"] == E_VALIDATION
    for op in ("lab.approve", "lab.stage", "bogus.lab"):
        r = bridge.dispatch(env(op, {}))
        assert r["ok"] is False, op
        assert r["error"]["code"] in (E_OP_NOT_AVAILABLE, E_UNKNOWN_OP), op


def test_workspace_static_files_exist():
    for name in ("workspace.css", "workspace.js", "markdown.js"):
        assert (STATIC / name).is_file(), name


def test_index_is_workspace():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "/static/workspace.js" in html
    assert "/static/workspace.css" in html
    assert "/vendor/mathlive/mathlive-static.css" in html
    assert "/vendor/mathlive/mathlive-fonts.css" in html
    assert 'id="transcript"' in html and 'id="composer-input"' in html
    assert 'id="view-library"' in html and 'id="dlg-settings"' in html


def test_no_raw_hex_in_workspace_css():
    css = (STATIC / "workspace.css").read_text(encoding="utf-8")
    stripped = re.sub(r'url\("data:image/svg\+xml[^)]*"\)', '', css)
    hexes = re.findall(r'#[0-9a-fA-F]{3,8}\b', stripped)
    assert not hexes, f"raw colors in workspace.css: {hexes[:5]}"


def test_i18n_keys_covered_across_all_frontend_files():
    """Every marwanai_f.* literal in app.js/workspace.js/index.html must
    exist in both locale files."""
    keys = set()
    for name in ("app.js", "workspace.js"):
        src = (STATIC / name).read_text(encoding="utf-8")
        keys |= {k for k in re.findall(r"'(marwanai_f\.[^']+)'", src)
                 if not k.endswith("_")}
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    keys |= set(re.findall(r'data-i18n(?:-ph)?="(marwanai_f\.[^"]+)"', html))
    assert len(keys) >= 60
    nl = json.loads((REPO / "locales" / "nl.json").read_text(encoding="utf-8"))
    en = json.loads((REPO / "locales" / "en.json").read_text(encoding="utf-8"))
    missing_nl = keys - set(nl)
    missing_en = keys - set(en)
    assert not missing_nl, f"missing nl: {sorted(missing_nl)[:8]}"
    assert not missing_en, f"missing en: {sorted(missing_en)[:8]}"


def test_host_serves_workspace_assets():
    src = (REPO / "apps" / "marwanai_web" / "host.py").read_text(
        encoding="utf-8")
    for name in ("workspace.css", "workspace.js", "markdown.js"):
        assert f'"{name}"' in src
