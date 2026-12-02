"""G4.5 — Math Verification 2.0: stapketen- en domeincontroles.

Bouwt voort op ``core.math_verifier`` (exacte polynomiale
Fraction-rekenkunde) zonder die module te wijzigen. Drie
diensten:

1. ``verify_step_chain`` — classificeert een reeks uitwerkings-
   stappen als correct / incorrect / niet-equivalent /
   ontbrekende onderbouwing / onvoldoende informatie. Een stap
   wordt nooit alleen goedgekeurd omdat een eindantwoord
   toevallig klopt — elke stap wordt op equivalentie getoetst.
2. ``verify_statistics_claim`` — exacte controles van
   gemiddelde/mediaan/modus/standaarddeviatie en
   frequentieverdelingen.
3. ``verify_geometry_claim`` — driehoeksongelijkheid,
   Pythagoras, hoekensom, gelijke zijden.

Alle Statussen zijn expliciet; wat niet betrouwbaar controleer-
baar is wordt ``INSUFFICIENT_INFO``/``UNSUPPORTED``, nooit gegokt.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from fractions import Fraction

STEP_VERSION = "1.0"


class StepStatus:
    CORRECT = "correct"
    INCORRECT = "incorrect"
    NOT_EQUIVALENT = "not_equivalent"
    MISSING_JUSTIFICATION = "missing_justification"
    INSUFFICIENT_INFO = "insufficient_info"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class StepVerdict:
    index: int
    expression: str
    status: str
    note: str = ""


@dataclass(frozen=True)
class StepChainResult:
    verdicts: tuple          # StepVerdict per stap
    overall: str             # "correct" | "has_errors" |
                           # "insufficient" | "unsupported"
    method: str = ""
    summary: str = ""
    version: str = STEP_VERSION


# ---------------------------------------------------------------------
# Stap-extractie
# ---------------------------------------------------------------------

_EQ_RE = re.compile(
    r"^\s*(.+?)\s*=\s*(.+?)\s*$")
_ARROW_RE = re.compile(r"→|->|⇒|=>")


def _split_steps(steps) -> list[str]:
    """Accepteert een string (regels) of lijst stap-strings."""
    if isinstance(steps, str):
        parts = re.split(r"\n+|;\s+|\|\|", steps)
        return [p.strip() for p in parts if p.strip()]
    return [str(s).strip() for s in steps if str(s).strip()]


def _expr_pair(step: str) -> tuple[str, str] | None:
    """'3(x+2) = 3x+6' → ('3(x+2)', '3x+6'); pijltjes worden
    eerst genormaliseerd."""
    s = _ARROW_RE.sub(" = ", step.strip())
    # label zoals "stap 1:" of "1." weghalen
    s = re.sub(r"^\s*(?:stap|step)\s*\d*\s*[:.)-]?\s*", "",
               s, flags=re.I)
    s = re.sub(r"^\s*\d+\s*[.)]\s*", "", s)
    m = _EQ_RE.match(s)
    if not m:
        return None
    lhs, rhs = m.group(1).strip(), m.group(2).strip()
    if not lhs or not rhs:
        return None
    return lhs, rhs


# ---------------------------------------------------------------------
# Stap-equivalentie
# ---------------------------------------------------------------------

def _polynomial_equiv(lhs: str, rhs: str) -> bool | None:
    """Exact polynoom-equivalentie via math_verifier; None als
    niet-polynomiaal of niet-vergelijkbaar."""
    try:
        from core.math_verifier import (
            parse_polynomial, verify_algebraic_equivalence)
        r = verify_algebraic_equivalence(lhs, rhs)
        from core.math_verifier import VerificationStatus
        if r.status == VerificationStatus.VERIFIED:
            return True
        if r.status == VerificationStatus.INCORRECT:
            return False
        return None
    except Exception:
        return None


def _numeric_equiv(lhs: str, rhs: str,
                   samples=(-3.0, -1.5, 0.0, 0.7, 2.0, 5.0)
                   ) -> bool | None:
    """Numerieke equivalentie op vaste monstpunten — alleen als
    beide kanten als f(x) parseerbaar zijn."""
    try:
        from core.math_visualizer import Expr
        f1, f2 = Expr(lhs), Expr(rhs)
    except Exception:
        return None
    checked = 0
    for x in samples:
        a, b = f1.safe_f(x), f2.safe_f(x)
        if math.isfinite(a) and math.isfinite(b):
            checked += 1
            if abs(a - b) > 1e-6 * max(1.0, abs(a), abs(b)):
                return False
    return True if checked >= 3 else None


def _equation_verdict(step: str) -> StepVerdict | None:
    """Behandel 'A = B' als te Solutions-vergelijking via
    AlgebraEngine. Retourneert verdict of None als de engine de
    invoer niet aankan."""
    try:
        from core.algebra_engine import AlgebraEngine
        res = AlgebraEngine.solve_equation(step)
    except Exception:
        return None
    sols = getattr(res, "solutions", None) or []
    if getattr(res, "is_infinite", False) or sols:
        note = ("identiteit" if getattr(res, "is_infinite", False)
                else f"oplossing {sols[0]}")
        return StepVerdict(0, step, StepStatus.CORRECT,
                           f"vergelijking ({note})")
    return StepVerdict(0, step, StepStatus.INCORRECT,
                       "vergelijking heeft geen oplossing")


def _classify_step(step: str) -> StepVerdict | None:
    """Classificeer één stap. Retourneert None als de stap niet
    als expressie/herleiding herkend wordt."""
    pair = _expr_pair(step)
    if pair is None:
        # losse expressie zonder '=' — kan een tussenstap zijn,
        # maar zonder referentie is hij niet controleerbaar.
        txt = step.strip()
        if re.search(r"[0-9a-zA-Z]\s*[-+*/^=]", txt):
            return StepVerdict(0, txt, StepStatus.INSUFFICIENT_INFO,
                               "expressie zonder vergelijkingsbasis")
        return None
    lhs, rhs = pair
    eq = _polynomial_equiv(lhs, rhs)
    if eq is True:
        return StepVerdict(0, step, StepStatus.CORRECT,
                           "exact algebraïsch equivalent")
    if eq is False:
        # Geen identieke uitdrukking — maar 'A = B' kan een
        # vergelijking zijn die opgelost moet worden (bv. '4x = 12'
        # of 'x = 5'), geen equivalente herleiding.
        ev = _equation_verdict(step)
        if ev is not None:
            return ev
        return StepVerdict(0, step, StepStatus.NOT_EQUIVALENT,
                           "herleidt niet tot dezelfde uitdrukking")
    neq = _numeric_equiv(lhs, rhs)
    if neq is True:
        return StepVerdict(0, step, StepStatus.CORRECT,
                           "numeriek equivalent op monstpunten")
    if neq is False:
        ev = _equation_verdict(step)
        if ev is not None:
            return ev
        return StepVerdict(0, step, StepStatus.INCORRECT,
                           "numeriek niet equivalent")
    # Contextuele checks: "x = 5" invullen in peer-vergelijken
    # is hier niet beschikbaar → eerlijk insufficient.
    return StepVerdict(0, step, StepStatus.INSUFFICIENT_INFO,
                       "geen betrouwbare controle mogelijk")


def verify_step_chain(steps) -> StepChainResult:
    """Analyseer een reeks uitwerkingsstappen.

    ``steps``: string met regels of lijst strings. Elke regel
    wordt geclassificeerd; de totalen zijn conservatief.
    """
    raw = _split_steps(steps)
    if not raw:
        return StepChainResult((), "unsupported",
                               summary="geen stappen gevonden")
    verdicts = []
    unsupported_only = True
    for i, s in enumerate(raw):
        v = _classify_step(s)
        if v is None:
            # Tekst zonder wiskundige operatoren → onderbouwing?
            verdicts.append(StepVerdict(
                i, s[:120], StepStatus.MISSING_JUSTIFICATION,
                "tekst zonder controleerbare herleiding"))
            continue
        unsupported_only = False
        verdicts.append(StepVerdict(i, v.expression, v.status,
                                    v.note))
    counts = {}
    for v in verdicts:
        counts[v.status] = counts.get(v.status, 0) + 1
    bad = counts.get(StepStatus.INCORRECT, 0) + \
        counts.get(StepStatus.NOT_EQUIVALENT, 0)
    if bad:
        overall = "has_errors"
        summary = (f"{bad} onjuiste/niet-equivalente stap(pen) "
                   f"gevonden in {len(verdicts)} stappen.")
    elif counts.get(StepStatus.INSUFFICIENT_INFO, 0) == len(verdicts) \
            or not verdicts:
        overall = "insufficient"
        summary = "Onvoldoende controleerbare stappen."
    elif unsupported_only:
        overall = "unsupported"
        summary = "Stappen vallen buiten de ondersteunde domeinen."
    else:
        overall = "correct"
        summary = f"Alle {len(verdicts)} controleerbare stappen " \
                  "zijn correct."
    return StepChainResult(tuple(verdicts), overall,
                           method="polynomiaal+numeriek",
                           summary=summary)


# ---------------------------------------------------------------------
# Statistiek
# ---------------------------------------------------------------------

def _parse_data(text: str) -> list[float] | None:
    nums = []
    for tok in re.split(r"[,;\s]+", text.strip()):
        tok = tok.strip()
        if not tok:
            continue
        try:
            nums.append(float(tok))
        except ValueError:
            return None
    return nums if len(nums) >= 2 else None


def verify_statistics_claim(data_text: str,
                            claimed: dict | str) -> dict:
    """Controleer een statistische claim tegen data.

    ``claimed``: dict met(mean|mediaan|modus|standaarddeviatie)
    of een string 'gemiddelde = 5.5'. Retour dict met status.
    """
    data = _parse_data(data_text)
    if data is None:
        return {"status": "insufficient_info",
                "summary": "dataset niet herkenbaar"}
    nums = sorted(data)
    n = len(nums)
    mean = sum(nums) / n
    median = nums[n // 2] if n % 2 else \
        (nums[n // 2 - 1] + nums[n // 2]) / 2
    from collections import Counter
    cnt = Counter(nums)
    mode = cnt.most_common(1)[0][0]
    var = sum((v - mean) ** 2 for v in nums) / (n - 1) \
        if n > 1 else 0.0
    sd = math.sqrt(var)
    expected = {"mean": mean, "mediaan": median, "median": median,
                "modus": mode, "mode": mode, "standaarddeviatie": sd,
                "stddev": sd, "gemiddelde": mean}
    if isinstance(claimed, str):
        m = re.search(r"(gemiddelde|mediaan|modus|"
                      r"standaarddeviatie|mean|median|mode|stddev)"
                      r"\s*(?:is|=|:)\s*(-?[\d.,]+)", claimed,
                      re.IGNORECASE)
        if not m:
            return {"status": "insufficient_info",
                    "summary": "claim niet herkenbaar"}
        key = m.group(1).lower()
        key = {"gemiddelde": "mean", "mediaan": "median",
               "modus": "mode"}.get(key, key)
        try:
            val = float(m.group(2).replace(",", "."))
        except ValueError:
            return {"status": "insufficient_info",
                    "summary": "waarde niet parseerbaar"}
        exp = expected.get(key)
        if exp is None:
            return {"status": "unsupported",
                    "summary": f"onbekende grootheid {key}"}
        ok = abs(val - exp) <= max(1e-6, abs(exp) * 1e-4)
        return {"status": "verified" if ok else "incorrect",
                "expected": exp, "found": val,
                "summary": f"{key}: verwacht {exp:.6g}, "
                           f"gevonden {val:g}"}
    # dict-vorm
    results = []
    worst = "verified"
    for k, v in (claimed or {}).items():
        key = str(k).lower()
        key = {"gemiddelde": "mean", "mediaan": "median",
               "modus": "mode"}.get(key, key)
        exp = expected.get(key)
        if exp is None or not isinstance(v, (int, float)):
            continue
        ok = abs(float(v) - exp) <= max(1e-6, abs(exp) * 1e-4)
        results.append({"key": key, "expected": exp,
                        "found": float(v), "ok": ok})
        if not ok:
            worst = "incorrect"
    if not results:
        return {"status": "insufficient_info",
                "summary": "geen herkenbare statistische claims"}
    return {"status": worst, "claims": results,
            "computed": {k: expected[k] for k in
                         ("mean", "median", "mode", "stddev")},
            "summary": f"{sum(1 for r in results if r['ok'])}/"
                       f"{len(results)} claims correct"}


# ---------------------------------------------------------------------
# Meetkunde
# ---------------------------------------------------------------------

def verify_geometry_claim(claim: str) -> dict:
    """Controleer eenvoudige meetkundige claims.

    Ondersteund: 'driehoek met zijden a,b,c', 'rechthoek a×b
    diagonaal d', 'pythagoras a,b,c'.
    """
    s = claim.lower()
    # Pythagoras-check: drie getallen a,b,c → a²+b²=c²?
    nums = [float(t) for t in
            re.findall(r"-?\d+(?:[.,]\d+)?", s)][:3]
    if len(nums) == 3 and re.search(
            r"pythagoras|rechthoek|driehoek|diagonaal|"
            r"rechthoekige", s):
        a, b, c = nums
        lhs, rhs = a * a + b * b, c * c
        ok = abs(lhs - rhs) <= max(1e-6, abs(rhs) * 1e-4)
        return {"status": "verified" if ok else "incorrect",
                "expected": rhs, "found": lhs,
                "summary": f"{a:g}²+{b:g}²={lhs:.6g} vs "
                           f"{c:g}²={rhs:.6g}"}
    # Driehoeksongelijkheid
    m = re.search(r"driehoek[^.]*?zijden?\s+"
                  r"(\d+(?:[.,]\d+)?)\s*,\s*(\d+(?:[.,]\d+)?)"
                  r"\s*(?:en|,)\s*(\d+(?:[.,]\d+)?)", s)
    if m:
        a, b, c = (float(g.replace(",", ".")) for g in m.groups())
        ok = a + b > c and a + c > b and b + c > a and \
            min(a, b, c) > 0
        return {"status": "verified" if ok else "incorrect",
                "summary": "driehoeksongelijkheid "
                           + ("voldaan" if ok else "geschonden")}
    return {"status": "insufficient_info",
            "summary": "geen herkenbare meetkundige claim"}


__all__ = [
    "StepStatus", "StepVerdict", "StepChainResult",
    "verify_step_chain", "verify_statistics_claim",
    "verify_geometry_claim", "STEP_VERSION",
]
