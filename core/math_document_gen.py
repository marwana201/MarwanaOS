"""B6-MS5 — MARWANA AI → Math Studio document builder.

Kleine, deterministische adapter die een chatbot-verzoek om een
werkblad/toets omzet in een echt Math-Studio-document (v2
``MathDocument``-dict) via de bestaande, algebraïsch gecontroleerde
``core.math_studio.generate_questions``-generator.

Ontwerpprincipes (zelfde lijn als de lespipeline G4.7.x):

* **Geen LLM-content.** Wiskundige inhoud wordt NIET door een model
  verzonnen; alle sommen worden deterministic gegenereerd en de
  antwoorden *berekend* (Fraction/rekenkunde) vóórdat ze in het
  document staan. Een syntactisch geldige maar wiskundig foute
  "AI-output" kan hier niet ontstaan.
* **Geen tweede documentmodel.** De output is een gewoon
  ``blank_document()``-dict — identiek aan wat de editor en
  ``load_documents`` verwerken. Opslag gebeurt pas via de
  bestaande Math Studio-documentworkflow (de builder slaat niets op).
* **Eerlijk over verificatie.** ``verification_report`` onderscheidt
  *onafhankelijk her-verifieerd* (nu: vergelijkingen via
  ``AlgebraEngine``) van *berekend-bij-generatie* (de andere
  onderwerpen) en *niet-verifieerbaar*. Er wordt niets als
  "gevalideerd" gepresenteerd wat dat niet is.
* **Geen stille verrijking.** Onbekende onderwerpen → expliciete
  fout met de ondersteunde lijst; ongeldige parameters → ValueError.
  De gegenereerde blokken dragen ``provenance.origin = "marwanai"``
  en het document ``meta.origin`` idem — herkomst is altijd zichtbaar.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from core.math_content import validate as mvalidate

GENERATOR_VERSION = "1.0"
DEFAULT_AMOUNT = 6
MAX_AMOUNT = 30

# Topic-sleutels → canonieke generate_questions-onderwerpen.
# Volgorde bepaalt de documentvolgorde bij gemengde requests.
_TOPIC_KEYWORDS = (
    ("Breuken", ("breuk", "breuken", "fraction")),
    ("Procenten", ("procent", "percent")),
    ("Verhoudingen", ("verhouding", "verhoudingen", "ratio",
                      "schaal", "verhoudingstabellen")),
    ("Negatieve getallen", ("negatief", "negatieve", "min getal",
                            "aftrekken")),
    ("Machten en wortels", ("macht", "machten", "wortel", "wortels",
                            "kwadraat", "verheffen", "demacht",
                            "machtsverheffen")),
    ("Lineaire verbanden", ("lineair", "lineaire", "verband",
                            "verbanden", "helling", "richtingscoefficient")),
    ("Vergelijkingen", ("vergelijking", "vergelijkingen", "los op",
                        "oplossing", "x berekenen")),
    ("Meetkunde", ("meetkunde", "hoek", "pythagoras", "driehoek",
                   "cirkel", "omtrek")),
    ("Oppervlakte en inhoud", ("oppervlakte", "inhoud", "volume",
                               "balk", "kubus", "lichaam",
                               "oppervlakte en inhoud")),
    ("Statistiek", ("statistiek", "gemiddelde", "mediaan", "data",
                    "Frequentietabel", "boxplot", "staafdiagram")),
)

_LEVEL_KEYWORDS = {
    "basis": "Basis", "eenvoudig": "Basis", "makkelijk": "Basis",
    "rekenen": "Basis", "easy": "Basis",
    "standaard": "Standaard", "gemiddeld": "Standaard", "normaal": "Standaard",
    "average": "Standaard",
    "uitdaging": "Uitdaging", "moeilijk": "Uitdaging", "verdiepend": "Uitdaging",
    "uitdagend": "Uitdaging", "gevorderd": "Uitdaging",
    "hard": "Uitdaging", "challenging": "Uitdaging", "difficult": "Uitdaging",
}

_KIND_KEYWORDS = {
    "toets": "assessment", "toetsje": "assessment",
    "examen": "assessment", "proefwerk": "assessment",
    "overhoring": "assessment",
}

_NUM_WORDS = {"een": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5,
              "zes": 6, "zeven": 7, "acht": 8, "negen": 9, "tien": 10,
              "twaalf": 12, "vijftien": 15, "twintig": 20}

_AMOUNT_RE = re.compile(
    r"\b(\d{1,2}|" + "|".join(_NUM_WORDS) + r")\s*"
    r"(?:vragen|opdrachten|oefeningen|sommen|items?)\b", re.I)

_UNSUPPORTED_HINT = (
    "Ondersteunde onderwerpen: " + ", ".join(t for t, _ in _TOPIC_KEYWORDS)
    + ".")


class WorksheetSpecError(ValueError):
    """Onbekend/ongeldig worksheet-verzoek — message is docenteert."""


@dataclass(frozen=True)
class WorksheetBuild:
    """Resultaat van ``build_worksheet`` — data only, niets opgeslagen."""
    document: dict
    title: str
    topics: tuple
    level: str
    kind: str
    amount_requested: int
    questions: int
    verification: dict          # verified/incorrect/unverifiable/total
    warnings: tuple = ()
    spec_version: str = GENERATOR_VERSION
    generator: str = "core.math_document_gen"

    def summary(self) -> dict:
        return {
            "title": self.title, "topics": list(self.topics),
            "level": self.level, "kind": self.kind,
            "questions": self.questions,
            "verification": dict(self.verification),
            "warnings": list(self.warnings),
        }


# ---------------------------------------------------------------------
# Detectie / parsing
# ---------------------------------------------------------------------

def detect_topics(text: str) -> list[str]:
    """Canonieke onderwerpen in een request, in vaste volgorde.

    Keywords matchen op woordbegin (geen slot-\b) zodat verbogen
    vormen als 'breuken'/'procenten'/'verhoudingen' meedoen.
    """
    low = " " + re.sub(r"\s+", " ", (text or "").lower()) + " "
    found = []
    for topic, keywords in _TOPIC_KEYWORDS:
        if any(re.search(r"\b" + re.escape(k), low)
               for k in keywords):
            found.append(topic)
    return found


def parse_level(text: str) -> str:
    low = (text or "").lower()
    for key, level in _LEVEL_KEYWORDS.items():
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            return level
    return "Standaard"


def parse_amount(text: str, default: int = DEFAULT_AMOUNT) -> int:
    m = _AMOUNT_RE.search(text or "")
    if not m:
        return default
    tok = m.group(1).lower()
    n = int(tok) if tok.isdigit() else _NUM_WORDS.get(tok, default)
    return max(1, min(MAX_AMOUNT, int(n)))


def parse_kind(text: str) -> str:
    low = (text or "").lower()
    for key, kind in _KIND_KEYWORDS.items():
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            return kind
    return "worksheet"


# ---------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------

def _split_amount(amount: int, n_topics: int) -> list[int]:
    """Verdeel vragen over onderwerpen; elke krijgt er ≥1."""
    if n_topics <= 1:
        return [amount]
    base, extra = divmod(amount, n_topics)
    parts = [base + (1 if i < extra else 0) for i in range(n_topics)]
    return [max(1, p) for p in parts]


def build_worksheet(message: str = "", *, topic: str | None = None,
                    topics: list | None = None,
                    level: str | None = None, amount: int | None = None,
                    kind: str | None = None,
                    title: str | None = None) -> WorksheetBuild:
    """Bouw een Math-Studio-documentdict uit een request of expliciete
    parameters. Gooit ``WorksheetSpecError`` bij onbekend onderwerp of
    ongeldige invoer; ``ValueError`` bij interne generatorfouten.

    Het document wordt **niet** opgeslagen — levering aan de editor
    is de callersverantwoordelijkheid.
    """
    from core.math_studio import blank_document, generate_questions

    text = (message or "").strip()

    # --- onderwerp ---
    valid = {t for t, _ in _TOPIC_KEYWORDS}
    if topics:
        # expliciete lijst (bv. AI-spec): valideer élk element
        topics = [str(t).strip() for t in topics
                  if str(t).strip()][:3]
        bad = [t for t in topics if t not in valid]
        if bad:
            raise WorksheetSpecError(
                f"Onbekend onderwerp '{bad[0]}'. {_UNSUPPORTED_HINT}")
    elif topic:
        topics = [topic.strip()]
        bad = [t for t in topics if t not in valid]
        if bad:
            raise WorksheetSpecError(
                f"Onbekend onderwerp '{bad[0]}'. {_UNSUPPORTED_HINT}")
    else:
        topics = detect_topics(text)
        if not topics:
            raise WorksheetSpecError(
                "Ik weet niet goed waarover het werkblad moet gaan. "
                + _UNSUPPORTED_HINT)

    lvl = level or parse_level(text)
    if lvl not in ("Basis", "Standaard", "Uitdaging"):
        raise WorksheetSpecError(
            f"Onbekend niveau '{lvl}'. Gebruik Basis, Standaard of "
            "Uitdaging.")
    kind_ = kind or parse_kind(text)
    if kind_ not in ("worksheet", "assessment", "scratchpad"):
        kind_ = "worksheet"
    amount_n = amount if amount is not None else parse_amount(text)
    amount_n = max(1, min(MAX_AMOUNT, int(amount_n)))

    # --- blokken genereren ---
    blocks = []
    per_topic = _split_amount(amount_n, len(topics))
    made = 0
    for t, n in zip(topics, per_topic):
        qs = generate_questions(t, level=lvl, amount=n)
        for b in qs:
            if isinstance(b, dict):
                prov = dict(b.get("provenance") or {})
                prov["origin"] = "marwanai"
                prov["generator"] = "core.math_document_gen"
                b["provenance"] = prov
                blocks.append(b)
                made += 1

    if not blocks:
        raise WorksheetSpecError(
            "De generator leverde geen vragen op — probeer een "
            "ander onderwerp of niveau.")

    # --- document samenstellen ---
    topic_label = " + ".join(topics)
    doc = blank_document()
    doc["title"] = title or (
        f"{'Toets' if kind_ == 'assessment' else 'Werkblad'}: "
        f"{topic_label}")
    doc["subtitle"] = f"{lvl} · {made} vragen"
    doc["level"] = lvl
    doc["kind"] = kind_

    intro = {
        "id": uuid.uuid4().hex,
        "type": "text", "role": "instruction",
        "content": {"format": "inline", "segments": [
            {"t": "text", "v":
             f"Werkblad over {topic_label} ({lvl}). "
             f"Beantwoord de {made} vragen; de puntentelling staat "
             "bij elke vraag."}]},
        "points": 0,
        "provenance": {"origin": "marwanai",
                       "generator": "core.math_document_gen"},
    }
    doc["blocks"] = [intro] + blocks

    meta = dict(doc.get("meta") or {})
    meta.update({
        "origin": "marwanai",
        "generator": "core.math_document_gen",
        "generator_version": GENERATOR_VERSION,
        "request": text[:200] or None,
        "topics": list(topics),
    })
    doc["meta"] = meta

    warnings = tuple(
        i.message for i in mvalidate.validate_document(doc)
        if i.severity == "warning")[:10]

    return WorksheetBuild(
        document=doc, title=doc["title"], topics=tuple(topics),
        level=lvl, kind=kind_, amount_requested=amount_n,
        questions=made,
        verification=verification_report(doc),
        warnings=warnings)


# ---------------------------------------------------------------------
# Verificatie — eerlijk gelaagd
# ---------------------------------------------------------------------

def _block_answer_text(block: dict) -> str:
    from core.math_content import display as mdisp
    return mdisp.block_field_display(block, "answer").strip()


def _block_prompt_text(block: dict) -> str:
    from core.math_content import display as mdisp
    return mdisp.block_field_display(block, "prompt").strip()


def _verify_equation_block(block: dict):
    """Onafhankelijke her-check voor 'Los op: …'-blokken via
    AlgebraEngine. Retourneert 'verified'|'incorrect'|'unverifiable'."""
    prompt = _block_prompt_text(block)
    answer = _block_answer_text(block)
    if not prompt.lower().startswith("los op") or "=" not in prompt:
        return "unverifiable"
    eq = prompt.split(":", 1)[-1].strip()
    m = re.match(r"^x\s*=\s*(-?\d+(?:[.,]\d+)?)\.?$", answer)
    if not m:
        return "unverifiable"
    expected_x = float(m.group(1).replace(",", "."))
    try:
        from core.algebra_engine import AlgebraEngine
        res = AlgebraEngine.solve_equation(eq)
    except Exception:
        return "unverifiable"
    if getattr(res, "error", None):
        return "unverifiable"
    sols = [str(s) for s in (getattr(res, "solutions", None) or [])]
    for s in sols:
        sm = re.match(r"^x\s*=\s*(-?\d+(?:[.,]\d+)?)\.?$", s.strip())
        if sm and abs(float(sm.group(1).replace(",", "."))
                      - expected_x) < 1e-9:
            return "verified"
    return "incorrect"


def verification_report(document: dict) -> dict:
    """Eerlijke verificatiestatus per blok-type.

    * ``verified``      — onafhankelijk her-verifieerd (AlgebraEngine).
    * ``computed``      — antwoord is bij genereren berekend
                          (Fraction/rekenkunde); niet her-geverifieerd.
    * ``unverifiable``  — geen controle-pad voor dit blok.
    * ``incorrect``     — her-verificatie vond een fout (zou bij de
                          deterministische generator niet moeten
                          voorkomen; als het toch gebeurt is dat een
                          echte bevinding).
    """
    counts = {"verified": 0, "computed": 0, "incorrect": 0,
              "unverifiable": 0, "total": 0}
    blocks = document.get("blocks") if isinstance(document, dict) else []
    for b in blocks or []:
        if not isinstance(b, dict):
            continue
        btype = str(b.get("type") or b.get("kind") or "")
        if btype == "text" and not _block_answer_text(b):
            continue  # inleidende tekst telt niet mee
        counts["total"] += 1
        if btype != "question":
            counts["unverifiable"] += 1
            continue
        answer = _block_answer_text(b)
        if not answer:
            counts["unverifiable"] += 1
            continue
        if _block_prompt_text(b).lower().startswith("los op"):
            verdict = _verify_equation_block(b)
            counts[{"verified": "verified",
                    "incorrect": "incorrect"}.get(verdict,
                                                   "unverifiable")] += 1
        else:
            # generator berekende het antwoord deterministisch
            counts["computed"] += 1
    return counts


def validate_document(document: dict) -> list:
    """Doorverwijzing naar de canonieke modelvalidator."""
    return mvalidate.validate_document(document)


def preview_text(build: WorksheetBuild) -> str:
    """Compact chatoverzicht van een worksheet-voorstel."""
    v = build.verification
    ver = (f"{v['verified']} her-verifieerd"
           if v["verified"] else "0 her-verifieerd")
    comp = f"{v['computed']} berekend"
    lines = [
        f"WERKBLADVOORSTEL — {build.title}",
        f"{build.kind} · {build.level} · {build.questions} vragen "
        f"over {', '.join(build.topics)}",
        f"Verificatie: {ver}, {comp}"
        + (f", {v['incorrect']} ONJUIST" if v["incorrect"] else "")
        + (f", {v['unverifiable']} niet controleerbaar"
           if v["unverifiable"] else ""),
    ]
    if build.warnings:
        lines.append("Let op: " + "; ".join(build.warnings[:3]))
    lines.append(
        "Zeg **ja** of **open in math studio** om dit als nieuw "
        "document te openen (niets wordt automatisch opgeslagen), "
        "pas het zelf aan, of **annuleer**.")
    return "\n".join(lines)


__all__ = [
    "WorksheetBuild", "WorksheetSpecError", "GENERATOR_VERSION",
    "DEFAULT_AMOUNT", "MAX_AMOUNT", "detect_topics", "parse_level",
    "parse_amount", "parse_kind", "build_worksheet",
    "verification_report", "validate_document", "preview_text",
]
