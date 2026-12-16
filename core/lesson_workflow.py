"""G4.7.5 — lesworkflow voor MarwanaAI Chat.

Orchestratie van de deterministische lespipeline::

    lesverzoek → is_lesson_request → plan_lesson → generate_content
      → content_to_lesson_spec → preview in chat
      → gebruiker past aan / bevestigt / annuleert
      → whiteboard.add_lesson (G4.6 executor + ConfirmationBroker)
      → deliver_lesson → nieuwe whiteboard-documenten

Ontwerpprincipes:

* **Geen LLM nodig.** Plan, content, verificatie, paginering en de
  whiteboard-payload zijn volledig deterministisch — de workflow is
  daardoor identiek voor Ollama, Gemini en offline gebruik. Er wordt
  geen betaalde call gedaan en geen providerarchitectuur aangeraakt.
* **Eén bron van waarheid.** Aanpassingen muteren ``plan`` /
  ``content`` en regenereren daarna spec + preview; er is geen
  tweede les-engine.
* **Eerlijkheid.** Unsupported edits en failed generators rapporteren
  dat; succes wordt pas geclaimd op een gevalideerd IPC-resultaat.
* **Veiligheid.** Plaatsing loopt via ``whiteboard.add_lesson``
  (permission level 2) door de bestaande ToolExecutor — zelfde
  confirm-dialoog, idempotency en audit als elke andere tool.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field, replace

from core.lesson_generator import (
    is_lesson_request as _is_lesson_request,
    plan_lesson,
)
from core.lesson_content import (
    generate_content,
    render_preview,
    add_exercises,
    add_graph,
)
from core.lesson_whiteboard import (
    content_to_lesson_spec,
    validate_lesson_spec,
)
from core.ai_tools.registry import ToolRequest

WORKFLOW_VERSION = "1.2"

# M6-5: lesprofielen. Standaard is het vaste negen-diaprofiel van de
# docente; ``generic`` behoudt de G4.7-sectionpipeline (compatibiliteit
# en fallback). Onbekende profiel-id's vallen terug op generic.
from core.lesson_profiles import (  # noqa: E402
    DEFAULT_LESSON_PROFILE,
    GENERIC_LESSON_PROFILE,
    build_lesson_profile,
)

# Een preview older dan dit vervalt: de docent moet een vers
# lesvoorstel genereren i.p.v. een mogelijk verouderde payload te
# bevestigen.
WORKFLOW_TTL_S = 1800.0


def _new_rid() -> str:
    return "les-" + uuid.uuid4().hex[:12]

_NUM_WORDS = {
    "een": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6,
    "zeven": 7, "acht": 8, "negen": 9, "tien": 10,
}
_NUM_RE = r"(\d+|" + "|".join(_NUM_WORDS) + r")"


def _to_int(tok: str) -> int | None:
    tok = (tok or "").strip()
    if tok.isdigit():
        return int(tok)
    return _NUM_WORDS.get(tok)


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

class WorkflowClarify(Exception):
    """Lesverzoek mist informatie; ``args[0]`` is de docentevraag."""


@dataclass
class LessonWorkflow:
    """Één actieve les in preview/staat."""
    request_id: str
    request_text: str
    plan: object                 # lesson_generator.LessonPlan
    content: object              # lesson_content.LessonContent
    spec: dict                   # lesson_whiteboard payload
    preview: str
    status: str = "preview"      # preview|placing|done|cancelled
    placed: dict | None = None
    place_done: bool = False     # M6-4: async-place leverde resultaat
    profile: str = ""            # M6-5: ""=generic, anders profiel-id
    designed: bool = False       # ANIMATION_24A: vast lesontwerp
    created: float = field(default_factory=time.monotonic)

    def to_summary(self) -> dict:
        return {
            "request_id": self.request_id,
            "topic": getattr(self.content, "topic", ""),
            "status": self.status,
            "pages": len(getattr(self.content, "pages", ()) or ()),
            "items": getattr(self.content, "item_count", 0),
        }


def is_expired(wf: LessonWorkflow,
               now: float | None = None) -> bool:
    """True als de preview zijn TTL heeft overschreden."""
    now = time.monotonic() if now is None else now
    return (now - wf.created) > WORKFLOW_TTL_S


# ---------------------------------------------------------------------
# Detectie
# ---------------------------------------------------------------------

def is_request(message: str) -> bool:
    """True als het bericht een (nieuw) lesverzoek is."""
    return _is_lesson_request(message or "")


_CANCEL_RE = re.compile(
    r"\b(annuleer\w*|niet\s+doen|nee\b|nee\s+geen|stop\b|afbreken|"
    r"laat\s+maar|vergeet\s+het|cancel)\b", re.IGNORECASE)

_CONFIRM_RE = re.compile(
    r"^\s*(ja|jo|joo|ok|okay|oke|bevestig\w*|akkoord|prima|"
    r"doe\s+maar|ga\s+door|doorvoeren|uitvoeren|prima\s+zo)\b",
    re.IGNORECASE)

_PLACE_RE = re.compile(
    r"\b(zet|plaats|verplaats|neem\s+plek|doe|zet\s+op|"
    r"op\s+het\s+whiteboard|op\s+mijn\s+whiteboard)\b"
    r"[^.?!]{0,60}\b(whiteboard|bord)\b|"
    r"\b(whiteboard|bord)\b[^.?!]{0,40}\b(doe|erop|zet|plaats)\b",
    re.IGNORECASE)


def classify(message: str) -> str:
    """``cancel`` | ``confirm`` | ``edit`` | ``other``."""
    low = (message or "").strip()
    if not low:
        return "other"
    if _CANCEL_RE.search(low):
        return "cancel"
    if _CONFIRM_RE.match(low) or _PLACE_RE.search(low):
        return "confirm"
    if _is_edit(low):
        return "edit"
    return "other"


def _is_edit(low: str) -> bool:
    return any((
        re.search(_NUM_RE + r"\s*pagina'?s?\b", low),
        re.search(_NUM_RE + r"\s*(minuten|min\b)", low)
        or re.search(r"\buur\b|half\s*uur", low),
        re.search(r"\b(voeg|extra|nog|meer)\b[^.]{0,40}"
                  r"oefening", low),
        re.search(r"\b(voeg|extra|nog|meer)\b[^.]{0,40}"
                  r"(grafiek|figuur|visualisatie|diagram)", low),
        re.search(r"\b(verwijder|weglaten|schrap|zonder)\b[^.]{0,40}"
                  r"(differentiatie|sectie|oefening)", low),
        re.search(r"\b(eenvoudiger|makkelijker|moeilijker|"
                  r"uitdagender|basisniveau)\b", low),
        re.search(r"\b(havo|vmbo|vwo|mbo)\b[^.]{0,15}\d?\b", low)
        and re.search(r"\b(les|uitleg|geschikt|voor|aan)\b", low),
        re.search(r"\b(les|lesje)\b[^.]{0,20}\b(aan|pas|wijzig|"
                  r"verander|pas\s+aan)\b", low),
    ))


# ---------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------

def _build(request_text: str, plan=None,
           profile: str | None = None) -> LessonWorkflow:
    plan = plan if plan is not None else plan_lesson(request_text)
    if getattr(plan, "needs_clarification", False):
        q = (getattr(plan, "clarification", "")
             or "Kunt u het onderwerp of de klas wat specifieker maken?")
        raise WorkflowClarify(q)

    # ANIMATION_24A: ontworpen lescatalogus — voor onderwerpen met
    # een gevalideerd classroom-ontwerp ( presently: de loodrechte
    # middellijn) wint dat ontwerp van de generieke profiel- en
    # section-pipeline. Preview/bevestiging/plaatsing lopen via
    # exact dezelfde paden; chat-bewerkingen worden eerlijk
    # geweigerd (het ontwerp is vast — nascholing gebeurt in het
    # Whiteboard-document zelf).
    designed = None
    try:
        from core import math_lesson
        designed = math_lesson.for_request(request_text)
    except Exception:
        designed = None
    if designed is not None:
        from core import math_lesson as _ml
        spec = _ml.to_payload(designed)
        problems = validate_lesson_spec(spec)
        if problems:
            raise WorkflowClarify(
                "Het ontworpen lesconcept is ongeldig "
                f"({problems[0]}). Probeer een ander onderwerp.")
        return LessonWorkflow(
            request_id=_new_rid(),
            request_text=request_text,
            plan=plan, content=designed, spec=spec,
            preview=_ml.preview_text(designed),
            profile="", designed=True)

    # M6-5: probeer's eerst het gevraagde lesprofiel; bij onbekend
    # profiel of fout valt de pipeline terug op de generieke
    # G4.7-sectionopbouw (nooit een kapotte les).
    profile_name = profile or DEFAULT_LESSON_PROFILE
    if profile_name == GENERIC_LESSON_PROFILE:
        profile_name = ""
    prof = None
    if profile_name:
        try:
            prof = build_lesson_profile(
                plan, request_text=request_text, profile=profile_name)
        except Exception:
            prof = None
        if prof is None:
            profile_name = ""

    if prof is not None:
        content, spec, preview = prof, prof.spec, prof.preview
    else:
        try:
            content = generate_content(plan)
            spec = content_to_lesson_spec(content)
        except Exception as e:
            raise WorkflowClarify(
                "De les kon niet automatisch worden opgebouwd "
                f"({type(e).__name__}). Probeer een concreter, "
                "wiskundig onderwerp.")
        preview = render_preview(content)
        if profile:
            # profiling gevraagd maar niet gebouwd → eerlijke noot
            preview += ("\n\nLet op: het gevraagde lesprofiel kon "
                        "niet worden opgebouwd; de generieke "
                        "sectie-indeling is gebruikt.")
    problems = validate_lesson_spec(spec)
    if problems:
        raise WorkflowClarify(
            "De gegenereerde les payload is ongeldig "
            f"({problems[0]}). Probeer een ander onderwerp.")
    return LessonWorkflow(
        request_id=_new_rid(),
        request_text=request_text,
        plan=plan, content=content, spec=spec,
        preview=preview, profile=profile_name)


def start(message: str, profile: str | None = None) -> LessonWorkflow:
    """Nieuwe workflow voor een lesverzoek; ``None`` als het bericht
    géén lesverzoek is. Werpt ``WorkflowClarify`` bij onvoldoende
    context of builder-fouten.

    ``profile`` selecteert het lesprofiel (M6-5): standaard
    ``personalized_nine_slide``; ``"generic"`` forceert de
    G4.7-sectionpipeline."""
    text = (message or "").strip()
    if not text or not is_request(text):
        return None
    return _build(text, profile=profile)


# ---------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------

def preview_message(wf: LessonWorkflow) -> str:
    """Compact chatoverzicht van de les ter beoordeling."""
    head = [f"LESVOORSTEL — {getattr(wf.content, 'topic', '')}"]
    meta = []
    lvl = getattr(wf.content, "education_level", None)
    if lvl:
        yg = getattr(wf.content, "year_group", None)
        meta.append(f"niveau {lvl}" + (f" {yg}" if yg else ""))
    meta.append(f"±{getattr(wf.content, 'duration_min', '?')} min")
    meta.append(f"{len(getattr(wf.content, 'pages', ()) or ())} "
                "pagina's")
    head.append(" · ".join(meta))
    head.append("")
    head.append(wf.preview)
    head.append("")
    head.append(
        "Zeg **ja** of **zet op whiteboard** om dit als nieuw "
        "document te plaatsen, pas aan (bv. 'voeg twee oefeningen "
        "toe', 'maak er vier pagina's van', 'verwijder de "
        "differentiatie'), of **annuleer**.")
    return "\n".join(head)


# ---------------------------------------------------------------------
# Edits (voor bevestiging)
# ---------------------------------------------------------------------

def _regen_from_plan(wf: LessonWorkflow, plan) -> None:
    """Regeneer content+spec+preview na een plan-wijziging.

    M6-5: een profiel-workflow (``wf.profile`` gezet) herbouwt via
    hetzelfde lesprofiel; een profieldat niet (meer) bouwbaar is valt
    terug op de generieke pipeline — de workflow blijft bruikbaar."""
    if getattr(wf, "profile", ""):
        try:
            prof = build_lesson_profile(
                plan, request_text=wf.request_text, profile=wf.profile)
        except Exception:
            prof = None
        if prof is not None:
            wf.plan, wf.content, wf.spec = plan, prof, prof.spec
            wf.preview = prof.preview
        else:
            wf.profile = ""
            content = generate_content(plan)
            spec = content_to_lesson_spec(content)
            wf.plan, wf.content, wf.spec = plan, content, spec
            wf.preview = render_preview(content) + \
                "\n\nLet op: het lesprofiel is vervallen; de " \
                "generieke sectie-indeling is gebruikt."
    else:
        content = generate_content(plan)
        spec = content_to_lesson_spec(content)
        wf.plan, wf.content, wf.spec = plan, content, spec
        wf.preview = render_preview(content)
    wf.status = "preview"
    wf.placed = None
    # nieuwe spec-versie → nieuwe request-identiteit: een oude
    # idempotency-key mag de aangepaste les nooit "replayen"
    wf.request_id = _new_rid()


def _regen_content(wf: LessonWorkflow, content) -> None:
    spec = content_to_lesson_spec(content)
    wf.content, wf.spec = content, spec
    wf.preview = render_preview(content)
    wf.status = "preview"
    wf.placed = None
    wf.request_id = _new_rid()


_PROFILE_SUPPORTED_EDITS = (
    "In dit lesprofiel zijn de dia-indeling en de vaste dia's "
    "(welkom, quiz, uitleg, voorbeeld/oefening, huiswerk) niet "
    "aanpasbaar. Wel ondersteund: 'N minuten', 'voor vmbo/havo/vwo N', "
    "'eenvoudiger' of 'moeilijker'.")


def _apply_profile_edit(wf: LessonWorkflow, message: str):
    """Bewerkingen voor profiel-workflows: alleen plan-niveau
   aanpassingen (duur/niveau/moeilijkheid) regenereren het profiel;
    alles wat de dia-structuur raakt wordt eerlijk geweigerd."""
    low = (message or "").strip().lower()

    # --- duur ---
    m = re.search(r"(\d{1,3})\s*minuten\b", low)
    if not m:
        m = re.search(_NUM_RE + r"\s*min\b", low)
    mins = None
    if m:
        mins = _to_int(m.group(1))
    elif re.search(r"\bhalf\s*uur\b", low):
        mins = 30
    elif re.search(r"(\d{1,2})\s*uur\b", low):
        h = re.search(r"(\d{1,2})\s*uur\b", low)
        mins = int(h.group(1)) * 60 if h else None
    if mins:
        mins = max(15, min(240, int(mins)))
        try:
            new_plan = plan_lesson(wf.request_text, duration_min=mins)
        except Exception:
            new_plan = replace(wf.plan, duration_min=mins)
        _regen_from_plan(wf, new_plan)
        return True, f"Lesduur aangepast naar {mins} minuten; " \
                     "het profiel is opnieuw opgebouwd."

    # --- niveau ---
    m = re.search(r"\b(vmbo|havo|vwo|mbo)\b\s*(\d)?", low)
    if m and re.search(r"\b(les|uitleg|geschikt|voor|aan|pas)\b", low):
        level = m.group(1)
        year = m.group(2)
        wf.plan = replace(
            wf.plan,
            education_level=level,
            year_group=year or getattr(wf.plan, "year_group", None),
            difficulty_level={"vmbo": 1, "mbo": 2, "havo": 2,
                              "vwo": 3}.get(level,
                                            wf.plan.difficulty_level))
        _regen_from_plan(wf, wf.plan)
        return True, f"Niveau aangepast naar {level}" \
                     + (f" {year}" if year else "") + \
                     "; het profiel is opnieuw opgebouwd."

    # --- moeilijkheid ---
    if re.search(r"\b(eenvoudiger|makkelijker|basisniveau|"
                 r"leerlingen\s+die\s+moeite\s+hebben|vastlopen)\b",
                 low):
        d = max(1, wf.plan.difficulty_level - 1)
        wf.plan = replace(wf.plan, difficulty_level=d)
        _regen_from_plan(wf, wf.plan)
        return True, f"Les gemaakt eenvoudiger (niveau L{d}); " \
                     "het profiel is opnieuw opgebouwd."
    if re.search(r"\b(moeilijker|uitdagender|verdieping)\b", low):
        d = min(3, wf.plan.difficulty_level + 1)
        wf.plan = replace(wf.plan, difficulty_level=d)
        _regen_from_plan(wf, wf.plan)
        return True, f"Les gemaakt moeilijker (niveau L{d}); " \
                     "het profiel is opnieuw opgebouwd."

    return False, ("Die aanpassing past niet binnen het "
                   "negen-diaprofiel. " + _PROFILE_SUPPORTED_EDITS)


_SUPPORTED_EDITS = (
    "ondersteund: 'N pagina's', 'N minuten', 'voor vmbo/havo/vwo N', "
    "'eenvoudiger/moeilijker', 'voeg N oefeningen toe', 'voeg een "
    "grafiek toe', 'verwijder de differentiatie'")


def apply_edit(wf: LessonWorkflow, message: str) -> tuple[bool, str]:
    """Pas een opdragewijziging toe op de lopende les.

    Retourneert (ok, toelichting). Bij ok=False is de workflow
    ongewijzigd en bevat de toelichting de ondersteunde bewerkingen.

    Status-invariant: bewerkingen zijn alleen toegestaan vanuit
    ``preview`` of ``done`` (re-preview). ``placing``/``cancelled``
    zijn immutable — een payload mag nooit wijzigen terwijl de
    bevestiging eraan is gebonden.
    """
    if wf.status not in ("preview", "done"):
        return False, ("Deze lesworkflow is niet bewerkbaar in de "
                       "huidige status.")

    # ANIMATION_24A: een ontworpen les is een vast classroom-
    # concept — chat-bewerkingen regenereren het niet. De docente
    # past de pagina's na plaatsing aan in het Whiteboard.
    if getattr(wf, "designed", False):
        return False, ("Deze les is een vast lesontwerp; "
                       "structuur-bewerkingen via de chat worden "
                       "niet ondersteund. Plaats de les en pas de "
                       "pagina's daarna in het Whiteboard aan.")

    # M6-5: het vaste negen-diaprofiel heeft een eigen, beperkte
    # bewerkingsruimte — de dia-indeling, dia 5/6/9 en de
    # twee-kolomsstructuur zijn vast. Wel bewerkbaar: duur, niveau
    # en moeilijkheid (die regenereren het hele profiel).
    if getattr(wf, "profile", ""):
        return _apply_profile_edit(wf, message)

    low = (message or "").strip().lower()
    notes: list[str] = []

    # --- pagina-aantal ---
    m = re.search(_NUM_RE + r"\s*(?:pagina'?s?|bladzijden?)\b", low)
    if m:
        n = _to_int(m.group(1))
        if n and 1 <= n <= 30:
            wf.plan = replace(wf.plan, target_pages=n)
            _regen_from_plan(wf, wf.plan)
            got = len(wf.content.pages)
            notes.append(
                f"Pagina-doel aangepast naar {n}; uitkomst: "
                f"{got} pagina's (verdeling volgt de inhoud).")
            return True, " ".join(notes)

    # --- duur ---
    m = re.search(r"(\d{1,3})\s*minuten\b", low)
    if not m:
        m = re.search(_NUM_RE + r"\s*min\b", low)
    mins = None
    if m:
        mins = _to_int(m.group(1))
    elif re.search(r"\bhalf\s*uur\b", low):
        mins = 30
    elif re.search(r"\b(\d{1,2})\s*uur\b", low):
        h = re.search(r"(\d{1,2})\s*uur\b", low)
        mins = int(h.group(1)) * 60 if h else None
    if mins:
        mins = max(15, min(240, int(mins)))
        try:
            new_plan = plan_lesson(wf.request_text, duration_min=mins)
        except Exception:
            new_plan = replace(wf.plan, duration_min=mins)
        _regen_from_plan(wf, new_plan)
        notes.append(f"Lesduur aangepast naar {mins} minuten.")
        return True, " ".join(notes)

    # --- differentie verwijderen ---
    if re.search(r"\b(verwijder|weglaten|schrap)\b[^.]{0,40}"
                 r"differentiatie", low) or \
            re.search(r"\bzonder\s+differentiatie\b", low):
        secs = tuple(s for s in wf.plan.sections
                     if getattr(s, "kind", "") != "differentiation")
        if len(secs) == len(wf.plan.sections):
            return False, ("Er is geen differentiatie-sectie in deze "
                           "les om te verwijderen. " + _SUPPORTED_EDITS)
        wf.plan = replace(wf.plan, sections=secs,
                          differentiation=False)
        _regen_from_plan(wf, wf.plan)
        notes.append("Differentiatie-sectie verwijderd.")
        return True, " ".join(notes)

    # --- extra oefeningen ---
    m = re.search(r"\b(?:voeg|extra|nog|meer)\b[^.]{0,30}?"
                  + _NUM_RE + r"?\s*oefeningen?\b", low)
    if m:
        n = _to_int(m.group(1)) if m.group(1) else 2
        n = n or 2
        content, added = add_exercises(wf.content, n)
        if added:
            _regen_content(wf, content)
            notes.append(f"{added} oefening(en) toegevoegd aan de "
                         "oefensectie(s) (+antwoorden voor docente).")
            return True, " ".join(notes)
        return False, ("Voor dit onderwerp is geen geverifieerde "
                       "oefengenerator beschikbaar; de oefening "
                       "wordt niet verzonnen. " + _SUPPORTED_EDITS)

    # --- grafiek toevoegen ---
    if re.search(r"\b(voeg|extra|nog)\b[^.]{0,40}"
                 r"(grafiek|figuur|visualisatie|diagram)\b", low):
        content, added = add_graph(wf.content)
        if added:
            _regen_content(wf, content)
            notes.append("Een geverifieerde grafiek is toegevoegd.")
            return True, " ".join(notes)
        return False, ("Voor dit onderwerp is geen passende "
                       "grafiekgenerator beschikbaar. "
                       + _SUPPORTED_EDITS)

    # --- niveau ---
    m = re.search(r"\b(vmbo|havo|vwo|mbo)\b\s*(\d)?", low)
    if m and re.search(r"\b(les|uitleg|geschikt|voor|aan|pas)\b", low):
        level = m.group(1)
        year = m.group(2)
        wf.plan = replace(
            wf.plan,
            education_level=level,
            year_group=year or getattr(wf.plan, "year_group", None),
            difficulty_level={"vmbo": 1, "mbo": 2, "havo": 2,
                              "vwo": 3}.get(level,
                                            wf.plan.difficulty_level))
        _regen_from_plan(wf, wf.plan)
        notes.append(f"Niveau aangepast naar {level}"
                     + (f" {year}" if year else "") + ".")
        return True, " ".join(notes)

    # --- moeilijkheid ---
    if re.search(r"\b(eenvoudiger|makkelijker|basisniveau|"
                 r"leerlingen\s+die\s+moeite\s+hebben|vastlopen)\b",
                 low):
        d = max(1, wf.plan.difficulty_level - 1)
        wf.plan = replace(wf.plan, difficulty_level=d)
        _regen_from_plan(wf, wf.plan)
        notes.append(f"Les gemaakt eenvoudiger (niveau L{d}).")
        return True, " ".join(notes)
    if re.search(r"\b(moeilijker|uitdagender|verdieping)\b", low):
        d = min(3, wf.plan.difficulty_level + 1)
        wf.plan = replace(wf.plan, difficulty_level=d)
        _regen_from_plan(wf, wf.plan)
        notes.append(f"Les gemaakt moeilijker (niveau L{d}).")
        return True, " ".join(notes)

    return False, ("Die aanpassing wordt (nog) niet ondersteund. "
                   + _SUPPORTED_EDITS)


# ---------------------------------------------------------------------
# Bevestiging → toolrequest
# ---------------------------------------------------------------------

def to_tool_request(wf: LessonWorkflow) -> ToolRequest:
    """Bouw de G4.6-request voor ``whiteboard.add_lesson``.

    ``request_id`` is stabiel per spec-versie: herhaalde
    bevestigingen op dezelfde preview en executor-idempotency
    verwijzen naar hetzelfde plaatsingsverzoek, terwijl een bewerkte
    les een nieuwe request_id krijgt (geen valse replay). Dezelfde
    id gaat als IPC-request_id mee zodat de webapp-dedup een retry
    na timeout veilig maakt (nooit een tweede document)."""
    return ToolRequest(
        tool_id="whiteboard.add_lesson",
        arguments={"lesson_spec": wf.spec,
                   "request_id": wf.request_id},
        request_id=wf.request_id)


def placement_message(result: dict | None) -> str:
    """Chatfeedback na een whiteboard.add_lesson-executie.

    ``result`` is het deliver_lesson()-dict (of executor-output).
    Success wordt ALLEEN geclaimd bij ``ok`` + gevalideerde velden.
    """
    res = result if isinstance(result, dict) else {}
    if res.get("ok") and res.get("document_id"):
        parts = [
            "De les staat klaar op het whiteboard.",
            f"Document: {res.get('document_name') or res.get('name') or res.get('title') or 'Les'}",
            f"Pagina's: {res.get('page_count', '?')}",
            f"Objecten: {res.get('object_count', '?')}",
        ]
        # ANIMATION_24A-FIX: onderscheid "gegenereerd" van "werkelijk
        # zichtbaar". delivery_confirmed = state read-back match;
        # window_visible = False means the doc is er maar het
        # venster is (nog) verborgen.
        if res.get("delivery_confirmed") is False:
            parts.append("Let op: de whiteboard-bevestiging komt "
                         "niet overeen — controleer zelf of de les "
                         "in het synchron whiteboard staat.")
        elif res.get("window_visible") is False:
            parts.append("Het whiteboard-venster is verborgen; de "
                         "les verschijnt zodra je het opent.")
        elif res.get("delivery_confirmed") is True:
            parts.append("Bevestigd: het document staat actief in "
                         "het whiteboard.")
        errors = res.get("errors") or []
        skipped = res.get("skipped_items")
        if skipped:
            parts.append(f"Overgeslagen items: {skipped}")
        if errors:
            parts.append("Waarschuwingen: " + "; ".join(
                str(e)[:80] for e in errors[:4]))
        return "\n".join(parts)
    err = res.get("error") or "onbekend_resultaat"
    hints = {
        "whiteboard_host_onbereikbaar":
            "De whiteboard-host kon niet worden bereikt; start de "
            "Whiteboard-app en probeer opnieuw.",
        "lespayload_geweigerd":
            "De whiteboard-host weigerde de lespayload.",
        "timeout_wachten_op_resultaat":
            "Geen bevestiging van de whiteboard ontvangen binnen de "
            "tijdslimiet. Controleer het whiteboard — er kan alsnog "
            "een document verschijnen; plaats NIET blind opnieuw.",
    }
    return ("De les is niet geplaatst: "
            + hints.get(err, f"fout '{err}'. ")
            + "De preview blijft bewaard; probeer opnieuw of annuleer.")


__all__ = [
    "WORKFLOW_VERSION", "LessonWorkflow", "WorkflowClarify",
    "is_request", "classify", "start", "preview_message",
    "apply_edit", "to_tool_request", "placement_message",
    "is_expired", "WORKFLOW_TTL_S",
    "DEFAULT_LESSON_PROFILE", "GENERIC_LESSON_PROFILE",
]
