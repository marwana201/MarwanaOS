"""M6-6 Fase 2 — MathLive-editorserver, snippet-bouw, selecties.

Dekt: server lifecycle, request-validatie, sessie-isolatie, path-
whitelist, POST-limieten, cleanup, snippet-delimiters, selecties.
"""
from __future__ import annotations

import json
import urllib.request
import urllib.error
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps.math_input_server import (
    MathInputRegistry, MathInputServer, build_math_snippet,
    extract_math_selection)


@pytest.fixture()
def server():
    srv = MathInputServer(initial_latex="x^2")
    assert srv.start()
    yield srv
    srv.close()


def _get(srv, path):
    url = f"http://127.0.0.1:{srv.port}{path}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except urllib.error.URLError:
        return 0, b""  # server down / connection refused


def _post(srv, path, payload):
    url = f"http://127.0.0.1:{srv.port}{path}"
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class TestServerLifecycle:
    def test_start_and_port(self, server):
        assert server.port and server.port > 0
        assert server.url.startswith("http://127.0.0.1:")
        assert server.sid in server.url

    def test_close_idempotent(self):
        s = MathInputServer()
        assert s.start()
        s.close(); s.close()
        code, _ = _get(s, "/")
        assert code != 200  # server is down

    def test_get_editor_html(self, server):
        code, body = _get(server, "/")
        assert code == 200
        assert b"math-field" in body or b"mathlive" in body.lower()

    def test_get_vendor_whitelist(self, server):
        code, body = _get(server, "/vendor/mathlive/mathlive.min.mjs")
        assert code == 200 and len(body) > 1000
        code, body = _get(server, "/vendor/mathlive/mathlive-static.css")
        assert code == 200
        # traversal / niet-whitelist → 403/404
        code, _ = _get(server, "/vendor/mathlive/../secret.txt")
        assert code in (403, 404)
        code, _ = _get(server, "/vendor/mathlive/etc/passwd")
        assert code in (403, 404)
        code, _ = _get(server, "/vendor/other/x.js")
        assert code in (403, 404)

    def test_get_init_requires_sid(self, server):
        code, _ = _get(server, "/__math_init")
        assert code == 403
        code, body = _get(server, f"/__math_init?sid={server.sid}")
        assert code == 200
        assert json.loads(body)["latex"] == "x^2"

    def test_post_result_and_poll(self, server):
        code, _ = _post(server, "/__math_result",
                        {"sid": server.sid, "latex": "\\frac{1}{2}",
                         "display": True})
        assert code == 204
        res = server.poll()
        assert res == [{"latex": "\\frac{1}{2}", "display": True}]
        assert server.poll() == []  # drained

    def test_post_wrong_sid_rejected(self, server):
        code, _ = _post(server, "/__math_result",
                        {"sid": "deadbeef", "latex": "x", "display": False})
        assert code == 403
        assert server.poll() == []

    def test_post_invalid_latex_rejected(self, server):
        for bad in ["", "   ", None, 123, "x" * 30000]:
            code, _ = _post(server, "/__math_result",
                            {"sid": server.sid, "latex": bad,
                             "display": False})
            assert code == 400, bad
        code, _ = _post(server, "/__math_result",
                        {"sid": server.sid, "latex": "x", "display": "yes"})
        assert code == 400

    def test_post_unknown_path(self, server):
        code, _ = _post(server, "/__evil__", {"sid": server.sid})
        assert code == 404

    def test_close_endpoint(self, server):
        code, _ = _post(server, "/__math_close", {"sid": server.sid})
        assert code == 204
        assert server.is_closed()

    def test_idle_timeout(self):
        s = MathInputServer()
        s.start()
        s._last_activity = 0  # force expired
        assert s.idle_expired()
        s.close()


class TestRegistry:
    def test_open_and_sweep(self):
        reg = MathInputRegistry()
        s1 = reg.open("a")
        s2 = reg.open("b")
        assert s1 is not None and s2 is not None
        assert s1.sid != s2.sid
        # close s1 → sweep verwijdert hem
        _post(s1, "/__math_close", {"sid": s1.sid})
        reg.sweep()
        assert all(s is not s1 for s in reg._servers)
        reg.close_all()

    def test_max_sessions_evicts_oldest(self):
        reg = MathInputRegistry()
        servers = [reg.open(f"init{i}") for i in range(6)]
        assert all(s is not None for s in servers)
        assert len(reg._servers) == 4  # max 4, oudste gesloten
        assert servers[0].is_closed() and servers[1].is_closed()
        reg.close_all()

    def test_poll_all_isolation(self):
        reg = MathInputRegistry()
        s1 = reg.open()
        s2 = reg.open()
        _post(s1, "/__math_result",
              {"sid": s1.sid, "latex": "x", "display": False})
        _post(s2, "/__math_result",
              {"sid": s2.sid, "latex": "y", "display": True})
        out = reg.poll_all()
        got = {(s.sid, r["latex"]) for s, r in out}
        assert (s1.sid, "x") in got and (s2.sid, "y") in got
        reg.close_all()


class TestSnippetBuild:
    def test_inline(self):
        assert build_math_snippet("x^2") == "$x^2$"

    def test_display(self):
        assert build_math_snippet("x^2", True) == "$$x^2$$"

    def test_no_double_delimiters(self):
        assert build_math_snippet("$x^2$") == "$x^2$"
        assert build_math_snippet("$$x$$", True) == "$$x$$"
        assert build_math_snippet("\\(x\\)") == "$x$"
        assert build_math_snippet("\\[x\\]", True) == "$$x$$"

    def test_whitespace(self):
        assert build_math_snippet("  x  ") == "$x$"


class TestSelectionExtract:
    def test_inline_selection(self):
        assert extract_math_selection("$x^2$") == "x^2"
        assert extract_math_selection("$$x$$") == "x"
        assert extract_math_selection("\\(x\\)") == "x"
        assert extract_math_selection("\\[x\\]") == "x"

    def test_bare_latex(self):
        assert extract_math_selection("\\frac{a}{b}") == "\\frac{a}{b}"

    def test_plain_text_rejected(self):
        assert extract_math_selection("gewoon tekst") is None
        assert extract_math_selection("") is None
        assert extract_math_selection("hello world") is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
