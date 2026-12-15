"""Regression test: account-window auth callbacks must never touch
widgets destroyed by a concurrent re-render or window close.

Round 9 found a packaged-build TclError
(``invalid command name "...ctkbutton.!label"``) when ``_done`` ran
``_busy(False) -> submit_btn.configure`` after the auth-state listener
had already queued ``_render`` — which destroys the whole auth view —
or after the window itself was closed mid-request. The fix is a
targeted ``winfo_exists()`` guard in ``_done`` plus the existing
``_post`` no-op on destroyed windows — not broad exception suppression.

The tests drive the real Tk ``mainloop`` via ``after()`` chains because
the worker thread reads entry values with Tk calls, which only succeed
while the main thread is inside the Tcl event loop (same constraint as
the running application).
"""

from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from ctk_testutil import new_ctk_root
from core.connected.auth import account_auth, AuthOutcome
from ui.account_window import open_account_window


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _entries(win):
    # register fields exist but stay unmapped in login mode — only
    # mapped widgets can receive events
    return [w for w in _walk(win)
            if isinstance(w, ctk.CTkEntry) and w.winfo_ismapped()]


def _submit_button(win):
    # the auth submit button is the tall (36px) primary button; other
    # mapped buttons are mode toggles and the help "?"
    for w in _walk(win):
        if isinstance(w, ctk.CTkButton) and w.winfo_ismapped() \
                and str(w.cget("height")) == "36":
            return w
    raise AssertionError("submit button not found")


class TestAccountWindowCallbackSafety(unittest.TestCase):
    def setUp(self):
        self.root = new_ctk_root()
        self.root.deiconify()
        self.errors = []
        self._orig_report = self.root.report_callback_exception
        self.root.report_callback_exception = \
            lambda *a: self.errors.append(a)
        try:
            account_auth.logout()
        except Exception:
            pass
        self._orig_login = account_auth.login
        # De test target de auth-callbacks, niet de beta-gate: zonder
        # stub toont ensure_beta_ack een modale dialog die hier nooit
        # wordt afgedaan (open_account_window blokkeert in
        # wait_window). De gate wordt per test kort gesloten.
        import ui.beta_gate as _bg
        self._orig_gate = _bg.ensure_beta_ack
        _bg.ensure_beta_ack = lambda *a, **k: True

    def tearDown(self):
        account_auth.login = self._orig_login
        try:
            import ui.beta_gate as _bg
            _bg.ensure_beta_ack = self._orig_gate
        except Exception:
            pass
        try:
            account_auth.logout()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        self.root.report_callback_exception = self._orig_report

    def _pump_idle(self, ms=300):
        "brief update() pump before entering mainloop (no worker yet)"""
        import time
        end = time.time() + ms / 1000.0
        while time.time() < end:
            try:
                self.root.update()
            except Exception:
                pass
            time.sleep(0.01)

    # ---------------------------------------------------------- helpers
    def _open_and_submit(self, login_impl, after_submit):
        """Open the window, fill login fields, submit — all driven by
        ``after()`` callbacks inside ``mainloop`` so the worker thread's
        Tk calls always find the main thread in the Tcl loop.
        ``after_submit(win)`` is invoked ~1.5s after submit; it must
        schedule ``self.root.quit()`` (directly or via further
        ``after`` calls). Returns the helper state dict (contains
        ``"win"``)."""
        state = {}

        def open_step():
            try:
                state["win"] = open_account_window(self.root)
            except Exception as exc:
                state["fill_error"] = exc
                self.root.quit()
                return
            self.root.after(400, fill_step)

        def fill_step():
            try:
                win = state["win"]
                ents = _entries(win)
                assert len(ents) >= 2, "login entries not mapped"
                ents[0].insert(0, "race@example.com")
                ents[-1].insert(0, "Verify!2026")
                _submit_button(win).invoke()
            except Exception as exc:
                state["fill_error"] = exc
                self.root.quit()
                return
            self.root.after(1500, lambda: after_submit(state["win"]))

        account_auth.login = login_impl
        self.root.after(15000, self.root.quit)  # watchdog
        self.root.after(50, open_step)
        self.root.mainloop()
        if "fill_error" in state:
            self.fail(f"submit setup failed: {state['fill_error']}")
        return state

    # ------------------------------------------------------------ tests
    def test_done_callback_survives_render_race(self):
        """Fake login flips auth state + notifies BEFORE returning, so
        the listener queues ``_render`` (destroys auth widgets) ahead of
        the worker's ``_post(_done)`` — the exact Round-9 race. The
        ``winfo_exists`` guard must make ``_done`` a no-op."""
        box = {}

        def fake_login(_email, _password):
            account_auth._sessions.set_tokens(
                "at", "rt", 3600, {"username": "raceuser"})
            account_auth._notify()
            return AuthOutcome(True, "ok", "",
                               user={"username": "raceuser"})

        def finish():
            box["errors_final"] = list(self.errors)
            self.root.quit()

        def after_submit(win):
            box["errors_mid"] = list(self.errors)
            box["signed_in"] = account_auth.is_signed_in()
            try:
                win.destroy()
            except Exception:
                pass
            self.root.after(400, finish)

        self._open_and_submit(fake_login, after_submit)

        self.assertEqual(box.get("errors_mid"), [],
                         f"callback exceptions: {box.get('errors_mid')}")
        self.assertTrue(box.get("signed_in"),
                        "session should be signed in after fake login")
        self.assertEqual(box.get("errors_final"), [],
                         f"callback exceptions after close: "
                         f"{box.get('errors_final')}")

    def test_done_callback_survives_window_close(self):
        """Window destroyed while login is in flight: ``_post`` must
        no-op (and the guard must protect any path that still runs)
        instead of touching dead widgets."""
        box = {}
        release = threading.Event()

        def fake_login(_email, _password):
            release.wait(5)
            return AuthOutcome(False, "invalid_credentials", "nope")

        def finish():
            box["errors_final"] = list(self.errors)
            self.root.quit()

        def after_submit(win):
            # login worker is blocked inside fake_login; close the window
            try:
                win.destroy()
            except Exception:
                pass
            release.set()
            self.root.after(800, finish)

        self._open_and_submit(fake_login, after_submit)

        self.assertEqual(box.get("errors_final"), [],
                         f"callback exceptions: {box.get('errors_final')}")


if __name__ == "__main__":
    unittest.main()
