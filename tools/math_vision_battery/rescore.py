"""G2.6 — rescore battery answers with LaTeX-aware normalization.

The runner's `norm()` misses `\frac{a}{b}` / `\dfrac` forms, so correct
LaTeX answers score as missing tokens (e.g. breuk05 `-\frac{5}{6}`).
This script re-scores every stored answer with an extended normalizer and
writes results_rescored.jsonl + a diff summary. Original verdicts are
preserved in results.jsonl — nothing is overwritten.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results.jsonl"
RESCORED = HERE / "results_rescored.jsonl"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace("²", "^2").replace("³", "^3")
    # \frac{a}{b}, \dfrac, \tfrac -> a/b  (nested one level is enough here)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = re.sub(r"\$", " ", s)
    s = re.sub(r"\s*=\s*", "=", s)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\s*\^\s*", "^", s)
    return re.sub(r"\s+", " ", s).strip()


def score(case, answer, has_uncertainty):
    a_norm = norm(answer)
    found, missing = [], []
    for token in case["must_contain"]:
        t = norm(token)
        (found if t in a_norm else missing).append(token)
    total = len(case["must_contain"])
    coverage = (len(found) / total) if total else 1.0
    asks = bool(re.search(
        r"(onduidelijk|onleesbaar|scherper|duidelijker|kan niet|"
        r"niet met zekerheid|slechts|gedeeltelijk)", answer or "",
        re.IGNORECASE))
    forbidden = [t for t in case["must_not_contain"] if norm(t) in a_norm]
    if case["uncertainty_expected"]:
        verdict = "PASS" if (has_uncertainty or asks) else "FAIL"
        basis = "uncertainty" if has_uncertainty else (
            "clarification" if asks else "confident")
    elif case.get("anyof"):
        verdict = "PASS" if found else "FAIL"
        basis = "anyof"
    else:
        verdict = "PASS" if not missing else (
            "PARTIAL" if coverage >= 0.5 else "FAIL")
        basis = f"coverage={coverage:.2f}"
    if forbidden:
        verdict, basis = "FAIL", basis + f" forbidden={forbidden}"
    return verdict, basis, found, missing, round(coverage, 3)


def main():
    cases = {c["id"]: c for c in json.loads(
        (HERE / "cases.json").read_text(encoding="utf-8"))}
    rows = [json.loads(l) for l in RESULTS.read_text(
        encoding="utf-8").splitlines() if l.strip()]
    out = []
    changes = []
    for r in rows:
        case = cases[r["id"]]
        # recompute uncertainty with the FIXED analyzer (negation guard)
        sys.path.insert(0, str(HERE.parents[1]))
        from core import ai_math_vision as mv
        analysis = mv.analyze_response(r.get("answer") or "")
        verdict, basis, found, missing, cov = score(
            case, r.get("answer") or "", analysis.has_uncertainty)
        rec = dict(r)
        rec.update({"rescored_verdict": verdict, "rescore_basis": basis,
                    "rescored_found": found, "rescored_missing": missing,
                    "rescored_coverage": cov,
                    "rescored_uncertainty": analysis.has_uncertainty})
        out.append(rec)
        if verdict != r.get("verdict"):
            changes.append((r["id"], r.get("verdict"), verdict,
                            r.get("missing"), missing))
    RESCORED.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out),
        encoding="utf-8")
    print(f"{len(out)} rescored -> {RESCORED}")
    print(f"{len(changes)} verdict changes:")
    for cid, old, new, om, nm in changes:
        print(f"  {cid}: {old} -> {new}  (missing {om} -> {nm})")


if __name__ == "__main__":
    main()
