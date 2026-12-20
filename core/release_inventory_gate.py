"""Canonical application-inventory gate for MarwanaOS releases (MS-06a).

Verifies that a PROPOSED package inventory matches the canonical stable
set defined by ``core.app_status`` — and, when package evidence exists,
that VERIFIED contents match the proposal.

Three distinct inventories are kept strictly separate:

* ``canonical``  — ``app_status.STABLE_APPS`` (16 apps, source of truth)
* ``proposed``   — what the release intends to ship
* ``verified``   — what package evidence actually shows (optional)

Rules (fail-closed):

* Store distribution: proposed must equal canonical EXACTLY — missing
  stable apps, extra apps, beta apps, in-development apps and
  unclassified/unknown names are all violations.
* GitHub beta distribution: stable apps required; beta apps allowed but
  must be explicitly declared; in-development apps still rejected.
* Duplicates are always rejected.
* An app appearing in the canonical stable set is NOT thereby claimed
  MSIX-compatible — this gate checks inventory membership only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from core import app_status

DISTRIBUTION_GITHUB = "github"
DISTRIBUTION_STORE = "store"

CLASS_STABLE = "stable"
CLASS_BETA = "beta"
CLASS_IN_DEVELOPMENT = "in_development"
CLASS_UNCLASSIFIED = "unclassified"  # not in any canonical set → fail closed


@dataclass(frozen=True)
class InventoryViolation:
    kind: str          # missing_stable | unexpected | beta_included | dev_included | unclassified | duplicate
    app_name: str
    detail: str = ""

    def to_dict(self) -> dict:
        return {"kind": self.kind, "app_name": self.app_name, "detail": self.detail}


@dataclass
class InventoryReport:
    distribution: str
    canonical: tuple[str, ...]
    proposed: tuple[str, ...]
    verified: tuple[str, ...] | None
    violations: list[InventoryViolation] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def verdict(self) -> str:
        return "PASS" if self.ok else "FAIL"

    def to_dict(self) -> dict:
        return {
            "distribution": self.distribution,
            "canonical_count": len(self.canonical),
            "proposed_count": len(self.proposed),
            "verified_count": (len(self.verified) if self.verified is not None else None),
            "verdict": self.verdict,
            "violations": [v.to_dict() for v in self.violations],
        }


def classify_app(name: str) -> str:
    """Canonical status class for an app name; unclassified fails closed."""
    if name in app_status.STABLE_APPS:
        return CLASS_STABLE
    if name in app_status.BETA_APPS:
        return CLASS_BETA
    if name in app_status.IN_DEVELOPMENT_APPS:
        return CLASS_IN_DEVELOPMENT
    # Registry apps that are neither stable/beta/dev-listed (e.g. hidden
    # utilities, Owner Console, GeoGebra Studio) are beta-default per
    # app_status.status_for — but for inventory purposes they are NOT the
    # canonical beta set, so they classify as unclassified → rejected.
    return CLASS_UNCLASSIFIED


def canonical_stable_inventory() -> tuple[str, ...]:
    return tuple(sorted(app_status.STABLE_APPS))


def evaluate_inventory(
    proposed: Iterable[str],
    *,
    distribution: str = DISTRIBUTION_STORE,
    verified: Iterable[str] | None = None,
    allow_beta: bool = False,
) -> InventoryReport:
    """Compare proposed (and optionally verified) inventory vs canonical.

    ``allow_beta`` may only be True for github distribution; it permits
    explicitly declared BETA_APPS members but never in-development or
    unclassified names.
    """
    if distribution not in (DISTRIBUTION_GITHUB, DISTRIBUTION_STORE):
        raise ValueError(f"unsupported distribution {distribution!r}")
    canonical = canonical_stable_inventory()
    proposed_list = [str(n) for n in proposed]
    verified_list = [str(n) for n in verified] if verified is not None else None

    violations: list[InventoryViolation] = []

    def check_duplicates(names: list[str], label: str) -> None:
        seen: set[str] = set()
        for name in names:
            if name in seen:
                violations.append(InventoryViolation(
                    "duplicate", name, f"duplicate in {label}"))
            seen.add(name)

    check_duplicates(proposed_list, "proposed")
    if verified_list is not None:
        check_duplicates(verified_list, "verified")

    canonical_set = set(canonical)
    proposed_set = set(proposed_list)

    # Missing canonical stable apps
    for name in sorted(canonical_set - proposed_set):
        violations.append(InventoryViolation(
            "missing_stable", name, "canonical stable app absent from proposal"))

    # Extra / forbidden apps in proposal
    for name in sorted(proposed_set - canonical_set):
        cls = classify_app(name)
        if cls == CLASS_STABLE:
            continue  # unreachable (stable ⊆ canonical) but harmless
        if cls == CLASS_BETA:
            if allow_beta and distribution == DISTRIBUTION_GITHUB:
                continue  # explicitly permitted beta on GitHub channel
            violations.append(InventoryViolation(
                "beta_included", name,
                "beta app not permitted for this distribution"))
        elif cls == CLASS_IN_DEVELOPMENT:
            violations.append(InventoryViolation(
                "dev_included", name,
                "in-development app must be excluded"))
        else:
            violations.append(InventoryViolation(
                "unclassified", name,
                "app not present in any canonical status set — fail closed"))

    # Verified-vs-proposed consistency (when package evidence supplied)
    if verified_list is not None:
        verified_set = set(verified_list)
        for name in sorted(verified_set - proposed_set):
            violations.append(InventoryViolation(
                "unexpected", name, "verified package contains app absent from proposal"))
        for name in sorted(proposed_set - verified_set):
            violations.append(InventoryViolation(
                "unexpected", name, "proposed app not found in verified package contents"))

    return InventoryReport(
        distribution=distribution,
        canonical=canonical,
        proposed=tuple(sorted(proposed_set)),
        verified=(tuple(sorted(set(verified_list))) if verified_list is not None else None),
        violations=violations,
    )


def store_gate_summary(report: InventoryReport) -> dict:
    """Evidence payload suitable for attaching to a ReleaseRecord."""
    return {
        "gate": "APPLICATION_INVENTORY_GATE",
        "verdict": report.verdict,
        "distribution": report.distribution,
        "canonical_count": len(report.canonical),
        "proposed_count": len(report.proposed),
        "violation_kinds": sorted({v.kind for v in report.violations}),
        "violations": [v.to_dict() for v in report.violations][:50],
    }
