"""AI-gestuurde spec-extractie voor document-requests (G8.x).

De deterministische bouwers (`core.math_document_gen`,
`core.lesson_workflow`) blijven de ENIGE content-producenten:
zij genereren verifieerbare documenten zonder hallucinatie. Deze
module laat de geconfigureerde AI-provider alleen de *spec*
afleiden — onderwerp(en), niveau, aantal, soort — uit de
gebruikersvraag.

Elke AI-ronde is best-effort: bij provider-fout, leeg antwoord of
ongeldige/onbekende executie keert de functie ``None`` terug en
valt de aanroeper terug op de deterministische parser. De AI
kiest uitsluitend uit canonieke lijsten; er wordt niets verzonnen.
"""

from __future__ import annotations

import json
import re

from core.config import load_config

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

_LEVELS = ("Basis", "Standaard", "Uitdaging")
_KINDS = ("worksheet", "assessment", "scratchpad")

_MAX_TOPICS = 3
_MAX_AMOUNT = 30

_SYSTEM = (
    "Je bent een routerings-assistent voor een onderwijskundig "
    "documentsysteem. Antwoord ALLEEN met een JSON-object — geen "
    "markdown, geen code fences, geen toelichting."
)

_WORKSHEET_PROMPT = """\
Geef de specs voor een wiskunde-werkblad of -toets als JSON:
{{"topics": ["..."], "level": "Basis|Standaard|Uitdaging"|null,
 "kind": "worksheet|assessment|scratchpad"|null,
 "amount": <1-30>|null, "title": "<kort>"|null}}

Regels:
- "topics": 1-3 onderwerpen, elk EXACT uit deze canonieke lijst:
  Breuken, Procenten, Verhoudingen, Negatieve getallen,
  Machten en wortels, Lineaire verbanden, Vergelijkingen,
  Meetkunde, Oppervlakte en inhoud, Statistiek.
  Geen andere waarden; als niets past → lege lijst.
- "level"/"kind"/"amount"/"title": ALLEEN invullen als de
  gebruiker het expliciet vraagt of noemt; anders null.
  "toets"/"proefwerk"/"examen" → kind "assessment";
  "oefening"/"werkblad" → kind "worksheet".
- "amount": 1-30, alleen als een aantal genoemd is.

Gebruikersverzoek:
\"\"\"{message}\"\"\"
"""

_LESSON_PROMPT = """\
Geef de specs voor een lesvoorstel als JSON:
{{"topic": "<kort onderwerp>"|null,
 "level": "<onderwijsniveau + jaarlaag, bv. 'havo 3', 'vmbo 2'>"|null,
 "duration_min": <15-240>|null, "pages": <1-30>|null}}

Regels:
- "topic": het lesonderwerp in 1-4 woorden; null als onduidelijk.
- "level": alleen als de gebruiker een niveau/jaarlaag noemt.
- "duration_min"/"pages": alleen als expliciet genoemd.
- Onbekend → null. Geen verzinsels.

Gebruikersverzoek:
\"\"\"{message}\"\"\"
"""


def chat_text(prompt: str, *, timeout: float = 45.0,
              max_output_tokens: int = 600,
              temperature: float = 0.2) -> str | None:
    """Stuur ``prompt`` door de geconfigureerde provider-stack en
    retourneer de ruwe tekstrespons; ``None`` bij elke fout
    (geen provider, geen consent, budget, netwerk, ...)."""
    try:
        from core.ai_providers import chat_bridge as _bridge
        from core.ai_providers import router as _pr
        from core.ai_providers.base import ProviderRequest

        plan, consent = _bridge.plan_for_chat(
            prompt, ask_consent=None, config=load_config())
        if plan is None:
            # plan_for_chat() returnt None voor local_only; vraag dan
            # direct een plan aan de router (dezelfde deterministische
            # routing, zonder cloud-consent-flow).
            plan = _pr.plan_request(
                message=prompt,
                metadata={"cloud_consent": False},
                config=load_config())
            consent = False
        if plan is None or plan.primary is None:
            return None
        req = ProviderRequest(
            model="", temperature=temperature,
            messages=[{"role": "user", "content": prompt}],
            timeout=timeout, max_tokens=max_output_tokens,
            metadata={"cloud_consent": bool(consent)})
        parts: list[str] = []
        for kind, payload in _pr.stream(plan, req):
            if kind == "chunk":
                parts.append(str(payload))
            elif kind == "error":
                return None
        text = "".join(parts).strip()
        return text or None
    except Exception:
        return None


def _chat_json(prompt: str) -> str | None:
    return chat_text(prompt, timeout=45.0, max_output_tokens=600,
                     temperature=0.0)


def _parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    m = _JSON_RE.search(text)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _canonical_topics() -> set[str]:
    try:
        from core.math_document_gen import _TOPIC_KEYWORDS
        return {t for t, _ in _TOPIC_KEYWORDS}
    except Exception:
        return set()


def extract_worksheet_spec(message: str) -> dict | None:
    """AI-spec voor een werkblad/toets-verzoek; ``None`` bij
    onbruikbare invoer. Return: ``{"topics": [...], "level"?,
    "kind"?, "amount"?, "title"?}`` — allen gevalideerd."""
    prompt = (_SYSTEM + "\n\n" +
              _WORKSHEET_PROMPT.format(message=(message or "")[:4000]))
    data = _parse_json(_chat_json(prompt))
    if not data:
        return None
    valid = _canonical_topics()
    topics: list[str] = []
    for t in (data.get("topics") or []):
        if isinstance(t, str):
            t = t.strip()
            if t in valid and t not in topics:
                topics.append(t)
        if len(topics) >= _MAX_TOPICS:
            break
    if not topics:
        return None
    spec: dict = {"topics": topics}
    lvl = data.get("level")
    if isinstance(lvl, str) and lvl.strip() in _LEVELS:
        spec["level"] = lvl.strip()
    kind = data.get("kind")
    if isinstance(kind, str) and kind.strip() in _KINDS:
        spec["kind"] = kind.strip()
    try:
        amt = int(data.get("amount"))
        if 1 <= amt <= _MAX_AMOUNT:
            spec["amount"] = amt
    except (TypeError, ValueError):
        pass
    title = data.get("title")
    if isinstance(title, str) and title.strip():
        spec["title"] = title.strip()[:80]
    return spec


def extract_lesson_request(message: str) -> str | None:
    """AI-herschreven canoniek lesverzoek; ``None`` bij onbruikbare
    invoer. Return bv. ``"les over Breuken voor havo 3, 45
    minuten, 9 pagina's"`` — verstuurd naar de deterministische
    ``lesson_workflow.start``."""
    prompt = (_SYSTEM + "\n\n" +
              _LESSON_PROMPT.format(message=(message or "")[:4000]))
    data = _parse_json(_chat_json(prompt))
    if not data:
        return None
    topic = data.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        return None
    parts = [f"les over {topic.strip()[:80]}"]
    lvl = data.get("level")
    if isinstance(lvl, str) and lvl.strip():
        parts.append(f"voor {lvl.strip()[:40]}")
    try:
        dur = int(data.get("duration_min"))
        if 15 <= dur <= 240:
            parts.append(f"{dur} minuten")
    except (TypeError, ValueError):
        pass
    try:
        pages = int(data.get("pages"))
        if 1 <= pages <= 30:
            parts.append(f"{pages} pagina's")
    except (TypeError, ValueError):
        pass
    return ", ".join(parts)
