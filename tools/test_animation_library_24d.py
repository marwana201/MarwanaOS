"""ANIMATION_24D — standalone animatiebibliotheek.

Dekt:
- save/list/get/rename/delete van MarwanaMathAnimation-specs
- validatie van de spec bij opslaan (nooit ongeldig opgeslagen)
- snapshot-semantiek: spec wordt gedupliceerd, niet gelinkt
"""
from __future__ import annotations

import copy

import pytest

from core import animation_library as al
from core import math_lesson as ml


def _spec():
    les = ml.for_request("les over de loodrechte middellijn")
    return les.animation["spec"]


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setattr(al, "LIBRARY_FILE",
                        tmp_path / "animation_library.json")
    monkeypatch.setattr(al, "AI_LAB_DIR", tmp_path)
    yield


def test_save_and_list():
    e = al.save(_spec(), name="Test", topic="meetkunde")
    assert e["id"].startswith("animlib_")
    items = al.list_entries()
    assert len(items) == 1
    assert items[0]["name"] == "Test"
    assert "spec" not in items[0]  # metadata-only in lijst


def test_get_returns_full_spec():
    e = al.save(_spec(), name="X")
    g = al.get(e["id"])
    assert g["spec"]["format"] == "MarwanaMathAnimation"
    assert {i["type"] for i in g["spec"]["interactions"]} >= {
        "construct", "class_question", "predict"}


def test_invalid_spec_rejected():
    with pytest.raises(Exception):
        al.save({"format": "KAPOT"})
    assert al.list_entries() == []


def test_rename_and_delete():
    e = al.save(_spec(), name="Oud")
    r = al.rename(e["id"], "Nieuw")
    assert r["name"] == "Nieuw"
    assert al.delete(e["id"]) is True
    assert al.get(e["id"]) is None
    assert al.delete(e["id"]) is False


def test_snapshot_independence():
    """De opgeslagen spec is een eigen kopie — muteren van de
    caller-spec na opslaan mag de bibliotheek niet wijzigen."""
    spec = _spec()
    e = al.save(spec, name="Snap")
    spec["scene"]["parameters"]["hacked"] = {"value": 999}
    g = al.get(e["id"])
    assert "hacked" not in (g["spec"]["scene"].get("parameters") or {})


def test_corrupt_file_backed_up_not_lost(tmp_path):
    """STABLE-01: corrupt JSON → leege bibliotheek + corrupt bestand
    bewaard als .corrupt-<ts>, niet stil overschreven."""
    al.LIBRARY_FILE.write_text("{kapot", encoding="utf-8")
    assert al.list_entries() == []
    backups = list(tmp_path.glob("animation_library.corrupt-*"))
    assert len(backups) == 1
    # eerste save herschrijft schoon; backup blijft als redding bestaan
    al.save(_spec(), name="Na corruptie")
    assert len(al.list_entries()) == 1
    assert backups[0].exists()


def test_multiple_entries_independent():
    e1 = al.save(_spec(), name="A")
    spec2 = copy.deepcopy(_spec())
    spec2["id"] = "anim_other"
    e2 = al.save(spec2, name="B")
    assert al.delete(e1["id"]) is True
    assert al.get(e2["id"]) is not None
    assert len(al.list_entries()) == 1
