"""Display-model en constanten voor MarwanaChat.

Geëxtraheerd uit apps/marwana_chat.py (M6-2): thema's,
emoji/sjabloon-tabellen, bestandslimieten en de pure
kwaliteitrapport-weergavemodel. Geen Tk-afhankelijkheid.
"""
from __future__ import annotations

from pathlib import Path

from ui.design import (BG, BG_ALT, BG_DEEPEST, CYAN, DANGER,
                       DANGER_SOFT, MUTED, NAVY, PANEL,
                       PANEL_ACTIVE, TEXT, primary)


# ─── Theme Definitions ───────────────────────────────────────────────────────

THEMES = {
    "scientific_dark": {
        "label": "Scientific Dark",
        "bg": BG_DEEPEST, "sidebar": BG, "header": BG_ALT, "chat_bg": "#080E16",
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
                   "assistant": "MarwanAI-antwoord"}.get(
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

