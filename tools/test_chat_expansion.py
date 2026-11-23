"""Comprehensive test suite for MARWANA CHAT Fase 6 feature expansion.

Tests:
1. Chat management: delete, empty cleanup, archive, pin, duplicate, date groups, previews
2. Mathematical rendering: 2D fractions, roots, powers, integrals, matrices, cases, limits
3. Emoji & code: categories, unicode preservation, supported file attachments
4. Personalization: themes, config persistence
5. Export & Import: JSON, HTML, Markdown, TXT
"""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.chat_sessions as cs
from ui.chat_formatting import find_inline_fractions, latex_to_readable
from apps.marwana_chat import THEMES, EMOJI_CATEGORIES, DEFAULT_SHORTCUTS, SUPPORTED_FILE_TYPES, _read_text_file
from core.config import load_config, save_config


def test_session_management():
    print("--- Test 1: Chatbeheer & Sessie-operaties ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        orig_dir, orig_file, orig_legacy = cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE
        try:
            cs.AI_LAB_DIR = Path(tmpdir)
            cs.SESSIONS_FILE = cs.AI_LAB_DIR / "sessions.json"
            cs.CHAT_FILE = cs.AI_LAB_DIR / "legacy.json"

            # 1a. Aanmaken en opslaan
            sess = cs.new_session("Wiskunde H1")
            assert sess["id"] and sess["title"] == "Wiskunde H1"
            assert not sess["pinned"] and not sess["archived"]
            # Een nieuw, nog leeg gesprek is direct een opgeslagen document.
            assert cs.get_session(sess["id"]) is not None
            assert any(item["id"] == sess["id"] for item in cs.sessions())

            # 1b. Berichten toevoegen
            sess["messages"] = [
                {"role": "user", "content": "Wat is een integraal?"},
                {"role": "assistant", "content": "Een integraal berekent de oppervlakte onder een kromme."}
            ]
            sess = cs.save_session(sess)
            assert len(sess["messages"]) == 2

            # 1c. Preview & Datumgroepen
            prev = cs.session_preview(sess)
            assert prev["message_count"] == 2
            assert "oppervlakte" in prev["last_snippet"]
            assert prev["category"] == "Vandaag"

            # 1d. Vastzetten (Pinning)
            cs.pin_session(sess["id"], True)
            assert cs.get_session(sess["id"])["pinned"] is True
            cs.pin_session(sess["id"], False)
            assert cs.get_session(sess["id"])["pinned"] is False

            # 1e. Archiveren
            cs.archive_session(sess["id"], True)
            assert cs.get_session(sess["id"])["archived"] is True
            # Default sessions() excludes archived
            assert len(cs.sessions(include_archived=False)) == 0
            assert len(cs.sessions(include_archived=True)) == 1
            cs.archive_session(sess["id"], False)
            assert len(cs.sessions(include_archived=False)) == 1

            # 1f. Dupliceren
            dup = cs.duplicate_session(sess["id"])
            assert dup is not None
            assert dup["id"] != sess["id"]
            assert "(kopie)" in dup["title"]
            assert len(dup["messages"]) == 2

            # 1g. Zoeken op inhoud
            found = cs.sessions(query="kromme")
            assert len(found) >= 1

            # 1h. Automatisch opruimen van lege chats
            empty1 = cs.new_session("Leeg 1")
            empty2 = cs.new_session("Leeg 2")
            assert len(cs.sessions()) >= 4
            # Clean up empty sessions, excluding empty2 as active draft
            cleaned = cs.cleanup_empty_sessions(exclude_id=empty2["id"])
            assert cleaned >= 1
            assert cs.get_session(empty1["id"]) is None
            assert cs.get_session(empty2["id"]) is not None
            # Clean up all empty
            cleaned_all = cs.cleanup_empty_sessions(exclude_id=None)
            assert cs.get_session(empty2["id"]) is None

            # 1i. Verwijderen
            assert cs.delete_session(sess["id"])
            assert cs.get_session(sess["id"]) is None
            assert cs.delete_session(dup["id"])

        finally:
            cs.AI_LAB_DIR, cs.SESSIONS_FILE, cs.CHAT_FILE = orig_dir, orig_file, orig_legacy
    print("✓ Chatbeheer tests geslaagd!")


def test_mathematical_rendering():
    print("--- Test 2: Wiskundeweergave (geen zichtbare LaTeX) ---")
    # 2a. Breuken: 2D display vs inline
    display_frac = latex_to_readable(r"\frac{a+b}{c}", is_display=True)
    assert "─" in display_frac and "a+b" in display_frac and "c" in display_frac

    inline_half = latex_to_readable(r"\frac{1}{2}", is_display=False)
    assert inline_half == "½"

    inline_frac = latex_to_readable(r"\frac{x+1}{x-1}", is_display=False)
    assert "⁄" in inline_frac

    # 2a2. Veilige herkenning van gewone, inline breuknotatie.
    assert find_inline_fractions("Bereken: 1/2 + 3/4 = 5/4") == [("1", "2"), ("3", "4"), ("5", "4")]
    assert find_inline_fractions("(x+1)/2 en (a+b)/(c+d)") == [("(x+1)", "2"), ("(a+b)", "(c+d)")]
    assert find_inline_fractions("https://voorbeeld.nl/a/b") == []

    # 2b. Machten & Subscripts
    assert "x²" in latex_to_readable(r"x^2")
    assert "x¹⁰" in latex_to_readable(r"x^{10}")
    assert "a₁" in latex_to_readable(r"a_1")
    assert "xₙ₊₁" in latex_to_readable(r"x_{n+1}")

    # 2c. Wortels
    assert "√(x)" in latex_to_readable(r"\sqrt{x}")
    assert "√(b² - 4ac)" in latex_to_readable(r"\sqrt{b^2 - 4ac}")
    assert "³√(8)" in latex_to_readable(r"\sqrt[3]{8}")

    # 2d. Integralen & Sommaties
    int_res = latex_to_readable(r"\int_0^3 x^2 \, dx = 9")
    assert "∫[0 → 3]" in int_res and "x²" in int_res
    sum_res = latex_to_readable(r"\sum_{i=1}^n i")
    assert "∑" in sum_res

    # 2e. Matrices (2D weergave met haken)
    mat_res = latex_to_readable(r"\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}", is_display=True)
    assert "⎛" in mat_res and "⎝" in mat_res

    box_mat = latex_to_readable(r"\begin{bmatrix} a & b \\ c & d \end{bmatrix}", is_display=True)
    assert "⎡" in box_mat and "⎣" in box_mat

    # 2f. Stelsels van vergelijkingen (cases)
    cases_res = latex_to_readable(r"\begin{cases} 2x + y = 5 \\ x - y = 1 \end{cases}", is_display=True)
    assert "⎧" in cases_res and "⎩" in cases_res

    # 2g. Limieten & Grieks
    lim_res = latex_to_readable(r"\lim_{x \to 0}")
    assert "lim[x → 0]" in lim_res
    greek_res = latex_to_readable(r"\alpha + \beta = \pi")
    assert "α + β = π" in greek_res

    # 2h. Vectoren
    vec_res = latex_to_readable(r"\vec{v}")
    assert "v⃗" in vec_res

    print("✓ Wiskundeweergave tests geslaagd!")


def test_emoji_and_files():
    print("--- Test 3: Emoji en Bestandsbijlagen ---")
    assert len(EMOJI_CATEGORIES) >= 6
    assert "Smileys" in EMOJI_CATEGORIES
    assert "Wiskunde" in EMOJI_CATEGORIES
    assert "➕" in EMOJI_CATEGORIES["Wiskunde"]

    # File types
    assert ".py" in SUPPORTED_FILE_TYPES
    assert ".json" in SUPPORTED_FILE_TYPES
    assert ".md" in SUPPORTED_FILE_TYPES
    assert ".csv" in SUPPORTED_FILE_TYPES

    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", encoding="utf-8", delete=False) as f:
        f.write("def test():\n    return 42\n")
        f.flush()
        content = _read_text_file(Path(f.name))
        assert "def test():" in content

    print("✓ Emoji en Bestandsbijlagen tests geslaagd!")


def test_themes_and_personalization():
    print("--- Test 4: Thema's en Personalisatie ---")
    for key in ["scientific_dark", "midnight", "graphite", "high_contrast"]:
        assert key in THEMES
        th = THEMES[key]
        assert "bg" in th and "accent" in th and "text" in th

    cfg = load_config()
    assert "chat" in cfg
    assert "theme" in cfg["chat"]
    assert "font_size" in cfg["chat"]
    print("✓ Thema's en personalisatie tests geslaagd!")


def test_export_import():
    print("--- Test 5: Export en Import (Markdown, TXT, JSON, HTML) ---")
    session = {
        "id": "exp-123",
        "title": "Quantum Fysica",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "messages": [
            {"role": "user", "content": "Wat is kwantummechanica?"},
            {"role": "assistant", "content": "Kwantummechanica beschrijft het gedrag van materie op atomaire schaal:\n$$E = h\\nu$$"}
        ]
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        # JSON
        json_path = cs.export_session_advanced(session, tmp / "test.json", format_type="json")
        assert json_path.exists()
        loaded = json.loads(json_path.read_text(encoding="utf-8"))
        assert loaded["title"] == "Quantum Fysica"
        assert len(loaded["messages"]) == 2

        # HTML
        html_path = cs.export_session_advanced(session, tmp / "test.html", format_type="html")
        assert html_path.exists()
        html_text = html_path.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in html_text
        assert "Quantum Fysica" in html_text
        assert "Kwantummechanica" in html_text

        # TXT
        txt_path = cs.export_session_advanced(session, tmp / "test.txt", format_type="txt")
        assert txt_path.exists()
        assert "Jij [" in txt_path.read_text(encoding="utf-8")

        # MD
        md_path = cs.export_session_advanced(session, tmp / "test.md", format_type="markdown")
        assert md_path.exists()
        assert "# Quantum Fysica" in md_path.read_text(encoding="utf-8")

        # Import
        orig_dir, orig_file = cs.AI_LAB_DIR, cs.SESSIONS_FILE
        try:
            cs.AI_LAB_DIR = tmp
            cs.SESSIONS_FILE = tmp / "sessions.json"
            cs.CHAT_FILE = tmp / "legacy.json"

            imported = cs.import_session(json_path)
            assert imported["title"] == "Quantum Fysica"
            assert len(imported["messages"]) == 2
        finally:
            cs.AI_LAB_DIR, cs.SESSIONS_FILE = orig_dir, orig_file

    print("✓ Export en Import tests geslaagd!")


def main():
    print("==================================================")
    print("START MARWANA CHAT FASE 6 COMPREHENSIVE TEST SUITE")
    print("==================================================")
    test_session_management()
    test_mathematical_rendering()
    test_emoji_and_files()
    test_themes_and_personalization()
    test_export_import()
    print("==================================================")
    print("ALLE FASE 6 TESTS ZIJN SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
