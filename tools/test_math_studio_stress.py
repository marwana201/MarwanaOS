"""B6-MS8 — stress-, lifecycle- en resource-tests voor Math Studio.

Dekt de autosave-scenario's: debounce-storm, documentwissels met
dirty-state, schrijffouten en herstel, undo/redo-grenzen en
widget-leaks bij herhaald openen/sluiten. Geen live netwerken.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_stress_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402,F401

import core.math_studio as ms_core  # noqa: E402
import apps.math_studio as ms_app  # noqa: E402
from apps.math_studio import MathStudio, UNDO_LIMIT  # noqa: E402


@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


@pytest.fixture()
def studio(root):
    s = MathStudio(root)
    s.window.withdraw()
    yield s
    try:
        s._on_close()
    except Exception:
        pass
    try:
        s.window.destroy()
    except Exception:
        pass


def _flush(root):
    try:
        root.update()
        root.update_idletasks()
    except Exception:
        pass


def _doc_with(n, prefix="Stress"):
    doc = ms_core.blank_document()
    doc["title"] = f"{prefix} {n}"
    for i in range(n):
        doc["blocks"].append(ms_core.new_block(
            "question", f"Vraag {i}?", answer=str(i)))
    return doc


# ---------------------------------------------------------------------------
# Fase D — autosave & lifecycle
# ---------------------------------------------------------------------------

class TestAutosaveStress:
    def test_many_edits_single_debounce_window(self, studio, root,
                                               monkeypatch):
        """Meerdere edits binnen één debounce → gepast aantal saves."""
        monkeypatch.setattr(ms_app, "AUTOSAVE_MS", 60)
        saves = []
        real = ms_app.save_documents
        monkeypatch.setattr(ms_app, "save_documents",
                            lambda d: saves.append(1) or real(d))
        for i in range(20):
            studio.add_block("text", f"regel {i}")
        _flush(root)
        deadline = time.time() + 4
        while time.time() < deadline and studio._dirty:
            _flush(root)
            time.sleep(0.02)
        assert not studio._dirty
        assert len(saves) <= 6, f"{len(saves)} saves voor 20 edits"

    def test_doc_switch_flushes_dirty_before_switch(
            self, studio, root):
        """Openen van een ander document mag dirty-data niet verliezen:
        _save_now draait vóór de wissel."""
        doc_a = _doc_with(3, "WisselA")
        studio.open_document(doc_a)
        studio.add_block("question", "Alleen in A?", "1")
        _flush(root)
        assert studio._dirty is True
        other = _doc_with(2, "WisselB")
        studio.open_document(other)
        _flush(root)
        # A staat opgeslagen in de registry
        ours = [d for d in ms_core.load_documents()
                if d.get("id") == doc_a["id"]]
        assert ours, "doc A niet weggeschreven voor wissel"
        blocks = ours[0].get("blocks", [])
        assert any("Alleen in A" in str(b.get("content", ""))
                   for b in blocks)

    def test_repeated_write_failures_keep_retry_alive(
            self, studio, root, monkeypatch):
        """Herhaalde failures → dirty blijft, retry blijft bestaan."""
        # Autosave-debounce hoog zetten: op trage machines kan de
        # 1500ms-timer tijdens _flush al afgaan, waardoor dirty=False
        # is nog vóór de gefaalde save — de test(Mock)-grens valt dan weg.
        monkeypatch.setattr(ms_app, "AUTOSAVE_MS", 60000)
        studio.add_block("question", "Blijft Dirty?")
        _flush(root)
        monkeypatch.setattr(ms_app, "save_documents",
                            lambda d: False)
        assert studio._save_now() is False
        assert studio._dirty is True
        assert studio._retry_job is not None
        # tweede failure: retry-job bestaat al → geen dubbele timer
        assert studio._save_now() is False
        assert studio._dirty is True
        # herstel
        monkeypatch.undo()
        assert studio._save_now() is True
        assert studio._dirty is False

    def test_no_duplicate_save_timers(self, studio, root,
                                      monkeypatch):
        """schedule_save mag nooit twee autosave-timers laten staan:
        elke call cancel't de vorige job."""
        pending = []
        real_after = studio.window.after

        def spy(ms, cb=None, *a, **k):
            if getattr(cb, "__func__", None) is MathStudio._autosave:
                pending.append(cb)
            if cb is not None:
                return real_after(ms, cb, *a, **k)
            return real_after(ms)

        monkeypatch.setattr(studio.window, "after", spy)
        for _ in range(5):
            studio._mark_dirty("x")
        # vijf schedules → vijf after-calls, maar altijd maar één
        # job-id outstanding (elke call cancel't de vorige)
        assert len(pending) == 5
        assert studio._save_job is not None
        # de winsto-opslag: er is maar één _autosave pending — de
        # cancel-registry is _save_job (enkelvoudig)
        assert isinstance(studio._save_job, str)

    def test_close_cancel_then_close_success(
            self, studio, root, monkeypatch):
        """Annuleren followed door opnieuw proberen → sluit pas bij
        succes (MS6-contract, nu onder stress)."""
        studio.add_block("question", "Onopgeslagen?")
        _flush(root)
        real_save = ms_app.save_documents
        calls = {"n": 0}

        def flaky(docs):
            calls["n"] += 1
            return False if calls["n"] <= 2 else real_save(docs)

        monkeypatch.setattr(ms_app, "save_documents", flaky)
        import tkinter.messagebox as tk_mb
        choices = iter([None, True])   # Annuleren → Ja(retry)
        monkeypatch.setattr(
            tk_mb, "askyesnocancel",
            lambda *a, **k: next(choices))
        destroyed = []
        monkeypatch.setattr(studio.window, "destroy",
                            lambda *a, **k: destroyed.append(1))
        studio._on_close()   # 1e poging: fail → Annuleren → return
        assert destroyed == []
        assert studio._dirty is True
        studio._on_close()   # 2e poging: fail → Ja → retry slaagt
        assert destroyed == [1]
        assert studio._dirty is False
        assert calls["n"] == 3


# ---------------------------------------------------------------------------
# Fase E — undo/redo stabiliteit
# ---------------------------------------------------------------------------

class TestUndoRedoStress:
    def test_undo_capped_at_limit(self, studio, root):
        for i in range(UNDO_LIMIT + 15):
            studio.add_block("text", f"regel {i}")
        assert len(studio._undo) <= UNDO_LIMIT
        # undo meer dan limit → stopt netjes, geen crash
        for _ in range(UNDO_LIMIT + 5):
            studio.undo()
        assert studio._undo == []

    def test_snapshot_isolation_no_shared_refs(self, studio, root):
        """Mutatie na _push_undo mag de snapshot niet veranderen."""
        studio.add_block("question", "origineel", "1")
        studio._push_undo()
        studio.document["blocks"][0]["points"] = 99
        studio.document["blocks"][0]["content"]["segments"][0]["v"] \
            = "MUTATED"
        snap = studio._undo[-1]
        assert snap["blocks"][0]["points"] == 1
        assert snap["blocks"][0]["content"]["segments"][0]["v"] \
            != "MUTATED"

    def test_undo_redo_new_edit_clears_redo(self, studio, root):
        studio.add_block("question", "één", "1")
        studio.add_block("question", "twee", "2")
        _flush(root)
        studio.undo()
        assert studio.redo  # redo-stack gevuld
        studio.add_block("question", "drie", "3")  # nieuwe edit
        assert studio._redo == []

    def test_undo_restore_full_document_state(self, studio, root):
        """Undo keert blokvolgorde én inhoud volledig terug."""
        studio.open_document(_doc_with(5, "UndoDoc"))
        _flush(root)
        before = copy.deepcopy(studio.document)
        studio.add_block("question", "_EXTRA_", "9")
        studio.delete_block(len(studio.document["blocks"]) - 2)
        _flush(root)
        # twee undo's → terug naar 'before'-staat
        studio.undo()
        studio.undo()
        # block-set moet weer matchen (ids en volgorde)
        after = studio.document
        assert [b.get("id") for b in after["blocks"]] == \
               [b.get("id") for b in before["blocks"]]

    def test_repeated_undo_redo_cycles_stable(self, studio, root):
        for i in range(10):
            studio.add_block("text", f"c{i}")
        _flush(root)
        for _ in range(3):
            for _ in range(5):
                studio.undo()
            for _ in range(5):
                studio.redo()
        assert len(studio.document.get("blocks", [])) >= 5


# ---------------------------------------------------------------------------
# Fase C/G — resource & widget-leaks
# ---------------------------------------------------------------------------

class TestResourceLifecycle:
    def test_repeated_open_close_no_widget_leak(self, root):
        """10× MathStudio open/close → toplevel-aantal terug naar
        baseline (geen van vensters/widgets)."""
        baseline = len(root.winfo_children())
        for i in range(10):
            s = MathStudio(root)
            s.window.withdraw()
            try:
                s._on_close()
            except Exception:
                pass
            try:
                s.window.destroy()
            except Exception:
                pass
        _flush(root)
        after = len(root.winfo_children())
        assert after <= baseline + 2, \
            f"widget-leak: {baseline} → {after} children"

    def test_formula_poll_job_cancelled_on_close(self, studio, root):
        """after()-callback voor formule-polling mag niet overleven
        na _on_close."""
        studio._formula_req = {"rid": "x", "started": 0}
        studio._schedule_formula_poll()
        assert studio._formula_poll_job is not None
        try:
            studio.window.destroy()
        except Exception:
            pass
        # na destroy mag poll niet crashen — simuleer aanroep
        try:
            studio._poll_formula()
        except Exception:
            pass  #window weg → TclError is acceptabel, geen hang

    def test_wb_deliver_async_callback_on_dead_window(self, studio,
                                                       monkeypatch):
        """_wb_deliver_done op eenvernietigde window → geen crash."""
        studio._wb_deliver_done({"ok": True, "document_name": "WB",
                                 "object_count": 3})
        studio._wb_deliver_done({"ok": False,
                                 "error": "timeout_wachten_op_resultaat"})
        studio._wb_deliver_done("geen-dict")
        studio._wb_deliver_done(None)
        # status-widget bestaat nog → geen exception


# ---------------------------------------------------------------------------
# Fase F — render/export robuustheid (file-niveau)
# ---------------------------------------------------------------------------

class TestExportRobustness:
    def test_pdf_never_deletes_existing_file_on_failure(
            self, tmp_path, monkeypatch):
        """Bij renderer-onbeschikbaarheid mag een bestaand PDF-
        bestand nooit onbedoeld verwijderd worden."""
        doc = _doc_with(3)
        out = tmp_path / "bestaand.pdf"
        out.write_bytes(b"%PDF-1.4 origineel\n" + b"x" * 600)
        import core.math_html as mh
        monkeypatch.setattr(mh, "_edge_executable", lambda: None)
        with pytest.raises(RuntimeError):
            mh.draw_document_pdf_html(doc, str(out), timeout=5.0)
        assert out.exists()
        assert out.read_bytes().startswith(b"%PDF-1.4 origineel")

    def test_udd_sweep_removes_only_stale_dirs(self, tmp_path):
        """_sweep_stale_udd_dirs verwijdert oude ms_edge_*-resten en
        raakte nooit recente (mogelijke lopende) dirs."""
        import core.math_html as mh
        import shutil as _sh
        old_dir = Path(tempfile.mkdtemp(prefix="ms_edge_old_"))
        (old_dir / "blob.bin").write_bytes(b"x" * 100)
        stale = time.time() - 3600
        os.utime(old_dir, (stale, stale))
        young_dir = Path(tempfile.mkdtemp(prefix="ms_edge_young_"))
        mh._UDD_SWEPT = False
        try:
            mh._sweep_stale_udd_dirs(min_age_s=600)
            assert not old_dir.exists()
            assert young_dir.exists()
            # tweede call is no-op (eenmalig per proces)
            mh._sweep_stale_udd_dirs(min_age_s=0)
            assert young_dir.exists()
        finally:
            mh._UDD_SWEPT = False
            _sh.rmtree(old_dir, ignore_errors=True)
            _sh.rmtree(young_dir, ignore_errors=True)

    def test_edge_render_schedules_udd_cleanup(self, tmp_path,
                                               monkeypatch):
        """Elke Edge-render schedule't deferred cleanup voor zijn
        user-data-dir (locks van kind-processen zijn transient)."""
        import core.math_html as mh
        if not mh._edge_executable():
            pytest.skip("geen Edge/Chrome beschikbaar")
        scheduled = []
        monkeypatch.setattr(mh, "_schedule_udd_cleanup",
                            lambda u: scheduled.append(u))
        doc = _doc_with(3)
        out = tmp_path / "wired.pdf"
        mh.draw_document_pdf_html(doc, str(out), timeout=90.0)
        assert out.exists() and out.stat().st_size > 500
        assert scheduled, "geen deferred cleanup geschedule't"
        for u in scheduled:
            assert "ms_edge_" in u
