"""Opgavengenerator 3.0 — AI-providerketen: Cloud → Ollama → Templates.

Hergebruikt de bestaande ``core.ai_providers``-router (geen tweede
AI-client). Volgorde conforms spec:

1. Cloud (Gemini) — alleen als ``provider_mode`` cloud toestaat én
   consent is gegeven (persistent of per-request via callback).
2. Ollama — lokale fallback via dezelfde router.
3. Templates — deterministische patronen in ``math_gen_engine``;
   deze module retourneert ``None`` zodat de caller daarop terugvalt.

AI-output is ALTijd suspect: we parsen strikt JSON, valideren velden en
markeren antwoorden als ``unverifiable`` (AI mag nooit zelf een
verificatiestatus claimen). Geen verzonnen ``verified``/``computed``.
"""
from __future__ import annotations

import json
import re

from core import math_gen_engine as eng
from core import math_studio as ms

AI_TIMEOUT = 120.0          # seconden; compact prompt, geen giant request
MAX_ITEMS = 30

_METHOD_LABELS = {
    "gemini": "Cloud-AI",
    "ollama": "Lokale AI (Ollama)",
    "template": "Templates",
}


def method_label(method):
    return _METHOD_LABELS.get(method, "Templates")


def _prompt_for(spec):
    """Compact, gestructureerde opdracht — geen persoonsgegevens."""
    topic = spec.get("topic", "")
    sub = spec.get("subtopic") or ""
    edu = eng.EDU_LABELS.get(spec.get("edu"), "Havo")
    level = spec.get("level", "gemiddeld")
    amount = spec.get("amount", 5)
    qtype = spec.get("question_type") or "open"
    return (
        "Je bent een wiskundedocent. Maak opgaven voor voortgezet "
        "onderwijs. Antwoord UITSLUITEND met een JSON-array van "
        "objecten, geen andere tekst.\n"
        f"Onderwijsniveau: {edu}\n"
        f"Onderwerp: {topic}" + (f" — {sub}" if sub else "") + "\n"
        f"Moeilijkheid: {level}\n"
        f"Gewenst aantal: {amount}\n"
        f"Vraagtypevoorkeur: {qtype}\n\n"
        "Elk object: {\"prompt\": string (de opgave, NL), "
        "\"answer\": string (kort eindantwoord), "
        "\"explanation\": string (korte uitwerking in het Nederlands), "
        "\"steps\": [string] (optioneel, tussenstappen), "
        "\"points\": int (1-5)}. "
        "Antwoorden moeten wiskundig correct zijn."
    )


def _parse_ai_json(text):
    """Extracteer de JSON-array uit model-output; None bij mislukking."""
    if not text:
        return None
    #-strip code fences
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    # find eerste [ ... ]
    m = re.search(r"\[.*\]", t, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    out = []
    for item in data[:MAX_ITEMS]:
        if not isinstance(item, dict):
            continue
        prompt = str(item.get("prompt") or "").strip()
        answer = str(item.get("answer") or "").strip()
        if not prompt or not answer:
            continue
        out.append({
            "prompt": prompt[:2000],
            "answer": answer[:500],
            "explanation": str(item.get("explanation") or "")[:2000],
            "steps": [str(s)[:500] for s in
                      (item.get("steps") or []) if str(s).strip()][:8],
            "points": max(1, min(5, int(item.get("points") or 2))),
        })
    return out or None


def _items_to_blocks(items, spec, provider, model):
    """AI-items -> v2-blocks met onafhankelijke verificatie (MS14).

    ``core.math_gen_verify.verify_answer`` rekent waar mogelijk het
    antwoord opnieuw na. Resultaat:
    - ``True``  -> steps ``verified`` + ``prov['verification']``
    - ``False`` -> item wordt OVERGESLAGEN (nooit als correct
      gepresenteerd); de caller valt terug op templates als de set
      leeg wordt.
    - ``None``  -> ``unverifiable`` (ehrelijke status).
    """
    from core import math_gen_verify as mverify
    blocks = []
    rejected = 0
    topic = spec.get("topic", "")
    edu = spec.get("edu") or "havo"
    for i, it in enumerate(items):
        verdict = mverify.verify_answer(it["prompt"], it["answer"])
        if verdict is False:
            rejected += 1
            continue
        status = ("verified" if verdict is True else "unverifiable")
        steps = tuple(
            {"expr": s, "explanation": "", "verified_by": status}
            for s in (it.get("steps") or ()))
        block = ms.new_block(
            "question", it["prompt"], it["answer"],
            it.get("explanation", ""),
            points=it.get("points", 2), topic=topic)
        # answer-node met eerlijke status
        from core.math_content import serialize as mserialize
        node = mserialize.make_answer_node(
            final_text=it["answer"],
            explanation_text=it.get("explanation", ""),
            steps=steps)
        if node is not None:
            block["answer"] = mserialize.answer_to_dict(node)
        prov = block.setdefault("provenance", {})
        prov.update({
            "origin": "generator",
            "generator": "core.math_gen_ai",
            "generator_version": eng.GENERATOR_VERSION,
            "question_type": "ai_generated",
            "topic": topic,
            "subtopic": spec.get("subtopic") or "",
            "difficulty": spec.get("level", "gemiddeld"),
            "education_level": edu,
            "method": provider,
            "ai_provider": provider,
            "ai_model": model,
            "seed": spec.get("seed"),
            "verification": status,
        })
        if rejected:
            prov["verification_rejected"] = rejected
        block["education_level"] = edu
        block["subtopic"] = spec.get("subtopic") or ""
        blocks.append(block)
    return blocks


def _collect_stream(plan, template, providers=None, cancel_event=None):
    """Draai router.stream en verzamel chunks tot done/error.

    Retourneert (text, status, error, done_metrics). ``done_metrics``
    bevat ``router.last_provider`` — de provider diefeitelijk antwoordde
    (kan afwijken van plan.primary na fallback).
    """
    from core.ai_providers import router
    text_parts, status, err, done_m = [], "", None, {}
    providers = providers if providers is not None \
        else router.default_providers()
    for kind, payload in router.stream(plan, template,
                                       providers=providers,
                                       cancel_event=cancel_event):
        if kind == "chunk":
            text_parts.append(str(payload))
        elif kind == "status":
            status = str(payload)
        elif kind == "error":
            err = payload
        elif kind == "done":
            done_m = payload if isinstance(payload, dict) else {}
            break
    return "".join(text_parts), status, err, done_m


def _actual_provider(done_m, fallback):
    """Werkelijke provider uit done-metrics (router.last_provider)."""
    router_info = (done_m or {}).get("router") or {}
    return router_info.get("provider") or router_info.get(
        "last_provider") or fallback


def generate_via_ai(spec, *, ask_consent=None, providers=None,
                    cancel_event=None):
    """Probeer Cloud → Ollama. Retourneert (blocks, meta) of (None, why).

    ``why`` is machine-string: 'no_provider', 'cloud_declined',
    'invalid_output', 'cancelled', 'error'.
    """
    from core.ai_providers import router
    from core.ai_providers.base import ProviderRequest
    from core.config import load_config

    cfg = load_config()
    ai = cfg.get("ai", {}) or {}
    mode = ai.get("provider_mode", "local_only")
    if mode not in router.MODES:
        mode = "local_only"

    # ── Cloud ──────────────────────────────────────────────────────
    cloud_reason = ""
    consent = bool(ai.get("cloud_consent_persistent"))
    if not consent and ask_consent is not None:
        try:
            consent = bool(ask_consent())
        except Exception:
            consent = False
    metadata = {"cloud_consent": consent}
    plan = router.plan_request(
        message=_prompt_for(spec)[:500], metadata=metadata,
        config=cfg, mode=mode, prefer_cloud=True)

    # Plan bevat targets; voer uit
    if plan.primary is not None:
        template = ProviderRequest(
            model=plan.primary.model,
            messages=[{"role": "user",
                       "content": _prompt_for(spec)}],
            max_tokens=2000, timeout=AI_TIMEOUT, temperature=0.7,
            metadata=dict(metadata))
        text, _st, err, done_m = _collect_stream(
            plan, template, providers=providers,
            cancel_event=cancel_event)
        if err is None and text:
            items = _parse_ai_json(text)
            if items:
                actual = _actual_provider(done_m,
                                          plan.primary.provider)
                blocks = _items_to_blocks(items, spec, actual,
                                          plan.primary.model)
                if not blocks:
                    return None, "all_rejected"
                return blocks, {
                    "method": actual,
                    "model": plan.primary.model,
                    "route": plan.diagnostics,
                }
            return None, "invalid_output"
        if err is not None and getattr(err, "category", "") == "user_cancel":
            return None, "cancelled"
        cloud_reason = getattr(err, "category", "error") if err else "empty"

    # ── Ollama direct (als router geen ollama-primary had) ─────────
    # plan_request in local_only/hybrid zonder cloud geeft ollama als
    # primary; de executie hierboven dekt dat al. Alleen als de primary
    # gemini was en die faalde, probeert router zelf de fallback —
    # dus hier=>'explicit' ollama-poging als plan géén ollama bevatte.
    targets = [t for t in [plan.primary] + list(plan.fallbacks or [])
               if t is not None]
    has_ollama = any(t.provider == "ollama" for t in targets)
    if not has_ollama:
        # plan zonder cloud: opnieuw plannen als local_only
        plan2 = router.plan_request(
            message=_prompt_for(spec)[:500], metadata={},
            config=cfg, mode="local_only")
        if plan2.primary is not None and \
                plan2.primary.provider == "ollama":
            template = ProviderRequest(
                model=plan2.primary.model,
                messages=[{"role": "user",
                           "content": _prompt_for(spec)}],
                max_tokens=2000, timeout=AI_TIMEOUT, temperature=0.7,
                metadata={})
            text, _st, err, done_m = _collect_stream(
                plan2, template, providers=providers,
                cancel_event=cancel_event)
            if err is None and text:
                items = _parse_ai_json(text)
                if items:
                    blocks = _items_to_blocks(items, spec, "ollama",
                                              plan2.primary.model)
                    if not blocks:
                        return None, "all_rejected"
                    return blocks, {"method": "ollama",
                                    "model": plan2.primary.model,
                                    "route": plan2.diagnostics}
            if err is not None and getattr(err, "category",
                                           "") == "user_cancel":
                return None, "cancelled"

    return None, cloud_reason or "no_provider"


def generate_set_ai(spec, *, ask_consent=None, providers=None,
                    cancel_event=None):
    """Volledige keten: AI → template. Retourneert (blocks, meta).

    meta["method"] is 'gemini' | 'ollama' | 'template'.
    """
    result = generate_via_ai(spec, ask_consent=ask_consent,
                             providers=providers,
                             cancel_event=cancel_event)
    if result[0] is not None:
        blocks, info = result
        lj = spec.get("leerjaar")
        if lj not in (None, "", "alle", "Alle leerjaren"):
            for b in blocks:
                b.setdefault("provenance", {})["grade"] = str(lj)
        meta = {
            "generator": "core.math_gen_ai",
            "generator_version": eng.GENERATOR_VERSION,
            "topic": spec.get("topic"),
            "subtopic": spec.get("subtopic"),
            "edu": spec.get("edu"),
            "method": info.get("method"),
            "ai_provider": info.get("method"),
            "ai_model": info.get("model"),
            "count": len(blocks),
        }
        return blocks, meta
    # Template-fallback — altijd beschikbaar
    tblocks, tmeta = eng.generate_set_v3(
        {**spec, "method": "template"})
    tmeta["ai_fallback_reason"] = result[1]
    return tblocks, tmeta


__all__ = [
    "AI_TIMEOUT", "MAX_ITEMS", "method_label",
    "generate_via_ai", "generate_set_ai", "_parse_ai_json",
    "_prompt_for", "_items_to_blocks",
]
