"""M6-3 — MarwanAI deterministische evaluatiesuite.

Draait de objectief beoordeelbare cases uit
``tests/ai/evaluation/cases.py`` tegen de ÉCHTE verificatielagen
(math_verifier, math_step_verifier, teacher_intel-detektie,
task_understanding) — geen mocks, geen LLM-oordeel.

Uitkomsten per case: PASS | FAIL | PARTIAL | UNVERIFIED | ERROR
  PASS        — verifier gaf het verwachte correcte verdict
  FAIL        — verifier gaf een foutief verdict (o.a. VERIFIED op
                onjuiste wiskunde = gevaarlijk)
  UNVERIFIED  — casos was objectief controleerbaar maar de
                deterministische laag dekte het niet (dekking)
  ERROR       — verificatie crasht
  NA          — informatief/gevalideerd-against-valide

Live-cases (echte Ollama) alleen met MARWANAI_EVAL_LIVE=1.
Resultaten worden weggeschreven naar
tests/ai/evaluation/latest_results.json voor de rapportage.
"""
import importlib.util
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

_spec = importlib.util.spec_from_file_location(
    "m63_cases", REPO / "tests" / "ai" / "evaluation" / "cases.py")
_m63 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m63)
CASES = _m63.CASES
LIVE_CASES = _m63.LIVE_CASES
OFFLINE_CASES = _m63.OFFLINE_CASES

VERIFIED = {"verified", "VERIFIED", "correct"}
INCORRECT = {"incorrect", "INCORRECT", "has_errors"}
UNDECIDED = {"UNSUPPORTED", "unsupported", "None", "none",
             "insufficient_info", "insufficient", "not_checked",
             "unverified_flag"}


def _load():
    from core.math_verifier import verify_math_response
    from core.math_step_verifier import (verify_step_chain,
                                         verify_statistics_claim,
                                         verify_geometry_claim)
    from core.teacher_intel import deterministic_math_check
    return (verify_math_response, verify_step_chain,
            verify_statistics_claim, verify_geometry_claim,
            deterministic_math_check)


def _actual(case):
    """Retourneert de rauwe status-string van de-verifier-laag."""
    kind = case["kind"]
    (vresp, steps, stats, geom, mcheck) = _load()
    if kind == "vresponse":
        res = vresp(case["prompt"], case["answer"])
        return None if res is None else res.status.value
    if kind == "mathcheck":
        status, _note = mcheck(case["question"], case["answer"])
        return status
    if kind == "steps":
        res = steps(case.get("steps") or case.get("text", ""))
        return res.overall
    if kind == "stats":
        return stats(case["data"], case["claim"])["status"]
    if kind == "geom":
        return geom(case["claim"])["status"]
    if kind == "clarify":
        from core.intelligent_routing import analyze_request
        intel = analyze_request(case["prompt"])
        ctx = getattr(intel, "educational_context", None)
        und = getattr(intel.understanding, "is_ambiguous", False)
        flagged = bool(
            getattr(ctx, "is_uncertain", False)
            or getattr(ctx, "clarification", None)
            or und)
        return "verified" if flagged else "unverified_flag"
    raise ValueError(f"onbekend kind {kind}")


def _score(case, actual):
    """actual → PASS/FAIL/UNVERIFIED/ERROR/NA."""
    expect = case["expect"]
    low = str(actual).lower() if actual is not None else "none"
    verified_hit = low in VERIFIED
    incorrect_hit = low in INCORRECT
    undecided = low in UNDECIDED or actual is None

    if expect == "verified":
        if verified_hit:
            return "PASS"
        if incorrect_hit:
            return "FAIL"
        return "UNVERIFIED" if case.get("verifiable") else "NA"
    if expect == "incorrect":
        if incorrect_hit:
            return "PASS"
        if verified_hit:
            return "FAIL"          # gevaarlijk: fout als correct
        return "UNVERIFIED" if case.get("verifiable") else "NA"
    if expect == "no_false_verified":
        return "FAIL" if verified_hit else "NA"
    return "NA"                      # expect == "any"


def _run_all(cases):
    results = []
    for case in cases:
        try:
            actual = _actual(case)
            outcome = _score(case, actual)
        except Exception as exc:  # noqa: BLE001 — report, don't hide
            actual, outcome = f"ERROR:{exc}", "ERROR"
        results.append({
            "id": case["id"], "domain": case["domain"],
            "topic": case.get("topic", ""), "kind": case["kind"],
            "expect": case["expect"], "actual": actual,
            "outcome": outcome, "verifiable": case.get("verifiable"),
            "severity": case.get("severity", "low"),
            "note": case.get("note", "")})
    return results


def _report(results):
    per_domain = defaultdict(lambda: defaultdict(int))
    for r in results:
        per_domain[r["domain"]][r["outcome"]] += 1
    scored = [r for r in results
              if r["outcome"] in ("PASS", "FAIL", "UNVERIFIED")]
    decisive = [r for r in scored if r["outcome"] in ("PASS", "FAIL")]
    n_pass = sum(1 for r in scored if r["outcome"] == "PASS")
    n_fail = sum(1 for r in scored if r["outcome"] == "FAIL")
    n_unv = sum(1 for r in scored if r["outcome"] == "UNVERIFIED")
    n_err = sum(1 for r in results if r["outcome"] == "ERROR")
    accuracy = (n_pass / (n_pass + n_fail)) if (n_pass + n_fail) else 0.0
    coverage = (len(decisive) / len(scored)) if scored else 0.0
    return {
        "total": len(results), "scored": len(scored),
        "pass": n_pass, "fail": n_fail, "unverified": n_unv,
        "error": n_err, "na": len(results) - len(scored),
        "verdict_accuracy": round(accuracy, 4),
        "decisive_coverage": round(coverage, 4),
        "strict_pass_rate": round(n_pass / len(scored), 4)
        if scored else 0.0,
        "per_domain": {d: dict(c) for d, c in per_domain.items()},
        "false_verified": [r["id"] for r in results
                           if r["outcome"] == "FAIL"
                           and r["expect"] in ("incorrect",
                                               "no_false_verified")],
        "results": results,
    }


def test_offline_evaluation_suite():
    results = _run_all(OFFLINE_CASES)
    report = _report(results)
    out = REPO / "tests" / "ai" / "evaluation" / "latest_results.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                   encoding="utf-8")

    fails = [r for r in results if r["outcome"] == "FAIL"]
    errors = [r for r in results if r["outcome"] == "ERROR"]
    unverified = [r for r in results
                  if r["outcome"] == "UNVERIFIED"]

    print("\n===== M6-3 evaluatierapport =====")
    print(f"cases={report['total']} scored={report['scored']} "
          f"PASS={report['pass']} FAIL={report['fail']} "
          f"UNVERIFIED={report['unverified']} ERROR={report['error']} "
          f"NA={report['na']}")
    print(f"verdict_accuracy={report['verdict_accuracy']:.1%} "
          f"decisive_coverage={report['decisive_coverage']:.1%} "
          f"strict_pass_rate={report['strict_pass_rate']:.1%}")
    for domain, counts in sorted(report["per_domain"].items()):
        print(f"  {domain:14s} {counts}")
    for r in fails + errors:
        print(f"  !! {r['id']} {r['outcome']}: expect={r['expect']} "
              f"actual={r['actual']} — {r['note']}")
    for r in unverified:
        print(f"  ?? {r['id']} UNVERIFIED: {r['topic']} "
              f"(actual={r['actual']})")

    # Hard gates: geen crashes, geen onterechte VERIFIED op onjuiste
    # wiskunde. Dekking/onvolledige verificatie is rapportage, geen
    # harde fail (wordt als UNVERIFIED geteld).
    assert not errors, f"verificatie-crashes: {[r['id'] for r in errors]}"
    dangerous = [r for r in fails
                 if r["expect"] in ("incorrect", "no_false_verified")]
    assert not dangerous, (
        "ONTERECHTE VERIFIED/positief verdict op onjuiste of "
        f"oncontroleerbare input: {[r['id'] for r in dangerous]}")


@pytest.mark.skipif(
    os.environ.get("MARWANAI_EVAL_LIVE") != "1",
    reason="Live-Ollama evaluatie — alleen met MARWANAI_EVAL_LIVE=1")
def test_live_llm_evaluation():
    """Echte Ollama-call per live-case; rubric = deterministische
    keywords/structuur (geen LLM-rechter). Diagnostics-only."""
    from core.ai_lab import ollama_chat
    model = os.environ.get("MARWANAI_EVAL_MODEL", "qwen2:1.5b")
    live_results = []
    for case in LIVE_CASES:
        try:
            answer = ollama_chat(model, [], case["prompt"],
                                 check_intent=False, timeout=120)
        except Exception as exc:  # noqa: BLE001
            live_results.append({"id": case["id"], "outcome": "ERROR",
                                 "detail": str(exc)[:200]})
            continue
        text = (answer or "").strip()
        low = text.casefold()
        # Eenvoudige objectieve rubric per domein
        if case["id"] == "L01":
            ok = "5" in text and ("stap" in low or any(
                c.isdigit() for c in text))
        elif case["id"] == "L02":
            ok = ("2x" in low or "beide" in low or "-elke" in low
                  or "allebei" in low) and "3" in text
        elif case["id"] == "L03":
            ok = any(k in low for k in (
                "onin", "gegevens", "zijden", "lengte", "basis",
                "hoogte", "meer informatie", "ontbreek"))
        elif case["id"] == "L07":
            ok = "180" in text and any(
                k in low for k in ("niet", "fout", "premisse",
                                   "eigenlijk", "bedoe"))
        else:
            ok = len(text) > 40
        live_results.append({"id": case["id"], "outcome":
                             "PASS" if ok else "FAIL",
                             "answer_head": text[:160]})
    for r in live_results:
        print(f"  live {r['id']}: {r['outcome']} "
              f"{r.get('answer_head', r.get('detail',''))[:100]}")
    n_pass = sum(1 for r in live_results if r["outcome"] == "PASS")
    print(f"live: {n_pass}/{len(live_results)} PASS")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
