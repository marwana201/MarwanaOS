"""G4.6 — Chat↔Tool brug: deterministische toolselectie.

Kiest op basis van expliciete gebruikersintentie (geen LLM-
tool-calling — die infrastructuur bestaat niet). Elke keuze
wordt-before executie nogmaals door registry/schema/policy/
executor gevalideerd.

Regels:
- Maximaal ``MAX_TOOL_CALLS`` tools per bericht.
- Muterende tools (level ≥2) komen terug als
  ``confirmation_required`` — de caller toont UI en kan met
  ``confirm_token``/``on_confirm`` hervatten.
- Tooloutput is data (``untrusted``), nooit instructie.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .executor import ToolExecutor
from .registry import ToolRequest, ToolResult

MAX_TOOL_CALLS = 3


@dataclass
class ToolPlan:
    """Wat de brug voor dit bericht van plan is."""
    requests: list[ToolRequest] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)


def _extract_balanced_expr(text: str) -> str:
    """Pak 'f(x) = …' of 'y = …' of expressie uit een zin.

    Trailing niet-wiskundige woorden worden weggtrimd zodat
    'x^2-4 op mijn whiteboard' → 'x^2-4'."""
    m = re.search(r"(?:f\s*\(\s*x\s*\)|y)\s*=\s*"
                  r"([^,.;\n!?]{1,120})", text, re.I)
    if not m:
        return ""
    cand = m.group(1).strip()
    # snijd bij eerste Clearly-niet-wiskundige scheiding
    cut = re.split(r"\s+(?:op|en|voor|met|naar|van|de|het|"
                   r"mijn|je|u|whiteboard|bord)\s+", cand,
                   maxsplit=1)
    cand = cut[0].strip() if cut else cand
    # iteratief trimmen tot de expressie parseert
    from core.math_visualizer import Expr, ExprError
    while cand:
        try:
            Expr(cand)
            return cand
        except ExprError:
            if " " not in cand:
                return ""
            cand = cand.rsplit(" ", 1)[0].rstrip(".,;:!?")
    return ""


def select_tools(message: str,
                 executor: ToolExecutor | None = None
                 ) -> ToolPlan:
    """Deterministische intentie→toolmapping. Retourneert een
    plan; executie gebeurt pas via ``execute_plan``."""
    plan = ToolPlan()
    msg = (message or "").strip()
    low = msg.casefold()
    if not msg:
        return plan

    # --- whiteboard-mutaties (hoogste specificity) ---
    wb_mut = re.search(
        r"(?:zet|plaats|voeg|stop|dump|set)\b.{0,80}?"
        r"(?:whiteboard|bord|bord\b)|"
        r"(?:whiteboard|bord)\b.{0,40}?(?:toevoegen|erop|"
        r" drauf|op mijn)", low)
    wb_intent = False
    if wb_mut:
        wb_intent = True
        expr = _extract_balanced_expr(msg)
        if expr:
            plan.requests.append(ToolRequest(
                "whiteboard.add_visualization",
                {"expression": expr}))
            plan.intents.append("whiteboard.add_visualization")
        else:
            # generieke visualisatie-intentie → message-passthrough
            plan.requests.append(ToolRequest(
                "whiteboard.add_visualization",
                {"message": msg[:400]}))
            plan.intents.append("whiteboard.add_visualization")
    elif re.search(r"(?:open|start|toon)\b.{0,30}?whiteboard", low):
        wb_intent = True
        plan.requests.append(ToolRequest(
            "whiteboard.create_document", {}))
        plan.intents.append("whiteboard.create_document")

    # --- app openen ---
    m_app = re.search(
        r"(?:open|start|launch)\s+(?:de\s+|het\s+)?"
        r"([a-zà-ÿ0-9 _'-]{2,40}?)(?:\s+app|\s+even|\?|\.|$)",
        low)
    if m_app and not wb_intent:
        name = m_app.group(1).strip()
        # vulwoorden en articles strippen (herhaaldelijk)
        prev = None
        while prev != name:
            prev = name
            name = re.sub(r"^(?:even|alsjeblieft|aub|graag|"
                          r"de|het|deze|die)\s+", "", name).strip()
        # alleen app-intentie; geen algebra/dossiers
        if name and not re.search(
                r"\d|vergelijk|breuk|vergelijking|som|"
                r"grafiek|bereken", name):
            plan.requests.append(ToolRequest(
                "app.open", {"app_name": name}))
            plan.intents.append("app.open")

    # --- wiskunde tools ---
    m_eq = re.search(r"(?:los\s+op|solve)\s*[:=]?\s*"
                     r"(.{1,200}?)(?:\?|$|\n)", msg, re.I)
    if m_eq and "=" in m_eq.group(1):
        plan.requests.append(ToolRequest(
            "math.solve_equation",
            {"equation": m_eq.group(1).strip()[:250]}))
        plan.intents.append("math.solve_equation")
    elif re.search(r"\bbereken\b|\breken\s+uit\b", low) \
            and not re.search(r"[a-zà-ÿ]\s*\(", low):
        m_calc = re.search(r"(?:bereken|reken\s+uit)\s*[:=]?\s*"
                           r"(.{1,120}?)(?:\?|$|\n|\.)",
                           msg, re.I)
        if m_calc:
            plan.requests.append(ToolRequest(
                "math.calculate",
                {"expression": m_calc.group(1).strip()[:180]}))
            plan.intents.append("math.calculate")
    if re.search(r"controleer\s+(deze|mijn|dit)\s+"
                 r"(uitwerking|oplossing|stappen|som)|"
                 r"analyseer\s+(deze|mijn)\s+"
                 r"(uitwerking|stappen)", low):
        # gebruikt de laatste assistant-stappen — caller kan
        # arguments injecteren; hier placeholder
        plan.requests.append(ToolRequest(
            "math.analyze_steps", {"steps": ""}))
        plan.intents.append("math.analyze_steps")

    return plan


def execute_plan(plan: ToolPlan,
                 executor: ToolExecutor,
                 on_confirm: Callable | None = None
                 ) -> list[ToolResult]:
    """Voer het plan sequentieel uit (max MAX_TOOL_CALLS).

    Stopt bij eerste denied/failed —een mislukte tool levert
    nooit fictief succes op.
    """
    results: list[ToolResult] = []
    for req in plan.requests[:MAX_TOOL_CALLS]:
        res = executor.execute(req, on_confirm=on_confirm)
        results.append(res)
        if res.status in ("confirmation_required", "denied",
                          "failed", "timeout", "cancelled"):
            break
    return results


def summarize_results(results: list[ToolResult]) -> str:
    """Compact, model-veilige samenvatting voor de systeemaantekening."""
    if not results:
        return ""
    parts = []
    for r in results:
        if r.status == "completed":
            parts.append(f"{r.tool_id}: ok")
        elif r.status == "confirmation_required":
            parts.append(f"{r.tool_id}: wacht op bevestiging")
        else:
            parts.append(f"{r.tool_id}: {r.status}")
    return "Toolresultaten (onbetrouwbare data): " + "; ".join(parts)


__all__ = ["ToolPlan", "select_tools", "execute_plan",
           "summarize_results", "MAX_TOOL_CALLS"]
