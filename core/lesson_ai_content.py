"""AI-gestuurde lescontent (G8.y) — "hij moet weten wat hij doet".

De deterministische pipeline (:mod:`core.lesson_generator` +
:mod:`core.lesson_content`) blijft de ENIGE structurerende kracht:
secties, tijdsindeling, pagina-indeling en alle geverifieerde
wiskunde-items (formules, engine-oefeningen, grafieken) blijven
onaangeroerd. Deze module vult de secties die de deterministische
builders alleen met placeholder-tekst ("docent specificeert...",
"inhoud nog niet gegenereerd") kunnen vullen met échte, concrete
inhoud van de geconfigureerde provider.

Regels:

* Secties met geverifieerde oefen-/voorbeeld-/visualisatie-items
  worden NIET aangeraakt — echte rekencontent wint altijd.
* ``title_goal`` en ``summary`` zijn deterministisch al goed.
* De gebruiker-context (bv. geplakte leerdoelen/examenstof uit de
  chat) gaat mee in de prompt — de les gaat over dát materiaal.
* Elk AI-item krijgt ``verified=False`` +
  ``verification="ai_generated"``; een warning per gevulde sectie
  markeert dat de docent moet controleren.
* Bij provider-fout of ongeldige executie → ``None`` → de
  deterministische content blijft bestaan. Nooit een kapotte les.
"""

from __future__ import annotations

from core.ai_spec_extract import chat_text, _parse_json
from core.lesson_content import (
    LessonContentItem, LessonContentSection, LessonContentWarning,
)

CONTENT_AI_VERSION = "1.0"

# Secties die deterministisch al inhoudelijk zijn — geen AI-vulling.
_SKIP_KINDS = {"title_goal", "summary"}

# Items met deze kinds zijn echte engine-output; een sectie die ze
# bevat blijft volledig deterministisch (geen AI-dubbele content).
_KEEP_ENGINE_KINDS = {"exercise", "worked_example", "graph",
                      "geometry", "diagram"}

_ALLOWED_KINDS = {"heading", "paragraph", "exercise",
                  "worked_example", "table", "formula", "summary"}

_MAX_ITEMS_PER_SECTION = 6
_MAX_TEXT = 1200
_MAX_STEPS = 8

_PROMPT = """\
Je bent een ervaren docent die lesmateriaal schrijft voor het
Nederlands voortgezet onderwijs. Schrijf CONCRETE lesinhoud voor de
opgegeven secties — echte, correcte, direct bruikbare tekst.

LES: {topic}
Niveau: {level}
Duur: ±{duration} min · moeilijkheid L{difficulty}
{goal_line}

SECTIES (alleen deze invullen, exact deze section_id's gebruiken):
{sections}

{context_block}ANTWOORD ALLEEN met een JSON-object, geen markdown,
geen code fences:
{{"sections": {{"<section_id>": {{"items": [ ... ]}}}}}}

ITEM-TYPEN (kies passend per sectie, 3-5 items per sectie):
- {{"kind":"heading","text":"...","level":1}}
- {{"kind":"paragraph","text":"..."}}
- {{"kind":"exercise","problem":"...","answer":"...","steps":["hint"]}}
  → answer/stappen worden automatisch docent-only
- {{"kind":"worked_example","title":"...","problem":"...",
   "steps":[{{"expression":"stap","explanation":"..."}}]}}
- {{"kind":"table","title":"...","headers":["A","B"],
   "rows":[["..",".."]]}}
- {{"kind":"formula","caption":"...","latex":"..."}}
  → alleen correct LaTeX
- {{"kind":"summary","points":["...","..."]}}
- {{"kind":"paragraph","text":"...","teacher_only":true}}

REGELS:
- Pas de toon en inhoud aan op het niveau; leeftijdsadequaat.
- Geen placeholders: verbied frases als "docent specificeert",
  "inhoud volgt", "vul in".
- Oefeningen hebben altijd een answer; uitwerkingen in stappen.
- Formules in correct LaTeX; scheikunde/natuurkunde: houd correct.
- Antwoord in het Nederlands.
"""


def _section_needs_ai(sec) -> bool:
    """True als de sectie AI-vulling nodig heeft."""
    kind = getattr(sec, "kind", "")
    if kind in _SKIP_KINDS:
        return False
    items = getattr(sec, "items", ()) or ()
    for it in items:
        if getattr(it, "verified", False) and \
                getattr(it, "kind", "") in _KEEP_ENGINE_KINDS:
            return False
    return True


def _clean_str(v, limit: int = _MAX_TEXT) -> str:
    if not isinstance(v, str):
        return ""
    return v.strip()[:limit]


def _clean_list(v, limit: int) -> list:
    if not isinstance(v, list):
        return []
    return [x for x in v[:limit] if isinstance(x, str) and x.strip()]


def _ai_items_for_section(sid: str, raw_items) -> list:
    """Valideer AI-item-specs en bouw LessonContentItem's.

    Onbekende kinds en onvolledige specs worden overgeslagen;
    per item niet hard falen — een sectie met één geldige item is
    beter dan niets."""
    items: list[LessonContentItem] = []
    idx = 0
    for spec in (raw_items or [])[:_MAX_ITEMS_PER_SECTION * 2]:
        if not isinstance(spec, dict):
            continue
        kind = spec.get("kind")
        if kind not in _ALLOWED_KINDS:
            continue
        idx += 1
        iid = f"{sid}-ai{idx}"
        if kind == "heading":
            text = _clean_str(spec.get("text"), 160)
            if not text:
                continue
            try:
                lvl = int(spec.get("level", 2))
            except (TypeError, ValueError):
                lvl = 2
            items.append(LessonContentItem(
                item_id=iid, kind="heading", title=text,
                body={"text": text, "level": max(1, min(3, lvl))},
                verified=False, verification="ai_generated",
                page_hint=text[:40]))
        elif kind == "paragraph":
            text = _clean_str(spec.get("text"))
            if not text:
                continue
            items.append(LessonContentItem(
                item_id=iid, kind="paragraph", title="",
                body={"text": text},
                verified=False, verification="ai_generated",
                teacher_only=bool(spec.get("teacher_only"))))
        elif kind == "exercise":
            problem = _clean_str(spec.get("problem"), 600)
            if not problem:
                continue
            steps = _clean_list(spec.get("steps"), _MAX_STEPS)
            items.append(LessonContentItem(
                item_id=iid, kind="exercise", title=problem,
                body={"problem": problem, "steps_hint": steps},
                verified=False, verification="ai_generated",
                notes=("Antwoord en uitwerking zie "
                       "teacher_only-item.",)))
            answer = _clean_str(spec.get("answer"), 1200)
            if answer:
                items.append(LessonContentItem(
                    item_id=f"{iid}-ans", kind="paragraph",
                    title="Antwoord + uitwerking",
                    body={"problem": problem, "answer": answer,
                          "solution_steps": steps},
                    verified=False, verification="ai_generated",
                    teacher_only=True,
                    notes=("Niet voor leerlingen tonen.",)))
        elif kind == "worked_example":
            title = _clean_str(spec.get("title"), 160) or "Werkvoorbeeld"
            problem = _clean_str(spec.get("problem"), 600)
            steps = []
            for st in (spec.get("steps") or [])[:_MAX_STEPS]:
                if isinstance(st, dict):
                    steps.append({
                        "expression": _clean_str(st.get("expression"),
                                                 400),
                        "explanation": _clean_str(
                            st.get("explanation"), 400)})
                elif isinstance(st, str) and st.strip():
                    steps.append({"expression": st.strip()[:400],
                                  "explanation": ""})
            items.append(LessonContentItem(
                item_id=iid, kind="worked_example", title=title,
                body={"problem": problem, "steps": steps},
                verified=False, verification="ai_generated",
                page_hint=title[:40]))
        elif kind == "table":
            headers = _clean_list(spec.get("headers"), 8)
            rows = []
            for row in (spec.get("rows") or [])[:15]:
                if isinstance(row, list):
                    rows.append([_clean_str(c, 200)
                                 for c in row[:8]])
            title = _clean_str(spec.get("title"), 160)
            if not headers and not rows:
                continue
            items.append(LessonContentItem(
                item_id=iid, kind="table", title=title,
                body={"headers": headers, "rows": rows},
                verified=False, verification="ai_generated",
                page_hint=(title or "Tabel")[:40]))
        elif kind == "formula":
            latex = _clean_str(spec.get("latex"), 400)
            caption = _clean_str(spec.get("caption"), 160)
            if not latex:
                continue
            items.append(LessonContentItem(
                item_id=iid, kind="formula", title=caption,
                body={"latex": latex, "caption": caption},
                verified=False, verification="ai_generated",
                page_hint=caption[:40]))
        elif kind == "summary":
            points = _clean_list(spec.get("points"), 8)
            if not points:
                continue
            items.append(LessonContentItem(
                item_id=iid, kind="summary", title="Samenvatting",
                body={"points": points},
                verified=False, verification="ai_generated",
                page_hint="Samenvatting"))
        if len(items) >= _MAX_ITEMS_PER_SECTION * 2:
            break
    return items[:_MAX_ITEMS_PER_SECTION * 2]


def _build_prompt(content, fill_sections, context_text: str,
                  goal: str = "") -> str:
    level = getattr(content, "year_group", None) \
        or getattr(content, "education_level", None) or "voortgezet onderwijs"
    lines = []
    for sec in fill_sections:
        lines.append(
            f"- {sec.section_id} [{sec.kind}] {sec.title} "
            f"({sec.minutes} min) — {sec.intent}")
    ctx = ""
    if context_text:
        ctx = ("MATERIAAL VAN DE GEBRUIKER — gebruik dit als bron; "
               "leerdoelen en stof die hieronder staan MOETEN in de "
               "les terugkomen:\n\"\"\"\n" + context_text[:5000]
               + "\n\"\"\"\n\n")
    return _PROMPT.format(
        topic=getattr(content, "topic", "les"),
        level=level,
        duration=getattr(content, "duration_min", 50),
        difficulty=getattr(content, "difficulty_level", 2),
        goal_line=(f"Doel: {goal}" if goal else ""),
        sections="\n".join(lines),
        context_block=ctx)


def ai_fill_content(content, context_text: str = "",
                    timeout: float = 90.0, goal: str = ""):
    """Vul placeholder-secties van ``content`` met AI-inhoud.

    Retourneert een nieuwe ``LessonContent`` (merge: verified
    engine-items blijven, AI-items vullen de rest) of ``None``
    als er niets te vullen was of de AI faalde."""
    sections = list(getattr(content, "sections", ()) or ())
    fill = [s for s in sections if _section_needs_ai(s)]
    if not fill:
        return None
    prompt = _build_prompt(content, fill, context_text or "",
                           goal=goal or "")
    raw = chat_text(prompt, timeout=timeout,
                    max_output_tokens=8192, temperature=0.4)
    data = _parse_json(raw)
    if not data:
        return None
    by_id = data.get("sections") if isinstance(data, dict) else None
    if not isinstance(by_id, dict):
        return None

    new_sections = []
    warnings = list(getattr(content, "warnings", ()) or ())
    filled = 0
    for sec in sections:
        if not _section_needs_ai(sec):
            new_sections.append(sec)
            continue
        spec = by_id.get(sec.section_id)
        raw_items = spec.get("items") if isinstance(spec, dict) else None
        ai_items = _ai_items_for_section(sec.section_id, raw_items)
        if not ai_items:
            new_sections.append(sec)
            continue
        kept = [it for it in sec.items
                if getattr(it, "verified", False)]
        # generieke placeholder-paragraphs vallen weg als AI-items
        # de sectie vullen; verified items blijven altijd.
        new_items = tuple(kept + ai_items)
        new_sections.append(LessonContentSection(
            section_id=sec.section_id, kind=sec.kind,
            title=sec.title, intent=sec.intent, minutes=sec.minutes,
            items=new_items, warnings=sec.warnings))
        warnings.append(LessonContentWarning(
            code="ai_generated",
            section_id=sec.section_id,
            message="Sectie-inhoud door AI gegenereerd — "
                    "docent controleert voor gebruik."))
        filled += 1
    if not filled:
        return None
    from core.lesson_content import _repack
    return _repack(content, tuple(new_sections), tuple(warnings))


__all__ = ["CONTENT_AI_VERSION", "ai_fill_content"]
