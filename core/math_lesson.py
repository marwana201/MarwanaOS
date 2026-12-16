"""ANIMATION_24A — Whiteboard-lesgeneratie: ontworpen lescatalogus.

Fase 3 van de MarwanAI-animatieontwikkeling: van losse animaties naar
coherente, bewerkbare wiskundelessen in het Whiteboard.

Deze module definieert een **declaratief, gevalideerd lesmodel** dat
bovenop de bestaande ``/__wb_lesson``-infrastructuur ligt
(``core.lesson_whiteboard.validate_lesson_spec`` + ``insertLesson``
in de whiteboard-webapp). Het model beschrijft een les als een
reeks didactische pagina's — elke pagina met een eigen lesdoel —
waarbinnen native whiteboard-items leven: ``text``, ``formula``,
``segment``, ``point`` en ``animation`` (MarwanaMathAnimation-spec,
dezelfde gevalideerde specs als fase 2).

Ontwerpprincipes (Teacher-Led Classroom Mode):

* De docente presenteert; de lespagina's zijn chapterniveau —
  introductie, verkenning, animatie, redenering, conclusie.
* Tekst is beknopt en leesbaar op een digibord; formules dragen de
  wiskundige relatie, geen muur tekst.
* De animatie is één lesinstrument, geen doel op zich: hij staat op
  een eigen pagina met een korte docentinstructie.
* Geen willekeurige code: items zijn het neutrale whiteboard-item
  contract; animation-specs gaan door ``validate_or_raise``.
* Onbekende objecttypes worden NIET stilletjes weggelaten:
  ``validate_lesson`` rapporteert elk probleem.

De catalogus is bewust klein: alleen onderwerpen met een
geverifieerd lesontwerp krijgen hier een ``DesignedLesson``. Alle
andere lesverzoeken blijven de bestaande ``lesson_workflow``-
pipeline (generiek profiel of G4.7-secties) gebruiken.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

LESSON_VERSION = "1.0"

# Pagina-coördinaten komen overeen met het neutrale item-contract
# (page units; core.lesson_whiteboard gebruikt MARGIN_X=48 e.d.).
MARGIN_X = 48.0
CONTENT_W = 620.0

# Animatie-placeholder op de animatiepagina — zelfde afmetingen als
# ``math_animation_gen.animation_lesson_payload``.
ANIM_X = 48.0
ANIM_Y = 120.0
ANIM_W = 560.0
ANIM_H = 340.0


# ---------------------------------------------------------------------
# Lesmodel
# ---------------------------------------------------------------------

@dataclass
class DesignedLesson:
    """Eén ontworpen, gevalideerde les uit de catalogus.

    ``pages`` is een lijst ``{"name", "purpose", "items"}`` — de
    ``purpose`` is didactisch (voor preview en-validatie), de
    ``items`` zijn neutrale whiteboard-items in page-coördinaten.
    Het object tut als LessonContent voor ``lesson_workflow``:
    ``topic``, ``pages``, ``item_count``, ``duration_min`` e.d.
    """
    key: str
    title: str
    topic: str
    objective: str
    pages: list[dict]
    animation: dict | None = None      # {"key","spec","page_index"}
    duration_min: int = 25
    education_level: str | None = None
    year_group: str | None = None
    difficulty_level: int = 2
    warnings: tuple = ()
    version: str = LESSON_VERSION

    @property
    def item_count(self) -> int:
        return sum(len(p.get("items") or []) for p in self.pages)


# ---------------------------------------------------------------------
# Item-helpers (neutraal whiteboard-item contract)
# ---------------------------------------------------------------------

def _t(x: float, y: float, text: str, size: float = 16.0,
       color: str = "#D7E3EE") -> dict:
    return {"kind": "text", "x": round(x, 1), "y": round(y, 1),
            "text": text[:4000], "size": size, "color": color}


def _f(x: float, y: float, latex: str) -> dict:
    return {"kind": "formula", "x": round(x, 1), "y": round(y, 1),
            "latex": latex[:500]}


def _seg(x1: float, y1: float, x2: float, y2: float,
         label: str = "") -> dict:
    it = {"kind": "segment",
          "pts": [[round(x1, 1), round(y1, 1)],
                  [round(x2, 1), round(y2, 1)]]}
    if label:
        it["label"] = label
    return it


def _pt(x: float, y: float, label: str = "") -> dict:
    it = {"kind": "point", "pts": [[round(x, 1), round(y, 1)]]}
    if label:
        it["label"] = label
    return it


def _fn(x: float, y: float, expr: str, label: str = "") -> dict:
    """Function-item (grafiek) — ``expr`` is een parseerbare
    expressie zoals ``2x + 1``; het ankerpunt ``(x, y)`` bepaalt de
    plotpositie in pagina-coördinaten."""
    it = {"kind": "function", "x": round(x, 1), "y": round(y, 1),
          "expr": expr[:200]}
    if label:
        it["label"] = label
    return it


def _tri(x1: float, y1: float, x2: float, y2: float,
         x3: float, y3: float, label: str = "") -> dict:
    """Driehoek als polygon-item."""
    it = {"kind": "triangle",
          "pts": [[round(x1, 1), round(y1, 1)],
                  [round(x2, 1), round(y2, 1)],
                  [round(x3, 1), round(y3, 1)]]}
    if label:
        it["label"] = label
    return it


def _circ(cx: float, cy: float, r: float, label: str = "") -> dict:
    it = {"kind": "circle", "cx": round(cx, 1), "cy": round(cy, 1),
          "rx": round(r, 1), "ry": round(r, 1)}
    if label:
        it["label"] = label
    return it


# ---------------------------------------------------------------------
# Catalogus
# ---------------------------------------------------------------------

def _animation_spec_for(key: str) -> dict:
    """Haalt de gevalideerde MarwanaMathAnimation-spec voor een
    animatie-designsleutel op (fase-2-catalogus)."""
    from core import math_animation_designs as designs
    from core.math_animation import validate_or_raise
    for d in designs._DESIGNS:
        if d.key == key:
            return validate_or_raise(d.builder())
    raise KeyError(f"onbekend animatie-design '{key}'")


def _animation_item(spec: dict, page_index: int) -> dict:
    return {"kind": "animation", "x": ANIM_X, "y": ANIM_Y,
            "width": ANIM_W, "height": ANIM_H, "spec": spec}


def _page(name: str, purpose: str, items: list[dict]) -> dict:
    return {"name": name, "purpose": purpose, "items": items}


def _loodrechte_middellijn() -> DesignedLesson:
    """Referentieles: de loodrechte middellijn — 6 pagina's.

    Didactische boog (constructie-onderwerp): vraag activeren →
    verkenning → volledige animatie → redenering → toepassing →
    definitie. De pagina-indeling volgt de leerstof, niet een
    vast template."""
    spec = _animation_spec_for("loodrechte_middellijn")
    ax, ay, bx, by = 200.0, 300.0, 560.0, 300.0
    mx, my = 380.0, 300.0
    pages = [
        _page(
            "01 — De vraag",
            "voorkennis activeren en het probleem stellen",
            [
                _t(MARGIN_X, 56, "De loodrechte middellijn", 26),
                _t(MARGIN_X, 96,
                   "Gegeven is lijnstuk AB. We zoeken de punten "
                   "die evenver van A en van B liggen.", 16),
                _t(MARGIN_X, 128,
                   "Centrale vraag: waar liggen al die punten — "
                   "en wat hebben ze met elkaar gemeen?", 16,
                   "#9FB3C8"),
                _seg(ax, ay, bx, by, "AB"),
                _pt(ax, ay, "A"), _pt(bx, by, "B"),
                _t(ax - 14, ay + 26, "A", 14, "#EAF3F8"),
                _t(bx - 6, by + 26, "B", 14, "#EAF3F8"),
            ]),
        _page(
            "02 — Verkenning",
            "het midden M en gelijke stukken in beeld",
            [
                _t(MARGIN_X, 56, "Verkenning: het midden", 22,
                   "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Noem het midden van AB punt M. Dan geldt:", 16),
                _f(MARGIN_X + 10, 140, "MA = MB"),
                _seg(ax, ay, mx, my),
                _seg(mx, my, bx, by),
                _pt(mx, my, "M"),
                _t(mx - 6, my + 26, "M", 14, "#EAF3F8"),
                _t(ax - 14, ay + 26, "A", 14, "#EAF3F8"),
                _t(bx - 6, by + 26, "B", 14, "#EAF3F8"),
                _t(MARGIN_X, 420,
                   "Vraag aan de klas: zijn er meer punten die "
                   "evenver van A en B zijn dan alleen M?",
                   16, "#9FB3C8"),
            ]),
        _page(
            "03 — Animatie",
            "de constructie-animatie als kerninstrument",
            [
                _t(MARGIN_X, 60,
                   "Animatie: de middellijn construren", 22,
                   "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "De docent speelt de animatie af en bepaalt "
                   "het tempo. Punten slepen en de constructie-"
                   "opdracht zijn optioneel.", 15, "#9FB3C8"),
                _animation_item(spec, 2),
            ]),
        _page(
            "04 — Redenering",
            "waarom geldt PA = PB voor élk punt P op de middellijn",
            [
                _t(MARGIN_X, 56, "Redenering", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "De getrokken lijn staat loodrecht op AB in M "
                   "— de middellijn. Voor een punt P erop zijn de "
                   "driehoeken AMP en BMP congruent.", 16),
                _f(MARGIN_X + 10, 150, "PA = PB"),
                _f(MARGIN_X + 10, 200, "d(P,A) = d(P,B)"),
                _t(MARGIN_X, 270,
                   "Elk punt op de middellijn heeft dus gelijke "
                   "afstand tot A en tot B. Punt R erbuiten: "
                   "daar geldt RA ≠ RB.", 16),
            ]),
        _page(
            "05 — Toepassing",
            "de eigenschap in een herkenbare situatie",
            [
                _t(MARGIN_X, 56, "Toepassing", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Een zender moet even ver van twee masten A en "
                   "B staan. Waar mag de zender staan?", 16),
                _t(MARGIN_X, 140,
                   "Antwoord: op de middellijn van AB — elk punt "
                   "daarop heeft gelijke afstand tot beide "
                   "masten.", 16),
                _seg(ax, ay, bx, by, "AB"),
                _pt(ax, ay, "A"), _pt(bx, by, "B"),
                _t(ax - 14, ay + 26, "A", 14, "#EAF3F8"),
                _t(bx - 6, by + 26, "B", 14, "#EAF3F8"),
                _t(MARGIN_X, 320,
                   "Probeer zelf: construeer de middellijn met "
                   "de constructie-opdracht in de animatie.", 16,
                   "#9FB3C8"),
            ]),
        _page(
            "06 — Conclusie",
            "de definitie als samenvatting van de les",
            [
                _t(MARGIN_X, 56, "Conclusie", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "De middellijn van AB is de verzameling van "
                   "alle punten die evenver van A en van B liggen.",
                   17),
                _f(MARGIN_X + 10, 160, "PA = PB"),
                _t(MARGIN_X, 230,
                   "Kenmerk: de middellijn staat loodrecht op AB "
                   "en gaat door het midden M.", 16),
            ]),
    ]
    return DesignedLesson(
        key="loodrechte_middellijn",
        title="Les: de loodrechte middellijn",
        topic="de loodrechte middellijn",
        objective=("De leerling ontdekt dat elk punt op de "
                   "loodrechte middellijn evenver van A en B is, "
                   "en kan de middellijn zelf construren."),
        pages=pages,
        animation={"key": "loodrechte_middellijn", "spec": spec,
                   "page_index": 2},
        duration_min=30,
        difficulty_level=2,
    )


def _pythagoras() -> DesignedLesson:
    """Meetkundige les: de stelling van Pythagoras — 5 pagina's.

    Opbouw: concreet probleem → verkenning van de vierkanten →
    animatie (oppervlakte-bewijs) → redenering/toepassing →
    definitie. Gebruikt de ``pythagoras_areas``-animatie."""
    spec = _animation_spec_for("pythagoras_areas")
    ax, ay, bx, by, cx, cy = 160.0, 380.0, 520.0, 380.0, 160.0, 140.0
    pages = [
        _page(
            "01 — Het probleem",
            "een herkenbare vraag die de stelling nodig heeft",
            [
                _t(MARGIN_X, 56, "De stelling van Pythagoras", 26),
                _t(MARGIN_X, 96,
                   "Een ladder van 5 m leunt tegen een muur. De "
                   "voet staat 3 m van de muur. Hoe hoog komt de "
                   "ladder?", 16),
                _t(MARGIN_X, 140,
                   "We hebben een rechthoekige driehoek nodig — "
                   "wat weten we over de zijden?", 16, "#9FB3C8"),
                _tri(ax, ay, bx, by, cx, cy),
                _t(340, 400, "a", 18), _t(180, 260, "b", 18),
                _t(330, 270, "c", 18),
            ]),
        _page(
            "02 — Verkenning",
            "vierkanten op de zijden als meetinstrument",
            [
                _t(MARGIN_X, 56, "Verkenning: vierkanten op de "
                   "zijden", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Zet op elke zijde van de driehoek een vierkant. "
                   "Is er een verband tussen de drie gearceerde "
                   "oppervlakken?", 16),
                _tri(ax, ay, bx, by, cx, cy),
                _t(MARGIN_X, 420,
                   "Hypothese om te toetsen: a² + b² = c² ?",
                   16, "#9FB3C8"),
            ]),
        _page(
            "03 — Animatie",
            "het oppervlakte-bewijs als kerninstrument",
            [
                _t(MARGIN_X, 60,
                   "Animatie: het Pythagoras-bewijs", 22,
                   "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "De animatie toont stap voor stap waarom de "
                   "oppervlakte van het vierkant op de schuine "
                   "zijde gelijk is aan de som van de andere "
                   "twee.", 15, "#9FB3C8"),
                _animation_item(spec, 2),
            ]),
        _page(
            "04 — Redenering en toepassing",
            "van observatie naar de stelling en een eerste "
            "berekening",
            [
                _t(MARGIN_X, 56, "Redenering", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Omdat de vierkanten exact overlappende "
                   "delen hebben, blijft over:", 16),
                _f(MARGIN_X + 10, 150, "a^{2} + b^{2} = c^{2}"),
                _t(MARGIN_X, 230,
                   "Toepassing — de ladder: c² = 5² = 25 en "
                   "a² = 3² = 9, dus b² = 16 en b = 4 m.", 16),
                _f(MARGIN_X + 10, 280, "h = \\sqrt{5^{2} - 3^{2}} "
                   "= 4"),
            ]),
        _page(
            "05 — Conclusie",
            "de stelling als definitie van de les",
            [
                _t(MARGIN_X, 56, "Conclusie", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "In een rechthoekige driehoek is de som van de "
                   "kwadraten van de rechthoekszijden gelijk aan "
                   "het kwadraat van de schuine zijde.", 17),
                _f(MARGIN_X + 10, 170, "a^{2} + b^{2} = c^{2}"),
                _t(MARGIN_X, 240,
                   "Voorwaarde: de driehoek moet rechthoekig "
                   "zijn — de stelling geldt niet voor "
                   "willekeurige driehoeken.", 16, "#9FB3C8"),
            ]),
    ]
    return DesignedLesson(
        key="pythagoras",
        title="Les: de stelling van Pythagoras",
        topic="de stelling van Pythagoras",
        objective=("De leerling kan de stelling van Pythagoras "
                   "toepassen om een ontbrekende zijde van een "
                   "rechthoekige driehoek te berekenen."),
        pages=pages,
        animation={"key": "pythagoras_areas", "spec": spec,
                   "page_index": 2},
        duration_min=30,
        difficulty_level=2,
    )


def _functie_lineair() -> DesignedLesson:
    """Algebraïsche les: lineaire functies — 4 pagina's.

    Opbouw: verkenning via grafiek → animatie → redenering
    (ricoef afleiden) → toepassing + conclusie. Gebruikt de
    ``functie_lineair``-animatie en een function-item voor
    directe grafiekweergave."""
    spec = _animation_spec_for("functie_lineair")
    pages = [
        _page(
            "01 — Wat is lineair?",
            "voorkennis: constante toename en het grafiekbeeld",
            [
                _t(MARGIN_X, 56, "Lineaire functies", 26),
                _t(MARGIN_X, 96,
                   "Een lineaire functie heeft de vorm:", 16),
                _f(MARGIN_X + 10, 140, "y = ax + b"),
                _t(MARGIN_X, 200,
                   "Bij elke stap van 1 in x verandert y met "
                   "dezelfde hoeveelheid a — de ricoeficiënt.",
                   16),
                _fn(MARGIN_X + 40, 300, "2*x + 1",
                    "y = 2x + 1"),
            ]),
        _page(
            "02 — Animatie",
            "de grafiek als kerninstrument",
            [
                _t(MARGIN_X, 60,
                   "Animatie: ricoeficiënt en startpunt", 22,
                   "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Sleep a en b in de animatie en observeer "
                   "hoe de grafiek kantelt en verschuift. De "
                   "docent bepaalt het tempo.", 15, "#9FB3C8"),
                _animation_item(spec, 1),
            ]),
        _page(
            "03 — Redenering",
            "de ricoeficiënt als afgeleide grootheid",
            [
                _t(MARGIN_X, 56, "Redenering", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "De ricoeficiënt is de verhouding van de "
                   "toename in y en de toename in x:", 16),
                _f(MARGIN_X + 10, 150, "a = \\frac{\\Delta y}"
                   "{\\Delta x}"),
                _t(MARGIN_X, 230,
                   "Voor y = 2x + 1 is a = 2: elke stap naar "
                   "rechts kost 2 omhoog. b = 1 is waar de "
                   "lijn de y-as snijdt.", 16),
            ]),
        _page(
            "04 — Toepassing en conclusie",
            "een lineair verband herkennen en beschrijven",
            [
                _t(MARGIN_X, 56, "Toepassing", 22, "#EAF3F8"),
                _t(MARGIN_X, 96,
                   "Een taxi rekent € 3,+ € 2,– per kilometer: "
                   "kosten = 3 + 2k. Dat is y = ax + b met "
                   "a = 2 en b = 3.", 16),
                _t(MARGIN_X, 170,
                   "Conclusie: een lineaire functie is volledig "
                   "bepaald door ricoeficiënt a en startpunt b.",
                   16),
            ]),
    ]
    return DesignedLesson(
        key="functie_lineair",
        title="Les: lineaire functies",
        topic="lineaire functies",
        objective=("De leerling herkent het lineaire verband "
                   "y = ax + b, kan a en b interpreteren en "
                   "de grafiek wijzigen."),
        pages=pages,
        animation={"key": "functie_lineair", "spec": spec,
                   "page_index": 1},
        duration_min=25,
        difficulty_level=2,
    )


# Sleutelwoorden waaraan een lesaanvraag wordt herkend. De
# DesignedLesson-key is leidend; de animatie-key komt uit de
# fase-2-catalogus. Elke entree bouwt een eigen,
# onderwerp-afhankelijke pagina-structuur — geen vast template.
_DESIGNS = {
    "loodrechte_middellijn": {
        "match": ("middellijn",),
        "build": _loodrechte_middellijn,
    },
    "pythagoras": {
        "match": ("pythagor", "stelling van pythagoras"),
        "build": _pythagoras,
    },
    "functie_lineair": {
        # STABLE-01: "lineair" alleen is te breed — het kaapte ook
        # "lineaire verbanden" en andere niet-functie-contexten en
        # blokkeerde daarmee de bewerkbare generieke pipeline
        # (lesson_workflow-tests). Alleen expliciete functie-
        # formuleringen triggeren het ontwerp.
        "match": ("lineaire functie", "lineaire functies",
                  "y = ax", "y=ax", "ricoef",
                  "richtingscoefficient", "richtingscoëfficiënt"),
        "build": _functie_lineair,
    },
}


def for_request(message: str) -> DesignedLesson | None:
    """Retourneert een DesignedLesson als het lesverzoek op een
    gekalibreerd ontwerp slaat; anders ``None`` (fallback naar de
    bestaande pipeline)."""
    low = (message or "").lower()
    for key, cfg in _DESIGNS.items():
        if any(k in low for k in cfg["match"]):
            try:
                return cfg["build"]()
            except Exception:
                return None
    return None


# ---------------------------------------------------------------------
# Payload + preview
# ---------------------------------------------------------------------

def to_payload(lesson: DesignedLesson) -> dict:
    """DesignedLesson → ``/__wb_lesson`` payload.

    Alleen ``name`` + ``items`` gaan mee; ``purpose`` is metadata
    voor preview/validatie en wordt niet naar de whiteboard
    verstuurd. Animatie-items dragen de volledige, gevalideerde
    MarwanaMathAnimation-spec."""
    pages = [{"name": p["name"], "items": p["items"]}
             for p in lesson.pages]
    return {
        "spec_version": LESSON_VERSION,
        "title": lesson.title[:200],
        "topic": lesson.topic[:60],
        "pages": pages,
        "stats": {
            "page_count": len(pages),
            "item_count": lesson.item_count,
            "skipped_items": 0,
        },
    }


def preview_text(lesson: DesignedLesson) -> str:
    """Docent-overzicht van de-les in de chat (zelfde rol als
    ``render_preview``/``PersonalizedLesson.preview``)."""
    lines = [f"LESVOORSTEL — {lesson.title} "
             "(ontworpen les, Teacher-Led)"]
    meta = [f"{len(lesson.pages)} pagina's",
            f"±{lesson.duration_min} min"]
    if lesson.education_level:
        meta.append(lesson.education_level)
    lines.append(" · ".join(meta))
    lines.append("")
    lines.append(f"Doel: {lesson.objective}")
    lines.append("")
    for i, p in enumerate(lesson.pages, 1):
        lines.append(f"  {i}. {p['name']} — {p['purpose']}")
    anim = lesson.animation
    if anim:
        lines.append("")
        lines.append(
            f"Animatie: {anim['key']} op pagina "
            f"{anim['page_index'] + 1} — de docent bedient de "
            "animatie (play/pauze/stap), leerlingen kijken mee.")
    if lesson.warnings:
        lines.append("")
        lines.append("WAARSCHUWINGEN:")
        for w in lesson.warnings:
            lines.append(f"  ! {w}")
    lines.append("")
    lines.append(
        "Zeg **ja** of **zet op whiteboard** om dit als nieuw "
        "document te plaatsen, of **annuleer**. Na plaatsing is "
        "elke pagina een bewerkbare whiteboard-pagina.")
    return "\n".join(lines)


def validate_lesson(lesson: DesignedLesson) -> list[str]:
    """Valideert het lesmodel zelf: structurele regels plus de
    payload-validatie. Lege lijst = geldig."""
    problems: list[str] = []
    if not lesson.title or not lesson.title.strip():
        problems.append("title ontbreekt of is leeg")
    if not lesson.objective or not lesson.objective.strip():
        problems.append("objective ontbreekt of is leeg")
    if not lesson.pages:
        problems.append("geen pagina's")
        return problems
    for i, p in enumerate(lesson.pages):
        if not isinstance(p.get("name"), str) or not p["name"].strip():
            problems.append(f"pagina {i + 1}: name ontbreekt")
        items = p.get("items")
        if not isinstance(items, list) or not items:
            problems.append(f"pagina {i + 1}: items ontbreekt of "
                            "is leeg")
    anim = lesson.animation
    if anim is not None:
        pi = anim.get("page_index")
        if not isinstance(pi, int) or not (0 <= pi < len(lesson.pages)):
            problems.append("animation.page_index verwijst buiten "
                            "de pagina's")
        spec = anim.get("spec")
        try:
            from core.math_animation import validate_or_raise
            validate_or_raise(spec)
        except Exception as e:
            problems.append(f"animation.spec ongeldig: {e}")
    # eindcontrole via het bestaande payload-contract
    from core.lesson_whiteboard import validate_lesson_spec
    problems.extend(validate_lesson_spec(to_payload(lesson)))
    return problems


__all__ = [
    "LESSON_VERSION", "DesignedLesson", "for_request", "to_payload",
    "preview_text", "validate_lesson",
]
