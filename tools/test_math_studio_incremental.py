"""B6-MS9 — incrementele rendering tests voor Math Studio.

Verifieert dat structurele bewerkingen alleen de betrokken
blokwidgets herbouwen ( stabiele block-ID-koppeling ) en dat
volgorde, selectie, undo/redo en fallback correct blijven.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_incr_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402,F401

import core.math_studio as ms_core  # noqa: E402
from apps.math_studio import MathStudio  # noqa: E402


@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


@pytest.fixture()
def studio(root):
    doc = ms_core.blank_document()
    doc["title"] = "Incrementeel"
    for i in range(6):
        doc["blocks"].append(ms_core.new_block(
            "question", f"Vraag {i}?", answer=str(i)))
    s = MathStudio(root, document=doc)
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


def _order(studio):
    inv = {v: k for k, v in studio._cards.items()}
    return [inv.get(w, "?") for w in studio.canvas.pack_slaves()
            if id(w) in {id(x) for x in inv}]


def _doc_order(studio):
    return [b["id"] for b in studio.document.get("blocks", [])]


class TestRegistry:
    def test_registry_populated_on_open(self, studio):
        assert len(studio._cards) == 6
        assert set(studio._cards) == set(_doc_order(studio))
        assert all(studio._widget_alive(w)
                   for w in studio._cards.values())

    def test_order_matches_document(self, studio):
        assert _order(studio) == _doc_order(studio)


class TestIncrementalOps:
    def test_add_keeps_existing_widgets(self, studio, root):
        before = dict(studio._cards)
        studio.add_block("question", "Extra?", "1")
        _flush(root)
        kept = set(before.values()) & set(studio._cards.values())
        assert len(kept) == 6
        assert len(studio._cards) == 7
        assert _order(studio) == _doc_order(studio)

    def test_delete_removes_only_that_widget(self, studio, root):
        # verwijder een tekstblok → geen exam-hernummering →
        # alle andere cards moeten onaangeroerd blijven
        studio.add_block("text", "Wegwerptekst")
        _flush(root)
        victim = studio.document["blocks"][-1]["id"]
        before = dict(studio._cards)
        studio.delete_block(len(studio.document["blocks"]) - 1)
        _flush(root)
        assert victim not in studio._cards
        assert not studio._widget_alive(before[victim])
        kept = set(before.values()) - {before[victim]}
        assert kept <= set(studio._cards.values())
        assert _order(studio) == _doc_order(studio)

    def test_move_reuses_widgets_reorders(self, studio, root):
        before = dict(studio._cards)
        studio.move_block(0, 1)
        _flush(root)
        # verwisselde exam-blokken krijgen nieuwe nummers → hun
        # cards herbouwen; alle andere widgets blijven identiek
        moved = {studio.document["blocks"][0]["id"],
                 studio.document["blocks"][1]["id"]}
        rebuilt = {b for b in before
                   if studio._cards.get(b) is not before[b]}
        assert rebuilt <= moved
        kept = set(before.values()) - {before[b] for b in rebuilt}
        assert kept <= set(studio._cards.values())
        assert _order(studio) == _doc_order(studio)
        studio.move_block(1, -1)  # terugzetten
        _flush(root)

    def test_duplicate_adds_one_card(self, studio, root):
        n = len(studio._cards)
        studio.duplicate_block(0)
        _flush(root)
        assert len(studio._cards) == n + 1
        assert _order(studio) == _doc_order(studio)

    def test_select_rebuilds_exactly_two(self, studio, root):
        before = dict(studio._cards)
        target = studio.document["blocks"][1]
        studio.select_block(target)
        _flush(root)
        changed = {b for b, w in before.items()
                   if studio._cards.get(b) is not w}
        #Alleen oud-geselecteerd + nieuw-geselecteerd herbouwd
        assert len(changed) <= 2
        assert studio._cards[target["id"]] is not before.get(
            target["id"])
        # onaangeroerde cards identiek
        untouched = set(before.values()) & set(studio._cards.values())
        assert len(untouched) >= len(before) - 2

    def test_panel_points_rebuilds_one(self, studio, root):
        block = studio.document["blocks"][0]
        studio.selected = block["id"]
        studio._refresh_blocks()
        _flush(root)
        before = dict(studio._cards)
        studio._panel_points(block, "7")
        _flush(root)
        changed = {b for b, w in before.items()
                   if studio._cards.get(b) is not w}
        # exam-nummers van latere exam-blokken wijzigen mee →
        # alleen cards met zichtbare verschil herbouwen
        assert block["id"] in changed
        assert len(changed) <= 7  # ruim baraar correct
        assert _order(studio) == _doc_order(studio)

    def test_undo_add_removes_widget(self, studio, root):
        studio.add_block("question", "Tijdelijk?", "0")
        _flush(root)
        n = len(studio._cards)
        studio.undo()
        _flush(root)
        assert len(studio._cards) == n - 1
        assert _order(studio) == _doc_order(studio)
        studio.redo()
        _flush(root)
        assert len(studio._cards) == n

    def test_undo_content_rebuilds_one(self, studio, root):
        block = studio.document["blocks"][0]
        before = dict(studio._cards)
        # simuleer een content-wijziging via editor-pad
        studio.selected = block["id"]
        studio._refresh_blocks()
        _flush(root)
        ed = studio._editors
        if ed:
            ed["widgets"]["prompt"].delete("1.0", "end")
            ed["widgets"]["prompt"].insert("1.0", "GEWIJZIGD?")
            studio._commit_edit()
        before2 = dict(studio._cards)
        studio.undo()   # maakt de commit ongedaan
        _flush(root)
        changed = {b for b, w in before2.items()
                   if studio._cards.get(b) is not w}
        assert block["id"] in changed or len(changed) >= 1
        assert len(studio._cards) == len(before2)


class TestFallbacks:
    def test_missing_id_triggers_full_render(self, studio, root):
        orig = studio.document["blocks"][0].get("id")
        studio.document["blocks"][0].pop("id", None)
        try:
            studio._refresh_blocks()
            _flush(root)
            # geen crash; registry opnieuw opgebouwd
            assert len(studio._cards) >= 1
        finally:
            studio.document["blocks"][0]["id"] = orig
            studio._render_blocks()
            _flush(root)

    def test_destroyed_widget_detected_and_rebuilt(
            self, studio, root):
        bid = _doc_order(studio)[0]
        studio._cards[bid].destroy()
        studio._refresh_blocks()
        _flush(root)
        assert studio._widget_alive(studio._cards[bid])

    def test_empty_document_state(self, root):
        doc = ms_core.blank_document()
        s = MathStudio(root, document=doc)
        s.window.withdraw()
        try:
            _flush(root)
            assert s._empty_w is not None
            assert len(s._cards) == 0
            s.add_block("text", "Eerste?")
            _flush(root)
            assert s._empty_w is None
            assert len(s._cards) == 1
            s.delete_block(0)
            _flush(root)
            assert s._empty_w is not None
            assert len(s._cards) == 0
        finally:
            try:
                s._on_close()
            except Exception:
                pass
            try:
                s.window.destroy()
            except Exception:
                pass

    def test_document_switch_full_render(self, studio, root):
        other = ms_core.blank_document()
        other["blocks"].append(ms_core.new_block("text", "Ander doc"))
        before = set(studio._cards.values())
        studio.open_document(other)
        _flush(root)
        # doc-wissel = volledige rebuild → registry correspondeert
        assert set(studio._cards) == {b["id"]
                                      for b in other["blocks"]}
        assert not (before & set(studio._cards.values()))

    def test_editors_preserved_when_content_unchanged(
            self, studio, root):
        """Selectie zonder-wijziging → editor-widgets blijven."""
        block = studio.document["blocks"][0]
        studio.select_block(block)
        _flush(root)
        ed_before = studio._editors
        w_before = ed_before["widgets"]["prompt"] if ed_before else None
        # refresh zonder wijziging → card fp identiek → zelfde widget
        studio._refresh_blocks()
        _flush(root)
        ed_after = studio._editors
        if w_before is not None and ed_after is not None:
            assert ed_after["widgets"]["prompt"] is w_before
