"""Targeted regression tests for the MARWANA CHAT QA audit.

Covers the non-GUI fixes made during the audit:
- _sanitize_messages robustness (bad active_variant, model_message, attachments)
- Attachment names preserved in HTML/TXT/MD exports
- Session ordering, archive/favorite filters, pinned-first sort
- date_category boundaries and cleanup_empty_sessions
- duplicate_session independence
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.chat_sessions as cs
from apps.marwana_chat import _read_text_file, MAX_FILE_SIZE


def _use_temp_sessions(tmpdir: str):
    cs.AI_LAB_DIR = Path(tmpdir)
    cs.SESSIONS_FILE = cs.AI_LAB_DIR / "sessions.json"
    cs.CHAT_FILE = cs.AI_LAB_DIR / "legacy.json"
    cs._read_cache["key"] = None
    cs._read_cache["data"] = None


def _restore_sessions(orig):
    cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE = orig
    cs._read_cache["key"] = None
    cs._read_cache["data"] = None


def test_sanitize_robustness():
    print("--- sanitize: active_variant/model_message/attachments ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        orig = (cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE)
        try:
            _use_temp_sessions(tmpdir)
            sess = cs.new_session("sanitize")
            sess["messages"] = [
                {"role": "user", "content": " hoi ", "attachments": ["a.py", 123],
                 "model_message": "[Bijlage: a.py]\n```py\ncode\n```\nhoi",
                 "variants": ["v1"], "active_variant": "geen-getal",
                 "unknown_field": "moet-verdwijnen"},
                {"role": "assistant", "content": "antwoord", "reactions": ["👍"],
                 "favorite": True, "active_variant": 2},
                {"role": "system", "content": "genegeerd"},
                {"role": "user"},  # geen content -> genegeerd
            ]
            saved = cs.save_session(sess)
            msgs = saved["messages"]
            assert len(msgs) == 2, f"verwacht 2 records, kreeg {len(msgs)}"
            u, a = msgs
            assert u["content"] == " hoi "  # content wordt niet gestript door sanitize
            assert u["attachments"] == ["a.py", "123"]
            assert u["model_message"].startswith("[Bijlage:")
            assert u["variants"] == ["v1"]
            assert u["active_variant"] == 0  # ongeldige waarde -> 0, geen crash
            assert "unknown_field" not in u
            assert a["reactions"] == ["👍"] and a["favorite"] is True
            # Round-trip via disk
            loaded = cs.get_session(sess["id"])
            assert loaded["messages"][0]["model_message"] == u["model_message"]
        finally:
            _restore_sessions(orig)
    print("sanitize tests passed")


def test_exports_include_attachments():
    print("--- exports: bijlage-namen in html/txt/md ---")
    session = {
        "id": "exp-att",
        "title": "Bijlage test",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "messages": [
            {"role": "user", "content": "Bekijk dit bestand",
             "attachments": ["script.py", "data.csv"], "at": "2025-01-01T10:00:00+00:00"},
            {"role": "assistant", "content": "Ziet er goed uit.", "at": "2025-01-01T10:01:00+00:00"},
        ],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html = cs.export_session_advanced(session, tmp / "t.html", format_type="html").read_text(encoding="utf-8")
        assert "script.py" in html and "data.csv" in html and "atts" in html
        txt = cs.export_session_advanced(session, tmp / "t.txt", format_type="txt").read_text(encoding="utf-8")
        assert "📎 script.py, data.csv" in txt
        md = cs.export_session_advanced(session, tmp / "t.md", format_type="markdown").read_text(encoding="utf-8")
        assert "📎 script.py, data.csv" in md
        # Bericht zónder bijlagen krijgt geen 📎-regel
        plain = {**session, "messages": [{"role": "user", "content": "Hallo", "at": "2025-01-01T10:00:00+00:00"}]}
        md2 = cs.export_session_advanced(plain, tmp / "p.md", format_type="markdown").read_text(encoding="utf-8")
        assert "📎" not in md2
    print("export attachment tests passed")


def test_session_ordering_and_filters():
    print("--- sessions(): sort, archive, favorites, query ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        orig = (cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE)
        try:
            _use_temp_sessions(tmpdir)
            old = cs.new_session("Oud")
            old["updated_at"] = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
            cs.save_session(old)
            new = cs.new_session("Nieuw")
            new["messages"] = [{"role": "user", "content": "uniekzoekwoord hagedis"}]
            cs.save_session(new)
            pinned = cs.new_session("Vastgezet")
            cs.pin_session(pinned["id"], True)
            arch = cs.new_session("Gearchiveerd")
            cs.archive_session(arch["id"], True)
            fav = cs.new_session("Favoriet")
            cs.pin_session(fav["id"], False)
            fav["favorite"] = True
            cs.save_session(fav)

            all_s = cs.sessions()
            # pinned_first: beide gepinde sessies bovenaan
            assert all_s[0]["id"] in {pinned["id"], fav["id"]} or all_s[0].get("pinned") or all_s[0].get("favorite")
            ids = [s["id"] for s in all_s]
            assert arch["id"] not in ids  # archived uitgesloten
            assert pinned["id"] in ids
            inc = cs.sessions(include_archived=True)
            assert arch["id"] in [s["id"] for s in inc]
            only_fav = cs.sessions(favorites_only=True)
            assert all(s.get("favorite") for s in only_fav) and len(only_fav) == 1
            found = cs.sessions(query="hagedis")
            assert len(found) == 1 and found[0]["id"] == new["id"]
            found_title = cs.sessions(query="archief")
            assert len(found_title) == 0  # archived titels niet in default view
        finally:
            _restore_sessions(orig)
    print("session ordering/filter tests passed")


def test_date_category_and_cleanup():
    print("--- date_category + cleanup_empty_sessions ---")
    now = datetime.now(timezone.utc)
    assert cs.date_category(now.isoformat()) == "Vandaag"
    assert cs.date_category((now - timedelta(days=1)).isoformat()) == "Gisteren"
    assert cs.date_category((now - timedelta(days=3)).isoformat()) == "Deze week"
    assert cs.date_category((now - timedelta(days=15)).isoformat()) == "Deze maand"
    assert cs.date_category((now - timedelta(days=60)).isoformat()) == "Eerder"
    assert cs.date_category("onzin") == "Eerder"
    # Toekomst -> Vandaag (diff <= 0)
    assert cs.date_category((now + timedelta(days=2)).isoformat()) == "Vandaag"

    with tempfile.TemporaryDirectory() as tmpdir:
        orig = (cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE)
        try:
            _use_temp_sessions(tmpdir)
            empty = cs.new_session("Leeg")
            full = cs.new_session("Vol")
            full["messages"] = [{"role": "user", "content": "x"}]
            cs.save_session(full)
            cleaned = cs.cleanup_empty_sessions()
            assert cleaned == 1
            assert cs.get_session(empty["id"]) is None
            assert cs.get_session(full["id"]) is not None
        finally:
            _restore_sessions(orig)
    print("date_category/cleanup tests passed")


def test_duplicate_and_preview():
    print("--- duplicate_session + session_preview ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        orig = (cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE)
        try:
            _use_temp_sessions(tmpdir)
            sess = cs.new_session("Origineel")
            sess["messages"] = [{"role": "user", "content": "eerste vraag\ntweede regel"},
                                {"role": "assistant", "content": "antwoord"}]
            sess = cs.save_session(sess)
            dup = cs.duplicate_session(sess["id"])
            assert dup["id"] != sess["id"]
            assert "(kopie)" in dup["title"]
            assert len(dup["messages"]) == 2
            # preview: snippet uit laatste bericht, single-line
            prev = cs.session_preview(dup)
            assert prev["message_count"] == 2
            assert "antwoord" in prev["last_snippet"]
            assert "\n" not in prev["last_snippet"]
            # duplicate van onbestaande -> None
            assert cs.duplicate_session("bestaat-niet") is None
        finally:
            _restore_sessions(orig)
    print("duplicate/preview tests passed")


def test_read_text_file_limits():
    print("--- _read_text_file limieten ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        small = tmp / "small.txt"
        small.write_text("hello", encoding="utf-8")
        assert _read_text_file(small) == "hello"
        big = tmp / "big.txt"
        big.write_bytes(b"x" * (MAX_FILE_SIZE + 10))
        out = _read_text_file(big)
        assert "te groot" in out
        missing = _read_text_file(tmp / "weg.txt")
        assert "Kan bestand niet lezen" in missing or missing is None
    print("file read tests passed")


def main():
    print("=" * 50)
    print("MARWANA CHAT QA REGRESSION TESTS")
    print("=" * 50)
    test_sanitize_robustness()
    test_exports_include_attachments()
    test_session_ordering_and_filters()
    test_date_category_and_cleanup()
    test_duplicate_and_preview()
    test_read_text_file_limits()
    print("=" * 50)
    print("ALLE CHAT-QA TESTS GESLAAGD")
    print("=" * 50)


if __name__ == "__main__":
    main()
