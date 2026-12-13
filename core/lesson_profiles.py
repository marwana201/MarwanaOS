"""M6-5 — lesprofielen voor MarwanAI.

 Een lesprofiel is een *vaste dia-indeling* bovenop de bestaande
G4.7-pipeline. Het profielproduceert een ``PersonalizedLesson``: een
object met dezelfde duck-type attributen als ``LessonContent``
(``topic``, ``pages``, ``item_count``, …) plus een kant-en-klare
``spec`` in exact hetzelfde IPC-formaat als
``core.lesson_whiteboard.content_to_lesson_spec``.

Profiel ``personalized_nine_slide`` (de standaard van de docente):

    1. Welkom                        — vaste teksten + auto-onderwerp
    2. Weten jullie het nog?         — korte quiz (voorkennis of
                                        eerdere stof), antwoorden
                                        docente-bewerkbaar
    3. Uitleg — deel 1               — basisblok, visueel, weinig tekst
    4. Voorbeeld | Jouw beurt        — tweekoloms, GEEN uitwerkingen
    5. Huiswerk bespreken            — één vaste vraag, verder leeg
    6. Huiswerk                      — vast sjabloon, lege invulplekken
    7. Uitleg — deel 2               — vervolgblok (toepassing/zwaarder)
    8. Voorbeeld | Jouw beurt        — idem dia 4, niveau+1
    9. Huiswerk                      — exacte kopie van dia 6

Harde ontwerpregels:

* Alle dia's hebben een witte achtergrond (licht thema, geen
  patroon) in een vast 16:9-dia-formaat — uitgedrukt in de spec,
  niet als vastgebakken afbeelding.
* Alle inhoud is gewone whiteboard-objecten (tekst/formule/grafiek)
  → volledig bewerkbaar na plaatsing.
* Lege schrijfruimte is functioneel: dia's 4 en 8 bevatten bewust
  wél een opgave maar NOOIT een uitwerking of antwoord.
* Wiskundige content komt uit dezelfde geverifieerde generators als
  de generieke pipeline (``core.lesson_content`` helpers);
  onverifieerbare content wordt als invul-sjabloon gemarkeerd,
  nooit als geverifieerd gepresenteerd.
* Deterministisch: zelfde plan + request → zelfde dia's.

Het profiel is bewust klein en uitbreidbaar: ``LESSON_PROFILES`` is
de registry; ``generic`` means "gebruik de G4.7-section pipeline".
"""
from __future__ import annotations

import copy  # noqa: F401  (toekomstige profielvarianten)
from dataclasses import dataclass, field

from core import lesson_content as lc
from core.lesson_whiteboard import visualization_items, SPEC_VERSION

PROFILE_VERSION = "1.0"
DEFAULT_LESSON_PROFILE = "personalized_nine_slide"
GENERIC_LESSON_PROFILE = "generic"

# Dia-formaat: 16:9 lesdia in whiteboard-pagina-eenheden.
SLIDE_W, SLIDE_H = 1280.0, 720.0
PAGE_FORMAT = {"preset": "free", "width": int(SLIDE_W),
               "height": int(SLIDE_H)}
PAGE_BACKGROUND = {"theme": "light", "pattern": "blank"}
DOC_THEME = "light"

# Layout-marges (pagina-eenheden, x/y in het zelfde stelsel als
# content_to_lesson_spec).
M = 56.0
RIGHT_X = 700.0

# Rustig palet voor een witte lesdia (hex → qdColorName mapt op de
# dichtstbijzijnde QD-palettekleur).
C_HEAD = "#111827"
C_INK = "#1F2937"
C_MUTED = "#6B7280"
C_ACCENT = "#1D4ED8"
C_TEACHER = "#0F766E"

MAX_TEXT = 3900
SLIDE_COUNT = 9


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class Slide:
    """Eén dia van het profiel: neutrale whiteboard-items + metadata."""
    slide_no: int
    kind: str
    title: str
    items: tuple = ()


@dataclass
class PersonalizedLesson:
    """Lesprofiel-output — duck-type compatibel met LessonContent."""
    profile: str
    request_text: str
    plan: object
    topic: str
    education_level: str | None
    year_group: str | None
    goal: str | None
    duration_min: int
    difficulty_level: int
    slides: tuple
    warnings: tuple = ()
    quiz_kind: str = ""
    spec: dict = field(default_factory=dict)
    preview: str = ""

    # --- LessonContent-compatibiliteit (wordt door preview_message /
    # to_summary geraadpleegd) ---
    @property
    def pages(self):
        return self.slides

    @property
    def item_count(self) -> int:
        return sum(len(s.items) for s in self.slides)

    def to_summary(self) -> dict:
        return {
            "profile": self.profile,
            "topic": self.topic,
            "slides": len(self.slides),
            "items": self.item_count,
        }


# ---------------------------------------------------------------------
# Item helpers — zelfde neutrale payload als lesson_whiteboard
# ---------------------------------------------------------------------

def _t(x: float, y: float, text: str, size: float = 18.0,
       color: str = C_INK) -> dict:
    return {"kind": "text", "x": round(float(x), 1),
            "y": round(float(y), 1), "text": str(text)[:MAX_TEXT],
            "size": size, "color": color}


def _formula(x: float, y: float, latex: str) -> dict:
    return {"kind": "formula", "x": round(float(x), 1),
            "y": round(float(y), 1), "latex": str(latex)[:500]}


def _viz(gen_spec: dict, x: float, y: float) -> list:
    """gen_spec → native items; lege lijst → caller voegt tekst-fallback
    toe (nooit stil weglaten)."""
    return visualization_items(gen_spec, x, y)


# ---------------------------------------------------------------------
# Didactische tekstfragmenten (deterministisch, thema-gekoppeld)
# ---------------------------------------------------------------------

# (deel_1_basis, deel_2_toepassing) — korte, bordgeschikte zinnen.
# Het tweede blok bouwt bewust voort op het eerste (toepassing /
# hogere moeilijkheid), het is géén herhaling.
_EXPLAIN = {
    "lineair": (
        ["Een lineair verband verandert met constante stappen: "
         "y = ax + b. De richtingscoëfficiënt a bepaalt de steilheid, "
         "b is de startwaarde.",
         "Lees eerst de tabel of grafiek: wat verandert er elke stap?"],
        ["Toepassing: lees a en b direct af uit een tabel of grafiek "
         "en gebruik het verband om een ontbrekende waarde te "
         "berekenen.",
         "Let op: een lineair verband is géén Evenredigheid — check "
         "of de stapgrootte constant is."]),
    "kwadratisch": (
        ["Een kwadratische functie heeft de vorm ax² + bx + c; de "
         "grafiek is een parabool met een top.",
         "Bepaal eerst a (opening omhoog/omlaag) en de top."],
        ["Toepassing: gebruik de top of snijpunten om vragen over "
         "maxima, minima en nulpunten te beantwoorden.",
         "Herschrijf eventueel naar de topvorm als dat het rekenwerk "
         "vereenvoudigt."]),
    "procent": (
        ["Een percentage is een deel van een geheel: "
         "percentage = deel / geheel × 100%.",
         "Schrijf percentages eerst als breuk of decimaal."],
        ["Toepassing: percentage-toename of -daling berekenen; let "
         "op het verschil tussen 'procent van' en 'procent erbij'.",
         "Reken stap voor stap: deel → breuk → percentage."]),
    "breuk": (
        ["Een breuk a/b is een deling; de noemer mag nooit nul zijn.",
         "Breuken kun je vereenvoudigen door teller en noemer door "
         "dezelfde factor te delen."],
        ["Toepassing: breuken optellen of aftrekken via een "
         "gemene noemer; vermenigvuldigen via teller×teller.",
         "Controleer je antwoord altijd in lowest terms."]),
    "verhouding": (
        ["Verhoudingen vergelijk je met de kruisproductregel: "
         "a : b = c : d ⇔ ad = bc.",
         "Schaal een verhouding eerst terug naar één deel."],
        ["Toepassing: verdeel een hoeveelheid over twee of meer "
         "delen via de verhouding.",
         "Let op: verhoudingen blijven gelijk als je alle getallen "
         "met dezelfde factor vermenigvuldigt."]),
    "vergelijking": (
        ["Bij een vergelijking zoek je de waarde van x waarvoor beide "
         "zijden gelijk zijn.",
         "Werk stap voor stap: x-termen naar links, constants naar "
         "rechts."],
        ["Toepassing: vergelijkingen met x aan beide kanten — breng "
         "eerst alle x-termen bij elkaar.",
         "Controleer je oplossing door invullen."]),
    "functie": (
        ["Een functie koppelt aan elke invoer precies één uitvoer.",
         "f(x) is de uitvoer bij invoer x — lees de tabel of grafiek "
         "af."],
        ["Toepassing: bereken functiewaarden en lees verschuivingen "
         "in de grafiek af.",
         "Let op het domein: niet elke invoer is toegestaan."]),
    "algebra": (
        ["Algebra draait om het herschrijven van uitdrukkingen met "
         "reken- en haakjesregels.",
         "Werk van binnen naar buiten; let op voorrang."],
        ["Toepassing: werk haakjes uit, vereenvoudig en controleer "
         "door invullen.",
         "Let op tekens bij het wegwerken van haakjes."]),
    "pythagoras": (
        ["In een rechthoekige driehoek geldt a² + b² = c² — de som "
         "van de kwadraten van de rechthoekszijden is het kwadraat "
         "van de hypotenusa.",
         "Markeer eerst welke zijde de hypotenusa is."],
        ["Toepassing: gebruik de stelling om een ontbrekende zijde "
         "te berekenen — given de twee andere zijden.",
         "Controleer eerst of de driehoek rechthoekig is."]),
    "meetkunde": (
        ["Basisformules voor oppervlakte en omtrek van driehoek, "
         "rechthoek en cirkel.",
         "Kies eerst de juiste formule voor de gevraagde grootheid."],
        ["Toepassing: bereken oppervlakte of omtrek in samengestelde "
         "figuren door ze op te splitsen.",
         "Let op de eenheden: lengtes in cm, oppervlakte in cm²."]),
    "statistiek": (
        ["Het gemiddelde is de som van alle waarnemingen gedeeld "
         "door het aantal.",
         "De mediaan is de middelste waarde van de gesorteerde "
         "data."],
        ["Toepassing: vergelijk centrummaten en kies de juiste "
         "maat voor de vraag.",
         "Let op uitschieters: die beïnvloeden het gemiddelde sterk."]),
    "kans": (
        ["Kans = gunstige uitkomsten / totale uitkomsten (bij "
         "gelijke kansen).",
         "Schrijf de kans als breuk en vereenvoudig."],
        ["Toepassing: bereken kansen bijomboeren of keuzemogelijkheden.",
         "Let op: 'of' betekent optellen, 'en' betekent vermenigvuldigen."]),
    "differentiaal": (
        ["De afgeleide meet de helling van een grafiek in een punt.",
         "f'(x) geeft de rico van de raaklijn."],
        ["Toepassing: bepaal afgeleiden van machtsfuncties en gebruik "
         "ze voor helling en extremen.",
         "Let op de kettingregel bij samengestelde functies."]),
    "integraal": (
        ["Een integraal berekent de oppervlakte onder een grafiek "
         "tussen twee grenzen.",
         "∫ f(x) dx is de antiderivaat-familie; de bepaalde integraal "
         "is F(b) − F(a)."],
        ["Toepassing: bereken de oppervlakte tussen grafiek en "
         "x-as of tussen twee krommen.",
         "Let op de tekens: oppervlakte onder de as telt negatief."]),
    "logaritme": (
        ["Een logaritme beantwoordt de vraag: tot welke macht moet "
         "ik het grondtal verheffen?",
         "logₐ(b) = c ⇔ aᶜ = b."],
        ["Toepassing: los exponentiële vergelijkingen op met "
         "logaritmen.",
         "Let op de grondtallen: reken om via de rekenregels als "
         "nodig."]),
    "getal": (
        ["Werk met de rekenregels: eerst vermenigvuldigen/delen, "
         "dan optellen/aftrekken.",
         "Let op haakjes en voorrang."],
        ["Toepassing: bereken stap voor stap en controleer met een "
         "schatting.",
         "Schrijf tussenstappen op — dat voorkomt slordigheidsfouten."]),
}

_GENERIC_EXPLAIN = (
    ["Bespreek de kernbegrippen van {topic} stap voor stap, van "
     "eenvoudig naar complex.",
     "Gebruik een kort voorbeeld om het idee tastbaar te maken."],
    ["Ga dieper in op de toepassing van {topic}: een moeilijkere "
     "opgave of casus.",
     "Laat leerlingen een eigen voorbeeld bedenken en vastleggen."])


# ---------------------------------------------------------------------
# Content builders per dia
# ---------------------------------------------------------------------

def _topic_display(topic: str) -> str:
    t = (topic or "").strip()
    return t[:1].upper() + t[1:] if t else "wiskunde"


def _slide_welcome(plan, topic_disp: str) -> Slide:
    items = [
        _t(M, 56, "Welkom! 👋", size=30, color=C_HEAD),
        _t(M, 124, "Pak alvast je spullen erbij!", size=18,
           color=C_INK),
        _t(RIGHT_X - 40, 548, "🎯 Vandaag leren we…", size=20,
           color=C_ACCENT),
        _t(RIGHT_X - 40, 606, f"🧠 {_topic_display(topic_disp)}",
           size=26, color=C_HEAD),
    ]
    return Slide(1, "welcome", "Welkom", tuple(items))


def _exercises_or_templates(plan, count: int, level: int, seed: int,
                            warnings: list):
    """Geverifieerde oefeningen of eerlijke invul-sjablonen."""
    exs, warns = lc.verified_exercises(plan.topic, count, level, seed)
    warnings.extend(str(w) for w in warns)
    if exs:
        return exs
    warnings.append("Geen geverifieerde oefengenerator voor "
                    f"'{plan.topic}'; docent vult de opgaven in.")
    return [{"problem": f"Opgave {i + 1} ({plan.topic}): …",
             "answer": "", "steps": [], "verified": False}
            for i in range(count)]


def _slide_quiz(plan, request_text: str, warnings: list) -> tuple:
    """Return (Slide, quiz_kind)."""
    # Keuze quiztype:vositieve context (bekende voorkennis) →
    # 'voorkennis'; anders 'eerdere stof'. Deterministisch.
    quiz_kind = "eerdere_stof"
    try:
        from core.context_intelligence import analyze_context
        from core.task_understanding import classify_task
        from core.math_task_profile import classify_math_task
        u = classify_task(request_text or "")
        mp = classify_math_task(request_text or "", understanding=u)
        ctx = analyze_context(request_text or "", understanding=u,
                              math_profile=mp)
        if getattr(ctx, "prior_knowledge", ()):
            quiz_kind = "voorkennis"
    except Exception:
        pass

    items = [_t(M, 52, "Weten jullie het nog?", size=30, color=C_HEAD)]
    label = ("Even checken: benodigde voorkennis"
             if quiz_kind == "voorkennis"
             else "Even herhalen: eerdere stof")
    items.append(_t(M, 112, label, size=15, color=C_MUTED))

    exs = _exercises_or_templates(plan, 3, 1, 7001, warnings)
    y = 190.0
    answers = []
    for i, ex in enumerate(exs[:3]):
        prob = str(ex.get("problem", "")).strip()
        items.append(_t(M, y, f"{i + 1}. {prob}", size=18))
        answers.append(str(ex.get("answer", "") or "…"))
        y += 86.0
    # Docent-ANTWOORDEN: klein, onderaan, bewerkbaar — niet als
    # "controleer yourself"-gedeelte voor leerlingen.
    items.append(_t(M, 610,
                    "Docent — antwoorden: " +
                    " ; ".join(f"{i + 1}) {a}" for i, a in
                               enumerate(answers)),
                    size=12, color=C_TEACHER))
    return Slide(2, "quiz", "Weten jullie het nog?",
                 tuple(items)), quiz_kind


def _viz_for_slide(specs: list, slide_idx: int, x: float, y: float):
    """Kies een gen_spec per slide: deel 1 → spec[0], deel 2 → spec[1]
    (of exprs[1:] bij function_graph). Lege lijst als er niets past."""
    if slide_idx == 0:
        return _viz(specs[0], x, y) if specs else []
    # slide 7: tweede visualisatie of tweede grafiek-expressie
    if not specs:
        return []
    spec = specs[0]
    if spec.get("gen") == "function_graph" and \
            len(spec.get("expressions", [])) > 1:
        spec = {"gen": "function_graph",
                "expressions": spec["expressions"][1:2]}
    elif len(specs) > 1:
        spec = specs[1]
    else:
        return []
    return _viz(spec, x, y)


def _slide_explain(plan, part: int, warnings: list) -> Slide:
    """Deel 1 (basis) of deel 2 (toepassing) van de uitleg."""
    key = lc.topic_key(plan.topic)
    lines_pair = _EXPLAIN.get(key, _GENERIC_EXPLAIN)
    lines = lines_pair[0 if part == 1 else 1]
    topic_disp = _topic_display(plan.topic)

    items = [
        _t(M, 46, f"Uitleg — deel {part}", size=28, color=C_HEAD),
        _t(M, 100, f"Thema: {topic_disp}"
                  + (" · basis" if part == 1 else " · toepassing"),
           size=15, color=C_MUTED),
    ]
    y = 150.0
    # Canonieke formule op deel 1 (exacte tabel uit lesson_content);
    # deel 2 krijgt bewust geen herhaling.
    if part == 1:
        f = lc.canonical_formula(plan.topic)
        if f:
            items.append(_formula(M, y, f[0]))
            items.append(_t(M, y + 40, f[1], size=13, color=C_MUTED))
            y += 110.0
    for ln in lines:
        # eenvoudige tekstwrap op ~95 tekens
        for chunk in _wrap(ln.replace("{topic}", topic_disp), 95):
            items.append(_t(M, y, chunk, size=17))
            y += 30.0
        y += 8.0
    # Visualisatie onder de tekst
    specs = lc.visualization_gen_specs(plan.topic)
    viz = _viz_for_slide(specs, part - 1, M, y + 12)
    if viz:
        items.extend(viz)
    else:
        # visuele anchor ontbreekt → eerlijke tekstregel i.p.v.
        # decoratieve foto
        items.append(_t(M, y + 16,
                        "Visualisatie: geen passende figuur voor dit "
                        "onderdeel — docent tekent live mee.",
                        size=13, color=C_MUTED))
    return Slide(3 if part == 1 else 7,
                 f"explain_{part}", f"Uitleg — deel {part}",
                 tuple(items))


def _wrap(text: str, width: int) -> list:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines or [text]


def _slide_practice(plan, part: int, warnings: list) -> Slide:
    """Tweekoloms 'Voorbeeld | Jouw beurt' — geen uitwerkingen."""
    difficulty = int(getattr(plan, "difficulty_level", 2) or 2)
    level = min(3, difficulty + (1 if part == 2 else 0))
    seed = 4100 + part * 977
    exs = _exercises_or_templates(plan, 2, level, seed, warnings)
    left, right = exs[0], exs[1] if len(exs) > 1 else exs[0]
    # zelfde opgave/ would defeat the purpose — bump seed once
    if left.get("problem") == right.get("problem"):
        exs2, _ = lc.verified_exercises(plan.topic, 1, level,
                                        seed + 131)
        if exs2:
            right = exs2[0]

    items = [
        _t(M, 56, "✎ Uitgewerkt voorbeeld", size=20, color=C_ACCENT),
        _t(RIGHT_X, 56, "✎ Jouw beurt", size=20, color=C_ACCENT),
    ]
    # linkerkolom: alleen de opgave + snelle docente-cue; GEEN
    # uitwerking of antwoord
    for i, ln in enumerate(_wrap(str(left.get("problem", "…")), 52)):
        items.append(_t(M, 150 + i * 32,
                        ln, size=17, color=C_INK))
    items.append(_t(M, 420, "→ werk hier klassikaal uit",
                    size=13, color=C_MUTED))
    # rechterkolom: vergelijkbare zelfstandige opgave, evenveel
    # letterlijke ruimte, geen antwoord
    for i, ln in enumerate(_wrap(str(right.get("problem", "…")), 48)):
        items.append(_t(RIGHT_X, 150 + i * 32,
                        ln, size=17, color=C_INK))
    return Slide(4 if part == 1 else 8,
                 f"practice_{part}",
                 f"Voorbeeld & Jouw beurt — deel {part}",
                 tuple(items))


def _slide_homework_talk() -> Slide:
    return Slide(5, "homework_talk", "Huiswerk bespreken",
                 (_t(200, 340,
                    "Zijn er moeilijkheden met het vorige huiswerk?",
                    size=28, color=C_HEAD),))


def _homework_items() -> tuple:
    """Vaste huiswerk-dia-inhoud — wordt ook dia 9 exact."""
    return (
        _t(M, 56, "Huiswerk", size=30, color=C_HEAD),
        _t(M, 148, "Dit maakt iedereen:", size=20, color=C_HEAD),
        _t(M, 208, "Opdrachten op blz. ____________________",
           size=18, color=C_INK),
        _t(M, 330, "Klaar met je huiswerk?", size=20, color=C_HEAD),
        _t(M, 384, "Kijk je antwoorden goed na.", size=18, color=C_INK),
        _t(M, 500, "Heb je een vraag? Volg deze stappen:",
           size=20, color=C_HEAD),
        _t(M, 560, "1. Kijk eerst goed in je boek.", size=18,
           color=C_INK),
        _t(M, 606, "2. Vraag het aan je buur.", size=18,
           color=C_INK),
        _t(M, 652, "3. Kom je er nog niet uit? Steek dan je vinger "
                   "op.", size=18, color=C_INK),
    )


# ---------------------------------------------------------------------
# Profiel-build
# ---------------------------------------------------------------------

def _render_preview(lesson: PersonalizedLesson) -> str:
    lines = [f"LESVOORSTEL — {lesson.topic} (profiel: 9 dia's)"]
    meta = []
    if lesson.education_level:
        meta.append(f"niveau {lesson.education_level}"
                    + (f" {lesson.year_group}"
                       if lesson.year_group else ""))
    meta.append(f"±{lesson.duration_min} min")
    meta.append(f"moeilijkheid L{lesson.difficulty_level}")
    meta.append("witte dia-achtergrond")
    lines.append(" · ".join(meta))
    lines.append("")
    names = ["Welkom", "Weten jullie het nog? (quiz)",
             "Uitleg — deel 1", "Voorbeeld | Jouw beurt",
             "Huiswerk bespreken", "Huiswerk",
             "Uitleg — deel 2", "Voorbeeld | Jouw beurt",
             "Huiswerk (kopie van dia 6)"]
    for i, s in enumerate(lesson.slides):
        lines.append(f"  {i + 1}. {names[i]}")
    if lesson.quiz_kind:
        lines.append("")
        lines.append("Quiz-type: " +
                     ("benodigde voorkennis" if lesson.quiz_kind ==
                      "voorkennis" else "eerdere stof"))
    if lesson.warnings:
        lines.append("")
        lines.append("WAARSCHUWINGEN:")
        for w in lesson.warnings:
            lines.append(f"  ! {w}")
    lines.append("")
    lines.append("Elk dia is een bewerkbare whiteboard-pagina; "
                 "uitwerkingen op dia 4 en 8 blijven bewust leeg.")
    return "\n".join(lines)


def build_lesson_profile(plan, request_text: str = "",
                         profile: str = DEFAULT_LESSON_PROFILE
                         ) -> PersonalizedLesson | None:
    """Bouw een ``PersonalizedLesson`` voor een LessonPlan.

    ``profile`` is momenteel alleen ``personalized_nine_slide``;
    ``generic`` returnt ``None`` zodat de caller de G4.7-section
    pipeline gebruikt. Onbekende profielen → ``None`` (fallback).
    """
    if profile != DEFAULT_LESSON_PROFILE:
        return None
    if plan is None:
        raise ValueError("plan is vereist voor een lesprofiel")

    warnings: list[str] = []
    topic = getattr(plan, "topic", "") or "wiskunde"
    topic_disp = _topic_display(topic)

    quiz_slide, quiz_kind = _slide_quiz(plan, request_text, warnings)
    hw_items = _homework_items()
    slides = (
        _slide_welcome(plan, topic),
        quiz_slide,
        _slide_explain(plan, 1, warnings),
        _slide_practice(plan, 1, warnings),
        _slide_homework_talk(),
        Slide(6, "homework", "Huiswerk", hw_items),
        _slide_explain(plan, 2, warnings),
        _slide_practice(plan, 2, warnings),
        # Dia 9: exact dezelfde items als dia 6 — geen regeneratie.
        Slide(9, "homework_repeat", "Huiswerk", hw_items),
    )
    assert len(slides) == SLIDE_COUNT

    lesson = PersonalizedLesson(
        profile=profile,
        request_text=request_text or "",
        plan=plan,
        topic=topic,
        education_level=getattr(plan, "education_level", None),
        year_group=getattr(plan, "year_group", None),
        goal=getattr(plan, "goal", None),
        duration_min=int(getattr(plan, "duration_min", 50) or 50),
        difficulty_level=int(getattr(plan, "difficulty_level", 2) or 2),
        slides=slides,
        warnings=tuple(warnings),
        quiz_kind=quiz_kind,
    )
    lesson.spec = lesson_to_spec(lesson)
    lesson.preview = _render_preview(lesson)
    return lesson


def lesson_to_spec(lesson: PersonalizedLesson) -> dict:
    """PersonalizedLesson → IPC-payload (zelfde contract als
    ``content_to_lesson_spec``, plus optionele ``theme`` en
    per-pagina ``background``/``format`` voor dia-layout)."""
    topic = str(getattr(lesson, "topic", "") or "wiskunde")[:60]
    pages = []
    total = 0
    for s in lesson.slides:
        items = [dict(it) for it in s.items]
        total += len(items)
        pages.append({
            "name": f"{s.slide_no:02d} — {s.title}"[:80],
            "background": dict(PAGE_BACKGROUND),
            "format": dict(PAGE_FORMAT),
            "items": items,
        })
    return {
        "spec_version": SPEC_VERSION,
        "profile": lesson.profile,
        "title": f"Les: {topic}"[:120],
        "theme": DOC_THEME,
        "pages": pages,
        "stats": {
            "page_count": len(pages),
            "item_count": total,
            "skipped_items": 0,
            "profile": lesson.profile,
        },
    }


__all__ = [
    "PROFILE_VERSION", "DEFAULT_LESSON_PROFILE", "GENERIC_LESSON_PROFILE",
    "SLIDE_COUNT", "SLIDE_W", "SLIDE_H",
    "Slide", "PersonalizedLesson",
    "build_lesson_profile", "lesson_to_spec",
]
