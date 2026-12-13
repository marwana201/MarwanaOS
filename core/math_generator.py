"""Opgavengenerator 2.0 — richer question generation for Math Studio.

Bouwt voort op ``core.math_studio.generate_questions`` (de geteste,
deterministisch berekende basisengine). Deze module voegt toe:

- vraagtypen: open, meerkeuze, kort antwoord, toepassing, vergelijking
- differentiatie over basis / gemiddeld / gevorderd / uitdagend
- varianten en hergeneratie via seeds
- eerlijke antwoordmodellen: ``computed`` waar machine-verifieerbaar,
  ``manual`` waar niet — nooit verzonnen ``verified``
- provenance + generator-metadata op elke block

Alle wiskunde komt uit de bestaande engine of uit directe,
controleerbare berekeningen; distractoren worden zo gekozen dat ze de
juiste pipe nooit evenaren.
"""

from __future__ import annotations

import random
from fractions import Fraction

GENERATOR_NAME = "core.math_generator"
GENERATOR_VERSION = "2.0"

TOPICS = (
    "Breuken", "Procenten", "Verhoudingen", "Negatieve getallen",
    "Machten en wortels", "Lineaire verbanden", "Vergelijkingen",
    "Meetkunde", "Oppervlakte en inhoud", "Statistiek",
)

LEVELS = ("basis", "gemiddeld", "gevorderd", "uitdagend")

# Basis-engine kent drie multipliers; mapping naar ons nivo-model.
_LEVEL_TO_ENGINE = {
    "basis": "Basis",
    "gemiddeld": "Standaard",
    "gevorderd": "Standaard",
    "uitdagend": "Uitdaging",
}
# Puntenverdeling per niveau (voorstel).
_LEVEL_POINTS = {"basis": 1, "gemiddeld": 2, "gevorderd": 3,
                 "uitdagend": 4}

QUESTION_TYPES = (
    "open",          # vrije berekening
    "meerkeuze",     # A/B/C/D met distractoren
    "kort",          # kort antwoord + alternatieve correcte vormen
    "toepassing",    # context-opgave (zelfde wiskunde, verhaallaag)
    "vergelijking",  # welke uitkomst is groter / gelijk
    "redeneren",     # denk- en redeneerpatronen (MS14)
)

# Contextzinnen per onderwerp voor toepassing-vragen. De wiskunde
# blijft identiek aan de basisengine — alleen de presentation is
# anders (verhaallaag + rekenopdracht).
_CONTEXTS = {
    "Breuken": "Bij het inmaken van een maaltijd moet je de ingredienten "
               "opsplitsen. Bereken: ",
    "Procenten": "In een winkeladvertentie staat: ",
    "Verhoudingen": "Op een ingerichte kaart is de schaal. Gegeven: ",
    "Negatieve getallen": "De temperatuur op een winterochtend: ",
    "Machten en wortels": "Bij het opslaan van datagegevens in een "
                          "computergeheugen: ",
    "Lineaire verbanden": "Een transporttarief is lineair. Gegeven: ",
    "Vergelijkingen": "Bij het oplossen van een lineaire vergelijking: ",
    "Meetkunde": "Een hovenier meet een perce op. Gegeven: ",
    "Oppervlakte en inhoud": "Een dozenfabrikant berekent het volume. "
                             "Gegeven: ",
    "Statistiek": "Een docent analyseert de cijfers van een toets. "
                  "Gegeven: ",
}


def _norm_level(level):
    lv = str(level or "gemiddeld").lower()
    return lv if lv in _LEVEL_TO_ENGINE else "gemiddeld"


def _parse_numeric(answer_text):
    """Probeer het antwoord als getal/Fraction te lezen."""
    text = str(answer_text or "").strip().replace(",", ".")
    try:
        if "/" in text:
            return Fraction(text)
        return Fraction(text)
    except Exception:
        return None


def _format_num(fr):
    """Compacte NL-weergave van een Fraction."""
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    # eindige decimale breuk => decimaal, anders breuk
    dec = float(fr)
    if abs(dec - round(dec, 4)) < 1e-9:
        return f"{dec:g}"
    return str(fr)


def _distractors(value, rng, n=3):
    """Plausibele foute antwoorden die de juiste nooit evenaren."""
    out, seen = [], {value}
    attempts = 0
    while len(out) < n and attempts < 200:
        attempts += 1
        delta = rng.choice((1, 2, 3, -1, -2, -3, Fraction(1, 2),
                            Fraction(-1, 2)))
        cand = value + delta
        if cand in seen:
            # voor breuken: teller/ noemer verwarrel
            if isinstance(cand, Fraction) and cand.denominator != 1:
                alt = Fraction(cand.denominator, cand.numerator) \
                    if cand.numerator else cand
                if alt != value and alt not in seen:
                    seen.add(alt); out.append(alt)
            continue
        seen.add(cand); out.append(cand)
    # fallback: vermenigvuldig/som met(prompt-nummercontext)
    k = 2
    while len(out) < n:
        cand = value * k
        if cand != value and cand not in seen:
            seen.add(cand); out.append(cand)
        k += 1
    return out[:n]


def _accepted_forms(answer_text):
    """Alternatieve correcte schrijfwijzen voor een numeriek antwoord."""
    value = _parse_numeric(answer_text)
    if value is None:
        return []
    forms = set()
    if value.denominator != 1:
        dec = float(value)
        if abs(dec * 10 - round(dec * 10)) < 1e-6:
            forms.add(f"{dec:g}")
        forms.add(f"{value.numerator}/{value.denominator}")
    else:
        forms.add(f"{value.numerator}.0")
        forms.add(f"{value.numerator},0")
    forms.discard(str(answer_text).strip())
    return sorted(forms)


def _answer_text(block):
    try:
        from core import math_content as mcontent
        return mcontent.block_answer_text(block)
    except Exception:
        return ""


def _set_answer(block, final="", explanation="", steps=(),
                accepted=(), verified_by="computed"):
    """Herschrijf de answer-node met steps/accepted_forms."""
    from core.math_content import serialize as mserialize
    node = mserialize.make_answer_node(
        final_text=str(final), explanation_text=str(explanation),
        steps=[{"expr": s[0], "explanation": s[1],
                "verified_by": s[2] if len(s) > 2 else verified_by}
               for s in (steps or ())])
    if node is not None:
        block["answer"] = mserialize.answer_to_dict(node)
    elif "answer" in block:
        block.pop("answer", None)
    if accepted:
        ans = block.get("answer") or {}
        ans["accepted_forms"] = [str(a) for a in accepted]
        block["answer"] = ans


def _provenance(block, qtype, level, seed, variant_of=None):
    prov = block.setdefault("provenance", {})
    prov.update({
        "origin": "generator",
        "generator": GENERATOR_NAME,
        "generator_version": GENERATOR_VERSION,
        "question_type": qtype,
        "difficulty": level,
        "seed": seed,
    })
    if variant_of:
        prov["variant_of"] = variant_of
    if "topic" not in block:
        block["topic"] = ""


def _prompt_text(block):
    try:
        from core import math_content as mcontent
        return mcontent.block_prompt_text(block)
    except Exception:
        return ""


def _make_meerkeuze(block, rng):
    """Zet een open vraag om in een meerkeuzevraag."""
    prompt = _prompt_text(block)
    answer = _answer_text(block)
    if "x =" in answer:
        return None  # niet numeriek => geen betrouwbare distractoren
    # Noteer kale numerieke kern (bv. "21" of "3/4"); eenheden blijven
    # buiten de opties staan om verwarring te voorkomen.
    unit = ""
    core = answer.strip()
    for suffix in (" cm²", " cm³", " cm", " m²"):
        if core.endswith(suffix):
            unit = suffix.strip(); core = core[:-len(suffix)].strip()
            break
    try:
        num = _parse_numeric(core)
    except Exception:
        return None
    if num is None:
        return None
    distract = _distractors(num, rng, 3)
    options = [num] + distract
    rng.shuffle(options)
    letters = "ABCD"
    lines = [prompt.rstrip(), ""]
    for letter, opt in zip(letters, options):
        lines.append(f"{letter}) {_format_num(opt)}{(' ' + unit) if unit else ''}")
    correct_letter = letters[options.index(num)]
    block["content"] = {"format": "inline", "segments": [
        {"t": "text", "v": "\n".join(lines)}]}
    _set_answer(block, final=correct_letter,
                explanation=f"Het juiste antwoord is {correct_letter}: "
                            f"{_format_num(num)}{(' ' + unit) if unit else ''}.",
                verified_by="computed")
    return block


def _make_kort(block):
    """Kort antwoord: hetzelfde als open + alternatieve correcte vormen."""
    answer = _answer_text(block)
    forms = _accepted_forms(answer)
    if forms:
        _set_answer(block, final=answer,
                    explanation=_explanation_text(block),
                    accepted=forms, verified_by="computed")
    return block


def _explanation_text(block):
    try:
        from core import math_content as mcontent
        return mcontent.block_field_display(block, "explanation") or ""
    except Exception:
        return ""


def _make_toepassing(block, topic):
    """Context-wrapper: zelfde berekening, verhaallaag eromheen."""
    prefix = _CONTEXTS.get(topic, "In de volgende situatie: ")
    prompt = _prompt_text(block)
    block["content"] = {"format": "inline", "segments": [
        {"t": "text", "v": prefix + prompt}]}
    return block


def _make_vergelijking(topic, level, rng, seed):
    """Genereer een vergelijk-vraag: welke uitkomst is groter?

    Gebruikt de basisengine voor twee onafhankelijke berekeningen
    binnen hetzelfde onderwerp — het antwoord wordt hieruit Deterministisch
    afgeleid, dus de status is ``computed``.
    """
    from core import math_studio as ms
    engine_level = _LEVEL_TO_ENGINE[_norm_level(level)]
    base = _engine_questions(topic, engine_level, 2,
                             seed=seed if seed is not None else None)
    if len(base) < 2:
        return None
    a_ans = _parse_numeric(_answer_text(base[0]))
    b_ans = _parse_numeric(_answer_text(base[1]))
    if a_ans is None or b_ans is None or a_ans == b_ans:
        return None
    pa, pb = _prompt_text(base[0]), _prompt_text(base[1])
    prompt = (f"Twee berekeningen:\n"
              f"1. {pa}\n2. {pb}\n"
              f"Welke uitkomst is groter?")
    bigger = "1" if a_ans > b_ans else "2"
    if a_ans == b_ans:
        bigger = "gelijk"
    block = ms.new_block(
        "question", prompt,
        f"{bigger} ({_format_num(max(a_ans, b_ans))} is groter dan "
        f"{_format_num(min(a_ans, b_ans))})",
        f"De eerste uitkomst is {_format_num(a_ans)}, de tweede "
        f"{_format_num(b_ans)}. De grootste is uitkomst {bigger}.",
        points=_LEVEL_POINTS[_norm_level(level)], topic=topic)
    _provenance(block, "vergelijking", _norm_level(level), seed)
    return block


def _engine_questions(topic, engine_level, amount, seed=None):
    """Roep de basisengine aan; seed optioneel deterministisch.

    ``generate_questions`` gebruikt de module-level ``randint`` — we
    seeden/herstellen de globale random-state zodat een seed reproduceer-
    baar is zonder permanente bijwerkingen op andere modules.
    """
    import random as _r
    from core import math_studio as ms
    state = _r.getstate()
    try:
        if seed is not None:
            _r.seed(int(seed))
        return ms.generate_questions(topic, engine_level, amount)
    finally:
        _r.setstate(state)


def generate_item(topic, qtype="open", level="gemiddeld", seed=None,
                  variant_of=None):
    """Genereer één opgave. Retourneert een MathDocument-v2-blockdict."""
    rng = random.Random(seed) if seed is not None else random.Random()
    level = _norm_level(level)
    engine_level = _LEVEL_TO_ENGINE[level]

    if qtype == "vergelijking":
        block = _make_vergelijking(topic, level, rng,
                                   seed if seed is not None else 0)
        if block is not None:
            return block
        qtype = "open"  # fallback

    base = _engine_questions(topic, engine_level, 1,
                             seed=seed)
    if not base:
        raise ValueError(f"Geen generator voor onderwerp '{topic}'.")
    block = base[0]
    block["points"] = _LEVEL_POINTS[level]
    block["level"] = level

    if qtype == "meerkeuze":
        if _make_meerkeuze(block, rng) is None:
            qtype = "open"
    elif qtype == "kort":
        _make_kort(block)
    elif qtype == "toepassing":
        _make_toepassing(block, topic)
    elif qtype == "redeneren":
        pass  # redeneerpatronen leven in de v3-engine; v2 levert
              # hier een open opgave met het gevraagde label.
    # "open" => ongewijzigd

    _provenance(block, qtype, level,
                seed if seed is not None else "willekeurig",
                variant_of=variant_of)
    block["topic"] = topic
    block["level"] = level
    return block


def generate_set(spec):
    """Genereer een set opgaven uit een spec-dict.

    spec: {topic, question_type, level | levels: {basis:n, ...},
           amount, seed, include_answers}
    Retourneert (blocks, meta).
    """
    spec = dict(spec or {})
    topic = spec.get("topic") or "Breuken"
    if topic not in TOPICS:
        raise ValueError(f"Onbekend onderwerp '{topic}'.")
    qtype = spec.get("question_type") or "open"
    if qtype not in QUESTION_TYPES:
        raise ValueError(f"Onbekend vraagtype '{qtype}'.")
    include_answers = spec.get("include_answers", True)

    # differentiatie: levels-verdeling heeft voorrang op level/amount
    counts = spec.get("levels") or {}
    if isinstance(counts, dict) and counts:
        plan = [(lv, int(counts.get(lv, 0))) for lv in LEVELS]
        plan = [(lv, max(0, min(n, 30))) for lv, n in plan]
    else:
        level = _norm_level(spec.get("level", "gemiddeld"))
        amount = max(1, min(int(spec.get("amount", 5)), 30))
        plan = [(level, amount)]
    total = sum(n for _, n in plan)
    if total == 0:
        raise ValueError("Genereer ten minste één opgave.")
    if total > 60:
        raise ValueError("Maximaal 60 opgaven per set.")

    base_seed = spec.get("seed")
    blocks, warnings = [], []
    idx = 0
    for level, count in plan:
        for _ in range(count):
            seed = None if base_seed is None else int(base_seed) + idx
            try:
                block = generate_item(topic, qtype, level, seed=seed)
            except Exception as exc:
                warnings.append(f"Opgave overgeslagen: {exc}")
                continue
            if not include_answers:
                _set_answer(block, final="", explanation="")
                block.pop("answer", None)
            blocks.append(block)
            idx += 1
    meta = {
        "generator": GENERATOR_NAME,
        "generator_version": GENERATOR_VERSION,
        "topic": topic,
        "question_type": qtype,
        "levels": {lv: n for lv, n in plan if n},
        "seed": base_seed,
        "include_answers": include_answers,
        "count": len(blocks),
    }
    return blocks, meta


def make_document(title, blocks, meta):
    """Wikkel een gegenereerde set in een MathDocument-v2-dict."""
    from core import math_studio as ms
    doc = ms.blank_document()
    doc["title"] = title or f"Opgaven — {meta.get('topic', '')}"
    doc["blocks"] = list(blocks)
    doc.setdefault("meta", {})["generator"] = {
        "name": GENERATOR_NAME,
        "version": GENERATOR_VERSION,
        "spec": {k: v for k, v in (meta or {}).items()
                 if k != "count"},
    }
    doc.setdefault("provenance", {})["origin"] = "generator"
    return doc


def regenerate_variant(block, seed=None):
    """Maak een nieuwe variant van een eerder gegenereerde opgave.

    Leest topic/type/difficulty uit de provenance en genereert een
    nieuwe item met een ander seed — zelfde methode, andere getallen.
    """
    prov = (block or {}).get("provenance") or {}
    topic = (block or {}).get("topic") or prov.get("topic") or "Breuken"
    qtype = prov.get("question_type") or "open"
    level = prov.get("difficulty") or (block or {}).get("level") \
        or "gemiddeld"
    old_seed = prov.get("seed")
    new_seed = seed if seed is not None else (
        (int(old_seed) + 1) if str(old_seed).lstrip("-").isdigit()
        else None)
    variant = generate_item(topic, qtype, level, seed=new_seed,
                            variant_of=(block or {}).get("id"))
    return variant
