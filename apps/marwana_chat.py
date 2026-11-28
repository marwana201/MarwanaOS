"""MARWANA CHAT — Professional, feature-rich local conversation interface for MarwanaOS.

Fase 6 rewrite: chat management, math rendering, syntax highlighting, emoji,
file attachments, settings panel, keyboard shortcuts, and full personalization.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
import customtkinter as ctk

from core.ai_lab import (available_model_modes, latest_chat_diagnostics, ollama_chat_stream,
                         ollama_status, resolve_model_mode)
from core.chat_sessions import (archive_session, cleanup_empty_sessions, delete_session,
                                delete_sessions, duplicate_session, export_session_advanced,
                                get_session, import_session, new_session, pin_session,
                                save_session, session_preview, sessions)
from core.config import load_config, save_config
from core.window_manager import register_window
from ui.chat_formatting import configure_tags, render_messages, render_transcript
from ui.design import NAVY, PANEL, PANEL_ACTIVE, CYAN, TEXT, MUTED, primary

# ─── Theme Definitions ───────────────────────────────────────────────────────

THEMES = {
    "scientific_dark": {
        "label": "Scientific Dark",
        "bg": "#070B12", "sidebar": "#0A1018", "header": "#0D1520", "chat_bg": "#080E16",
        "input_bg": PANEL, "accent": CYAN, "text": TEXT, "muted": MUTED,
        "user_msg_bg": "#10202E", "ai_msg_bg": "#0C1622", "selected": PANEL_ACTIVE,
    },
    "midnight": {
        "label": "Midnight",
        "bg": "#0A0A14", "sidebar": "#0E0E1C", "header": "#12122A", "chat_bg": "#08081A",
        "input_bg": "#161630", "accent": "#7B8CFF", "text": "#E6E6F0", "muted": "#7A7A9E",
        "user_msg_bg": "#111128", "ai_msg_bg": "#0C0C1E", "selected": "#1E1E3C",
    },
    "graphite": {
        "label": "Graphite",
        "bg": "#1A1A1A", "sidebar": "#212121", "header": "#262626", "chat_bg": "#181818",
        "input_bg": "#2A2A2A", "accent": "#8ECAE6", "text": "#E8E8E8", "muted": "#888888",
        "user_msg_bg": "#222222", "ai_msg_bg": "#1E1E1E", "selected": "#333333",
    },
    "high_contrast": {
        "label": "Hoog Contrast",
        "bg": "#000000", "sidebar": "#0A0A0A", "header": "#111111", "chat_bg": "#000000",
        "input_bg": "#1A1A1A", "accent": "#00FF88", "text": "#FFFFFF", "muted": "#AAAAAA",
        "user_msg_bg": "#0D0D0D", "ai_msg_bg": "#050505", "selected": "#1A1A1A",
    },
}

# ─── Common Emoji Categories ────────────────────────────────────────────────

EMOJI_CATEGORIES = {
    "Smileys": ["😀", "😂", "🤣", "😊", "😇", "🙂", "😉", "😍", "🤩", "😎", "🤔", "🤗", "😏", "😢", "😭", "😤", "🤯", "🥳", "😴", "🤮"],
    "Gebaren": ["👍", "👎", "👏", "🙌", "🤝", "✌️", "🤞", "👋", "🖐️", "✊", "💪", "🙏", "👆", "👇", "👈", "👉", "🫡", "🫶", "🤙", "✍️"],
    "Harten": ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "💕", "💖", "💗", "💘", "💝", "❣️", "💔", "💟", "♥️", "🫀", "💞", "💓"],
    "Objecten": ["💻", "📱", "⌨️", "🖥️", "🖨️", "📂", "📁", "📊", "📈", "📉", "✏️", "📝", "📎", "🔗", "🔧", "⚙️", "🔬", "📐", "📏", "🧮"],
    "Wiskunde": ["➕", "➖", "✖️", "➗", "♾️", "📐", "📏", "🧮", "🔢", "🆚", "💯", "🔣", "⬆️", "⬇️", "⬅️", "➡️", "↗️", "↘️", "↙️", "↖️"],
    "Natuur": ["🌍", "🌙", "⭐", "🌟", "✨", "⚡", "🔥", "💧", "🌊", "🌈", "☀️", "🌤️", "⛈️", "❄️", "🍀", "🌸", "🌺", "🌻", "🌳", "🌲"],
    "Eten": ["☕", "🍕", "🍔", "🌮", "🍿", "🎂", "🍰", "🧁", "🍩", "🍫", "🍎", "🍊", "🍇", "🍓", "🥤", "🧃", "🍽️", "🥗", "🥐", "🧀"],
    "Activiteit": ["🎮", "🎯", "🏆", "🥇", "🎵", "🎶", "🎬", "📚", "🎨", "✈️", "🚀", "🏠", "🎓", "💡", "🔋", "📡", "🛡️", "⏰", "📅", "🗓️"],
}


# ─── Shortcuts Definition ────────────────────────────────────────────────────

DEFAULT_SHORTCUTS = {
    "new_chat": "<Control-n>",
    "search": "<Control-f>",
    "export": "<Control-Shift-S>",
    "clear_input": "<Control-BackSpace>",
    "stop": "<Escape>",
    "send": "<Control-Return>",
    "copy_answer": "<Control-Shift-C>",
    "regenerate": "<Control-r>",
    "settings": "<Control-comma>",
    "shortcuts_help": "<Control-slash>",
}


# ─── File Attachment Support ─────────────────────────────────────────────────

SUPPORTED_FILE_TYPES = {
    ".txt": "Tekstbestand",
    ".md": "Markdown",
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".json": "JSON",
    ".csv": "CSV",
    ".xml": "XML",
    ".html": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".ini": "INI",
    ".log": "Log",
    ".cfg": "Config",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"}
MAX_FILE_SIZE = 512 * 1024  # 512 KB text read limit
MAX_TOTAL_ATTACHMENT_CHARS = 200_000  # safeguard for the model context window
COMPACT_MIN_UNCOVERED = 8    # uncovered messages before compaction triggers
COMPACT_KEEP_RECENT = 6      # tail messages always kept verbatim
COMPACT_MAX_SOURCE_CHARS = 14_000

REACTION_EMOJIS = ["👍", "❤️", "😂", "🤔", "🙏", "🔥"]
MAX_REACTIONS = 3

PROMPT_TEMPLATES = [
    ("💡 Leg uit", "Leg dit stap voor stap uit."),
    ("📝 Vat samen", "Vat het voorgaande samen in een paar bullets."),
    ("🔍 Diepgaarder", "Vertel me er meer over, met de belangrijkste details."),
    ("🐛 Check code", "Check deze code op fouten en verbeterpunten."),
    ("✨ Korter", "Vat dit korter en bondiger samen."),
    ("🌍 Vertaal", "Vertaal dit naar het Engels."),
    ("📚 Lesontwerp", "Ontwerp een les over dit onderwerp: toetsbaar doel, opbouw, werkvormen, differentiatie en evaluatie."),
    ("📝 Toets", "Maak een toets over dit onderwerp: blueprint, opgaven met punten, nakijkmodel en beoordelingsrubric."),
    ("🎯 Oefening", "Geef 10 opgaven op het gevraagde niveau over dit onderwerp, oplopend in moeilijkheid, mét uitwerking."),
    ("🎫 Exit-ticket", "Ontwerp een exit-ticket (3 vragen) om te checken of de klas het zojuist behandelde onderwerp beheerst."),
    ("📅 Examen 2029", "Leg uit wat er verandert in dit examenonderwerp met de nieuwe examenprogramma's (invoering 2029-2030)."),
]

# Patterns that suggest the user is correcting or doubting the previous answer.
CORRECTION_HINTS = (
    "fout", "onjuist", "klopt niet", "niet juist", "verkeerd", "herbereken",
    "controleer", "betwijfel", "weet je zeker", "dat is niet", "nee,",
)

RETRIEVAL_STOPWORDS = frozenset({
    "de", "het", "een", "en", "of", "te", "dat", "die", "in", "op", "is",
    "zijn", "was", "waren", "voor", "met", "aan", "om", "je", "jij", "ik",
    "hij", "zij", "we", "niet", "ook", "maar", "als", "dan", "wat", "wie",
    "hoe", "waar", "wanneer", "waarom", "kan", "zal", "zou", "moet", "heb",
    "hebt", "heeft", "had", "uit", "over", "naar", "door", "bij", "tot",
    "van", "af", "zo", "wel", "nog", "al", "er", "hier", "daar", "deze",
    "dit", "nu", "ook", "mij", "mijn", "jouw", "hun", "ons", "the", "and",
    "for", "are", "was", "with", "this", "that", "from", "have", "has",
    "you", "your", "can", "will", "would", "should", "not", "all", "any",
    "some", "what", "when", "where", "which", "who", "how", "why", "about",
})
RETRIEVAL_MAX_CHARS = 1200


def _looks_like_correction(text: str) -> bool:
    lowered = text.casefold()
    return any(hint in lowered for hint in CORRECTION_HINTS)


def _last_assistant_exists(messages) -> bool:
    return bool(messages) and messages[-1].get("role") == "assistant"


def _read_text_file(path: Path) -> str | None:
    """Safely read text content from a supported file."""
    try:
        if path.stat().st_size > MAX_FILE_SIZE:
            return f"[Bestand te groot: {path.stat().st_size:,} bytes — maximaal {MAX_FILE_SIZE:,} bytes]"
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"[Kan bestand niet lezen: {e}]"


# ═══════════════════════════════════════════════════════════════════════════════
# QUALITY REPORT — display model (Fase 5B.8B)
# Pure functions over the persisted QualityReport dict — no Tk, fully
# testable headless and robust against old/partial session data.
# ═══════════════════════════════════════════════════════════════════════════════

_ANSWER_TYPE_NL = {
    "lesson_plan": "Lesplan",
    "worked_math": "Uitgewerkte wiskunde",
    "explanation": "Uitleg",
    "general": "Algemene vraag",
}
_OVERALL_NL = {
    "approved": "Goedgekeurd",
    "attention": "Aandachtspunten",
    "insufficient": "Gedeeltelijk gecontroleerd",
    "not_checked": "Niet gecontroleerd",
    "failed": "Controle mislukt",
}
_OVERALL_EXPLAIN = {
    "approved": "De uitgevoerde controles zijn geslaagd — geen absolute "
                "garantie voor de volledige inhoudelijke kwaliteit.",
    "attention": "Er zijn concrete aandachtspunten gevonden.",
    "insufficient": "Onvoldoende bewijs voor een volledig oordeel — "
                     "ontbrekend bewijs is geen bewezen fout.",
    "not_checked": "Er zijn geen controles uitgevoerd.",
    "failed": "De controle is technisch mislukt.",
}
_MATH_NL = {
    "verified": "Geverifieerd",
    "incorrect": "Fout gevonden",
    "unsupported": "Buiten bereik van de controle",
    "failed": "Controle mislukt",
    "not_checked": "Niet gecontroleerd",
}
# Fase 6.6: task-metadata labels (classifications, never judgements)
_TASK_INTENT_NL = {
    "lesson_plan_create": "lesplan maken",
    "lesson_plan_review": "lesplan beoordelen",
    "lesson_plan_grade": "lesplan becijferen",
    "lesson_plan_improve": "lesplan verbeteren",
    "math_calculation": "wiskundige berekening",
    "math_explanation": "wiskundige uitleg",
    "general_question": "algemene vraag",
}
_TASK_RESPONSE_NL = {
    "lesson_plan": "lesplan",
    "didactic_review": "didactische beoordeling",
    "grade_report": "cijferbeoordeling",
    "improvement_proposal": "verbeteringsvoorstel",
    "worked_math": "uitgewerkte berekening",
    "general_explanation": "algemene uitleg",
}
_TASK_CONF_NL = {"high": "hoog", "medium": "gemiddeld", "low": "laag"}
_TASK_WARN_NL = {
    "response_type_mismatch": "Antwoordtype wijkt af van de gevraagde "
                               "taak — het antwoord is anders ingedeeld "
                               "dan de vraag suggereert.",
    "missing_referent": "Geen eenduidige bron in de conversatie "
                        "gevonden voor deze verwijzing.",
    "fallback_referent_kind": "De referentie is een tussenbericht "
                               "(bijv. een beoordeling), niet het "
                               "oorspronkelijke bronmateriaal.",
    "combined_intent": "De vraag combineerde meerdere handelingen; "
                       "alleen de eerste is als hoofddoel geregistreerd.",
    "low_intent_confidence": "De herkende taak is onzeker.",
    "low_response_confidence": "De indeling van het antwoord is onzeker.",
    "unknown_intent": "De gebruikersintentie kon niet betrouwbaar "
                      "worden herkend.",
    "unknown_response_type": "Het antwoordtype kon niet betrouwbaar "
                              "worden herkend.",
}
_STRUCT_STATE_NL = {
    "present": "Aanwezig",
    "missing": "Ontbreekt",
    "insufficient": "Onvoldoende",
    "not_applicable": "Niet van toepassing",
    "unknown": "Onbekend",
}
_DIDACTIC_RESULT_NL = {"pass": "Voldoet", "fail": "Voldoet niet",
                       "unknown": "Onbekend"}
_STRUCTURE_LABEL_NL = {
    "has_lesson_goal": "Lesdoel",
    "goal_testable": "Toetsbaarheid doel",
    "has_lesson_structure": "Lesopbouw",
    "goal_activity_link": "Doel-activiteit-koppeling",
    "has_differentiation": "Differentiering",
    "has_formative_evaluation": "Formatieve evaluatie",
    "has_summative_evaluation": "Summatieve evaluatie",
    "time_planning": "Tijdsindeling",
    "materials_prerequisites": "Materialen/voorkennis",
    "_error": "Fout in structurele controle",
}
_RULE_LABEL_NL = {
    "goal_observability": "Observeerbaarheid doel",
    "activity_goal_overlap": "Doel-activiteit-overlap",
    "eval_matches_goal": "Evaluatie past bij doel",
    "differentiation_substance": "Inhoudelijke differentiatie",
    "time_realism": "Tijdrealiteit",
    "contradiction_check": "Tegenstrijdigheden",
    "_error": "Fout in didactische controle",
}
_AI_CRITERIA_NL = {
    "doel_toetsbaar": "Toetsbaar doel",
    "doel_activiteit": "Doel-activiteit-aansluiting",
    "lesopbouw": "Lesopbouw",
    "werkvormen": "Werkvormen",
    "differentiering": "Differentiering",
    "formatieve_evaluatie": "Formatieve evaluatie",
    "summatieve_evaluatie": "Summatieve evaluatie",
    "tijdsindeling": "Tijdsindeling",
}
_AI_VALUE_NL = {"pass": "Voldoet", "warn": "Aandacht", "fail": "Voldoet niet",
                "unknown": "Onbekend"}
_AI_VERDICT_NL = {"approved": "Goedgekeurd", "attention": "Aandachtspunten",
                  "insufficient": "Onvoldoende", "failed": "Mislukt"}

_TONE_COLOR = {"": None, "muted": "muted", "good": "good",
               "warn": "warn", "bad": "bad", "cyan": "cyan"}


def _tone_for_status(status: str, kind: str = "") -> str:
    """Map a check status to a display tone."""
    good = {"verified", "present", "pass", "approved", "supported"}
    bad = {"incorrect", "missing", "fail", "failed", "insufficient"}
    warn = {"attention", "unsupported", "unknown"}
    if status in good:
        return "good"
    if status in bad:
        return "bad" if status != "insufficient" else "warn"
    if status in warn:
        return "warn" if status != "unsupported" else "muted"
    return ""


def _fmt_seconds(value) -> str:
    try:
        return f"{float(value):.1f}s".replace(".", ",")
    except (TypeError, ValueError):
        return ""


def _quality_ai_review_status(q: dict) -> tuple[str, str]:
    """Infer the technical AI-review status from persisted data only.

    Returns (label, tone). Never invents a cause the data doesn't carry.
    """
    review = q.get("ai_review")
    timings = q.get("timings") or {}
    review_s = timings.get("review_s")
    suffix = f" ({_fmt_seconds(review_s)})" if review_s is not None else ""
    if isinstance(review, dict) and review:
        err = str(review.get("error") or "")
        if review.get("ok") is False or err:
            low = err.casefold()
            if "time" in low or "timeout" in low:
                return f"AI-review: timeout{suffix}", "warn"
            return "AI-review: technische fout" + (
                f" — {err[:120]}" if err else "") + suffix, "bad"
        if review.get("verdict") or review.get("criteria") is not None:
            verdict = _AI_VERDICT_NL.get(str(review.get("verdict", "")),
                                         str(review.get("verdict", "?")))
            label = f"AI-review voltooid — {verdict}{suffix}"
            if not review.get("criteria"):
                label += " (onvolledige uitvoer)"
            return label, "good" if review.get("verdict") == "approved" else "warn"
    # No review data at all.
    if q.get("answer_type") == "lesson_plan":
        return "AI-review: niet uitgevoerd" + suffix, "muted"
    return "AI-review: niet van toepassing (geen lesplan)", "muted"


def _quality_error_status(q: dict) -> str | None:
    """Classify report.error into a technical status label."""
    err = str(q.get("error") or "")
    if not err:
        return None
    low = err.casefold()
    if "geannuleerd" in low or "geannulleerd" in low:
        return "Geannuleerd door gebruiker"
    if low.startswith("verbetering"):
        return f"Verbetering: {err[:160]}"
    return f"Technische fout: {err[:160]}"


def _quality_report_model(q) -> list[dict]:
    """Build the display model for the quality report popup.

    ``q`` is the persisted ``msg["quality"]`` dict (or a QualityReport —
    both supported). Returns a list of sections:
    ``{"title": str, "rows": [(label, text, tone)]}`` where tone is one of
    "", "muted", "good", "warn", "bad", "cyan". Pure data — rendering is
    the caller's job. Never raises on missing/old fields.
    """
    if not isinstance(q, dict):
        try:
            q = q.to_dict() if q is not None else {}
        except Exception:
            q = {}
    q = q or {}
    timings = q.get("timings") or {}
    if not isinstance(timings, dict):
        timings = {}
    sections: list[dict] = []

    # ---- A. Algemen ----------------------------------------------------
    overall = str(q.get("overall_status") or "")
    overall_label = _OVERALL_NL.get(overall, overall or "Onbekend")
    overall_tone = _tone_for_status(overall) if overall else "muted"
    rows = [
        ("Antwoordtype",
         _ANSWER_TYPE_NL.get(str(q.get("answer_type") or ""),
                             str(q.get("answer_type") or "onbekend")), ""),
        ("Algemene status", overall_label, overall_tone),
    ]
    explain = _OVERALL_EXPLAIN.get(overall)
    if explain:
        rows.append(("Toelichting", explain, "muted"))
    try:
        cov = float(q.get("coverage") or 0.0)
    except (TypeError, ValueError):
        cov = 0.0
    if cov:
        rows.append(("Dekking", f"{round(cov * 100)}% van de controles had "
                                "een uitkomst", "muted"))
    try:
        conf = float(q.get("confidence") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    if conf:
        rows.append(("Confidence", f"{round(conf * 100)}%", "muted"))
    tech_ok = q.get("technical_ok", True)
    if tech_ok is False:
        rows.append(("Deterministische controles",
                     "Een controle liep tegen een fout — zie technische status",
                     "warn"))
    sections.append({"title": "Beoordeling", "rows": rows})

    # ---- B. Wiskundige controle ---------------------------------------
    math_status = str(q.get("math_status") or "not_checked")
    rows = [
        ("Status", _MATH_NL.get(math_status, math_status),
         _tone_for_status(math_status)),
    ]
    note = str(q.get("math_note") or "")
    if note:
        rows.append(("Toelichting", note[:400], "muted"))
    ms = timings.get("math_s")
    if ms is not None:
        rows.append(("Duur", _fmt_seconds(ms), "muted"))
    # Fase 5B.8C: per-claim results (persisted math_claims). Only shown
    # when the pipeline actually ran claim detection — never invented.
    claims = q.get("math_claims")
    claim_rows = 0
    if isinstance(claims, list):
        for c in claims:
            if not isinstance(c, dict):
                continue
            cstatus = str(c.get("status") or "")
            ctext = str(c.get("claim") or "")
            cdetail = str(c.get("detail") or "")
            if not ctext:
                continue
            cNL = {"verified": "Geverifieerd", "incorrect": "Onjuist",
                   "unverifiable": "Niet verifieerbaar"}.get(cstatus, cstatus or "Onbekend")
            ctone = {"verified": "good", "incorrect": "bad",
                     "unverifiable": "muted"}.get(cstatus, "")
            value = cNL + (f" — {cdetail[:140]}" if cdetail else "")
            rows.append((f"Claim {claim_rows + 1}", f"{ctext[:110]} → {value}", ctone))
            claim_rows += 1
    if claim_rows == 0 and str(q.get("answer_type") or "") in {
            "lesson_plan", "worked_math", "explanation"}:
        rows.append(("Claims", "Geen afzonderlijke verifieerbare claims "
                               "gevonden.", "muted"))
    sections.append({"title": "Wiskundige controle (deterministisch)",
                     "rows": rows})

    # ---- C. Structurele controle --------------------------------------
    structure = q.get("structure_checks")
    if isinstance(structure, dict) and structure:
        rows = []
        for cid, c in structure.items():
            if not isinstance(c, dict):
                continue
            state = str(c.get("state") or "unknown")
            detail = str(c.get("detail") or "")
            text = _STRUCT_STATE_NL.get(state, state)
            if detail:
                text += f" — {detail[:140]}"
            rows.append((_STRUCTURE_LABEL_NL.get(str(cid), str(cid)),
                         text, _tone_for_status(state)))
        sections.append({"title": "Structurele controle", "rows": rows})

    # ---- D. Didactische controle ---------------------------------------
    rules = q.get("didactic_checks")
    drows = []
    if isinstance(rules, dict) and rules:
        for rid, r in rules.items():
            if not isinstance(r, dict):
                continue
            result = str(r.get("result") or "unknown")
            evidence = str(r.get("evidence") or "")
            text = _DIDACTIC_RESULT_NL.get(result, result)
            if evidence:
                text += f" — {evidence[:140]}"
            drows.append((_RULE_LABEL_NL.get(str(rid), str(rid)),
                          text, _tone_for_status(result)))
    did_status = str(q.get("didactic_status") or "")
    if did_status and did_status != "not_checked":
        drows.insert(0, ("Samenvattende status",
                         _DIDACTIC_RESULT_NL.get(did_status, did_status)
                         if did_status in _DIDACTIC_RESULT_NL
                         else _OVERALL_NL.get(did_status, did_status),
                         _tone_for_status(did_status)))
    notes = q.get("didactic_notes") or []
    for n in notes[:5]:
        drows.append(("•", str(n)[:200], "muted"))
    criteria = q.get("didactic_criteria")
    if not (isinstance(criteria, dict) and criteria):
        # Older/partial reports may only carry the criteria inside
        # ai_review — same data, different persisted field.
        _ar = q.get("ai_review")
        if isinstance(_ar, dict):
            criteria = _ar.get("criteria")
    if isinstance(criteria, dict) and criteria:
        for key, val in criteria.items():
            drows.append((_AI_CRITERIA_NL.get(str(key), str(key)),
                          _AI_VALUE_NL.get(str(val), str(val)),
                          _tone_for_status(str(val))))
        try:
            dconf = float(q.get("didactic_confidence") or 0.0)
        except (TypeError, ValueError):
            dconf = 0.0
        if dconf:
            drows.append(("AI-confidence", f"{round(dconf * 100)}%", "muted"))
    if drows:
        sections.append({"title": "Didactische controle", "rows": drows})

    # ---- E. Technische status ------------------------------------------
    trows = []
    ai_label, ai_tone = _quality_ai_review_status(q)
    trows.append(("AI-review", ai_label, ai_tone))
    err_status = _quality_error_status(q)
    if err_status:
        tone = "muted" if "annuleerd" in err_status.casefold() else "warn"
        trows.append(("Foutstatus", err_status, tone))
    for key, label in (("deterministic_s", "Deterministische controles"),
                       ("review_s", "AI-review"), ("improve_s", "Verbetering"),
                       ("recheck_s", "Hercontrole"), ("total_s", "Totaal")):
        v = timings.get(key)
        if v is not None:
            trows.append((label, _fmt_seconds(v), "muted"))
    sections.append({"title": "Technische status", "rows": trows})

    # ---- F. Verbetering -------------------------------------------------
    improved = bool(q.get("improved"))
    rounds = int(q.get("rounds") or 0)
    vrows = []
    compare = None
    imp = q.get("improvement")
    if isinstance(imp, dict) and imp.get("decision"):
        # Fase 5B.8D: explicit attempt record — decision + reason + (for
        # rejected only) the proposed text, capped upstream.
        decision = str(imp.get("decision"))
        reason = str(imp.get("reason") or "")
        prop_text = imp.get("text")
        if decision == "accepted":
            vrows.append(("Resultaat", "Voorgestelde verbetering "
                                       "toegepast — het oorspronkelijke "
                                       "antwoord blijft beschikbaar via "
                                       "‹ ›", "good"))
        elif decision == "rejected":
            vrows.append(("Resultaat", "Voorgestelde verbetering "
                                       "afgewezen — origineel antwoord "
                                       "blijft actief", "warn"))
            if isinstance(prop_text, str) and prop_text.strip():
                compare = {"kind": "rejected",
                           "label": "Voorgestelde (niet-toegepaste) versie",
                           "text": prop_text,
                           "note": ("Deze tekst is alleen ter inzage — "
                                    "deze is NIET via ‹ › te selecteren.")}
        else:  # failed — technical, never a content verdict
            vrows.append(("Resultaat", "Verbeterpoging technisch "
                                       "mislukt — origineel antwoord "
                                       "ongewijzigd", "warn"))
        if reason:
            vrows.append(("Reden", reason[:300], "muted"))
        if imp.get("truncated"):
            vrows.append(("Let op", "Voorgestelde tekst is afgekapt "
                                    "weergegeven.", "muted"))
    elif improved:
        vrows.append(("Resultaat", "Verbeterde versie toegepast — het "
                                   "oorspronkelijke antwoord blijft "
                                   "herleidbaar via ‹ ›", "good"))
        inote = str(q.get("improvement_note") or "")
        if inote:
            vrows.append(("Reden", inote[:300], "muted"))
    elif rounds:
        vrows.append(("Resultaat", "Verbetering uitgevoerd maar niet "
                                   "toegepast", "warn"))
        inote = str(q.get("improvement_note") or "")
        if inote:
            vrows.append(("Reden", inote[:300], "muted"))
    elif str(q.get("improvement_note") or ""):
        vrows.append(("Resultaat", "Geen verbetering toegepast", "muted"))
        vrows.append(("Reden", str(q.get("improvement_note"))[:300],
                      "muted"))
    else:
        vrows.append(("Resultaat", "Geen verbetering nodig of "
                                   "uitgevoerd", "muted"))
    sec = {"title": "Verbetering", "rows": vrows}
    if compare:
        sec["compare"] = compare
    sections.append(sec)

    # ---- Fase 6.6: taakcontext & classificatie (collapsible, last) ----
    task = q.get("task")
    if isinstance(task, dict) and task:
        sections.append(_task_metadata_section(task))

    return sections


def _task_metadata_section(task: dict) -> dict:
    """Display model for QualityReport.task (Fase 6.4/6.5 metadata).

    Presentational labels only — classifications, never judgements.
    Missing/invalid fields are simply omitted; nothing is invented.
    """
    rows: list[tuple] = []

    def sval(key):
        v = task.get(key)
        return str(v).strip() if v is not None else ""

    intent = sval("intent")
    if intent:
        nl = _TASK_INTENT_NL.get(intent, intent)
        conf = _TASK_CONF_NL.get(sval("intent_confidence"), "")
        rows.append(("Taak", nl + (f" ({conf})" if conf else ""), ""))

    rtype = sval("response_type")
    if rtype:
        nl = _TASK_RESPONSE_NL.get(rtype, rtype)
        conf = _TASK_CONF_NL.get(sval("response_confidence"), "")
        rows.append(("Antwoordtype",
                     nl + (f" ({conf})" if conf else ""), ""))

    confs = []
    for key, label in (("intent_confidence", "intent"),
                       ("response_confidence", "antwoord"),
                       ("strategy_confidence", "strategie")):
        c = _TASK_CONF_NL.get(sval(key))
        if c:
            confs.append(f"{label}: {c}")
    if confs:
        rows.append(("Betrouwbaarheid", " · ".join(confs), "muted"))

    ref = task.get("referent")
    if isinstance(ref, dict):
        kind_nl = {"lesson_plan": "lesplan",
                   "didactic_review": "didactische beoordeling",
                   "grade_report": "cijferbeoordeling",
                   "improvement_proposal": "verbeteringsvoorstel",
                   "math_answer": "wiskundig antwoord"}.get(
                       str(ref.get("kind") or ""),
                       str(ref.get("kind") or "onbekend"))
        role_nl = {"user": "jouw bericht",
                   "assistant": "MARWANA AI-antwoord"}.get(
                       str(ref.get("role") or ""), "onbekend")
        rows.append(("Bronreferentie", f"{kind_nl} uit {role_nl}", "muted"))

    sec_intents = task.get("secondary_intents")
    sec_responses = task.get("secondary_response_types")
    extra = []
    if isinstance(sec_intents, (list, tuple)) and sec_intents:
        extra.append("intenties: " + ", ".join(
            _TASK_INTENT_NL.get(str(i), str(i)) for i in sec_intents[:4]))
    if isinstance(sec_responses, (list, tuple)) and sec_responses:
        extra.append("antwoordtypen: " + ", ".join(
            _TASK_RESPONSE_NL.get(str(r), str(r))
            for r in sec_responses[:4]))
    if extra:
        rows.append(("Aanvullend", " · ".join(extra), "muted"))

    warnings = task.get("strategy_warnings")
    if isinstance(warnings, (list, tuple)):
        for w in warnings[:6]:
            wnl = _TASK_WARN_NL.get(str(w))
            if wnl:
                rows.append(("Waarschuwing", wnl, "warn"))
            elif str(w).strip():
                rows.append(("Waarschuwing", str(w)[:200], "warn"))

    rows.append(("Toelichting",
                 "Classificaties zijn inschattingen van taak en antwoord, "
                 "geen kwaliteitslabels. Waarschuwingen zijn geen "
                 "inhoudelijke foutstatus; strategische controles zijn "
                 "nog niet uitgevoerd.", "muted"))
    return {"title": "Taakcontext en classificatie", "rows": rows,
            "collapsible": True}


# ═══════════════════════════════════════════════════════════════════════════════
# MARWANA CHAT — Main Class
# ═══════════════════════════════════════════════════════════════════════════════

class MarwanaChat:
    def __init__(self, app):
        self.app = app
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MARWANA CHAT")
        self.window.geometry("1200x780")
        self.window.minsize(860, 560)
        self.window.configure(fg_color=NAVY)
        register_window(self.window, "MARWANA CHAT")

        # State
        self.session = None
        self.sending = False
        self.cancel_event = None
        self.stream_queue = None
        self._poll_job = None
        self._answer = ""
        self._diagnostics = {}
        # Active-generation binding: which session owns the running stream.
        # Navigation is allowed mid-generation; all stream writes go to
        # _gen_sid, never to whatever chat happens to be displayed.
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments: list = []
        self._gen_model_message = None
        self._active_model = None
        self._attached_files: list[Path] = []
        self._multi_select_mode = False
        self._selected_session_ids: set[str] = set()
        self._show_archived = False
        self._sort_mode = "updated"  # updated, name, created
        self._theme_config = self._load_theme_config()
        self._pending_attachments: list[str] = []
        self._search_job = None
        self._popup_open = 0
        self._attachment_labels: list = []
        self._auto_title: str | None = None
        self._record_model_message: str | None = None
        self._pending_variants: list[str] = []

        # Build and initialize
        self._build()
        self._bind_shortcuts()
        self.refresh_runtime()
        self.create_session()

        self.window.protocol("WM_DELETE_WINDOW", self.close)

    # ─── Theme & Config ───────────────────────────────────────────────────

    def _load_theme_config(self) -> dict:
        cfg = load_config().get("chat", {})
        theme_name = cfg.get("theme", "scientific_dark")
        theme = THEMES.get(theme_name, THEMES["scientific_dark"])
        return {
            "font_family": cfg.get("font_family", "Segoe UI"),
            "font_size": cfg.get("font_size", 13),
            "code_font_size": cfg.get("code_font_size", 11),
            "show_timestamps": cfg.get("show_timestamps", True),
            "code_line_numbers": cfg.get("code_line_numbers", True),
            "compact_messages": cfg.get("compact_messages", False),
            "auto_scroll": cfg.get("auto_scroll", True),
            "confirm_delete": cfg.get("confirm_delete", True),
            "enter_sends": cfg.get("enter_sends", False),
            "math_rendering": cfg.get("math_rendering", True),
            "emoji_display": cfg.get("emoji_display", True),
            "show_diagnostics": cfg.get("show_diagnostics", True),
            **theme,
        }

    def _save_chat_config(self, **updates):
        config = load_config()
        config.setdefault("chat", {})
        config["chat"].update(updates)
        save_config(config)
        self._theme_config = self._load_theme_config()

    # ─── UI Build ─────────────────────────────────────────────────────────

    def _build(self):
        t = self._theme_config
        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=0, pady=0)

        # ── Left Sidebar ──
        self.sidebar = ctk.CTkFrame(body, width=260, fg_color=t["sidebar"], corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Sidebar top row
        sidebar_top = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=52)
        sidebar_top.pack(fill="x", padx=10, pady=(12, 4))
        primary(sidebar_top, "+ Nieuw gesprek", self.create_session, height=36).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(sidebar_top, text="⚙", width=36, height=36, fg_color="transparent",
                       hover_color=t["selected"], command=self._open_settings,
                       font=("Segoe UI", 16)).pack(side="right")

        # Search bar
        search_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        search_row.pack(fill="x", padx=10, pady=(2, 4))
        self.search = ctk.CTkEntry(search_row, placeholder_text="🔍 Zoeken...", height=32,
                                    fg_color=t["input_bg"], border_width=0)
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", self._on_search_key)

        # Sort/filter row
        filter_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        filter_row.pack(fill="x", padx=10, pady=(0, 4))
        self.sort_menu = ctk.CTkOptionMenu(filter_row, values=["Laatst bijgewerkt", "Naam A-Z", "Aangemaakt"],
                                            width=145, height=26, command=self._sort_changed,
                                            fg_color=t["input_bg"])
        self.sort_menu.pack(side="left")
        self.multi_btn = ctk.CTkButton(filter_row, text="☑", width=30, height=26,
                                        fg_color="transparent", hover_color=t["selected"],
                                        command=self._toggle_multiselect, font=("Segoe UI", 12))
        self.multi_btn.pack(side="right", padx=2)
        self.archive_btn = ctk.CTkButton(filter_row, text="📦", width=30, height=26,
                                          fg_color="transparent", hover_color=t["selected"],
                                          command=self._toggle_archived, font=("Segoe UI", 12))
        self.archive_btn.pack(side="right", padx=2)

        # Multi-select action bar (hidden by default).  ms_slot stays packed
        # permanently so the bar can toggle without reordering pack slaves —
        # CTkScrollableFrame cannot be used as a pack ``before`` reference.
        self.ms_slot = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.ms_slot.pack(fill="x", padx=10)
        t = self._theme_config
        self.ms_bar = ctk.CTkFrame(self.ms_slot, fg_color=t["header"], corner_radius=8)
        self.ms_count = ctk.CTkLabel(self.ms_bar, text="0 geselecteerd",
                                     text_color=t["text"], font=("Segoe UI", 10))
        self.ms_count.pack(side="left", padx=8)
        ib = {"height": 24, "fg_color": "transparent", "hover_color": t["selected"],
              "text_color": t["text"], "font": ("Segoe UI", 10)}
        ctk.CTkButton(self.ms_bar, text="📦", width=30, command=self._bulk_archive, **ib).pack(side="right", padx=2)
        ctk.CTkButton(self.ms_bar, text="🗑", width=30, command=self._bulk_delete, **ib).pack(side="right", padx=2)
        ctk.CTkButton(self.ms_bar, text="✕", width=30, command=self._toggle_multiselect, **ib).pack(side="right", padx=2)

        # Session list
        self.session_list = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.session_list.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Sidebar bottom
        bottom_bar = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=38)
        bottom_bar.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(bottom_bar, text="Lokaal opgeslagen · privé",
                      text_color=t["muted"], font=("Segoe UI", 9)).pack(side="left")
        ctk.CTkButton(bottom_bar, text="⌨", width=28, height=24, fg_color="transparent",
                       hover_color=t["selected"], command=self._show_shortcuts_help,
                       font=("Segoe UI", 12)).pack(side="right")

        # ── Center Chat Area ──
        center = ctk.CTkFrame(body, fg_color=t["bg"], corner_radius=0)
        center.pack(side="left", fill="both", expand=True)

        # Header bar
        header = ctk.CTkFrame(center, fg_color=t["header"], height=56, corner_radius=0)
        header.pack(fill="x")
        self.title = ctk.CTkLabel(header, text="Nieuw gesprek", font=("Segoe UI", 17, "bold"),
                                   text_color=t["text"])
        self.title.pack(side="left", padx=16)
        self.connection = ctk.CTkLabel(header, text="", text_color=t["muted"],
                                        font=("Segoe UI", 10))
        self.connection.pack(side="left", padx=8)

        # Header action buttons (right side)
        btn_cfg = {"fg_color": "transparent", "hover_color": t["selected"],
                   "text_color": t["muted"], "font": ("Segoe UI", 11), "height": 30}
        ctk.CTkButton(header, text="⋯", width=32, command=self._show_chat_menu, **btn_cfg).pack(side="right", padx=4)
        ctk.CTkButton(header, text="📤 Export", width=80, command=self.export, **btn_cfg).pack(side="right", padx=2)
        ctk.CTkButton(header, text="✏ Hernoem", width=85, command=self.rename, **btn_cfg).pack(side="right", padx=2)
        self.fav_btn = ctk.CTkButton(header, text="☆", width=32, command=self.toggle_favorite, **btn_cfg)
        self.fav_btn.pack(side="right", padx=2)
        self.pin_btn = ctk.CTkButton(header, text="📌", width=32, command=self.toggle_pin, **btn_cfg)
        self.pin_btn.pack(side="right", padx=2)

        # In-transcript search bar (hidden until Ctrl+F / ⋯ menu)
        t = self._theme_config
        self.search_bar = ctk.CTkFrame(center, fg_color=t["header"], height=34, corner_radius=0)
        self.search_entry = ctk.CTkEntry(self.search_bar, placeholder_text="Zoeken in gesprek…",
                                         height=26, fg_color=t["input_bg"], border_width=0,
                                         font=(t["font_family"], t["font_size"]))
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=4)
        self.search_entry.bind("<Return>", lambda _e: self._search_step(1))
        self.search_entry.bind("<Shift-Return>", lambda _e: self._search_step(-1))
        self.search_entry.bind("<Escape>", lambda _e: self._toggle_transcript_search())
        self.search_count = ctk.CTkLabel(self.search_bar, text="", text_color=t["muted"],
                                         font=("Segoe UI", 10), width=70)
        self.search_count.pack(side="left")
        sib = {"width": 26, "height": 24, "fg_color": "transparent",
               "hover_color": t["selected"], "text_color": t["text"], "font": ("Segoe UI", 10)}
        ctk.CTkButton(self.search_bar, text="↑", command=lambda: self._search_step(-1), **sib).pack(side="left", padx=1)
        ctk.CTkButton(self.search_bar, text="↓", command=lambda: self._search_step(1), **sib).pack(side="left", padx=1)
        ctk.CTkButton(self.search_bar, text="✕", command=self._toggle_transcript_search, **sib).pack(side="left", padx=(1, 8))
        self.search_bar.pack_forget()
        self._search_matches: list[str] = []
        self._search_pos = -1

        # Messages area
        self.messages = ctk.CTkTextbox(center, fg_color=t["chat_bg"], text_color=t["text"],
                                        font=(t["font_family"], t["font_size"]), wrap="word")
        self.messages.pack(fill="both", expand=True, padx=0, pady=0)
        self.messages.configure(state="disabled")

        # Meta row: diagnostics (left) + variant navigation + reactions (right)
        meta_row = ctk.CTkFrame(center, fg_color="transparent")
        meta_row.pack(fill="x", padx=16, pady=(2, 4))
        self.diagnostics = ctk.CTkLabel(meta_row, text="", text_color=t["muted"],
                                         font=("Segoe UI", 10), anchor="w")
        self.diagnostics.pack(side="left", fill="x", expand=True)
        self.quality_label = ctk.CTkLabel(meta_row, text="", text_color=t["muted"],
                                           font=("Segoe UI", 10), anchor="e",
                                           cursor="hand2")
        self.quality_label.pack(side="left", padx=(8, 4))
        self.quality_label.bind("<Button-1>", lambda _e: self._show_quality_report())
        self.variant_frame = ctk.CTkFrame(meta_row, fg_color="transparent")
        self.variant_frame.pack(side="right", padx=(8, 0))
        self.react_frame = ctk.CTkFrame(meta_row, fg_color="transparent")
        self.react_frame.pack(side="right")

        # Attachment bar (hidden by default)
        self.attachment_bar = ctk.CTkFrame(center, fg_color=t["header"], height=32, corner_radius=6)
        self._attachment_labels: list[ctk.CTkLabel] = []

        # Compose area
        compose = ctk.CTkFrame(center, fg_color="transparent")
        compose.pack(fill="x", padx=12, pady=(0, 12))

        # Prompt-template chips: click inserts a ready-made prompt phrase
        self.chip_row = ctk.CTkFrame(compose, fg_color="transparent")
        self.chip_row.pack(fill="x", pady=(0, 4))
        chip_cfg = {"height": 22, "fg_color": t["input_bg"],
                    "hover_color": t["selected"], "text_color": t["muted"],
                    "font": ("Segoe UI", 9)}
        for label, phrase in PROMPT_TEMPLATES:
            ctk.CTkButton(self.chip_row, text=label,
                          command=lambda p=phrase: self._insert_template(p),
                          **chip_cfg).pack(side="left", padx=(0, 4))

        # Input with left-side buttons
        input_frame = ctk.CTkFrame(compose, fg_color=t["input_bg"], corner_radius=10)
        input_frame.pack(side="left", fill="both", expand=True, padx=(0, 6))

        input_btns = ctk.CTkFrame(input_frame, fg_color="transparent", height=30)
        input_btns.pack(fill="x", padx=6, pady=(4, 0))
        ibtn_cfg = {"width": 28, "height": 26, "fg_color": "transparent",
                    "hover_color": t["selected"], "font": ("Segoe UI", 13)}
        ctk.CTkButton(input_btns, text="📎", command=self._attach_file, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="😊", command=self._open_emoji_picker, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="∑", command=self._open_math_input, **ibtn_cfg).pack(side="left", padx=1)

        self.input = ctk.CTkTextbox(input_frame, height=68, fg_color="transparent",
                                     text_color=t["text"], wrap="word", border_width=0,
                                     font=(t["font_family"], t["font_size"]))
        self.input.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Bind enter/shift+enter
        self.input.bind("<Return>", self._handle_enter)
        self.input.bind("<Shift-Return>", self._handle_shift_enter)

        # Right column: mode + send/stop
        right_col = ctk.CTkFrame(compose, fg_color="transparent", width=170)
        right_col.pack(side="right", fill="y")

        self.mode = ctk.CTkOptionMenu(right_col, values=["Balanced+ Mode"], width=155, height=30,
                                       command=self.mode_changed)
        self.mode.pack(pady=(0, 4))
        self.send_button = primary(right_col, "Versturen ➤", self.send, width=155, height=34)
        self.send_button.pack(pady=(0, 4))
        self.stop_button = ctk.CTkButton(right_col, text="■ Stop", width=155, height=30,
                                          state="disabled", command=self.stop,
                                          fg_color="#4D3035", hover_color="#69363E")
        self.stop_button.pack()

        # Footer
        footer_text = "Ctrl+Enter verstuurt · /onthoud & /geheugen voor geheugen · Markdown, wiskunde en code lokaal gerenderd"
        ctk.CTkLabel(center, text=footer_text, text_color=t["muted"],
                      font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 8))

    # ─── Keyboard Shortcuts ───────────────────────────────────────────────

    def _bind_shortcuts(self):
        shortcuts = DEFAULT_SHORTCUTS
        self.window.bind(shortcuts["new_chat"], lambda _e: self.create_session())
        self.window.bind(shortcuts["search"], lambda _e: self._toggle_transcript_search())
        self.window.bind(shortcuts["export"], lambda _e: self.export())
        self.window.bind(shortcuts["stop"], lambda _e: self._handle_escape())
        self.window.bind(shortcuts["copy_answer"], lambda _e: self._copy_last_answer())
        self.window.bind(shortcuts["regenerate"], lambda _e: self._regenerate_last())
        self.window.bind(shortcuts["settings"], lambda _e: self._open_settings())
        self.window.bind(shortcuts["shortcuts_help"], lambda _e: self._show_shortcuts_help())

    def _handle_enter(self, event):
        cfg = self._theme_config
        if cfg.get("enter_sends", False):
            self.send()
            return "break"
        return None  # default newline

    def _handle_shift_enter(self, event):
        cfg = self._theme_config
        if not cfg.get("enter_sends", False):
            # Shift+Enter sends when enter_sends is off
            self.send()
            return "break"
        return None  # default newline

    def _on_search_key(self, _event=None):
        """Debounce sidebar search; sessions() reads disk, so don't run per keystroke."""
        if self._search_job:
            self.window.after_cancel(self._search_job)
        self._search_job = self.window.after(200, self.refresh_sessions)

    def _handle_escape(self):
        if self._popup_open:
            return
        if self.sending:
            self.stop()

    def _track_popup(self, popup):
        """Count open transient windows so Escape doesn't stop generation behind them."""
        self._popup_open += 1
        popup.bind("<Destroy>", lambda _e: setattr(self, "_popup_open", max(0, self._popup_open - 1)), add="+")

    def _copy_last_answer(self):
        if not self.session:
            return
        msgs = self.session.get("messages", [])
        for m in reversed(msgs):
            if m.get("role") == "assistant":
                self.window.clipboard_clear()
                self.window.clipboard_append(m.get("content", ""))
                self.connection.configure(text="Laatste antwoord gekopieerd.", text_color=CYAN)
                return

    # ─── In-transcript search ─────────────────────────────────────────────

    def _toggle_transcript_search(self):
        if self.search_bar.winfo_ismapped():
            self.search_bar.pack_forget()
            self._clear_search_highlights()
            return
        self.search_bar.pack(fill="x", before=self.messages)
        self.search_entry.delete(0, "end")
        self.search_entry.focus_set()
        self._run_transcript_search()

    def _clear_search_highlights(self):
        raw = self.messages._textbox
        for tag in ("search_hit", "search_current"):
            try:
                raw.tag_remove(tag, "1.0", "end")
            except Exception:
                pass
        self._search_matches = []
        self._search_pos = -1
        self.search_count.configure(text="")

    def _run_transcript_search(self):
        raw = self.messages._textbox
        self._clear_search_highlights()
        query = self.search_entry.get().strip()
        if not query:
            return
        raw.tag_configure("search_hit", background="#35597B", foreground="#FFFFFF")
        raw.tag_configure("search_current", background="#C98F3D", foreground="#10141A")
        needle = query.casefold()
        pos = "1.0"
        while True:
            idx = raw.search(needle, pos, stopindex="end-1c", nocase=1)
            if not idx:
                break
            end = raw.index(f"{idx}+{len(query)}c")
            self._search_matches.append((idx, end))
            raw.tag_add("search_hit", idx, end)
            pos = end
        if not self._search_matches:
            self.search_count.configure(text="0 gevonden")
            return
        self._search_pos = 0
        self._paint_search_hit()

    def _paint_search_hit(self):
        raw = self.messages._textbox
        try:
            raw.tag_remove("search_current", "1.0", "end")
        except Exception:
            pass
        if not (0 <= self._search_pos < len(self._search_matches)):
            return
        idx, end = self._search_matches[self._search_pos]
        try:
            raw.tag_add("search_current", idx, end)
            raw.see(idx)
        except Exception:
            self._search_matches = []
            self._search_pos = -1
            self.search_count.configure(text="Zoekopdracht opnieuw typen.")
            return
        self.search_count.configure(
            text=f"{self._search_pos + 1}/{len(self._search_matches)}")

    def _search_step(self, delta: int):
        if not self._search_matches:
            self._run_transcript_search()
            return
        self._search_pos = (self._search_pos + delta) % len(self._search_matches)
        self._paint_search_hit()

    # ─── Save answer as study material / PDF ──────────────────────────────

    def _last_answer_record(self):
        if not self.session:
            return None
        msgs = self.session.get("messages", [])
        return msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None

    def _answer_to_document(self):
        """Turn the last assistant answer into a Math Studio-style document."""
        from core.math_studio import new_block
        from uuid import uuid4
        rec = self._last_answer_record()
        if not rec:
            return None
        title = (self.session.get("title") or "MARWANA AI-antwoord")[:80]
        doc = {"id": uuid4().hex, "title": title,
               "subtitle": "Gegenereerd door MARWANA AI", "level": "Standaard",
               "blocks": []}
        paragraphs = [p.strip() for p in rec.get("content", "").split("\n\n") if p.strip()]
        for para in paragraphs[:60]:
            doc["blocks"].append(new_block("text", para))
        return doc if doc["blocks"] else None

    def _save_answer_as_material(self):
        doc = self._answer_to_document()
        if not doc:
            self.connection.configure(text="Geen AI-antwoord om op te slaan.", text_color="#D99A9A")
            return
        try:
            from core.math_studio import load_documents, save_documents
            docs = load_documents()
            docs.append(doc)
            save_documents(docs)
            self.connection.configure(
                text=f"Opgeslagen als lesmateriaal: {doc['title']}", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"Opslaan mislukt: {e}", text_color="#D99A9A")

    def _export_answer_pdf(self):
        doc = self._answer_to_document()
        if not doc:
            self.connection.configure(text="Geen AI-antwoord om te exporteren.", text_color="#D99A9A")
            return
        target = filedialog.asksaveasfilename(
            parent=self.window, title="Antwoord als PDF exporteren",
            defaultextension=".pdf",
            initialfile=re.sub(r"[^\w\- ]+", "", doc["title"])[:60] + ".pdf",
            filetypes=[("PDF", "*.pdf")])
        if not target:
            return
        try:
            from core.math_studio import draw_document_pdf
            draw_document_pdf(doc, target)
            self.connection.configure(text="PDF geëxporteerd.", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"PDF-export mislukt: {e}", text_color="#D99A9A")

    # ─── Runtime & Model ──────────────────────────────────────────────────

    def refresh_runtime(self):
        available, models, message = ollama_status()
        modes = available_model_modes(models)
        labels = [mode["name"] + ("" if mode["available"] else " · ontbreekt") for mode in modes]
        self.mode.configure(values=labels)
        config = load_config().get("ai", {})
        selected = config.get("last_mode", "Balanced+ Mode")
        current = next((l for l in labels if l.startswith(selected) and "ontbreekt" not in l),
                        next((l for l in labels if "ontbreekt" not in l), labels[0] if labels else ""))
        if current:
            self.mode.set(current)
            self.mode_changed(current)
        self.connection.configure(
            text=("● " + message), text_color=CYAN if available else "#D99A9A"
        )
        self.send_button.configure(
            state="normal" if available and current and "ontbreekt" not in current else "disabled"
        )

    def mode_changed(self, displayed):
        name = displayed.split(" ·")[0]
        mode = resolve_model_mode(name)
        if not mode:
            return
        # No explicit unload here: switching modes back and forth would force a
        # full model reload each time. Ollama's keep_alive expires idle models.
        self._active_model = mode["model"]
        config = load_config()
        if config.get("ai", {}).get("last_mode") != name:
            config.setdefault("ai", {})["last_mode"] = name
            save_config(config)
        self.connection.configure(
            text=f"{name} · {mode['model']}", text_color=CYAN if mode["available"] else "#D99A9A"
        )

    # ─── Session Management ───────────────────────────────────────────────

    def refresh_sessions(self):
        # Auto-remove empty draft sessions; the currently open one is spared.
        cleanup_empty_sessions(exclude_id=self.session["id"] if self.session else None)
        for child in self.session_list.winfo_children():
            child.destroy()

        query = self.search.get()
        all_sessions = sessions(query=query, include_archived=self._show_archived)

        # Sort
        if self._sort_mode == "name":
            all_sessions = sorted(all_sessions, key=lambda s: s.get("title", "").lower())
        elif self._sort_mode == "created":
            all_sessions = sorted(all_sessions, key=lambda s: s.get("created_at", ""), reverse=True)

        # Group by date
        grouped: dict[str, list] = {}
        for s in all_sessions:
            preview = session_preview(s)
            cat = preview["category"]
            grouped.setdefault(cat, []).append((s, preview))

        t = self._theme_config
        for category in ["Vandaag", "Gisteren", "Deze week", "Deze maand", "Eerder"]:
            items = grouped.get(category, [])
            if not items:
                continue

            # Category header
            ctk.CTkLabel(self.session_list, text=category, text_color=t["muted"],
                          font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=6, pady=(8, 2))

            for sess, preview in items:
                is_active = self.session and sess["id"] == self.session["id"]
                is_selected = sess["id"] in self._selected_session_ids

                # CTkFrame has no ``hover_color`` option.  Passing it causes
                # CustomTkinter to abort this refresh after the list has been
                # cleared, which made the sidebar appear empty.
                frame = ctk.CTkFrame(
                    self.session_list,
                    fg_color=t["selected"] if is_active else ("transparent" if not is_selected else t["header"]),
                    corner_radius=8,
                    height=52,
                )
                frame.pack(fill="x", pady=1, padx=2)
                frame.pack_propagate(False)

                # Title row
                title_text = ""
                if preview["is_pinned"]:
                    title_text += "📌 "
                if preview["is_favorite"]:
                    title_text += "★ "
                if preview["is_archived"]:
                    title_text += "📦 "
                title_text += sess.get("title", "Nieuw gesprek")
                if len(title_text) > 32:
                    title_text = title_text[:30] + "…"

                label = ctk.CTkLabel(frame, text=title_text, anchor="w",
                                      text_color=t["text"], font=("Segoe UI", 11))
                label.pack(fill="x", padx=10, pady=(4, 0))

                # Preview snippet + count
                snippet = preview["last_snippet"] or "Leeg gesprek"
                count_text = f"{preview['message_count']} bericht{'en' if preview['message_count'] != 1 else ''}"
                sub = ctk.CTkLabel(frame, text=f"{snippet}  ·  {count_text}", anchor="w",
                                    text_color=t["muted"], font=("Segoe UI", 9))
                sub.pack(fill="x", padx=10, pady=(0, 4))

                # Click handlers
                sid = sess["id"]
                frame.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                label.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                sub.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))

                # Right-click context menu
                frame.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))
                label.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))
                sub.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))

    def _session_clicked(self, session_id: str):
        if self._multi_select_mode:
            if session_id in self._selected_session_ids:
                self._selected_session_ids.discard(session_id)
            else:
                self._selected_session_ids.add(session_id)
            self._update_ms_bar()
            self.refresh_sessions()
        else:
            self.open_session(session_id)

    def _menu_colors(self):
        t = self._theme_config
        return {"bg": t["sidebar"], "fg": t["text"],
                "activebackground": t["selected"], "activeforeground": t["text"]}

    def _session_context_menu(self, event, session_id: str):
        menu = tk.Menu(self.window, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        menu.add_command(label="📂 Openen", command=lambda: self.open_session(session_id))
        menu.add_command(label="✏ Hernoemen", command=lambda: self._rename_session(session_id))
        menu.add_command(label="📋 Dupliceren", command=lambda: self._duplicate_session(session_id))
        menu.add_separator()
        menu.add_command(label="★ Favoriet", command=lambda: self._toggle_fav(session_id))
        menu.add_command(label="📌 Vastzetten", command=lambda: self._toggle_pin_session(session_id))
        menu.add_command(label="📦 Archiveren", command=lambda: self._archive_session(session_id))
        menu.add_separator()
        menu.add_command(label="🗑 Verwijderen", command=lambda: self._delete_session_confirm(session_id))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _rename_session(self, session_id: str):
        sess = get_session(session_id)
        if not sess:
            return
        value = simpledialog.askstring("Gesprek hernoemen", "Naam:", initialvalue=sess["title"],
                                        parent=self.window)
        if value and value.strip():
            sess["title"] = value.strip()
            save_session(sess)
            if self.session and self.session["id"] == session_id:
                self.session["title"] = value.strip()
                self.title.configure(text=value.strip())
            self.refresh_sessions()

    def _duplicate_session(self, session_id: str):
        result = duplicate_session(session_id)
        if result:
            self.refresh_sessions()
            self.connection.configure(text="Gesprek gedupliceerd.", text_color=CYAN)

    def _toggle_fav(self, session_id: str):
        sess = get_session(session_id)
        if sess:
            sess["favorite"] = not sess.get("favorite", False)
            save_session(sess)
            if self.session and self.session["id"] == session_id:
                self.session["favorite"] = sess["favorite"]
                self._update_header_buttons()
            self.refresh_sessions()

    def _toggle_pin_session(self, session_id: str):
        sess = get_session(session_id)
        if sess:
            pin_session(session_id, not sess.get("pinned", False))
            if self.session and self.session["id"] == session_id:
                self.session["pinned"] = not self.session.get("pinned", False)
                self._update_header_buttons()
            self.refresh_sessions()

    def _archive_session(self, session_id: str):
        if self.sending and self._gen_sid == session_id:
            self.connection.configure(text="Actieve sessie kan tijdens generatio niet worden gearchiveerd.",
                                       text_color="#D99A9A")
            return
        sess = get_session(session_id)
        if sess:
            is_archived = sess.get("archived", False)
            archive_session(session_id, not is_archived)
            if self.session and self.session["id"] == session_id:
                self.create_session()
            self.refresh_sessions()
            action = "hersteld uit archief" if is_archived else "gearchiveerd"
            self.connection.configure(text=f"Gesprek {action}.", text_color=CYAN)

    def _delete_session_confirm(self, session_id: str):
        if self.sending and self._gen_sid == session_id:
            self.connection.configure(text="Actieve sessie kan tijdens generatio niet worden verwijderd.",
                                       text_color="#D99A9A")
            return
        if self._theme_config.get("confirm_delete", True):
            if not messagebox.askyesno("Gesprek verwijderen",
                                        "Weet je zeker dat je dit gesprek permanent wilt verwijderen?\n\nDit kan niet ongedaan worden gemaakt.",
                                        parent=self.window):
                return
        delete_session(session_id)
        if self.session and self.session["id"] == session_id:
            self.create_session()
        self.refresh_sessions()
        self.connection.configure(text="Gesprek verwijderd.", text_color=CYAN)

    def _sort_changed(self, value: str):
        mapping = {"Laatst bijgewerkt": "updated", "Naam A-Z": "name", "Aangemaakt": "created"}
        self._sort_mode = mapping.get(value, "updated")
        self.refresh_sessions()

    def _toggle_archived(self):
        self._show_archived = not self._show_archived
        self.archive_btn.configure(text="📦✓" if self._show_archived else "📦")
        self.refresh_sessions()

    def _toggle_multiselect(self):
        self._multi_select_mode = not self._multi_select_mode
        if not self._multi_select_mode:
            self._selected_session_ids.clear()
            self.ms_bar.pack_forget()
            self.multi_btn.configure(fg_color="transparent")
        else:
            self.ms_bar.pack(fill="x", pady=(0, 4))
            self.multi_btn.configure(fg_color=self._theme_config["selected"])
        self._update_ms_bar()
        self.refresh_sessions()

    def _update_ms_bar(self):
        count = len(self._selected_session_ids)
        self.ms_count.configure(text=f"{count} geselecteerd")

    def _bulk_archive(self):
        ids = list(self._selected_session_ids)
        if not ids:
            return
        if self.sending and self._gen_sid in ids:
            self.connection.configure(text="De actieve sessie zit in de selectie — generatio eerst stoppen.",
                                       text_color="#D99A9A")
            return
        for sid in ids:
            archive_session(sid, True)
        if self.session and self.session["id"] in ids:
            self.create_session()
        self._selected_session_ids.clear()
        self._update_ms_bar()
        self.refresh_sessions()
        self.connection.configure(text=f"{len(ids)} gesprek{'en' if len(ids) != 1 else ''} gearchiveerd.", text_color=CYAN)

    def _bulk_delete(self):
        ids = list(self._selected_session_ids)
        if not ids:
            return
        if self.sending and self._gen_sid in ids:
            self.connection.configure(text="De actieve sessie zit in de selectie — generatio eerst stoppen.",
                                       text_color="#D99A9A")
            return
        if self._theme_config.get("confirm_delete", True):
            if not messagebox.askyesno("Gesprekken verwijderen",
                                        f"Weet je zeker dat je {len(ids)} gesprek{'en' if len(ids) != 1 else ''} permanent wilt verwijderen?\n\nDit kan niet ongedaan worden gemaakt.",
                                        parent=self.window):
                return
        removed = delete_sessions(ids)
        if self.session and self.session["id"] in ids:
            self.create_session()
        self._selected_session_ids.clear()
        self._update_ms_bar()
        self.refresh_sessions()
        self.connection.configure(text=f"{removed} gesprek{'en' if removed != 1 else ''} verwijderd.", text_color=CYAN)

    def _clear_attachments(self):
        self._attached_files.clear()
        self._pending_attachments = []
        self._update_attachment_bar()

    def _gen_displayed(self) -> bool:
        """True when the chat on screen owns the running generation."""
        return bool(self.sending and self.session and self._gen_sid
                    and self.session.get("id") == self._gen_sid)

    def _sync_generation_ui(self):
        """Align input/send/stop buttons with where the generation lives."""
        here = self._gen_displayed()
        self.input.configure(state="disabled" if here else "normal")
        self.send_button.configure(state="disabled" if here else "normal")
        self.stop_button.configure(state="normal" if self.sending else "disabled")

    def _restore_active_gen_tail(self):
        """Rebuild the in-progress exchange when the user returns to the
        chat that owns the running generation (transcript only holds saved
        messages; the streamed tail lives in _answer + the queue)."""
        if not self._gen_displayed():
            self._stream_start = None
            return
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        self._stream_start = raw.index("end-1c")
        raw.insert("end", f"Jij\n{self._gen_user_message}\n", "user")
        if self._gen_attachments:
            raw.insert("end", "📎 " + ", ".join(self._gen_attachments) + "\n",
                       "user_stamp")
        raw.insert("end", "\n", "user")
        raw.insert("end", "MARWANA AI\n", "assistant")
        if self._answer:
            raw.insert("end", self._answer)
        if self._theme_config.get("auto_scroll", True):
            self.messages.see("end")
        self.messages.configure(state="disabled")

    def create_session(self):
        # A new conversation is a real user document immediately.  Do not
        # remove empty sessions here: users must be able to start a chat and
        # return to it after reopening MARWANA CHAT.
        self.session = new_session()
        self._clear_attachments()
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, [], self._theme_config)
        self._sync_generation_ui()
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self.refresh_sessions()

    def open_session(self, identifier_or_session):
        self.session = identifier_or_session if isinstance(identifier_or_session, dict) else get_session(identifier_or_session)
        if not self.session:
            return
        self._clear_attachments()
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, self.session["messages"], self._theme_config)
        self._sync_generation_ui()
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self.refresh_sessions()

    def _update_header_buttons(self):
        if not self.session:
            return
        self.fav_btn.configure(text="★" if self.session.get("favorite") else "☆")
        self.pin_btn.configure(text="📌✓" if self.session.get("pinned") else "📌")

    # ─── Header Actions ───────────────────────────────────────────────────

    def rename(self):
        if not self.session:
            return
        self._rename_session(self.session["id"])

    def toggle_favorite(self):
        if not self.session:
            return
        self._toggle_fav(self.session["id"])

    def toggle_pin(self):
        if not self.session:
            return
        self._toggle_pin_session(self.session["id"])

    def _show_chat_menu(self):
        """Three-dot menu on current chat."""
        if not self.session:
            return
        menu = tk.Menu(self.window, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        menu.add_command(label="📋 Dupliceren", command=lambda: self._duplicate_session(self.session["id"]))
        menu.add_command(label="🔁 Opnieuw genereren", command=self._regenerate_last)
        followups = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        for label, prompt in [
            ("✨ Verduidelijk", "Leg het vorige antwoord uit in eenvoudigere termen."),
            ("📝 Vat samen", "Vat het belangrijkste van dit gesprek samen."),
            ("💡 Geef een voorbeeld", "Geef een concreet voorbeeld bij het vorige antwoord."),
            ("🔍 Controleer", "Controleer het vorige antwoord op fouten of onnauwkeurigheden."),
        ]:
            followups.add_command(label=label, command=lambda p=prompt: self._quick_followup(p))
        menu.add_cascade(label="✨ Vervolgacties", menu=followups)
        # Model comparison: regenerate the last answer with another mode; the
        # result lands as a variant, flippable with ‹ ›.
        compare = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        current_mode = self.mode.get().split(" ·")[0]
        added = 0
        for m in available_model_modes():
            if m["name"] != current_mode and m["available"]:
                compare.add_command(
                    label=f"⚖ {m['name']}",
                    command=lambda n=m["name"]: self._regenerate_last(mode_name=n))
                added += 1
        if not added:
            compare.add_command(label="(geen andere modus beschikbaar)", state="disabled")
        menu.add_cascade(label="⚖ Vergelijk modus", menu=compare)
        menu.add_command(label="🔍 Zoek in gesprek", command=self._toggle_transcript_search)
        menu.add_command(label="📚 Sla op als lesmateriaal", command=self._save_answer_as_material)
        menu.add_command(label="🖨 Exporteer antwoord als PDF", command=self._export_answer_pdf)
        menu.add_command(label="📦 Archiveren", command=lambda: self._archive_session(self.session["id"]))
        menu.add_command(label="📥 Importeren...", command=self._import_conversation)
        menu.add_separator()
        menu.add_command(label="🗑 Verwijderen", command=lambda: self._delete_session_confirm(self.session["id"]))
        try:
            menu.tk_popup(
                self.window.winfo_pointerx(), self.window.winfo_pointery()
            )
        finally:
            menu.grab_release()

    def export(self):
        if not self.session:
            return
        target = filedialog.asksaveasfilename(
            parent=self.window, title="Gesprek exporteren",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("HTML", "*.html"), ("JSON", "*.json"), ("Tekst", "*.txt")]
        )
        if not target:
            return
        ext = Path(target).suffix.lower()
        fmt_map = {".md": "markdown", ".html": "html", ".json": "json", ".txt": "txt"}
        fmt = fmt_map.get(ext, "markdown")
        try:
            export_session_advanced(self.session, target, format_type=fmt)
            self.connection.configure(text=f"Gesprek geëxporteerd als {fmt.upper()}.", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"Exportfout: {e}", text_color="#D99A9A")

    def _import_conversation(self):
        path = filedialog.askopenfilename(
            parent=self.window, title="Gesprek importeren",
            filetypes=[("Ondersteund", "*.json *.md *.txt"), ("JSON", "*.json"),
                       ("Markdown", "*.md"), ("Tekst", "*.txt")]
        )
        if not path:
            return
        try:
            sess = import_session(path)
            self.open_session(sess)
            self.connection.configure(text="Gesprek succesvol geïmporteerd.", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"Importfout: {e}", text_color="#D99A9A")

    # ─── File Attachments ─────────────────────────────────────────────────

    def _attach_file(self):
        filetypes = [("Ondersteunde bestanden", " ".join(f"*{ext}" for ext in SUPPORTED_FILE_TYPES)),
                     ("Alle bestanden", "*.*")]
        paths = filedialog.askopenfilenames(parent=self.window, title="Bestanden toevoegen",
                                             filetypes=filetypes)
        if not paths:
            return
        for p in paths:
            fp = Path(p)
            if fp not in self._attached_files:
                self._attached_files.append(fp)
        self._update_attachment_bar()

    def _update_attachment_bar(self):
        for lbl in getattr(self, "_attachment_labels", []):
            lbl.destroy()
        self._attachment_labels = []

        bar = getattr(self, "attachment_bar", None)
        if bar is None:
            return
        if not self._attached_files:
            bar.pack_forget()
            return

        self.attachment_bar.pack(fill="x", padx=12, pady=(4, 0))
        for fp in self._attached_files:
            ext = fp.suffix.lower()
            icon = "📄"
            if ext in {".py"}: icon = "🐍"
            elif ext in {".js", ".ts"}: icon = "📜"
            elif ext in {".json"}: icon = "🗃"
            elif ext in {".md"}: icon = "📝"
            elif ext in IMAGE_EXTENSIONS: icon = "🖼"

            frame = ctk.CTkFrame(self.attachment_bar, fg_color="#15212E", corner_radius=6)
            frame.pack(side="left", padx=3, pady=4)
            ctk.CTkLabel(frame, text=f"{icon} {fp.name}", text_color=TEXT,
                          font=("Segoe UI", 10)).pack(side="left", padx=6)
            ctk.CTkButton(frame, text="✕", width=20, height=20, fg_color="transparent",
                           hover_color="#69363E", text_color="#D99A9A",
                           command=lambda f=fp: self._remove_attachment(f),
                           font=("Segoe UI", 10)).pack(side="right", padx=2)

    def _remove_attachment(self, fp: Path):
        if fp in self._attached_files:
            self._attached_files.remove(fp)
        self._update_attachment_bar()

    def _build_attachment_context(self) -> str:
        """Build text context from attached files to prepend to user message."""
        if not self._attached_files:
            return ""
        parts = []
        total = 0
        for fp in self._attached_files:
            ext = fp.suffix.lower()
            if ext in SUPPORTED_FILE_TYPES:
                content = _read_text_file(fp) or ""
                remaining = MAX_TOTAL_ATTACHMENT_CHARS - total
                if remaining <= 0:
                    parts.append(f"[Bijlage overgeslagen (limiet bereikt): {fp.name}]")
                    continue
                if len(content) > remaining:
                    content = content[:remaining] + "\n…[afgekapt: bijlage-limiet bereikt]"
                total += len(content)
                parts.append(f"[Bijlage: {fp.name}]\n```{ext.lstrip('.')}\n{content}\n```")
            elif ext in IMAGE_EXTENSIONS:
                parts.append(f"[Afbeelding bijgevoegd: {fp.name} — beeldverwerking is niet ondersteund door het huidige model]")
            else:
                parts.append(f"[Bijlage: {fp.name} — bestandstype niet ondersteund voor verwerking]")
        return "\n\n".join(parts) + "\n\n"

    def _retrieval_context(self, message: str) -> str:
        """Surface relevant snippets from the user's own question bank and
        lesson library, so answers can build on course material."""
        words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", message.casefold())} \
            - RETRIEVAL_STOPWORDS
        if len(words) < 2:
            return ""
        hits = []  # (score, label, snippet)

        try:
            from core.math_studio import load_question_bank
            for item in load_question_bank() or []:
                if not isinstance(item, dict):
                    continue
                hay = " ".join(str(item.get(k, "")) for k in
                               ("prompt", "answer", "topic", "level")).casefold()
                score = len(words & set(re.findall(r"[a-zà-ÿ]{4,}", hay)))
                if score >= 2:
                    topic = item.get("topic") or item.get("level") or ""
                    label = "Vragenbank" + (f" · {topic}" if topic else "")
                    snippet = str(item.get("prompt", ""))
                    answer = str(item.get("answer", "")).strip()
                    if answer:
                        snippet += f" → {answer[:120]}"
                    hits.append((score, label, snippet[:220]))
        except Exception:
            pass

        try:
            from core.data_store import read_json
            for rec in read_json("library.json", []) or []:
                if not isinstance(rec, dict):
                    continue
                hay = " ".join(str(rec.get(k, "")) for k in
                               ("name", "category", "notes")).casefold()
                score = len(words & set(re.findall(r"[a-zà-ÿ]{4,}", hay)))
                if score >= 2:
                    hits.append((score, f"Lesmateriaal · {rec.get('name', '')}",
                                 str(rec.get("notes", ""))[:220]))
        except Exception:
            pass

        if not hits:
            return ""
        hits.sort(key=lambda h: -h[0])
        parts, used = [], 0
        for _score, label, snippet in hits[:3]:
            if not snippet.strip():
                continue
            chunk = f"- [{label}] {snippet.strip()}"
            if used + len(chunk) > RETRIEVAL_MAX_CHARS:
                break
            parts.append(chunk)
            used += len(chunk)
        if not parts:
            return ""
        return "[Relevant uit je eigen materiaal]\n" + "\n".join(parts) + "\n\n"

    # ─── Emoji Picker ─────────────────────────────────────────────────────

    def _open_emoji_picker(self):
        picker = ctk.CTkToplevel(self.window)
        picker.title("Emoji kiezen")
        picker.geometry("420x460")
        picker.configure(fg_color=self._theme_config["sidebar"])
        picker.attributes("-topmost", True)
        picker.transient(self.window)
        self._track_popup(picker)
        from ui.motion import animate_popup; animate_popup(picker)

        t = self._theme_config

        # Search
        search_frame = ctk.CTkFrame(picker, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(10, 4))
        emoji_search = ctk.CTkEntry(search_frame, placeholder_text="Zoek emoji...", height=30)
        emoji_search.pack(fill="x")

        # Recent & favorites
        config = load_config().get("chat", {})
        recent = config.get("recent_emoji", [])
        favorites = config.get("favorite_emoji", [])

        content = ctk.CTkScrollableFrame(picker, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=6, pady=6)

        def insert_emoji(emoji_char):
            if self.sending:
                self.connection.configure(text="Even geduld — generatio bezig.", text_color=MUTED)
                return
            self.input.insert("end", emoji_char)
            # Update recent
            cfg = load_config()
            cfg.setdefault("chat", {})
            rec = cfg["chat"].get("recent_emoji", [])
            if emoji_char in rec:
                rec.remove(emoji_char)
            rec.insert(0, emoji_char)
            cfg["chat"]["recent_emoji"] = rec[:30]
            save_config(cfg)
            picker.destroy()

        def emoji_keywords(emoji_char, category=""):
            names = []
            for ch in emoji_char:
                if unicodedata.combining(ch) or ch in {"\ufe0f", "\u200d"}:
                    continue
                try:
                    names.append(unicodedata.name(ch))
                except ValueError:
                    pass
            return (" ".join(names) + " " + category).casefold()

        def render_grid(parent, emojis, label=None):
            if not emojis:
                return
            if label:
                ctk.CTkLabel(parent, text=label, text_color=t["muted"],
                              font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=4, pady=(4, 2))
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=2)
            for col, emoji in enumerate(emojis):
                btn = ctk.CTkButton(row, text=emoji, width=36, height=36, fg_color="transparent",
                                     hover_color=t["selected"], font=("Segoe UI Emoji", 18),
                                     command=lambda e=emoji: insert_emoji(e))
                btn.grid(row=col // 10, column=col % 10, padx=1, pady=1)

        def render_all(query=""):
            for child in content.winfo_children():
                child.destroy()
            needle = query.strip().casefold()
            recent = config.get("recent_emoji", [])
            favorites = config.get("favorite_emoji", [])

            def matches(emoji, category=""):
                return not needle or needle in emoji or needle in emoji_keywords(emoji, category)

            if not needle:
                if recent:
                    render_grid(content, recent[:20], "Recent")
                if favorites:
                    render_grid(content, favorites[:20], "Favorieten")
                for category, emojis in EMOJI_CATEGORIES.items():
                    render_grid(content, emojis, category)
            else:
                hits = []
                seen = set()
                for category, emojis in EMOJI_CATEGORIES.items():
                    for emoji in emojis:
                        if matches(emoji, category) and emoji not in seen:
                            seen.add(emoji)
                            hits.append(emoji)
                for emoji in list(recent) + list(favorites):
                    if matches(emoji) and emoji not in seen:
                        seen.add(emoji)
                        hits.insert(0, emoji)
                if hits:
                    render_grid(content, hits[:200], f"Resultaten ({min(len(hits), 200)})")
                else:
                    ctk.CTkLabel(content, text="Geen emoji gevonden.", text_color=t["muted"],
                                  font=("Segoe UI", 11)).pack(pady=20)

        render_all()
        emoji_search.bind("<KeyRelease>", lambda _e: render_all(emoji_search.get()))

    # ─── Math Input Helper (WYSIWYG editor) ──────────────────────────────

    def _open_math_input(self):
        """WYSIWYG math editor: type LaTeX, see it rendered live, insert
        $...$ or $$...$$ into the chat input."""
        from ui.chat_formatting import latex_to_readable

        editor = ctk.CTkToplevel(self.window)
        editor.title("Wiskunde-editor (WYSIWYG)")
        editor.geometry("640x520")
        editor.configure(fg_color=self._theme_config["sidebar"])
        editor.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(editor)
        editor.transient(self.window)
        self._track_popup(editor)

        t = self._theme_config

        # ── Symbol palette (inserts LaTeX source at the cursor) ──
        symbols = {
            "Breuken & Wortels": [
                ("Breuk", r"\frac{a}{b}"), ("Wortel", r"\sqrt{x}"), ("n-de wortel", r"\sqrt[n]{x}"),
            ],
            "Machten & Indices": [
                ("Macht", "x^{2}"), ("Index", "x_{i}"), ("x²", "x^2"), ("x³", "x^3"), ("xⁿ", "x^n"),
            ],
            "Integralen": [
                ("Integraal", r"\int"), ("Bepaald", r"\int_{a}^{b}"), ("Dubbel", r"\iint"),
            ],
            "Operatoren": [
                ("±", r"\pm"), ("×", r"\times"), ("÷", r"\div"), ("·", r"\cdot"),
                ("≤", r"\leq"), ("≥", r"\geq"), ("≠", r"\neq"), ("≈", r"\approx"),
                ("∞", r"\infty"), ("∂", r"\partial"), ("∇", r"\nabla"),
            ],
            "Grieks": [
                ("α", r"\alpha"), ("β", r"\beta"), ("γ", r"\gamma"), ("δ", r"\delta"),
                ("θ", r"\theta"), ("λ", r"\lambda"), ("π", r"\pi"), ("σ", r"\sigma"),
                ("φ", r"\phi"), ("ω", r"\omega"), ("Δ", r"\Delta"), ("Σ", r"\Sigma"),
            ],
            "Structuur": [
                ("Sommatie", r"\sum_{i=1}^{n}"), ("Product", r"\prod_{i=1}^{n}"),
                ("Limiet", r"\lim_{x \to 0}"), ("Stelsel", r"\begin{cases} x & x\ge0 \\ -x & x<0 \end{cases}"),
                ("Matrix", r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}"),
            ],
        }

        palette = ctk.CTkScrollableFrame(editor, fg_color="transparent", height=110)
        palette.pack(fill="x", padx=10, pady=(10, 4))

        source_box = ctk.CTkTextbox(
            editor, height=110, font=("Cascadia Mono", 12),
            fg_color=t["input_bg"], text_color=t["text"], wrap="none",
        )
        source_box.pack(fill="x", padx=10, pady=4)

        preview = tk.Text(
            editor, height=10, wrap="word", bd=0,
            bg=t["chat_bg"], fg=t["text"], font=("Cambria Math", 14),
            insertbackground=t["text"], relief="flat",
        )
        preview.pack(fill="both", expand=True, padx=10, pady=4)
        preview.configure(state="disabled")

        def refresh_preview(_event=None):
            src = source_box.get("1.0", "end-1c").strip()
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            if src:
                try:
                    rendered = latex_to_readable(src, is_display=True)
                except Exception:
                    rendered = src
                preview.insert("end", rendered if rendered else "(leeg)")
            else:
                preview.insert("end", "LaTeX hier typen of symbolen kiezen…", "dim")
            preview.tag_configure("dim", foreground=t["muted"], font=("Segoe UI", 11, "italic"))
            preview.configure(state="disabled")

        source_box.bind("<KeyRelease>", refresh_preview)

        def insert_tex(tex):
            if self.sending:
                self.connection.configure(text="Even geduld — generatio bezig.", text_color=MUTED)
                return
            source_box.insert("insert", tex)
            refresh_preview()
            source_box.focus_set()

        for category, items in symbols.items():
            ctk.CTkLabel(palette, text=category, text_color=t["muted"],
                          font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=4, pady=(4, 1))
            row = ctk.CTkFrame(palette, fg_color="transparent")
            row.pack(fill="x", padx=2, pady=1)
            for label, tex in items:
                ctk.CTkButton(row, text=label, width=64, height=24,
                              fg_color=t.get("input_bg", PANEL),
                              hover_color=t.get("selected", PANEL_ACTIVE),
                              text_color=t.get("text", TEXT),
                              font=("Segoe UI", 9),
                              command=lambda x=tex: insert_tex(x)).pack(side="left", padx=2)

        def use_expression(delimiter):
            src = source_box.get("1.0", "end-1c").strip()
            if not src:
                return
            if delimiter == "inline":
                snippet = f"${src}$"
            else:
                snippet = f"$${src}$$"
            self.input.insert("end", snippet + " ")
            editor.destroy()

        btn_row = ctk.CTkFrame(editor, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(btn_row, text="✦ Inline $…$", width=110, height=30,
                      command=lambda: use_expression("inline")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="✦✦ Display $$…$$", width=140, height=30,
                      command=lambda: use_expression("display")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="Wissen", width=80, height=30, fg_color="transparent",
                      hover_color=t["selected"], text_color=t["muted"],
                      command=editor.destroy).pack(side="right")

        refresh_preview()
        source_box.focus_set()

    # ─── Send / Stream ────────────────────────────────────────────────────

    def send(self, model_message=None, mode_override=None):
        if self.sending:
            # A generation is running — possibly in another chat. Only one
            # stream is supported; tell the user instead of silently
            # swallowing the message.
            if self.session and self._gen_sid and self.session.get("id") != self._gen_sid:
                self.connection.configure(
                    text="Er loopt een generatie in een andere chat — wacht af of stop die eerst.",
                    text_color=MUTED)
            return
        if not self.session:
            return
        message = self.input.get("1.0", "end-1c").strip()
        if not message:
            return

        # Slash commands (/onthoud, /vergeet, /geheugen, /help) are handled
        # locally — they manage the cross-session user memory, not the model.
        if message.startswith("/"):
            reply = self._handle_slash_command(message)
            if reply is not None:
                self.input.delete("1.0", "end")
                self._handle_local_response(message, reply, "commando")
                return

        # Check intent first — allow local response even without Ollama.
        # The classifier gets the clean display history: model_message can
        # contain attachment source code whose keywords would look "substantive".
        from core.intent_recognizer import classify_social_intent
        msgs = self.session.get("messages", [])
        clean_history = [{
            "role": item["role"], "content": item["content"]
        } for item in msgs]
        # Model history: opening message stays as topic anchor, the rolling
        # digest stands in for compacted middle turns, the uncovered tail is
        # sent verbatim (with attachment context via model_message).
        covered = int(self.session.get("digest_covered", 1) or 1)
        model_msgs = list(msgs[:1])
        if self.session.get("digest"):
            model_msgs.append({
                "role": "assistant",
                "content": "[Samenvatting van het eerdere deel van dit gesprek]\n"
                           + self.session["digest"],
            })
        model_msgs += msgs[covered:]
        history = [{
            "role": item["role"],
            "content": item.get("model_message") or item["content"]
        } for item in model_msgs]

        # Build full message with file attachments and retrieval context
        # (relevant snippets from the user's own question bank / library).
        attachment_context = self._build_attachment_context()
        retrieval_context = self._retrieval_context(message)
        context_prefix = attachment_context + retrieval_context
        full_message = model_message or (context_prefix + message if context_prefix else message)
        # If the user signals doubt or correction, nudge the model to
        # re-verify its previous answer instead of confidently repeating it.
        if not model_message and _last_assistant_exists(msgs) and _looks_like_correction(message):
            full_message += ("\n\n[Systeemnotitie: de gebruiker corrigeert of "
                             "betwijfelt je vorige antwoord. Controleer je "
                             "redenering of berekening zorgvuldig opnieuw "
                             "voordat je antwoordt.]")
        # Persist the exact model-facing text only when it differs from the
        # displayed message (i.e. attachments or a regenerate override were
        # involved) so Ctrl+R can resend identical context later.
        self._record_model_message = full_message if (context_prefix or model_message) else None

        mode_label = (mode_override or self.mode.get()).split(" ·")[0]
        mode = resolve_model_mode(mode_label)

        # Remember which files were attached so they stay visible in the transcript
        self._pending_attachments = [fp.name for fp in self._attached_files]

        # Try local intent first (works even if Ollama is offline)
        social = classify_social_intent(message, clean_history)
        if social is not None:
            self._handle_local_response(message, social.response, social.intent.value)
            return

        # Ollama required from here
        if not mode or not mode["available"]:
            self.refresh_runtime()
            return

        # A new user message safely cancels any still-running quality check.
        if getattr(self, "_quality_cancel", None) is not None:
            self._quality_cancel.set()
        self.sending = True
        self.cancel_event = threading.Event()
        self.stream_queue = Queue()
        self._answer = ""
        self._diagnostics = {}
        self.input.configure(state="disabled")
        self.send_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        # Bind this generation to the owning session — survives navigation.
        self._gen_sid = self.session["id"]
        self._gen_user_message = message
        self._gen_attachments = list(self._pending_attachments)
        self._gen_model_message = self._record_model_message

        # Insert user message into display.  Remember where the raw streamed
        # tail begins so finish() can re-render only this exchange instead of
        # rebuilding the whole transcript.
        raw = self.messages._textbox
        self._stream_start = raw.index("end-1c")
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        raw.insert("end", f"Jij\n{message}\n", "user")
        if self._pending_attachments:
            raw.insert("end", "📎 " + ", ".join(self._pending_attachments) + "\n", "user_stamp")
        raw.insert("end", "\n", "user")
        raw.insert("end", "MARWANA AI\n", "assistant")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        # Clear attachments
        self._attached_files.clear()
        self._update_attachment_bar()

        def work():
            try:
                for fragment in ollama_chat_stream(mode["model"], history, full_message,
                                                    self.cancel_event, self._diagnostics, mode,
                                                    check_intent=False):
                    if self.cancel_event.is_set():
                        self.stream_queue.put(("stopped", None))
                        return
                    self.stream_queue.put(("chunk", fragment))
            except Exception as error:
                self.stream_queue.put(("error", error))
            else:
                self.stream_queue.put(("stopped" if self.cancel_event.is_set() else "done", None))

        threading.Thread(target=work, daemon=True).start()
        self.poll(message)

    def _handle_local_response(self, user_message: str, response: str, intent: str):
        """Handle Conversation Intelligence responses without Ollama."""
        # Insert user message
        raw = self.messages._textbox
        self._stream_start = raw.index("end-1c")
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        raw.insert("end", f"Jij\n{user_message}\n", "user")
        if self._pending_attachments:
            raw.insert("end", "📎 " + ", ".join(self._pending_attachments) + "\n", "user_stamp")
        raw.insert("end", "\n", "user")
        raw.insert("end", "MARWANA AI\n", "assistant")
        raw.insert("end", response + "\n\n")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        # Save to session
        user_record = {"role": "user", "content": user_message}
        if self._pending_attachments:
            user_record["attachments"] = list(self._pending_attachments)
        if self._record_model_message:
            user_record["model_message"] = self._record_model_message
        self._record_model_message = None
        assistant_record = {"role": "assistant", "content": response}
        if self._pending_variants:
            assistant_record["variants"] = self._pending_variants + [response]
            assistant_record["active_variant"] = len(assistant_record["variants"]) - 1
        self._pending_variants = []
        self.session["messages"].extend([user_record, assistant_record])
        self.session = save_session(self.session)
        self._pending_attachments = []
        self._maybe_autotitle(user_message)
        self._maybe_compact()

        # Clear input
        self.input.delete("1.0", "end")
        self._attached_files.clear()
        self._update_attachment_bar()

        # Show local diagnostics
        self._diagnostics = {
            "prompt_tokens": 0,
            "backend": "Conversation Intelligence (geen model)",
        }
        self.show_diagnostics()
        self._render_stream_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self.refresh_sessions()

    def poll(self, user_message):
        parts = []
        terminal = None
        try:
            while len(parts) < 24:
                event, value = self.stream_queue.get_nowait()
                if event == "chunk":
                    parts.append(value)
                else:
                    terminal = (event, value)
                    break
        except Empty:
            pass

        if parts:
            self._answer += "".join(parts)
            # Streamed text may only be painted into the chat that owns the
            # generation — never into a different session the user opened.
            if self._gen_displayed():
                self.messages.configure(state="normal")
                self.messages._textbox.insert("end", "".join(parts))
                if self._theme_config.get("auto_scroll", True):
                    self.messages.see("end")
                self.messages.configure(state="disabled")

        if terminal:
            if terminal[0] == "done":
                self.finish(user_message)
            elif terminal[0] == "stopped":
                self.finish_stopped()
            else:
                self.finish_error(terminal[1])
            return

        self._poll_job = self.window.after(30, lambda: self.poll(user_message))

    def finish(self, user_message):
        # The answer belongs to the session that started the generation —
        # the user may be viewing a different chat right now.
        gen_sid = self._gen_sid or (self.session or {}).get("id")
        displayed = bool(self.session and gen_sid
                         and self.session.get("id") == gen_sid)
        owner = self.session if displayed else get_session(gen_sid)
        if owner is None:
            owner = {"id": gen_sid, "messages": []}
        user_record = {"role": "user", "content": user_message}
        if self._gen_attachments:
            user_record["attachments"] = list(self._gen_attachments)
        self._pending_attachments = []
        if self._gen_model_message:
            user_record["model_message"] = self._gen_model_message
        self._gen_model_message = None
        assistant_record = {"role": "assistant", "content": self._answer}
        if self._pending_variants:
            assistant_record["variants"] = self._pending_variants + [self._answer]
            assistant_record["active_variant"] = len(assistant_record["variants"]) - 1
        self._pending_variants = []
        owner.setdefault("messages", []).extend([user_record, assistant_record])
        saved = save_session(owner)
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._record_model_message = None
        self.sending = False
        if displayed:
            self.session = saved
            self._maybe_autotitle(user_message)
            self._maybe_compact()
            self.input.configure(state="normal")
            self.input.delete("1.0", "end")
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.show_diagnostics()
            self._render_stream_tail()
            self._update_variant_nav()
            self._update_reaction_bar()
            self._update_quality_ui()
            self._maybe_quality_check(user_message)
        else:
            # Generation ended while another chat is on screen: persist was
            # done above; just free the UI for the current chat.
            self._sync_generation_ui()
        self.refresh_sessions()

    def _render_stream_tail(self):
        """Replace the raw streamed tail with formatted messages — only the
        last exchange is re-rendered, not the whole transcript."""
        raw = self.messages._textbox
        start = getattr(self, "_stream_start", None)
        self.messages.configure(state="normal")
        if start:
            try:
                raw.delete(start, "end")
            except Exception:
                pass
        configure_tags(raw, self._theme_config)
        tail = self.session["messages"][-2:] if self.session else []
        render_messages(raw, tail, self._theme_config)
        if self._theme_config.get("auto_scroll", True):
            self.messages.see("end")
        self.messages.configure(state="disabled")
        self._stream_start = None

    def _clear_stream_tail(self):
        """Remove the raw streamed tail when the exchange was never saved."""
        raw = self.messages._textbox
        start = getattr(self, "_stream_start", None)
        if not start:
            render_transcript(raw, self.session.get("messages", []) if self.session else [],
                              self._theme_config)
            return
        self.messages.configure(state="normal")
        try:
            raw.delete(start, "end")
        except Exception:
            pass
        self.messages.configure(state="disabled")
        self._stream_start = None

    def _maybe_autotitle(self, first_user_message: str):
        """Name a still-untitled session after its first user message."""
        if not self.session:
            return
        title = (self.session.get("title") or "").strip()
        if title and title != "Nieuw gesprek":
            return
        user_msgs = [m for m in self.session.get("messages", []) if m.get("role") == "user"]
        if len(user_msgs) != 1:
            return
        snippet = " ".join(first_user_message.split())[:60].rstrip(" ,.;:")
        if not snippet:
            return
        if len(snippet) >= 60:
            snippet = snippet.rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
        self.session["title"] = snippet[:1].upper() + snippet[1:]
        self.session = save_session(self.session)
        self.title.configure(text=self.session["title"])
        self.refresh_sessions()
        self._auto_title = self.session["title"]
        mode_label = self.mode.get()
        threading.Thread(target=self._generate_model_title, args=(mode_label,), daemon=True).start()

    def _wait_for_idle(self, timeout: float = 180.0):
        """Background AI work yields to an active generation so the user's next
        message is never queued behind a title or digest request."""
        deadline = time.time() + timeout
        while self.sending and time.time() < deadline:
            time.sleep(1.5)

    def _generate_model_title(self, mode_label: str):
        """Ask the active model for a concise title; falls back silently."""
        try:
            self._wait_for_idle()
            if self.sending or not self.session:
                return
            mode = resolve_model_mode(mode_label.split(" ·")[0])
            if not mode or not mode["available"] or not self.session:
                return
            session_id = self.session["id"]
            excerpt = "\n".join(
                f"{m.get('role')}: {m.get('content', '')[:400]}"
                for m in self.session.get("messages", [])[:4]
            )
            if not excerpt.strip():
                return
            from core.ai_lab import ollama_chat
            raw = ollama_chat(mode["model"], [],
                              "Geef een korte titel (maximaal 5 woorden, Nederlands, "
                              "geen aanhalingstekens, geen punt aan het eind) voor dit "
                              f"gesprek:\n{excerpt}", check_intent=False)
            title = " ".join(str(raw).split()).strip("\"'“”‘’ .")
            if not title or len(title) > 60:
                return
            def apply():
                # Only replace the heuristic title; never override a user rename
                # or a title that changed while the model was thinking.
                if (self.session and self.session.get("id") == session_id
                        and self.session.get("title") == getattr(self, "_auto_title", None)):
                    self.session["title"] = title[:1].upper() + title[1:]
                    self.session = save_session(self.session)
                    self.title.configure(text=self.session["title"])
                    self.refresh_sessions()
            self.window.after(0, apply)
        except Exception:
            pass

    def _maybe_compact(self):
        """Schedule a background digest of old middle turns when enough
        uncovered messages have accumulated."""
        if not self.session or self.sending:
            return
        msgs = self.session.get("messages", [])
        covered = int(self.session.get("digest_covered", 1) or 1)
        middle_end = len(msgs) - COMPACT_KEEP_RECENT
        if middle_end - covered < COMPACT_MIN_UNCOVERED:
            return
        mode = resolve_model_mode(self.mode.get().split(" ·")[0])
        if not mode or not mode["available"]:
            return
        session_id = self.session["id"]
        middle = msgs[covered:middle_end]
        middle_text = "\n\n".join(
            f"{m.get('role')}: {m.get('content', '')[:1200]}" for m in middle
        )[:COMPACT_MAX_SOURCE_CHARS]
        threading.Thread(
            target=self._compact_worker,
            args=(session_id, mode["model"], covered, middle_end,
                  self.session.get("digest") or "", middle_text),
            daemon=True,
        ).start()

    def _compact_worker(self, session_id, model, covered, middle_end,
                        prior_digest, middle_text):
        """Summarize compacted turns into the session digest (background)."""
        try:
            self._wait_for_idle()
            if self.sending:
                return
            from core.ai_lab import ollama_chat, remember_fact
            prompt = (
                "Vat dit deel van een gesprek samen in maximaal 120 woorden "
                "(Nederlands). Behoud feiten, namen, getallen, bestands- en "
                "code-beslissingen en open vragen. Wees bondig.\n\n"
                "Als de gebruiker in dit deel iets blijvends over zichzelf of "
                "voorkeuren deelt (studie, doelen, technische voorkeuren), "
                "zet die feiten onder een aparte regel 'FEITEN:' als "
                "streepjeslijst (max 5, elk max 15 woorden). Als er geen "
                "blijvende feiten zijn, zet 'GEEN' op die regel.\n\n"
            )
            if prior_digest:
                prompt += f"Eerdere samenvatting:\n{prior_digest}\n\n"
            prompt += f"Gesprek:\n{middle_text}"
            raw_digest = ollama_chat(model, [], prompt, check_intent=False)
            digest_part, sep, facts_part = raw_digest.partition("FEITEN:")
            digest = " ".join(digest_part.split())[:1500]
            if not digest:
                return
            # Persist durable user facts discovered while compacting so the
            # cross-session memory learns passively from long conversations.
            if sep:
                for line in facts_part.splitlines():
                    fact = line.strip().lstrip("-*•").strip()
                    if fact and fact.upper() != "GEEN":
                        try:
                            remember_fact(fact[:200])
                        except Exception:
                            pass

            def apply():
                sess = get_session(session_id)
                if not sess:
                    return
                # The covered prefix must be unchanged or the digest would
                # describe a different slice of the conversation.
                if int(sess.get("digest_covered", 1) or 1) != covered:
                    return
                sess["digest"] = digest
                sess["digest_covered"] = middle_end
                save_session(sess)
                if self.session and self.session.get("id") == session_id:
                    self.session = sess
                    self.refresh_sessions()
            self.window.after(0, apply)
        except Exception:
            pass

    def finish_stopped(self):
        displayed = self._gen_displayed()
        self._pending_variants = []
        self.sending = False
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._gen_model_message = None
        self.connection.configure(text="Generatie gestopt; onvolledig antwoord niet opgeslagen.", text_color=MUTED)
        if displayed:
            self.input.configure(state="normal")
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            # The streamed exchange was never persisted — remove the raw
            # tail so the phantom bubbles disappear.
            self._clear_stream_tail()
        else:
            self._sync_generation_ui()

    def finish_error(self, error):
        displayed = self._gen_displayed()
        self._pending_variants = []
        self.sending = False
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._gen_model_message = None
        self.connection.configure(text=f"AI niet bereikbaar: {error}", text_color="#D99A9A")
        if displayed:
            self.input.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self._clear_stream_tail()
        else:
            self._sync_generation_ui()
        self.refresh_runtime()

    def stop(self):
        if self.cancel_event:
            self.cancel_event.set()
            self.connection.configure(text="Generatie wordt gestopt…", text_color=MUTED)

    # ─── Regenerate ───────────────────────────────────────────────────────

    def _regenerate_last(self, mode_name=None):
        """Re-generate the most recent AI answer with the same user message.
        ``mode_name`` regenerates with a different model mode; the result is
        stored as a variant so the user can compare answers with ‹ ›."""
        if self.sending or not self.session:
            return
        msgs = self.session.get("messages", [])
        if len(msgs) < 2:
            return

        last_user_record = None
        for m in reversed(msgs):
            if m["role"] == "user":
                last_user_record = m
                break
        if not last_user_record:
            return
        last_user = last_user_record["content"]

        # Remove the last exchange (assistant answers, then the user message
        # itself) so send() re-adds the user turn exactly once.  Previous
        # answers are kept as variants so the user can flip back and forth.
        self._pending_variants = []
        popped_assistants = []
        while msgs and msgs[-1]["role"] == "assistant":
            popped_assistants.insert(0, msgs.pop())
        if msgs and msgs[-1]["role"] == "user":
            msgs.pop()
        for old in popped_assistants:
            self._pending_variants.extend(old.get("variants") or [old.get("content", "")])
        self._pending_variants = [v for v in self._pending_variants if v]
        self.session["messages"] = msgs
        self.session = save_session(self.session)

        # Re-render and re-send.  model_message preserves the original
        # attachment context so a regenerate sends identical model input.
        self.open_session(self.session)
        self.input.delete("1.0", "end")
        self.input.insert("1.0", last_user)
        self.send(model_message=last_user_record.get("model_message"),
                  mode_override=mode_name)

    def _insert_template(self, phrase: str):
        """Insert a prompt-template phrase into the input box for editing."""
        self.input.configure(state="normal")
        current = self.input.get("1.0", "end-1c").strip()
        self.input.delete("1.0", "end")
        self.input.insert("1.0", (current + " " + phrase).strip() if current else phrase)
        self.input.focus_set()

    def _handle_slash_command(self, message: str):
        """Process /-commands locally; returns a reply string or None."""
        from core.ai_lab import load_user_memory, remember_fact, forget_memory
        parts = message.strip().split(None, 1)
        cmd = parts[0].casefold()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in {"/onthoud", "/onth"}:
            if not arg:
                return "Gebruik: /onthoud <feit over jou>"
            try:
                added = remember_fact(arg)
            except ValueError as exc:
                return str(exc)
            return (f"Onthouden: {arg}" if added
                    else f"Dat wist ik al: {arg}")

        if cmd in {"/vergeet", "/verget"}:
            if not arg:
                return ("Gebruik: /vergeet <tekst> of /vergeet <nummer> "
                        "of /vergeet alles")
            removed = forget_memory(arg)
            if removed:
                return f"Vergeten ({removed} item(en) verwijderd)."
            return "Niets gevonden om te vergeten."

        if cmd in {"/geheugen", "/memory"}:
            entries = load_user_memory()
            if not entries:
                return ("Ik weet nog niets over je. Probeer bijvoorbeeld: "
                        "/onthoud ik studeer wiskunde")
            listing = "\n".join(f"{i + 1}. {e}" for i, e in enumerate(entries))
            return f"Wat ik over je weet ({len(entries)}):\n{listing}"

        if cmd in {"/modus", "/mode"}:
            from core.ai_lab import resolve_model_mode
            mode = resolve_model_mode(self.mode.get().split(" ·")[0])
            if not mode:
                return "Geen actieve modus gevonden."
            status = "beschikbaar" if mode.get("available") else "NIET geïnstalleerd"
            return (f"Actieve modus: {self.mode.get()}\n"
                    f"Model: {mode['model']} ({status})\n"
                    f"Context: {mode.get('context_size')} · temp {mode.get('temperature')}")

        if cmd in {"/models", "/modellen"}:
            from core.ai_lab import ollama_models, available_model_modes
            installed = {m["name"] for m in ollama_models()}
            if not installed:
                return "Geen Ollama-modellen gevonden. Start Ollama of installeer een model."
            from core.ai_lab import resolve_model_mode
            active_model = (resolve_model_mode(self.mode.get().split(" ·")[0]) or {}).get("model")
            lines = []
            for m in available_model_modes():
                mark = " ← actief" if m["model"] == active_model else ""
                lines.append(f"{'✓' if m['available'] else '✗'} {m['name']} — {m['model']}{mark}")
            return "Modi en modellen:\n" + "\n".join(lines)

        if cmd in {"/help", "/hulp", "/?"}:
            return ("Commando's:\n"
                    "/onthoud <feit> — ik onthoud iets over jou\n"
                    "/vergeet <tekst|nr|alles> — verwijder herinneringen\n"
                    "/geheugen — toon wat ik over je weet\n"
                    "/modus — actieve modus en model\n"
                    "/models — alle modi en Ollama-modellen\n"
                    "/help — dit overzicht")

        return None

    def _quick_followup(self, prompt: str):
        """Send a canned follow-up prompt without typing it manually."""
        if self.sending or not self.session:
            return
        msgs = self.session.get("messages", [])
        if not any(m.get("role") == "assistant" for m in msgs):
            self.connection.configure(text="Nog geen antwoord om op verder te gaan.", text_color=MUTED)
            return
        self.input.delete("1.0", "end")
        self.input.insert("1.0", prompt)
        self.send()

    # ─── Variants & Reactions ─────────────────────────────────────────────

    def _last_assistant_message(self):
        if not self.session:
            return None
        msgs = self.session.get("messages", [])
        return msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None

    def _update_variant_nav(self):
        for child in self.variant_frame.winfo_children():
            child.destroy()
        last = self._last_assistant_message()
        variants = (last or {}).get("variants") or []
        if len(variants) < 2:
            return
        idx = int(last.get("active_variant", len(variants) - 1))
        t = self._theme_config
        ib = {"width": 26, "height": 22, "fg_color": "transparent",
              "hover_color": t["selected"], "text_color": t["muted"],
              "font": ("Segoe UI", 10)}
        prev_btn = ctk.CTkButton(self.variant_frame, text="‹", command=lambda: self._switch_variant(-1), **ib)
        prev_btn.pack(side="left", padx=1)
        if idx <= 0:
            prev_btn.configure(state="disabled")
        ctk.CTkLabel(self.variant_frame, text=f"{idx + 1}/{len(variants)}",
                     text_color=t["muted"], font=("Segoe UI", 9)).pack(side="left", padx=3)
        next_btn = ctk.CTkButton(self.variant_frame, text="›", command=lambda: self._switch_variant(1), **ib)
        next_btn.pack(side="left", padx=1)
        if idx >= len(variants) - 1:
            next_btn.configure(state="disabled")

    def _switch_variant(self, delta: int):
        last = self._last_assistant_message()
        if not last or self.sending:
            return
        variants = last.get("variants") or []
        if len(variants) < 2:
            return
        idx = int(last.get("active_variant", len(variants) - 1)) + delta
        idx = max(0, min(idx, len(variants) - 1))
        last["active_variant"] = idx
        last["content"] = variants[idx]
        self.session = save_session(self.session)
        self.open_session(self.session)
        self._update_reaction_bar()

    def _update_reaction_bar(self):
        for child in self.react_frame.winfo_children():
            child.destroy()
        last = self._last_assistant_message()
        if not last:
            return
        active = set(last.get("reactions", []))
        t = self._theme_config
        for emoji in REACTION_EMOJIS:
            is_on = emoji in active
            ctk.CTkButton(
                self.react_frame, text=emoji, width=30, height=22,
                fg_color=t["selected"] if is_on else "transparent",
                hover_color=t["selected"], font=("Segoe UI", 11),
                command=lambda e=emoji: self._toggle_reaction(e),
            ).pack(side="left", padx=1)

    def _toggle_reaction(self, emoji: str):
        last = self._last_assistant_message()
        if not last or self.sending:
            return
        reactions = list(last.get("reactions", []))
        if emoji in reactions:
            reactions.remove(emoji)
        else:
            if len(reactions) >= MAX_REACTIONS:
                reactions.pop(0)
            reactions.append(emoji)
        last["reactions"] = reactions
        self.session = save_session(self.session)
        self.open_session(self.session)
        self._update_reaction_bar()

    # ─── Teacher Intelligence / Kwaliteitscontrole ───────────────────────

    def _quality_config(self):
        cfg = load_config().get("ai", {})
        enabled = bool(cfg.get("quality_checks", True))
        try:
            rounds = int(cfg.get("max_review_rounds", 1) or 1)
        except (TypeError, ValueError):
            rounds = 1
        return enabled, max(0, min(2, rounds))

    def _maybe_quality_check(self, user_message: str):
        """Schedule the QA pipeline for the just-finished model answer.

        Runs on a daemon thread; yields to an active generation via
        _wait_for_idle inside the worker.  The original answer is never
        touched here — adoption happens only for a successful improved
        version, with the original preserved as a variant.
        """
        enabled, max_rounds = self._quality_config()
        if not enabled or not self.session or self.sending:
            return
        msgs = self.session.get("messages", [])
        last = msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
        if not last or last.get("quality"):
            return
        answer = last.get("content", "")
        if len(answer) < 60:
            return
        mode = resolve_model_mode(self.mode.get().split(" ·")[0])
        if not mode or not mode["available"]:
            return
        session_id = self.session["id"]
        msg_id = last.get("id")
        model = mode["model"]
        # Fase 6.5: bounded context snapshot for task-intent classification.
        # Everything before the produced answer (user + assistant turns);
        # primitives only — no widget/session objects cross the thread.
        context = [
            {"role": m.get("role"), "content": m.get("content", "")}
            for m in msgs[:-1]
            if m.get("role") in {"user", "assistant"}
            and isinstance(m.get("content"), str)
        ][-24:]
        self._quality_running = True
        self._quality_session_id = session_id
        self._quality_cancel = threading.Event()
        self._update_quality_ui()
        threading.Thread(
            target=self._quality_worker,
            args=(session_id, msg_id, user_message, answer, model, max_rounds,
                  self._quality_cancel, context),
            daemon=True,
        ).start()

    @staticmethod
    def _task_metadata(question, answer, context):
        """Fase 6.5: classify intent/response/strategy -> compact dict.

        Advisory metadata only; classification failure returns None and
        must never break the quality pipeline.
        """
        try:
            from core.task_intent import classify_task_intent
            from core.response_classifier import classify_response
            from core.quality_strategy import (
                build_quality_strategy, task_metadata)
            intent = classify_task_intent(question, context)
            response = classify_response(answer)
            strategy = build_quality_strategy(intent, response)
            return task_metadata(intent, response, strategy)
        except Exception:
            return None

    def _quality_worker(self, session_id, msg_id, question, answer, model,
                        max_rounds, cancel_event=None, context=None):
        report = None
        try:
            self._wait_for_idle()
            if self.sending:
                # Another generation started meanwhile — abort honestly.
                def abort():
                    self._quality_running = False
                    self._update_quality_ui()
                self.window.after(0, abort)
                return
            from core.teacher_intel import QualityReport, run_quality_pipeline
            report = run_quality_pipeline(model, question, answer,
                                          max_rounds=max_rounds,
                                          cancel_event=cancel_event)
            # Fase 6.5: attach compact task metadata — separate guard so a
            # classification failure can never discard a good report.
            report.task = self._task_metadata(question, answer, context)
        except Exception as exc:
            from core.teacher_intel import QualityReport
            report = QualityReport(error=f"Kwaliteitscontrole mislukt: {exc}")

        def apply():
            self._quality_running = False
            sess = get_session(session_id)
            if not sess:
                return
            target = None
            for m in reversed(sess.get("messages", [])):
                if m.get("role") != "assistant":
                    continue
                if m.get("id") == msg_id or m.get("content") == answer:
                    target = m
                    break
            if target is None:
                return
            target["quality"] = report.to_dict()
            # Adopt the improved version only when the pipeline verified it;
            # the original stays recoverable as a variant (‹ ›).
            if report.improved and report.improved_text:
                original = target.get("content", "")
                variants = list(target.get("variants") or [original])
                if not variants or variants[-1] != original:
                    variants.append(original)
                variants.append(report.improved_text)
                target["variants"] = variants
                target["active_variant"] = len(variants) - 1
                target["content"] = report.improved_text
            save_session(sess)
            if self.session and self.session.get("id") == session_id:
                self.session = sess
                if not self.sending:
                    self.open_session(sess)
                else:
                    self._update_quality_ui()
                self.refresh_sessions()
        try:
            self.window.after(0, apply)
        except Exception:
            # Chat window closed while the worker ran — nothing to update.
            pass

    _QUALITY_COMPACT_NL = {
        "approved": "✓ goedgekeurd",
        "attention": "⚠ aandacht",
        "insufficient": "◐ gedeeltelijk",
        "failed": "✗ controle mislukt",
        # not_checked stays quiet — nothing was actually checked.
    }

    def _update_quality_ui(self):
        if not self.session:
            self.quality_label.configure(text="")
            return
        msgs = self.session.get("messages", [])
        last = msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
        q = (last or {}).get("quality")
        if q is None:
            if (getattr(self, "_quality_running", False)
                    and getattr(self, "_quality_session_id", None) == self.session.get("id")):
                self.quality_label.configure(text="⏳ Kwaliteitscontrole…",
                                             text_color=MUTED)
            else:
                self.quality_label.configure(text="")
            return
        # Fase 5B.8B: compact indicator from overall_status — a technical
        # error is never shown as a content verdict.
        q = q if isinstance(q, dict) else {}
        err = str(q.get("error") or "")
        overall = str(q.get("overall_status") or "")
        improved = bool(q.get("improved"))
        if err and ("annuleerd" in err.casefold() or "geannuleerd" in err.casefold()):
            self.quality_label.configure(text="■ geannuleerd", text_color=MUTED)
            return
        if err:
            self.quality_label.configure(text="✗ controle mislukt",
                                         text_color="#D99A9A")
            return
        label = self._QUALITY_COMPACT_NL.get(overall, "")
        if not label:
            self.quality_label.configure(text="")
            return
        text = ("✨ " if improved else "") + label
        if improved or overall == "approved":
            color = CYAN
        elif overall in ("attention", "failed"):
            color = "#D99A9A"
        else:
            color = MUTED
        self.quality_label.configure(text=text, text_color=color)

    def _show_quality_report(self):
        if not self.session:
            return
        last = self._last_assistant_message()
        q = (last or {}).get("quality")
        if not q:
            self.connection.configure(
                text="Nog geen kwaliteitscontrole voor dit antwoord.", text_color=MUTED)
            return
        win = ctk.CTkToplevel(self.window)
        win.title("Kwaliteitscontrole — MARWANA AI")
        win.geometry("560x640")
        win.configure(fg_color=self._theme_config["sidebar"])
        win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(win)
        win.transient(self.window)
        self._track_popup(win)
        t = self._theme_config
        content = ctk.CTkScrollableFrame(win, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=16)

        tone_colors = {"": t["text"], "muted": t["muted"], "good": CYAN,
                       "warn": "#E0B36A", "bad": "#D99A9A", "cyan": CYAN}

        def section(title):
            ctk.CTkLabel(content, text=title, text_color=CYAN,
                          font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(12, 4))

        def row(parent, label, value, tone=""):
            frame = ctk.CTkFrame(parent, fg_color="transparent")
            frame.pack(fill="x", pady=2)
            ctk.CTkLabel(frame, text=label, text_color=t["muted"],
                          font=("Segoe UI", 10), width=190,
                          anchor="w").pack(side="left")
            ctk.CTkLabel(frame, text=value,
                          text_color=tone_colors.get(tone, t["text"]),
                          font=("Segoe UI", 10), anchor="w",
                          wraplength=320, justify="left").pack(
                              side="left", fill="x", expand=True)

        def render_section(sec, parent):
            for label, value, tone in sec["rows"]:
                row(parent, label, value, tone)
            # Fase 5B.8D: rejected improvement proposal — read-only
            # preview, never selectable via the ‹ › variant navigation.
            cmp_ = sec.get("compare")
            if cmp_:
                ctk.CTkLabel(parent, text=cmp_["label"],
                              text_color=t["muted"],
                              font=("Segoe UI", 10, "bold")).pack(
                                  anchor="w", pady=(6, 2))
                box = ctk.CTkTextbox(parent, height=140, wrap="word",
                                     font=("Segoe UI", 10),
                                     fg_color=t["sidebar"])
                box.pack(fill="x", pady=(0, 2))
                box.insert("1.0", str(cmp_.get("text") or ""))
                box.configure(state="disabled")
                if cmp_.get("note"):
                    ctk.CTkLabel(parent, text=cmp_["note"],
                                  text_color=t["muted"],
                                  font=("Segoe UI", 9), wraplength=500,
                                  justify="left").pack(anchor="w",
                                                      pady=(0, 4))

        # Fase 5B.8B: render the pure display model — robust against old
        # or partial QualityReport dicts. Fase 6.6: collapsible sections
        # render closed by default (metadata must not overshadow results).
        for sec in _quality_report_model(q):
            if sec.get("collapsible"):
                state = {"open": False}
                body = ctk.CTkFrame(content, fg_color="transparent")
                hdr = ctk.CTkButton(
                    content, text="▸ " + sec["title"], anchor="w",
                    fg_color="transparent", hover_color=t["sidebar"],
                    text_color=CYAN, font=("Segoe UI", 12, "bold"))

                def toggle(st=state, b=body, s=sec, h=hdr):
                    if st["open"]:
                        b.pack_forget()
                        st["open"] = False
                        h.configure(text="▸ " + s["title"])
                    else:
                        b.pack(fill="x", pady=(0, 4))
                        st["open"] = True
                        h.configure(text="▾ " + s["title"])
                        if not getattr(b, "_rendered", False):
                            render_section(s, b)
                            b._rendered = True

                hdr.configure(command=toggle)
                hdr.pack(anchor="w", pady=(12, 2), fill="x")
                continue
            section(sec["title"])
            render_section(sec, content)
        ctk.CTkLabel(content,
                     text="Het oorspronkelijke antwoord blijft bewaard als variant — "
                          "gebruik ‹ › om te wisselen.",
                     text_color=t["muted"], font=("Segoe UI", 9),
                     wraplength=500, justify="left").pack(anchor="w", pady=(14, 4))

    # ─── Diagnostics ──────────────────────────────────────────────────────

    def show_diagnostics(self):
        if not self._theme_config.get("show_diagnostics", True):
            self.diagnostics.configure(text="")
            return

        data = self._diagnostics or latest_chat_diagnostics(self._active_model)
        if not data:
            self.diagnostics.configure(text="")
            return

        if data.get("prompt_tokens") == 0 and data.get("backend") == "Conversation Intelligence (geen model)":
            self.diagnostics.configure(
                text="MARWANA AI (Lokaal) · sociaal antwoord · 0 prompttokens · <0.01s (geen model)"
            )
            return

        prompt = data.get("prompt_tokens") or f"~{data.get('estimated_prompt_tokens', '?')}"
        speed = data.get("generation_tokens_per_second")
        speed_text = f"{speed} tok/s" if speed is not None else "—"
        first = data.get("time_to_first_token_seconds")
        first_text = f"{first}s" if first is not None else "—"

        diag = (f"{data.get('model', '')} · context {data.get('context_size', '?')} · "
                f"prompt {prompt} tokens · TTFT {first_text} · {speed_text}")

        if data.get("math_verifier"):
            diag += f" · {data.get('math_verifier')}"

        if self.session and self.session.get("digest"):
            diag += " · oud deel samengevat"

        self.diagnostics.configure(text=diag)

    def _rebuild_ui(self):
        """Rebuild all widgets so theme/font changes apply everywhere, not just the transcript."""
        for child in self.window.winfo_children():
            child.destroy()
        self._build()
        self.refresh_runtime()
        self.refresh_sessions()
        self._update_attachment_bar()
        self._sync_generation_ui()
        if self.session:
            render_transcript(self.messages._textbox, self.session.get("messages", []), self._theme_config)
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()

    # ─── Settings Panel ───────────────────────────────────────────────────

    def _open_settings(self):
        settings_win = ctk.CTkToplevel(self.window)
        settings_win.title("MARWANA CHAT — Instellingen")
        settings_win.geometry("560x620")
        settings_win.configure(fg_color=self._theme_config["sidebar"])
        settings_win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(settings_win)
        settings_win.transient(self.window)
        self._track_popup(settings_win)

        config = load_config()
        chat_cfg = config.get("chat", {})
        t = self._theme_config

        content = ctk.CTkScrollableFrame(settings_win, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=16)

        def section(title):
            ctk.CTkLabel(content, text=title, text_color=CYAN,
                          font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(14, 6))

        def setting_row(label, widget_factory):
            row = ctk.CTkFrame(content, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=label, text_color=t["text"], font=("Segoe UI", 11),
                          width=200).pack(side="left")
            widget = widget_factory(row)
            widget.pack(side="right", padx=4)
            return widget

        def save_and_apply():
            config = load_config()
            config.setdefault("chat", {})
            config["chat"]["theme"] = theme_key_var.get()
            config["chat"]["font_size"] = int(font_size_var.get())
            config["chat"]["code_font_size"] = int(code_size_var.get())
            config["chat"]["show_timestamps"] = bool(timestamps_var.get())
            config["chat"]["code_line_numbers"] = bool(lineno_var.get())
            config["chat"]["compact_messages"] = bool(compact_var.get())
            config["chat"]["auto_scroll"] = bool(scroll_var.get())
            config["chat"]["confirm_delete"] = bool(confirm_var.get())
            config["chat"]["enter_sends"] = bool(enter_var.get())
            config["chat"]["math_rendering"] = bool(math_var.get())
            config["chat"]["emoji_display"] = bool(emoji_var.get())
            config["chat"]["show_diagnostics"] = bool(diag_var.get())
            config.setdefault("ai", {})["quality_checks"] = bool(qa_var.get())
            try:
                config["ai"]["max_review_rounds"] = max(0, min(2, int(rounds_var.get())))
            except (TypeError, ValueError):
                config["ai"]["max_review_rounds"] = 1
            save_config(config)
            self._theme_config = self._load_theme_config()
            settings_win.destroy()
            self._rebuild_ui()
            self.connection.configure(text="Instellingen opgeslagen en toegepast.", text_color=CYAN)

        # ── Thema ──
        section("Thema")
        theme_labels = {k: v["label"] for k, v in THEMES.items()}
        label_to_key = {v: k for k, v in theme_labels.items()}
        current_theme = chat_cfg.get("theme", "scientific_dark")
        theme_var = ctk.StringVar(value=theme_labels.get(current_theme, current_theme))
        theme_key_var = ctk.StringVar(value=current_theme)

        def _theme_changed(label):
            theme_key_var.set(label_to_key.get(label, label))

        setting_row("Thema", lambda p: ctk.CTkOptionMenu(p, values=list(theme_labels.values()),
                                                         variable=theme_var, width=180,
                                                         command=_theme_changed))

        # ── Weergave ──
        section("Weergave")
        font_size_var = ctk.StringVar(value=str(chat_cfg.get("font_size", 13)))
        setting_row("Tekstgrootte", lambda p: ctk.CTkOptionMenu(p, values=["11", "12", "13", "14", "15", "16"],
                                                                   variable=font_size_var, width=100))

        code_size_var = ctk.StringVar(value=str(chat_cfg.get("code_font_size", 11)))
        setting_row("Code lettergrootte", lambda p: ctk.CTkOptionMenu(p, values=["9", "10", "11", "12", "13", "14"],
                                                                        variable=code_size_var, width=100))

        timestamps_var = ctk.IntVar(value=1 if chat_cfg.get("show_timestamps", True) else 0)
        setting_row("Tijdstempels", lambda p: ctk.CTkSwitch(p, text="", variable=timestamps_var, onvalue=1, offvalue=0))

        lineno_var = ctk.IntVar(value=1 if chat_cfg.get("code_line_numbers", True) else 0)
        setting_row("Regelnummers in code", lambda p: ctk.CTkSwitch(p, text="", variable=lineno_var, onvalue=1, offvalue=0))

        compact_var = ctk.IntVar(value=1 if chat_cfg.get("compact_messages", False) else 0)
        setting_row("Compacte berichten", lambda p: ctk.CTkSwitch(p, text="", variable=compact_var, onvalue=1, offvalue=0))

        math_var = ctk.IntVar(value=1 if chat_cfg.get("math_rendering", True) else 0)
        setting_row("Wiskunderendering", lambda p: ctk.CTkSwitch(p, text="", variable=math_var, onvalue=1, offvalue=0))

        emoji_var = ctk.IntVar(value=1 if chat_cfg.get("emoji_display", True) else 0)
        setting_row("Emoji-weergave", lambda p: ctk.CTkSwitch(p, text="", variable=emoji_var, onvalue=1, offvalue=0))

        diag_var = ctk.IntVar(value=1 if chat_cfg.get("show_diagnostics", True) else 0)
        setting_row("Diagnostiek tonen", lambda p: ctk.CTkSwitch(p, text="", variable=diag_var, onvalue=1, offvalue=0))

        # ── Gedrag ──
        section("Gedrag")
        scroll_var = ctk.IntVar(value=1 if chat_cfg.get("auto_scroll", True) else 0)
        setting_row("Automatisch scrollen", lambda p: ctk.CTkSwitch(p, text="", variable=scroll_var, onvalue=1, offvalue=0))

        confirm_var = ctk.IntVar(value=1 if chat_cfg.get("confirm_delete", True) else 0)
        setting_row("Bevestiging bij verwijderen", lambda p: ctk.CTkSwitch(p, text="", variable=confirm_var, onvalue=1, offvalue=0))

        enter_var = ctk.IntVar(value=1 if chat_cfg.get("enter_sends", False) else 0)
        setting_row("Enter verstuurt bericht", lambda p: ctk.CTkSwitch(p, text="", variable=enter_var, onvalue=1, offvalue=0))

        # ── Kwaliteitscontrole ──
        section("Kwaliteitscontrole (Teacher Intelligence)")
        ai_cfg = config.get("ai", {})
        qa_var = ctk.IntVar(value=1 if ai_cfg.get("quality_checks", True) else 0)
        setting_row("Antwoorden controleren", lambda p: ctk.CTkSwitch(p, text="", variable=qa_var, onvalue=1, offvalue=0))
        rounds_var = ctk.StringVar(value=str(ai_cfg.get("max_review_rounds", 1)))
        setting_row("Max. verbeter-rondes", lambda p: ctk.CTkOptionMenu(
            p, values=["0", "1", "2"], variable=rounds_var, width=80))

        # ── Geheugen ──
        section("Geheugen (wat MARWANA AI over je weet)")
        from core.ai_lab import load_user_memory, forget_memory
        memories = load_user_memory()
        if not memories:
            ctk.CTkLabel(content, text="Nog geen herinneringen. Gebruik /onthoud <feit> in de chat.",
                          text_color=t["muted"], font=("Segoe UI", 10),
                          wraplength=460, justify="left").pack(anchor="w", pady=2)
        else:
            mem_box = ctk.CTkScrollableFrame(content, fg_color=t["input_bg"], height=120)
            mem_box.pack(fill="x", pady=4)
            for i, fact in enumerate(memories, 1):
                row = ctk.CTkFrame(mem_box, fg_color="transparent")
                row.pack(fill="x", padx=6, pady=2)
                ctk.CTkLabel(row, text=f"{i}. {fact}", text_color=t["text"],
                              font=("Segoe UI", 10), anchor="w",
                              wraplength=360, justify="left").pack(side="left", fill="x", expand=True)
                ctk.CTkButton(row, text="✕", width=24, height=22,
                              fg_color="transparent", hover_color="#4D3035",
                              text_color="#D99A9A", font=("Segoe UI", 10),
                              command=lambda idx=i: self._forget_memory_from_settings(idx, settings_win)).pack(side="right")
            def wipe_memory():
                if messagebox.askyesno("Geheugen wissen",
                                       "Weet MARWANA AI echt alles over je vergeten?",
                                       parent=settings_win):
                    forget_memory("alles")
                    settings_win.destroy()
                    self._open_settings()
            ctk.CTkButton(content, text="🧠 Wis alle herinneringen", width=200, height=28,
                          fg_color="#4D3035", hover_color="#69363E",
                          command=wipe_memory).pack(anchor="w", pady=(4, 0))

        # ── Buttons ──
        btn_row = ctk.CTkFrame(content, fg_color="transparent")
        btn_row.pack(fill="x", pady=(20, 0))
        primary(btn_row, "Opslaan & Toepassen", save_and_apply, width=180).pack(side="left")
        ctk.CTkButton(btn_row, text="Annuleren", width=100, fg_color="transparent",
                       hover_color=PANEL_ACTIVE, command=settings_win.destroy).pack(side="right")

    def _forget_memory_from_settings(self, index: int, settings_win):
        from core.ai_lab import forget_memory
        forget_memory(str(index))
        settings_win.destroy()
        self._open_settings()

    # ─── Shortcuts Help ───────────────────────────────────────────────────

    def _show_shortcuts_help(self):
        help_win = ctk.CTkToplevel(self.window)
        help_win.title("Sneltoetsen — MARWANA CHAT")
        help_win.geometry("420x400")
        help_win.configure(fg_color=self._theme_config["sidebar"])
        help_win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(help_win)
        help_win.transient(self.window)
        self._track_popup(help_win)

        t = self._theme_config
        ctk.CTkLabel(help_win, text="⌨ Sneltoetsen", font=("Segoe UI", 16, "bold"),
                      text_color=CYAN).pack(pady=(16, 12))

        shortcuts = [
            ("Ctrl+N", "Nieuw gesprek"),
            ("Ctrl+F", "Zoeken in open gesprek"),
            ("Ctrl+Shift+S", "Gesprek exporteren"),
            ("Ctrl+Enter / Shift+Enter", "Bericht versturen"),
            ("Escape", "Generatie stoppen"),
            ("Ctrl+Shift+C", "Laatste antwoord kopiëren"),
            ("Ctrl+R", "Laatste antwoord opnieuw genereren"),
            ("Ctrl+,", "Instellingen openen"),
            ("Ctrl+/", "Sneltoetsen tonen"),
        ]

        frame = ctk.CTkFrame(help_win, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=20, pady=8)

        for key, desc in shortcuts:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=key, text_color=CYAN, font=("Cascadia Mono", 11),
                          width=200, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=desc, text_color=t["text"],
                          font=("Segoe UI", 11), anchor="w").pack(side="left")

    # ─── Close ────────────────────────────────────────────────────────────

    def close(self):
        if getattr(self, "_quality_cancel", None) is not None:
            self._quality_cancel.set()
        if self.cancel_event:
            self.cancel_event.set()
        if self._poll_job:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
        if self._search_job:
            try:
                self.window.after_cancel(self._search_job)
            except Exception:
                pass
        self.window.destroy()


def open_marwana_chat(app):
    return MarwanaChat(app)
