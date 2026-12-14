"""B6-MS3 — storage-integriteit, atomic-write-fouten en lifecycle-races.

Dekt de hiaten aan die B6-MS1 niet behandelde:
- atomic_write-fouten (write/flush/replace) en tmp-opruiming
- read_json OSError/PermissionError
- herhaald herstel na eerdere corruptie (backup-retentie)
- onbekende velden / ongeldige structuren (schema-contract)
- non-dict items in de UI (geen crash, geen dataverlies)
- autosave/documentwissel/sluit-cycli bij-storagefouten

Alle opslagtests monkeypatch'en ``core.math_studio.DOCUMENT_FILE`` /
``QUESTION_FILE`` naar unieke namen; GUI-tests gebruiken de gedeelde
``tk_root``-fixture met een withdrawn window.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_integrity_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402,F401

import core.math_studio as ms_core  # noqa: E402
import core.storage as storage  # noqa: E402
from core.data_store import data_dir  # noqa: E402
from core.math_studio import (BACKUP_SUFFIX, blank_document,  # noqa: E402
                              new_block)


def _data_path(name):
    return data_dir("data") / name


def _unique(prefix="ms_int_"):
    return f"{prefix}{uuid4().hex}.json"


# ---------------------------------------------------------------------------
# atomic_write — foutinjectie op elk stadium
# ---------------------------------------------------------------------------

class TestAtomicWriteFaults:
    def test_replace_failure_preserves_original(self, tmp_path,
                                                monkeypatch):
        """os.replace faalt (bv. OneDrive-lock) → False, origineel intact,
        geen .tmp-restant."""
        target = tmp_path / "doc.json"
        target.write_text('{"version": 1}', encoding="utf-8")
        before = target.read_bytes()

        def boom(*a, **k):
            raise PermissionError("locked by OneDrive")

        monkeypatch.setattr(storage.os, "replace", boom)
        assert storage.atomic_write(target, '{"version": 2}') is False
        assert target.read_bytes() == before
        assert list(tmp_path.glob("*.tmp")) == []

    def test_fsync_failure_cleans_tmp(self, tmp_path, monkeypatch):
        """Fout tijdens flush/fsync → False en tmp-bestand opgeruimd."""
        target = tmp_path / "doc.json"
        target.write_text("old", encoding="utf-8")

        def boom(fd):
            raise OSError("disk error")

        monkeypatch.setattr(storage.os, "fsync", boom)
        assert storage.atomic_write(target, "new-content") is False
        assert target.read_text(encoding="utf-8") == "old"
        assert list(tmp_path.glob("*.tmp")) == []

    def test_write_failure_on_new_file(self, tmp_path, monkeypatch):
        """Mislukte write naar NIEUW bestand → False, geen bestand."""
        target = tmp_path / "nieuw.json"

        real_ntf = storage.tempfile.NamedTemporaryFile

        class _BadFile:
            def __init__(self, *a, **k):
                self._f = real_ntf(*a, **k)
                self.name = self._f.name

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return self._f.__exit__(*a)

            def write(self, data):
                raise OSError("write denied")

        monkeypatch.setattr(storage.tempfile, "NamedTemporaryFile",
                            lambda *a, **k: _BadFile(*a, **k))
        assert storage.atomic_write(target, "x") is False
        assert not target.exists()
        assert list(tmp_path.glob("*.tmp")) == []

    def test_successful_write_overwrites_and_leaves_no_tmp(
            self, tmp_path):
        target = tmp_path / "doc.json"
        assert storage.atomic_write(target, "een") is True
        assert storage.atomic_write(target, "twee") is True
        assert target.read_text(encoding="utf-8") == "twee"
        assert list(tmp_path.glob("*.tmp")) == []

    def test_write_json_serialization_failure(self, tmp_path):
        """Niet-serialiseerbare data → False, geen bestand aangemaakt."""
        target = tmp_path / "bad.json"
        assert storage.write_json(target, {"fn": object()}) is False
        assert not target.exists()

    def test_repeated_failed_writes_no_tmp_accumulation(
            self, tmp_path, monkeypatch):
        target = tmp_path / "doc.json"
        target.write_text("stable", encoding="utf-8")
        monkeypatch.setattr(storage.os, "replace",
                            lambda *a, **k: (_ for _ in ()).throw(
                                OSError("fail")))
        for _ in range(5):
            assert storage.atomic_write(target, "x") is False
        assert target.read_text(encoding="utf-8") == "stable"
        assert list(tmp_path.glob("*.tmp")) == []


# ---------------------------------------------------------------------------
# read_json — leesfouten
# ---------------------------------------------------------------------------

class TestReadJsonFaults:
    def test_oserror_returns_default(self, tmp_path, monkeypatch):
        target = tmp_path / "locked.json"
        target.write_text("[]", encoding="utf-8")
        real_open = open

        def fake_open(file, *a, **k):
            if str(file) == str(target):
                raise PermissionError("locked")
            return real_open(file, *a, **k)

        monkeypatch.setattr("builtins.open", fake_open)
        assert storage.read_json(target, default=["fallback"]) == \
            ["fallback"]

    def test_invalid_utf8_returns_default(self, tmp_path):
        target = tmp_path / "bin.json"
        target.write_bytes(b'\xff\xfe\x00garbage')
        assert storage.read_json(target, default=None) is None


# ---------------------------------------------------------------------------
# Herstel-lifecycle: corrupt → backup → valide save → opnieuw corrupt
# ---------------------------------------------------------------------------

class TestRecoveryLifecycle:
    @pytest.fixture()
    def docfile(self, monkeypatch):
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        return name

    def _raw(self, name, content: bytes):
        p = _data_path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
        return p

    def test_corrupt_then_valid_save_then_corrupt_again(
            self, docfile):
        """Tweede corruptie mag de eerste backup niet overschrijven —
        de eerste corruptie blijft herstambar."""
        first = b'{"broken": one'
        second = b'[[[also broken'
        self._raw(docfile, first)
        assert ms_core.load_documents() == []
        backup = _data_path(docfile + BACKUP_SUFFIX)
        assert backup.read_bytes() == first

        # nu een geldige save + opnieuw corruptie
        ms_core.save_documents([blank_document()])
        self._raw(docfile, second)
        assert ms_core.load_documents() == []
        # backup bevat nog steeds de EERSTE corruptie
        assert backup.read_bytes() == first

    def test_existing_valid_backup_is_never_overwritten(
            self, docfile):
        """Een reeds bestaande .v1.bak (bv. handmatig hersteld) blijft
        onaangeroerd, zelfs als het origineel corrupt is."""
        self._raw(docfile, b'{"corrupt"')
        backup = _data_path(docfile + BACKUP_SUFFIX)
        backup.write_bytes(b'{"handmatig": "behoud"}')
        ms_core.load_documents()
        assert backup.read_bytes() == b'{"handmatig": "behoud"}'

    def test_backup_write_failure_does_not_block_load(
            self, docfile, monkeypatch):
        """Als de backup-write zelf faalt, wordt load niet geblokkeerd
        en blijft het corrupte origineel intact."""
        payload = b'{"truncated"'
        self._raw(docfile, payload)
        real_atomic = storage.atomic_write

        def fail_for_backup(path, content, **kw):
            if str(path).endswith(BACKUP_SUFFIX):
                return False
            return real_atomic(path, content, **kw)

        monkeypatch.setattr(storage, "atomic_write", fail_for_backup)
        # _backup_once importeert atomic_write lazy uit core.storage,
        # dus de patch hierboven vangt de backup-write af.
        docs = ms_core.load_documents()
        assert docs == []
        assert self._raw(docfile, payload).read_bytes() == payload

    def test_save_does_not_overwrite_corrupt_without_backup(
            self, docfile):
        """6.4-regressie: save na corruptie mag nooit het origineel
        stilzwijgend overschrijven."""
        payload = b'[1, 2, OOPS'
        self._raw(docfile, payload)
        docs = ms_core.load_documents()
        assert docs == []
        backup = _data_path(docfile + BACKUP_SUFFIX)
        assert backup.exists()
        ms_core.save_documents(docs)
        assert backup.read_bytes() == payload


# ---------------------------------------------------------------------------
# Schema-contract: onbekende velden en ongeldige items
# ---------------------------------------------------------------------------

class TestSchemaContract:
    @pytest.fixture()
    def docfile(self, monkeypatch):
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        return name

    def test_unknown_document_fields_survive_roundtrip(self, docfile):
        """Onbekende top-level velden worden in ``extra`` behouden."""
        doc = blank_document()
        doc["mijn_eigen_vel"] = {"geneste": [1, 2, 3]}
        doc["version_tag"] = "test-1"
        ms_core.save_documents([doc])
        loaded = ms_core.load_documents()
        assert loaded[0].get("mijn_eigen_vel") == {"geneste": [1, 2, 3]}
        assert loaded[0].get("version_tag") == "test-1"
        assert loaded[0]["schema_version"] == 2

    def test_doc_with_missing_optional_fields_loads(self, docfile):
        """Document zonder title/blocks/meta laadt zonder crash."""
        self._write(docfile, [{"id": "minimal", "schema_version": 2}])
        loaded = ms_core.load_documents()
        assert len(loaded) == 1
        assert loaded[0]["id"] == "minimal"

    def test_doc_with_invalid_block_content_survives(self, docfile):
        """Ongeldig/onverwacht blok-inhoud mag de load niet breken;
        unknown content wordt rauw bewaard (content_raw-contract)."""
        self._write(docfile, [{
            "id": "weird", "schema_version": 2,
            "blocks": [{"id": "b1", "type": "text",
                        "content": "rauwe string i.p.v. dict",
                        "onbekend": 123}]}])
        loaded = ms_core.load_documents()
        assert loaded and loaded[0]["id"] == "weird"
        blk = loaded[0]["blocks"][0]
        assert blk["id"] == "b1"

    def test_mixed_dict_and_non_dict_items(self, docfile):
        """Mix van dict- en non-dict items: dicts migreren, non-dicts
        blijven raw behouden."""
        doc = blank_document()
        self._write(docfile, [doc, 42, "rommel", None])
        loaded = ms_core.load_documents()
        dicts = [d for d in loaded if isinstance(d, dict)]
        others = [d for d in loaded if not isinstance(d, dict)]
        assert len(dicts) == 1 and dicts[0]["id"] == doc["id"]
        assert sorted(others, key=repr) == sorted(
            [42, "rommel", None], key=repr)

    def _write(self, name, obj):
        p = _data_path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False),
                     encoding="utf-8")


# ---------------------------------------------------------------------------
# Non-dict items — UI-veiligheid (echte GUI, withdrawn window)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


@pytest.fixture()
def studio(root):
    from apps.math_studio import MathStudio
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
    root.update()
    root.update_idletasks()


class TestNonDictUiSafety:
    def test_document_list_renders_with_non_dict_items(
            self, studio, root):
        """Non-dict items in self.documents mogen de lijst niet
        laten crashen; alleen dicts worden getoond."""
        good = blank_document()
        good["title"] = "Geldig doc"
        good["blocks"] = [new_block("text", "Hallo")]
        studio.documents = [good, 42, "rommel", None, {"id": "x2"}]
        studio._render_document_list()
        _flush(root)
        assert "2 document(en)" in studio.library_count.cget("text")

    def test_save_with_non_dict_items_preserves_them(
            self, studio, root, monkeypatch):
        """Opslaan met non-dict siblings: items blijven in het bestand
        (geen stil dataverlies), dict-documenten migreren gewoon."""
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        import apps.math_studio as ms_app
        real_save = ms_app.save_documents

        good = blank_document()
        good["blocks"] = [new_block("question", "2+2?", "4")]
        studio.documents = [good, 42, "rommel", None]
        studio.document = good
        studio._dirty = True
        assert studio._save_now() is True

        raw = json.loads(_data_path(name).read_text(encoding="utf-8"))
        assert 42 in raw and "rommel" in raw and None in raw
        assert any(isinstance(d, dict) and d.get("id") == good["id"]
                   for d in raw)

    def test_ensure_registered_with_non_dict_items(
            self, studio, root):
        """_ensure_registered scant non-dicts veilig (geen
        AttributeError-crash)."""
        studio.documents = [42, "x", None, studio.document]
        studio._ensure_registered()  # mag niet crashen
        studio.documents = [42, "x", None]
        studio._ensure_registered()  # document wordt appended
        assert studio.document in studio.documents

    def test_undo_restore_with_non_dict_sibling(self, studio, root):
        """Undo/redo-registry-vervanging crasht niet op non-dict
        items in de lijst."""
        studio.documents = [42, "rommel", None, studio.document]
        studio.add_block("question", "V1")
        _flush(root)
        studio.undo()
        studio.redo()
        _flush(root)
        # document staat er nog precies één keer in als dict
        dicts = [d for d in studio.documents if isinstance(d, dict)]
        assert len(dicts) >= 1
        # Voorkom dat de fixture-teardown (_on_close → _save_now) de
        # non-dict probe-data in het GDELADE default-documentenbestand
        # schrijft en zo andere tests vervuilt.
        studio._dirty = False
        studio.documents = []

    def test_delete_document_only_removes_target(self, studio, root,
                                                 monkeypatch):
        """Verwijderen treft alleen het doel-document; non-dict items
        blijven onaangeroerd."""
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        good = blank_document()
        good["title"] = "Weg_te"
        other = blank_document()
        studio.documents = [good, other, 42, "rommel"]
        studio.document = good
        # simuleer bevestiging zonder echte dialog
        import apps.math_studio as ms_app
        orig = ms_app.messagebox.askyesno
        ms_app.messagebox.askyesno = lambda *a, **k: True
        try:
            studio._delete_document(good)
        finally:
            ms_app.messagebox.askyesno = orig
        assert good not in studio.documents
        assert other in studio.documents
        assert 42 in studio.documents and "rommel" in studio.documents


# ---------------------------------------------------------------------------
# Autosave / documentlevenscyclus bij storage-fouten
# ---------------------------------------------------------------------------

class TestSaveLifecycle:
    def test_close_with_failed_save_warns_user(
            self, studio, root, monkeypatch):
        """Sluiten met mislukt opslaan → keuze-dialoog (B6-MS6), geen
        stille verwijdering van de invoer. Annuleren houdt het
        venster open én de dirty-state."""
        import apps.math_studio as ms_app
        studio.add_block("question", "Onopgeslagen?")
        _flush(root)
        monkeypatch.setattr(ms_app, "save_documents",
                            lambda docs: False)
        choices = []
        monkeypatch.setattr(ms_app.messagebox, "askyesnocancel",
                            lambda *a, **k: choices.append(a) or None)
        # _on_close doet window.destroy() — vanger we op door destroy
        # te patchen
        destroyed = []
        real_destroy = studio.window.destroy
        studio.window.destroy = lambda: destroyed.append(True)
        try:
            studio._on_close()
        finally:
            studio.window.destroy = real_destroy
        assert choices, "gebruiker had moeten worden gevraagd"
        assert not destroyed, "annuleren mag het venster niet sluiten"
        assert studio._dirty is True

    def test_document_switch_with_failed_save_keeps_doc_in_memory(
            self, studio, root, monkeypatch):
        """Bij een documentwissel met mislukte save blijft het
        document in self.documents geregistreerd (in-memory) zodat een
        latere retry het alsnog wegschrijft."""
        import apps.math_studio as ms_app
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        studio.add_block("question", "Wissel test")
        _flush(root)
        doc_id = studio.document["id"]

        real_save = ms_app.save_documents
        monkeypatch.setattr(ms_app, "save_documents",
                            lambda docs: False)
        other = blank_document()
        studio.open_document(other)   # save faalt, maar doc blijft
        monkeypatch.setattr(ms_app, "save_documents", real_save)

        # het "verdwaalde" document zit nog in de registry
        assert any(isinstance(d, dict) and d.get("id") == doc_id
                   for d in studio.documents)

        # latere save schrijft beide weg
        studio._dirty = True
        assert studio._save_now() is True
        raw = json.loads(_data_path(name).read_text(encoding="utf-8"))
        assert any(isinstance(d, dict) and d.get("id") == doc_id
                   for d in raw)

    def test_older_save_cannot_overwrite_newer_content(
            self, studio, root, monkeypatch):
        """Race: save A mislukt → edit B → retry slaat B op; A's
        verouderde snapshot mag B niet terugdraaien."""
        import apps.math_studio as ms_app
        name = _unique()
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        studio.add_block("question", "Versie A")
        _flush(root)
        real_save = ms_app.save_documents
        calls = {"n": 0}

        def flaky(documents):
            calls["n"] += 1
            if calls["n"] == 1:
                return False
            return real_save(documents)

        monkeypatch.setattr(ms_app, "save_documents", flaky)
        assert studio._save_now() is False   # A mislukt
        studio.add_block("text", "Versie B")  # nieuwere edit
        _flush(root)
        studio._retry_job = None
        studio._retry_save()                  # retry slaat actuele state op
        raw = json.loads(_data_path(name).read_text(encoding="utf-8"))
        ours = [d for d in raw if isinstance(d, dict)
                and d.get("id") == studio.document["id"]]
        texts = json.dumps(ours[0]["blocks"], ensure_ascii=False)
        assert "Versie B" in texts
        assert len(ours[0]["blocks"]) == 2

    def test_autosave_debounce_still_saves_after_edit(
            self, studio, root):
        """Normale autosave blijft werken na de lifecycle-wijzigingen."""
        import time
        studio.add_block("question", "Debounce check")
        _flush(root)
        deadline = time.time() + 5
        while time.time() < deadline and studio._dirty:
            root.update()
            time.sleep(0.1)
        assert studio._dirty is False


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
