"""Serialisatie en migratie voor het Unified Mathematical Content Model.

- ``*_to_dict`` / ``*_from_dict``: conversions tussen frozen
dataclasses en de canonieke JSON-dict-vorm (schema_version 2).
- ``migrate_document`` / ``migrate_block``: pure, idempotente
  v1→v2-conversie. Behoudt blokvolgorde, id's, antwoorden,
  uitwerkingen, punten, niveaus en onbekende velden.
- Er wordt **nooit** automatique=formule-interpetatie van vrije tekst
  uitgevoerd: de prompt blijft één ``text``-segment.
"""
from __future__ import annotations

from .model import (SCHEMA_VERSION, BLOCK_TYPES, DEFAULT_ROLE, ROLES,
                    AnswerNode, ContentNode, MathBlock, MathDocument,
                    Segment, StepNode)

# Canonieke keys die een v2-block dict direct bezit; al de rest is
# "extra" en wordt bij serialisatie top-level behouden.
_BLOCK_CANONICAL = {"id", "type", "role", "content", "answer",
                    "points", "level", "tags", "provenance"}
_DOC_CANONICAL = {"schema_version", "id", "kind", "title", "subtitle",
                  "level", "curriculum", "blocks", "meta"}

# V1-blockkeys die geconsumeerd worden door de migratie (geen extra).
_V1_CONSUMED = {"id", "kind", "type", "role", "content", "answer",
                "explanation", "prompt", "points", "level", "tags",
                "provenance"}


# ---------------------------------------------------------------------------
# Segment / ContentNode
# ---------------------------------------------------------------------------

def _segment_from_dict(d) -> Segment | None:
    if isinstance(d, str):
        return Segment("text", d)
    if not isinstance(d, dict):
        return None
    t = str(d.get("t", "text"))
    v = str(d.get("v", ""))
    extra = {k: val for k, val in d.items() if k not in ("t", "v")}
    return Segment(t=t, v=v, extra=extra)


def content_from_dict(d) -> ContentNode:
    if isinstance(d, ContentNode):
        return d
    if isinstance(d, str):
        return ContentNode(segments=(Segment("text", d),))
    if not isinstance(d, dict):
        return ContentNode()
    segments = []
    for s in d.get("segments") or []:
        seg = _segment_from_dict(s)
        if seg is not None:
            segments.append(seg)
    return ContentNode(format=str(d.get("format", "inline")),
                       segments=tuple(segments))


# ---------------------------------------------------------------------------
# Answer / Step
# ---------------------------------------------------------------------------

def make_answer_node(final_text: str = "", explanation_text: str = "",
                     steps=()) -> AnswerNode | None:
    """Bouw een AnswerNode uit platte teksten; None als alles leeg is."""
    final_text = str(final_text or "")
    explanation_text = str(explanation_text or "")
    step_nodes = tuple(
        s if isinstance(s, StepNode)
        else StepNode(
            expr=str(s.get("expr", "") if isinstance(s, dict) else s),
            explanation=str(s.get("explanation", "") if isinstance(s, dict)
                            else ""),
            verified_by=str(s.get("verified_by", "manual")
                            if isinstance(s, dict) else "manual"))
        for s in (steps or ())
        if isinstance(s, (dict, StepNode, str)))
    if not final_text and not explanation_text and not step_nodes:
        return None
    final = ContentNode(segments=(Segment("text", final_text),)) \
        if final_text else None
    explanation = ContentNode(segments=(Segment("text", explanation_text),)) \
        if explanation_text else None
    return AnswerNode(final=final, steps=step_nodes,
                      accepted_forms=(), explanation=explanation)


def answer_from_dict(d) -> AnswerNode | None:
    if d is None or d == "":
        return None
    if isinstance(d, AnswerNode):
        return d
    if isinstance(d, str):
        return make_answer_node(final_text=d)
    if not isinstance(d, dict):
        return make_answer_node(final_text=str(d))
    final = content_from_dict(d["final"]) if d.get("final") else None
    explanation = content_from_dict(d["explanation"]) \
        if d.get("explanation") else None
    steps = []
    for s in (d.get("steps") or []):
        if isinstance(s, StepNode):
            steps.append(s)
        elif isinstance(s, dict):
            steps.append(StepNode(
                expr=str(s.get("expr", "")),
                explanation=str(s.get("explanation", "")),
                verified_by=str(s.get("verified_by", "manual"))))
        elif isinstance(s, str):
            steps.append(StepNode(expr=s))
    steps = tuple(steps)
    accepted = tuple(str(x) for x in (d.get("accepted_forms") or []))
    if final is None and explanation is None and not steps \
            and not accepted:
        return None
    return AnswerNode(final=final, steps=steps,
                      accepted_forms=accepted, explanation=explanation)


def answer_to_dict(node: AnswerNode | None) -> dict | None:
    return node.to_dict() if node is not None else None


# ---------------------------------------------------------------------------
# Block
# ---------------------------------------------------------------------------

def _block_from_legacy(d: dict) -> MathBlock:
    """Converteer een v1-blockdict (``kind``/``prompt``/``answer``/
    ``explanation``) naar een MathBlock. Geen formule-detectie."""
    kind = str(d.get("kind") or d.get("type") or "question")
    btype = kind if kind in BLOCK_TYPES else "question"
    role = str(d.get("role") or DEFAULT_ROLE.get(btype, "exercise"))
    if role not in ROLES:
        role = DEFAULT_ROLE.get(btype, "exercise")

    prompt = str(d.get("prompt") or "")
    content = ContentNode(
        format="inline",
        segments=(Segment("text", prompt),) if prompt else ())

    answer = make_answer_node(
        final_text=d.get("answer") or "",
        explanation_text=d.get("explanation") or "")

    try:
        points = max(0, int(d.get("points", 1)))
    except (TypeError, ValueError):
        points = 1

    extra = {k: v for k, v in d.items()
             if k not in _V1_CONSUMED and k != "schema_version"}
    provenance = dict(d.get("provenance") or {})
    provenance.setdefault("migrated_from", "v1")

    return MathBlock(
        id=str(d.get("id") or ""),
        type=btype,
        role=role,
        content=content,
        answer=answer,
        points=points,
        level=d.get("level") or None,
        tags=tuple(str(t) for t in (d.get("tags") or [])),
        provenance=provenance,
        extra=extra)


def _is_v2_shaped(d) -> bool:
    """Herken een v2-blockdict. ``content`` is de canonieke v2-markeer;
    ``type`` zonder ``kind``/``prompt`` wordt ook als v2 gezien. V1-blocks
    hebben altijd ``kind`` of ``prompt`` en blijven legacy."""
    return isinstance(d, dict) and (
        "content" in d
        or ("type" in d and "kind" not in d and "prompt" not in d))


def block_from_dict(d) -> MathBlock | None:
    """Dict → MathBlock. Accepteert v2 én v1; niet-dict → text-block
    met de raw waarde als tekst (data-behoud)."""
    if isinstance(d, MathBlock):
        return d
    if not isinstance(d, dict):
        return MathBlock(
            id="", type="text", role="instruction",
            content=ContentNode(segments=(
                Segment("text", str(d)),)),
            provenance={"migrated_from": "non_dict"})
    if _is_v2_shaped(d):
        # v2 pad
        answer = answer_from_dict(d.get("answer"))
        extra = {k: v for k, v in d.items() if k not in _BLOCK_CANONICAL}
        # Onverwachte content-vorm zonder 'segments' (bv. string of
        # kale dict) wordt genormaliseerd maar rauw bewaard in extra.
        raw_content = d.get("content")
        if isinstance(raw_content, dict) and "segments" not in raw_content:
            extra.setdefault("content_raw", raw_content)
        try:
            points = max(0, int(d.get("points", 1)))
        except (TypeError, ValueError):
            points = 1
        role = str(d.get("role") or DEFAULT_ROLE.get(
            str(d.get("type")), "exercise"))
        if role not in ROLES:
            role = DEFAULT_ROLE.get(str(d.get("type")), "exercise")
        return MathBlock(
            id=str(d.get("id") or ""),
            type=str(d.get("type") or "question"),
            role=role,
            content=content_from_dict(raw_content),
            answer=answer,
            points=points,
            level=d.get("level") or None,
            tags=tuple(str(t) for t in (d.get("tags") or [])),
            provenance=dict(d.get("provenance") or {}),
            extra=extra)
    return _block_from_legacy(d)


def block_to_dict(block: MathBlock) -> dict:
    """MathBlock → canonieke v2-dict. Extra/params blijven top-level
    (``figure``, ``slope``, ``intercept``, ``topic`` …)."""
    d = dict(block.extra)
    d.update({
        "id": block.id,
        "type": block.type,
        "role": block.role,
        "content": block.content.to_dict()
        if isinstance(block.content, ContentNode) else block.content,
        "points": block.points,
        "tags": list(block.tags),
        "provenance": dict(block.provenance),
    })
    if block.level:
        d["level"] = block.level
    if block.answer is not None:
        d["answer"] = answer_to_dict(block.answer)
    return d


def is_v2_block(d) -> bool:
    return _is_v2_shaped(d)


def migrate_block(raw):
    """Idempotente v1→v2 blockmigratie (dict → dict)."""
    if not isinstance(raw, dict):
        return block_to_dict(block_from_dict(raw))
    if is_v2_block(raw):
        return raw
    return block_to_dict(block_from_dict(raw))


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------

def _dict_or_empty(v, extra, key):
    """Dict-velden defensief omzetten; bij afwijkende vorm rauw bewaren."""
    if isinstance(v, dict):
        return dict(v)
    if v:
        extra[key + "_raw"] = v
    return {}


def document_from_dict(raw) -> MathDocument | None:
    if isinstance(raw, MathDocument):
        return raw
    if not isinstance(raw, dict):
        return None
    extra = {k: v for k, v in raw.items() if k not in _DOC_CANONICAL}
    raw_blocks = raw.get("blocks")
    if isinstance(raw_blocks, (list, tuple)):
        blocks = tuple(
            b for b in (block_from_dict(x) for x in raw_blocks)
            if b is not None)
    else:
        blocks = ()
        if raw_blocks:
            extra["blocks_raw"] = raw_blocks
    try:
        schema_version = int(raw.get("schema_version") or SCHEMA_VERSION)
    except (TypeError, ValueError):
        schema_version = SCHEMA_VERSION
    return MathDocument(
        schema_version=schema_version,
        id=str(raw.get("id") or ""),
        kind=str(raw.get("kind") or "worksheet"),
        title=str(raw.get("title") or ""),
        subtitle=str(raw.get("subtitle") or ""),
        level=str(raw.get("level") or "Standaard"),
        curriculum=_dict_or_empty(raw.get("curriculum"), extra,
                                  "curriculum"),
        blocks=blocks,
        meta=_dict_or_empty(raw.get("meta"), extra, "meta"),
        extra=extra)


def document_to_dict(doc: MathDocument) -> dict:
    d = dict(doc.extra)
    d.update({
        "schema_version": doc.schema_version or SCHEMA_VERSION,
        "id": doc.id,
        "kind": doc.kind,
        "title": doc.title,
        "subtitle": doc.subtitle,
        "level": doc.level,
        "curriculum": dict(doc.curriculum),
        "blocks": [block_to_dict(b) if isinstance(b, MathBlock)
                   else b for b in doc.blocks],
        "meta": dict(doc.meta),
    })
    return d


def is_v2_document(d) -> bool:
    if not isinstance(d, dict):
        return False
    if d.get("schema_version") != SCHEMA_VERSION:
        return False
    blocks = d.get("blocks") or []
    return all(is_v2_block(b) for b in blocks if isinstance(b, dict))


def migrate_document(raw):
    """Idempotente documentmigratie. Eenmaal v2 → ongemoeid geretourneerd
    (letterlijk), zodat de round-trip exact blijft."""
    if not isinstance(raw, dict):
        return raw
    if is_v2_document(raw):
        return raw
    doc = document_from_dict(raw)
    if doc is None:
        return raw
    # provenance-markeer de migratie op documentniveau
    meta = dict(doc.meta)
    meta.setdefault("migrated_from", "v1")
    doc = MathDocument(
        schema_version=SCHEMA_VERSION, id=doc.id, kind=doc.kind,
        title=doc.title, subtitle=doc.subtitle, level=doc.level,
        curriculum=doc.curriculum, blocks=doc.blocks, meta=meta,
        extra=doc.extra)
    return document_to_dict(doc)
