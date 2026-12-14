"""Persistent worksheet model, correct question generation and PDF output."""
from __future__ import annotations

import json
import os
from fractions import Fraction
from pathlib import Path
from random import randint
from textwrap import wrap
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from core.data_store import data_dir, read_json, write_json
from core.math_content import (model as mcontent, serialize as mserialize,
                               validate as mvalidate)
from core.math_content import display as mdisplay

DOCUMENT_FILE = "math_studio_documents.json"
QUESTION_FILE = "math_studio_questions.json"
BACKUP_SUFFIX = ".v1.bak"


def _utcnow():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _backup_once(filename):
    """Eenmalige backup van het origineel bestand vóór migratie.

    Schrijft via ``atomic_write`` (temp + os.replace) zodat een crash
    nooit een half bestand achterlaat; een bestaande backup wordt nooit
    overschreven. Faalt de write, dan blijft ``dst`` afwezig en wordt
    de backup bij de volgende load opnieuw geprobeerd.
    """
    try:
        from core.storage import atomic_write
        src = data_dir("data") / filename
        dst = data_dir("data") / (filename + BACKUP_SUFFIX)
        if src.exists() and not dst.exists():
            atomic_write(dst, src.read_bytes())
    except OSError:
        pass


def _backup_if_corrupt(filename):
    """Niet-lege file die geen geldige JSON is → bewaar origineel.

    ``read_json`` valt terug op het default bij decode-fouten; zonder
    deze backup zou een volgende ``save_*`` het corrupte origineel
    stilzwijgend overschrijven.
    """
    try:
        path = data_dir("data") / filename
        if not path.is_file():
            return
        raw = path.read_bytes()
        if raw.strip():
            json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        _backup_once(filename)


def _migrate_items(raw, item_migrator, is_v2_check):
    """Migreer een lijst items; return (items, any_changed)."""
    if not isinstance(raw, list):
        return [], False
    changed = False
    out = []
    for item in raw:
        if isinstance(item, dict) and not is_v2_check(item):
            changed = True
            out.append(item_migrator(item))
        else:
            out.append(item)
    return out, changed


def blank_document():
    from core.math_content.model import MathDocument
    doc = MathDocument(
        schema_version=mcontent.SCHEMA_VERSION,
        id=uuid4().hex, kind="worksheet", title="Nieuw werkblad",
        subtitle="", level="Standaard", curriculum={}, blocks=(),
        meta={"created": _utcnow(), "updated": _utcnow()}, extra={})
    return mserialize.document_to_dict(doc)


def load_documents():
    _backup_if_corrupt(DOCUMENT_FILE)
    raw = read_json(DOCUMENT_FILE, [])
    if not isinstance(raw, list):
        _backup_once(DOCUMENT_FILE)
        try:
            from core.logger import get_logger
            get_logger("MathStudio").warning(
                "%s heeft unexpected top-level type %s; lege lijst",
                DOCUMENT_FILE, type(raw).__name__)
        except Exception:
            pass
        return []
    docs, changed = _migrate_items(
        raw, mserialize.migrate_document, mserialize.is_v2_document)
    if changed:
        _backup_once(DOCUMENT_FILE)
        try:
            from core.logger import get_logger
            log = get_logger("MathStudio")
            for doc in docs:
                if not isinstance(doc, dict):
                    continue
                hard = [i for i in mvalidate.validate_document(doc)
                        if i.severity == "error"]
                if hard:
                    log.warning("document migratie met %d fout(en): %s",
                                len(hard), hard[0].message)
        except Exception:
            pass
    return docs


def save_documents(documents):
    # Kopieer-on-write: callers (UI, chat) behouden hun eigen dicts;
    # alleen het ``meta.updated``-veld van de op te slaan representatie
    # wordt gestempeld. Gedeelde nested objecten (blocks) worden niet
    # gemuteerd.
    out = []
    for doc in documents if isinstance(documents, list) else []:
        if isinstance(doc, dict) and isinstance(doc.get("meta"), dict):
            doc = {**doc, "meta": {**doc["meta"], "updated": _utcnow()}}
        out.append(doc)
    return write_json(DOCUMENT_FILE, out)


def load_question_bank():
    _backup_if_corrupt(QUESTION_FILE)
    raw = read_json(QUESTION_FILE, [])
    if not isinstance(raw, list):
        _backup_once(QUESTION_FILE)
        try:
            from core.logger import get_logger
            get_logger("MathStudio").warning(
                "%s heeft unexpected top-level type %s; lege lijst",
                QUESTION_FILE, type(raw).__name__)
        except Exception:
            pass
        return []
    items, changed = _migrate_items(
        raw, mserialize.migrate_block, mserialize.is_v2_block)
    if changed:
        _backup_once(QUESTION_FILE)
    return items


def save_question_bank(questions):
    write_json(QUESTION_FILE, questions)


def _safe_points(points):
    try:
        return max(0, int(points))
    except (TypeError, ValueError):
        return 1


def new_block(kind, prompt, answer="", explanation="", points=1, **extra):
    """Maak een v2 MathBlock-dict. ``kind`` blijft de v1-naam voor
    ``type``; extrahoeveelheden (``figure``, ``slope``, ``intercept``,
    ``topic`` …) blijven top-level behouden."""
    from core.math_content.model import (BLOCK_TYPES, DEFAULT_ROLE,
                                         MathBlock, ContentNode,
                                         Segment)
    btype = str(kind) if str(kind) in BLOCK_TYPES else "question"
    level = extra.pop("level", None)
    answer_node = mserialize.make_answer_node(
        final_text=str(answer or ""),
        explanation_text=str(explanation or ""))
    block = MathBlock(
        id=uuid4().hex, type=btype,
        role=DEFAULT_ROLE.get(btype, "exercise"),
        content=ContentNode(format="inline",
                            segments=(Segment("text", str(prompt or "")),)),
        answer=answer_node,
        points=_safe_points(points),
        level=level or None,
        tags=(),
        provenance={"origin": "studio"},
        extra=dict(extra))
    return mserialize.block_to_dict(block)


def update_block_fields(block, prompt, answer="", explanation="",
                        points=None, level=None):
    """Canonieke v2-update van editor-velden op een blockdict.

    Gebruikt door de UI; verwijdert legacy v1-mirrorkeys zodat
    helpers nooit verouderde data lezen.
    """
    # type borgen vóór legacy 'kind' wordt verwijderd
    btype = str(block.get("type") or block.get("kind") or "")
    if btype not in mcontent.BLOCK_TYPES:
        btype = "question"
    block["type"] = btype
    for legacy in ("prompt", "kind", "explanation"):
        block.pop(legacy, None)
    block["content"] = {"format": "inline",
                        "segments": [{"t": "text",
                                      "v": str(prompt or "")}]}
    node = mserialize.make_answer_node(
        final_text=str(answer or ""),
        explanation_text=str(explanation or ""))
    # Rijke answer-data (steps/accepted_forms) overleven een herbouw
    # via de platte editorvelden: drag ze over uit de bestaande node.
    if node is not None and isinstance(block.get("answer"), dict):
        old_node = mserialize.answer_from_dict(block.get("answer"))
        if old_node is not None and (old_node.steps
                                     or old_node.accepted_forms):
            from core.math_content.model import AnswerNode
            node = AnswerNode(final=node.final, steps=old_node.steps,
                              accepted_forms=old_node.accepted_forms,
                              explanation=node.explanation)
    if node is None:
        block.pop("answer", None)
    else:
        block["answer"] = mserialize.answer_to_dict(node)
    if points is not None:
        block["points"] = _safe_points(points)
    if level:
        block["level"] = level
    elif "level" in block and not block.get("level"):
        block.pop("level", None)


# ---------------------------------------------------------------------------
# Formule-segmenten (Fase 2.2)
#
# Velden: "prompt" → block["content"], "answer" → answer.final,
# "explanation" → answer.explanation. Formules leven als ``latex``-
# segmenten in de ContentNode; ``mathjson`` gaat in het segment-extra
# en wordt NOOIT als ``expr`` geïnterpreteerd.
# ---------------------------------------------------------------------------

FORMULA_FIELDS = ("prompt", "answer", "explanation")


def _field_content(block, field):
    """De ContentNode-dict van een editorveld (of None)."""
    if not isinstance(block, dict):
        return None
    if field == "prompt":
        c = block.get("content")
        return c if isinstance(c, dict) else None
    answer = block.get("answer")
    if not isinstance(answer, dict):
        return None
    key = "final" if field == "answer" else "explanation"
    c = answer.get(key)
    return c if isinstance(c, dict) else None


def _set_field_content(block, field, content):
    """Schrijf een ContentNode-dict terug in het veld; None = verwijder."""
    if field == "prompt":
        if content is None:
            block.pop("content", None)
        else:
            block["content"] = content
        return
    answer = block.get("answer")
    if not isinstance(answer, dict):
        if content is None:
            return
        answer = {}
        block["answer"] = answer
    key = "final" if field == "answer" else "explanation"
    if content is None:
        answer.pop(key, None)
    else:
        answer[key] = content
    # lege answer-node opruimen
    if not any(answer.get(k) for k in ("final", "explanation", "steps",
                                       "accepted_forms")):
        block.pop("answer", None)


def field_segments(block, field):
    """Segmentdicts van een veld; lege lijst als er geen content is."""
    content = _field_content(block, field)
    if not isinstance(content, dict):
        return []
    return [s for s in (content.get("segments") or [])
            if isinstance(s, dict)]


def field_formula(block, field):
    """(latex, mathjson) van de eerste latex-segment in het veld."""
    for seg in field_segments(block, field):
        if seg.get("t") == "latex":
            mj = seg.get("mathjson")
            return str(seg.get("v") or ""), \
                mj if isinstance(mj, dict) else None
    return "", None


def set_block_formula(block, field, latex, mathjson=None,
                      replace=False):
    """Zet of werk een latex-segment bij in een veld.

    Regels:
    - leeg latex → alle latex-segmenten in het veld worden verwijderd;
    - ``replace=True`` en geen latex aanwezig → het veld wordt exact
      één latex-segment (bestaande tekst wordt vervangen — alleen
      gebruiken waar dat de verwachte semantiek is, bv. antwoord);
    - veld leeg → content wordt één latex-segment;
    - veld is precies één latex-segment → die wordt bijgewerkt;
    - anders → er wordt een latex-segment achteraan toegevoegd
      (bestaande tekstsegmenten blijven behouden).

    ``mathjson`` (dict of None) wordt in het segment-extra bewaard.
    Return True als er iets veranderde.
    """
    if field not in FORMULA_FIELDS or not isinstance(block, dict):
        return False
    # Legacy string-answer omzetten naar AnswerNode-dict zodat de
    # bestaande tekst niet verloren gaat bij het toevoegen van een
    # formule in final/explanation.
    if field in ("answer", "explanation") \
            and isinstance(block.get("answer"), str) \
            and block.get("answer"):
        block["answer"] = mserialize.answer_to_dict(
            mserialize.answer_from_dict(block["answer"]))
    latex = str(latex or "").strip()
    segs = field_segments(block, field)
    latex_idx = [i for i, s in enumerate(segs) if s.get("t") == "latex"]

    def _seg():
        d = {"t": "latex", "v": latex}
        if isinstance(mathjson, dict) and mathjson:
            d["mathjson"] = mathjson
        return d

    if not latex:
        if not latex_idx:
            return False
        segs = [s for s in segs if s.get("t") != "latex"]
    elif len(latex_idx) == 1:
        # exact één latex-segment → bijwerken (voorkomt duplicaten
        # bij herhaald fx-bewerken van hetzelfde veld)
        segs[latex_idx[0]] = _seg()
    elif not segs or (replace and not latex_idx):
        segs = [_seg()]
    else:
        segs = segs + [_seg()]

    content = _field_content(block, field) or {}
    fmt = str(content.get("format") or "inline")
    if fmt not in mcontent.CONTENT_FORMATS:
        fmt = "inline"
    if not segs:
        _set_field_content(block, field, None)
        return True
    new_content = {"format": fmt, "segments": segs}
    old = _field_content(block, field)
    if old == new_content:
        return False
    _set_field_content(block, field, new_content)
    return True


def _text_content_node(text):
    return {"format": "inline",
            "segments": [{"t": "text", "v": str(text or "")}]}


def _content_node_from_segments(segments, fmt="inline"):
    """Segmentdicts → ContentNode via de canonieke deserializer."""
    return mserialize.content_from_dict(
        {"format": fmt if fmt in mcontent.CONTENT_FORMATS else "inline",
         "segments": [dict(s) for s in (segments or [])
                      if isinstance(s, dict)]})


def _write_answer_nodes(block, final_node, expl_node):
    """Schrijf answer.final/explanation als ContentNode's; behoudt
    steps/accepted_forms van de bestaande answer-node."""
    answer = block.get("answer")
    if isinstance(answer, str) and answer:
        answer = mserialize.answer_to_dict(
            mserialize.answer_from_dict(answer)) or {}
    if not isinstance(answer, dict):
        answer = {}
    cur = mserialize.answer_from_dict(answer)
    from core.math_content.model import AnswerNode
    if final_node is None and expl_node is None \
            and not (cur and (cur.steps or cur.accepted_forms)):
        block.pop("answer", None)
        return
    new_answer = mserialize.answer_to_dict(AnswerNode(
        final=final_node,
        steps=cur.steps if cur else (),
        accepted_forms=cur.accepted_forms if cur else (),
        explanation=expl_node))
    if new_answer:
        block["answer"] = new_answer
    else:
        block.pop("answer", None)


def _answer_nodes(block):
    """Huidige (final, explanation) ContentNode's van een block."""
    answer = block.get("answer")
    if isinstance(answer, str) and answer:
        answer = mserialize.answer_to_dict(
            mserialize.answer_from_dict(answer)) or {}
    cur = mserialize.answer_from_dict(answer) \
        if isinstance(answer, (dict, str)) else None
    return (cur.final if cur else None,
            cur.explanation if cur else None)


def update_block_text_fields(block, fields):
    """Segment-bewuste tekstupdate voor editor-velden.

    ``fields``: mapping van "prompt" | "answer" | "explanation" naar
    platte tekst. Alleen de opgegeven velden worden aangeraakt; een
    veld met latex/expr-segmenten wordt bij een echte tekstwijziging
    teruggebracht tot één text-segment (de caller beslist door de
    veld-displaytekst te vergelijken vóór aanroep). ``answer``-steps
    en ``accepted_forms`` blijven behouden.
    """
    if not isinstance(block, dict):
        return
    fields = fields or {}
    if "prompt" in fields:
        block["content"] = _text_content_node(fields["prompt"])
    if "answer" in fields or "explanation" in fields:
        from core.math_content.model import ContentNode, Segment
        final_node, expl_node = _answer_nodes(block)
        if "answer" in fields:
            final_node = ContentNode(segments=(
                Segment("text", str(fields["answer"] or "")),)) \
                if str(fields["answer"] or "") else None
        if "explanation" in fields:
            expl_node = ContentNode(segments=(
                Segment("text", str(fields["explanation"] or "")),)) \
                if str(fields["explanation"] or "") else None
        _write_answer_nodes(block, final_node, expl_node)


# ---------------------------------------------------------------------------
# Segmentveilige bewerking (Fase 2.3)
#
# Het bewerktoken-formaat ``⟦type:waarde⟧`` maakt segmenten air in
# een gewone teksteditor: tekst rond een token bewerken kan het token
# nooit stilletjes vernietigen. Ongewijzigde tokens round-trippen met
# hun extra/mathjson; een token dat de gebruiker wél aanpast verliest
# alleen zijn mathjson (die zou verouderd zijn).
# ---------------------------------------------------------------------------

_EDIT_TOKEN = None  # lazy — re alleen importeren als nodig


def _token_re():
    global _EDIT_TOKEN
    if _EDIT_TOKEN is None:
        import re
        _EDIT_TOKEN = re.compile(r"⟦(latex|expr|ref):(.*?)⟧",
                                 re.DOTALL)
    return _EDIT_TOKEN


def field_edit_text(block, field):
    """Bewerktuig-tekst van een veld: segmenten als ``⟦t:v⟧``-tokens.

    Tekstsegmenten verschijnen als platte tekst; latex/expr/ref als
    atomair token. Velden zonder content-dict (legacy) vallen terug op
    de displaytekst.
    """
    content = _field_content(block, field)
    if isinstance(content, dict) and content.get("segments"):
        parts = []
        for s in content["segments"]:
            if not isinstance(s, dict):
                continue
            t = str(s.get("t", "text"))
            v = str(s.get("v", ""))
            if t == "text":
                parts.append(v)
            else:
                # marker-tekens in de waarde kunnen niet round-trippen
                v = v.replace("⟧", "]").replace("⟦", "[")
                parts.append(f"⟦{t}:{v}⟧")
        return "".join(parts)
    from core.math_content import display as mdisplay
    return mdisplay.block_field_display(block, field)


def _append_edit_text(out, v):
    if not v:
        return
    if out and out[-1].get("t") == "text":
        out[-1]["v"] += v
    else:
        out.append({"t": "text", "v": v})


def edit_text_to_segments(text, orig_segments):
    """Parseer bewerktoken-tekst terug naar segmentdicts.

    Ongewijzigde tokens erven het volledige origin-segment (extra +
    mathjson); gewijzigde tokens worden een schoon segment zonder
    mathjson. Aangrenzende tekst wordt samengevoegd.
    """
    orig = {}
    text_orig = {}
    for s in (orig_segments or []):
        if isinstance(s, dict):
            key = (str(s.get("t", "text")), str(s.get("v", "")))
            orig[key] = s
            if key[0] == "text":
                text_orig.setdefault(key[1], []).append(s)
    out = []
    pos = 0
    for m in _token_re().finditer(str(text or "")):
        if m.start() > pos:
            _append_edit_text(out, str(text)[pos:m.start()])
        t, v = m.group(1), m.group(2)
        src = orig.get((t, v))
        if src is not None:
            out.append(dict(src))
        else:
            out.append({"t": t, "v": v})
        pos = m.end()
    if pos < len(str(text or "")):
        _append_edit_text(out, str(text)[pos:])
    # onaangeroerde tekstsegmenten erven hun extra (bv. opmaak) als de
    # waarde eenduidig aan één origin-segment toekent
    for seg in out:
        if seg.get("t") == "text":
            cands = text_orig.get(str(seg.get("v", "")), [])
            if len(cands) == 1:
                seg.clear()
                seg.update(dict(cands[0]))
    return out


def set_block_segment_formula(block, field, seg_index, latex,
                              mathjson=None):
    """Vervang of verwijder precies één niet-text segment.

    ``seg_index`` is de index in ``field_segments(block, field)`` —
    callers moeten de verwachte (t, v) valideren vóór aanroep, want
    indices verschuiven bij eerdere edits. Leeg ``latex`` verwijdert
    het segment; een niet-leeg latex behoudt het segmenttype
    (latex/expr/ref) en alle andere extra-sleutels; ``mathjson``
    wordt alleen bijgewerkt als een dict wordt meegegeven, anders
    verwijderd (verouderd bij een formule-wijziging).

    Return True als er iets veranderde.
    """
    if field not in FORMULA_FIELDS or not isinstance(block, dict):
        return False
    segs = field_segments(block, field)
    if not (0 <= seg_index < len(segs)):
        return False
    seg = segs[seg_index]
    if seg.get("t") not in ("latex", "expr", "ref"):
        return False
    latex = str(latex or "").strip()
    new_segs = [dict(s) for s in segs]
    if not latex:
        new_segs.pop(seg_index)
    else:
        ns = dict(seg)
        ns["v"] = latex
        if isinstance(mathjson, dict) and mathjson:
            ns["mathjson"] = mathjson
        else:
            ns.pop("mathjson", None)
        new_segs[seg_index] = ns
    if new_segs == [dict(s) for s in segs]:
        return False
    update_block_segment_fields(block, {field: new_segs})
    return True


def update_block_segment_fields(block, fields):
    """Segment-level update voor editor-velden.

    ``fields``: mapping van "prompt" | "answer" | "explanation" naar
    een lijst segmentdicts (uit ``edit_text_to_segments`` of
    ``set_block_formula``). Behoudt format, segmentvolgorde, extra en
    mathjson; ``answer``-steps/accepted_forms blijven behouden.
    """
    if not isinstance(block, dict):
        return
    fields = fields or {}
    if "prompt" in fields:
        content = _field_content(block, "prompt") or {}
        fmt = str(content.get("format") or "inline")
        block["content"] = _content_node_from_segments(
            fields["prompt"], fmt).to_dict()
    if "answer" in fields or "explanation" in fields:
        final_node, expl_node = _answer_nodes(block)
        if "answer" in fields:
            final_node = _content_node_from_segments(fields["answer"]) \
                if fields["answer"] else None
        if "explanation" in fields:
            expl_node = _content_node_from_segments(fields["explanation"]) \
                if fields["explanation"] else None
        _write_answer_nodes(block, final_node, expl_node)


def generate_questions(topic, level="Standaard", amount=5):
    """Generate algebraically checked questions; every result is computed first."""
    amount = max(1, min(int(amount), 30))
    multiplier = {"Basis": 6, "Standaard": 12, "Uitdaging": 24}.get(level, 12)
    questions = []
    for _ in range(amount):
        if topic == "Breuken":
            a, b = randint(1, multiplier), randint(2, multiplier)
            c, d = randint(1, multiplier), randint(2, multiplier)
            result = Fraction(a, b) + Fraction(c, d)
            questions.append(new_block("question", f"Bereken: {a}/{b} + {c}/{d}", str(result),
                                       f"Breng op gelijke noemer en vereenvoudig: {result}."))
        elif topic == "Procenten":
            percent, value = randint(5, 75), randint(2, multiplier) * 10
            result = percent * value / 100
            questions.append(new_block("question", f"Bereken {percent}% van {value}.", f"{result:g}",
                                       f"{percent}/100 × {value} = {result:g}."))
        elif topic == "Verhoudingen":
            a, b, factor = randint(1, 8), randint(1, 8), randint(2, multiplier)
            questions.append(new_block("question", f"Een verhouding is {a}:{b}. Als het eerste deel {a*factor} is, hoe groot is het tweede deel?", str(b*factor), f"De schaalfactor is {factor}, dus {b} × {factor} = {b*factor}."))
        elif topic == "Negatieve getallen":
            a, b = randint(-multiplier, multiplier), randint(-multiplier, multiplier)
            result = a - b
            questions.append(new_block("question", f"Bereken: ({a}) − ({b})", str(result), f"{a} − ({b}) = {result}."))
        elif topic == "Machten en wortels":
            base, power = randint(2, 6), randint(2, 3)
            result = base ** power
            questions.append(new_block("question", f"Bereken: {base}^{power}", str(result), f"{base} tot de macht {power} is {result}."))
        elif topic == "Lineaire verbanden":
            slope, intercept, x = randint(-5, 7), randint(-10, 10), randint(-multiplier, multiplier)
            y = slope * x + intercept
            questions.append(new_block("question", f"Voor y = {slope}x {'+' if intercept >= 0 else '−'} {abs(intercept)}: bereken y bij x = {x}.", str(y), f"y = {slope} × {x} {'+' if intercept >= 0 else '−'} {abs(intercept)} = {y}."))
        elif topic == "Vergelijkingen":
            x, coefficient, constant = randint(-10, 10), randint(2, 9), randint(-10, 10)
            rhs = coefficient * x + constant
            questions.append(new_block("question", f"Los op: {coefficient}x {'+' if constant >= 0 else '−'} {abs(constant)} = {rhs}", f"x = {x}", f"Trek {constant} af en deel door {coefficient}: x = {x}."))
        elif topic == "Meetkunde":
            width, height = randint(2, multiplier), randint(2, multiplier)
            area = width * height
            questions.append(new_block("question", f"Een rechthoek is {width} cm bij {height} cm. Bereken de oppervlakte.", f"{area} cm²", f"Oppervlakte = {width} × {height} = {area} cm².", figure="rectangle"))
        elif topic == "Oppervlakte en inhoud":
            length, width, height = randint(2, multiplier), randint(2, multiplier), randint(2, multiplier)
            volume = length * width * height
            questions.append(new_block("question", f"Een balk is {length} cm × {width} cm × {height} cm. Bereken de inhoud.", f"{volume} cm³", f"Inhoud = {length} × {width} × {height} = {volume} cm³.", figure="cuboid"))
        else:  # Statistiek
            values = [randint(1, multiplier * 2) for _ in range(5)]
            mean = sum(values) / len(values)
            questions.append(new_block("question", f"Bereken het gemiddelde van: {', '.join(map(str, values))}.", f"{mean:g}", f"Som = {sum(values)}; deel door {len(values)}: {mean:g}."))
    return questions


def draw_document_pdf(document, path, answers=False):
    """Export a print-ready A4 PDF using Pillow, available in every build."""
    path = Path(path)
    page_size = (1654, 2339)  # A4 at approximately 150 dpi
    margin, line = 110, 39
    pages, image = [], Image.new("RGB", page_size, "white")
    draw = ImageDraw.Draw(image)
    try:
        title_font = ImageFont.truetype("segoeuib.ttf", 34)
        text_font = ImageFont.truetype("segoeui.ttf", 22)
    except OSError:
        title_font = text_font = ImageFont.load_default()
    y = margin

    def page_break():
        nonlocal image, draw, y
        pages.append(image)
        image = Image.new("RGB", page_size, "white")
        draw = ImageDraw.Draw(image)
        y = margin

    def lines(text, font=text_font):
        nonlocal y
        for paragraph in str(text).splitlines() or [""]:
            for part in wrap(paragraph, width=105) or [""]:
                if y > page_size[1] - margin - line:
                    page_break()
                draw.text((margin, y), part, fill="#151A20", font=font)
                y += line

    draw.text((margin, y), document.get("title", "Werkblad"), fill="#09111D", font=title_font); y += 58
    lines(document.get("subtitle", "")); y += 22
    for number, block in enumerate(document.get("blocks", []), 1):
        btype = mcontent.block_type(block)
        if btype == "text":
            lines(mdisplay.block_field_display(block, "prompt"))
            y += 12
            continue
        label = (f"{number}. "
                 f"{mdisplay.block_field_display(block, 'prompt')}  "
                 f"({mcontent.block_points(block)} pt)")
        lines(label)
        if btype == "graph":
            if y > page_size[1] - margin - 280:
                page_break()
            left, top, size = margin + 40, y + 12, 235
            draw.rectangle((left, top, left + size, top + size), outline="#89949D", width=2)
            for offset in range(0, size + 1, 24):
                draw.line((left + offset, top, left + offset, top + size), fill="#E1E5E8")
                draw.line((left, top + offset, left + size, top + offset), fill="#E1E5E8")
            draw.line((left, top + size / 2, left + size, top + size / 2), fill="#111820", width=2)
            draw.line((left + size / 2, top, left + size / 2, top + size), fill="#111820", width=2)
            slope, intercept = block.get("slope", 1), block.get("intercept", 0)
            points = []
            for px in range(size + 1):
                x = (px - size / 2) / 12
                py = size / 2 - (slope * x + intercept) * 12
                points.append((left + px, top + py))
            draw.line(points, fill="#245E86", width=3)
            y = top + size + 24
        elif block.get("figure") in {"rectangle", "cuboid", "triangle", "circle"}:
            if y > page_size[1] - margin - 170:
                page_break()
            left, top = margin + 40, y + 8
            if block["figure"] == "rectangle":
                draw.rectangle((left, top, left + 220, top + 110), outline="#245E86", width=4)
            elif block["figure"] == "triangle":
                draw.polygon(((left, top + 125), (left + 120, top), (left + 240, top + 125)), outline="#245E86", width=4)
            elif block["figure"] == "circle":
                draw.ellipse((left, top, left + 150, top + 150), outline="#245E86", width=4)
            else:
                draw.rectangle((left, top + 35, left + 170, top + 145), outline="#245E86", width=3)
                draw.rectangle((left + 45, top, left + 215, top + 110), outline="#245E86", width=3)
                draw.line((left, top + 35, left + 45, top), fill="#245E86", width=3)
                draw.line((left + 170, top + 35, left + 215, top), fill="#245E86", width=3)
                draw.line((left + 170, top + 145, left + 215, top + 110), fill="#245E86", width=3)
            y = top + 170
        if answers:
            lines("Antwoord: "
                  f"{mdisplay.block_field_display(block, 'answer')}")
            lines("Uitwerking: "
                  f"{mdisplay.block_field_display(block, 'explanation')}")
        else:
            y += line * 2
    pages.append(image)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic outlets: mislukte save mag geen half PDF achterlaten.
    tmp = path.with_name(path.name + ".tmp")
    try:
        pages[0].save(tmp, "PDF", resolution=150, save_all=True,
                      append_images=pages[1:])
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return path
