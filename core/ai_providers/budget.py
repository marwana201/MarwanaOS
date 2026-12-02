"""Cloud cost & quota guards (G3.2).

Fail-closed by design: with the default config (monthly budget 0.0)
cloud requests are refused before any network I/O. Limits live in
``config["ai"]``; the usage ledger is a plain local JSON file — it
stores token counts and *estimated* cost, never request content.

Unknown token usage is recorded as ``unpriced`` — never silently as
zero cost.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from core.config import load_config

# Serialises every read-modify-write of the usage ledger and the
# in-memory reservation table. The app is single-process; this makes
# concurrent chat requests safe within it.
_LOCK = threading.Lock()

# Reservations: token -> {"day": iso, "month": "YYYY-MM",
#                        "est_cost_usd": float, "ts": float}
# A reservation is created BEFORE the request leaves the machine and
# settled exactly once afterwards — retries share one reservation, so a
# logical user request can never double-count.
_pending: dict = {}
_PENDING_TTL_S = 3600.0

# Indicative USD-per-1M-token prices. These are ESTIMATES for budget
# guarding only — the UI must present them as indicative, never as an
# official Google price list.
DEFAULT_PRICE_IN_PER_MTOK = 0.10   # ~flash-lite class
DEFAULT_PRICE_OUT_PER_MTOK = 0.40


def _usage_path() -> Path:
    override = os.environ.get("MARWANAOS_DATA_DIR")
    base = Path(override) if override else Path(
        os.environ.get("LOCALAPPDATA", "") or ".") / "MarwanaOS"
    return base / "cloud_usage.json"


def _today() -> str:
    return datetime.now(timezone.utc).astimezone().date().isoformat()


def _month() -> str:
    return _today()[:7]


def _load() -> dict:
    try:
        data = json.loads(_usage_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"days": {}, "month": _month()}


def _save(data: dict) -> None:
    try:
        p = _usage_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass  # bookkeeping must never break a request path


def _ai() -> dict:
    try:
        return load_config().get("ai", {}) or {}
    except Exception:
        return {}


def limits() -> dict:
    ai = _ai()
    return {
        "max_tokens_per_request": int(ai.get(
            "cloud_max_tokens_per_request", 1024) or 1024),
        "daily_request_limit": int(ai.get(
            "cloud_daily_request_limit", 50) or 50),
        "monthly_budget_usd": float(ai.get(
            "cloud_monthly_budget_usd", 0.0) or 0.0),
        "price_in_per_mtok": float(ai.get(
            "cloud_price_in_per_mtok", DEFAULT_PRICE_IN_PER_MTOK)
            or DEFAULT_PRICE_IN_PER_MTOK),
        "price_out_per_mtok": float(ai.get(
            "cloud_price_out_per_mtok", DEFAULT_PRICE_OUT_PER_MTOK)
            or DEFAULT_PRICE_OUT_PER_MTOK),
    }


def _estimate_cost(tokens_in: int | None, tokens_out: int | None,
                   lim: dict) -> float | None:
    """None when token counts are unknown — unknown is NOT zero."""
    if tokens_in is None or tokens_out is None:
        return None
    return round(
        tokens_in / 1e6 * lim["price_in_per_mtok"]
        + tokens_out / 1e6 * lim["price_out_per_mtok"], 6)


def _month_cost(data: dict, lim: dict) -> tuple[float, int]:
    """(known_cost_usd, unpriced_request_count) for the current month."""
    cost = 0.0
    unpriced = 0
    prefix = _month() + "-"
    for day, rec in (data.get("days") or {}).items():
        if not str(day).startswith(prefix):
            continue
        unpriced += int(rec.get("unpriced", 0) or 0)
        c = rec.get("cost_usd")
        if c is None:
            unpriced += int(rec.get("requests", 0) or 0)
        else:
            cost += float(c)
    return round(cost, 6), unpriced


def check_request(max_tokens: int | None = None) -> tuple[bool, str]:
    """Fail-closed guard evaluated BEFORE any cloud request is sent.

    Returns (allowed, user-safe reason). Reason is '' when allowed.
    """
    lim = limits()
    data = _load()
    today = _today()
    day = data["days"].get(today) or {"requests": 0, "tokens_in": 0,
                                      "tokens_out": 0, "cost_usd": 0.0,
                                      "unpriced": 0}
    if int(day.get("requests", 0) or 0) >= lim["daily_request_limit"]:
        return False, ("Dagelijkse cloud-limiet bereikt "
                       f"({lim['daily_request_limit']} requests).")
    month_cost, _unpriced = _month_cost(data, lim)
    budget = lim["monthly_budget_usd"]
    if budget <= 0:
        return False, ("Cloud-budget staat op 0 — cloudProcessing is "
                       "uit Tot de limiet in Settings wordt verhoogd.")
    if month_cost >= budget:
        return False, (f"Maandelijkse cloud-budget bereikt "
                       f"(${budget:.2f}).")
    return True, ""


def effective_max_tokens(requested: int | None) -> int | None:
    lim = limits()["max_tokens_per_request"]
    if requested is None:
        return lim
    return min(int(requested), lim)


def _pending_for(day: str, month: str) -> list:
    """Live reservations for a day/month; stale entries are dropped."""
    now = time.time()
    live = []
    for token, rec in list(_pending.items()):
        if now - float(rec.get("ts", 0)) > _PENDING_TTL_S:
            _pending.pop(token, None)
            continue
        if rec.get("day") == day and rec.get("month") == month:
            live.append((token, rec))
    return live


def _record_into(data: dict, usage: dict | None,
                 count_request: bool = True) -> None:
    """Shared ledger update — caller must hold ``_LOCK``."""
    lim = limits()
    today = _today()
    if data.get("month") != _month():
        data.clear()
        data.update({"days": {}, "month": _month()})
    day = data["days"].setdefault(
        today, {"requests": 0, "tokens_in": 0, "tokens_out": 0,
                "cost_usd": 0.0, "unpriced": 0})
    if count_request:
        day["requests"] = int(day.get("requests", 0) or 0) + 1
    tin = tout = None
    if usage:
        tin = (usage.get("prompt_tokens")
               or usage.get("promptTokenCount"))
        tout = (usage.get("candidates_tokens")
                or usage.get("candidatesTokenCount")
                or usage.get("total_tokens")
                or usage.get("totalTokenCount"))
    if tin is None and tout is None:
        day["unpriced"] = int(day.get("unpriced", 0) or 0) + 1
        return data
    tin = int(tin or 0)
    tout = int(tout or 0)
    day["tokens_in"] = int(day.get("tokens_in", 0) or 0) + tin
    day["tokens_out"] = int(day.get("tokens_out", 0) or 0) + tout
    cost = _estimate_cost(tin, tout, lim)
    if cost is None:
        day["unpriced"] = int(day.get("unpriced", 0) or 0) + 1
    else:
        day["cost_usd"] = round(float(day.get("cost_usd", 0.0) or 0.0)
                                + cost, 6)
    return data


def record_usage(provider: str, model: str,
                 usage: dict | None) -> None:
    """Append one request's usage (legacy/direct path).

    ``usage`` may be None (unknown) — that is recorded as unpriced,
    never as zero cost. For router-driven requests prefer
    ``settle_request`` so retries cannot double-count.
    """
    with _LOCK:
        data = _load()
        data = _record_into(data, usage) or data
        _save(data)


def _estimate_pending_cost(max_tokens: int | None, lim: dict) -> float:
    """Conservative worst-case estimate for an in-flight request:
    the output cap priced at BOTH directions (input is unknown, so we
    assume it can be as large as the output budget)."""
    mtok = 1e6
    out = float(max_tokens or lim["max_tokens_per_request"])
    return round(out / mtok * (lim["price_in_per_mtok"]
                               + lim["price_out_per_mtok"]), 6)


def reserve_request(max_tokens: int | None = None
                    ) -> tuple[bool, str, str | None]:
    """Atomically reserve one cloud request slot BEFORE network I/O.

    Returns ``(allowed, reason, reservation_token)``. The token must be
    passed to ``settle_request`` (request happened — possibly with
    unknown usage) or ``release_request`` (nothing was ever sent).
    Retries of the same logical request reuse the SAME token.
    """
    lim = limits()
    with _LOCK:
        data = _load()
        today, month = _today(), _month()
        day = data["days"].get(today) or {}
        pending_today = _pending_for(today, month)
        if int(day.get("requests", 0) or 0) + len(pending_today) \
                >= lim["daily_request_limit"]:
            return False, ("Dagelijkse cloud-limiet bereikt "
                           f"({lim['daily_request_limit']} requests)."), None
        month_cost, _u = _month_cost(data, lim)
        budget_usd = lim["monthly_budget_usd"]
        if budget_usd <= 0:
            return False, ("Cloud-budget staat op 0 — cloudProcessing "
                           "is uit Tot de limiet in Settings wordt "
                           "verhoogd."), None
        pending_cost = sum(float(r.get("est_cost_usd", 0) or 0)
                           for _t, r in pending_today)
        est = _estimate_pending_cost(max_tokens, lim)
        if month_cost + pending_cost + est > budget_usd:
            return False, (f"Maandelijkse cloud-budget bereikt "
                           f"(${budget_usd:.2f})."), None
        token = f"{time.time_ns()}-{len(_pending)}"
        _pending[token] = {"day": today, "month": month,
                           "est_cost_usd": est, "ts": time.time()}
        return True, "", token


def reservation_open(token: str | None) -> bool:
    if not token:
        return False
    with _LOCK:
        rec = _pending.get(token)
        if rec is None:
            return False
        if time.time() - float(rec.get("ts", 0)) > _PENDING_TTL_S:
            _pending.pop(token, None)
            return False
        return True


def settle_request(token: str | None, usage: dict | None) -> None:
    """Close a reservation exactly once.

    ``usage=None`` records the request as unpriced — the conservative
    choice for timeouts and mid-stream failures where the provider may
    still have billed tokens we never saw.
    """
    if not token:
        return
    with _LOCK:
        rec = _pending.pop(token, None)
        if rec is None:
            return  # already settled/released — never double-count
        data = _load()
        data = _record_into(data, usage) or data
        _save(data)


def release_request(token: str | None) -> None:
    """Cancel a reservation for a request that never reached the wire
    (consent/key/config gates, build errors). No usage is recorded."""
    if not token:
        return
    with _LOCK:
        _pending.pop(token, None)


def usage_summary() -> dict:
    """UI-safe summary: counts and cost only, no content."""
    data = _load()
    lim = limits()
    today = data["days"].get(_today()) or {}
    month_cost, unpriced = _month_cost(data, lim)
    return {
        "today_requests": int(today.get("requests", 0) or 0),
        "today_tokens_in": int(today.get("tokens_in", 0) or 0),
        "today_tokens_out": int(today.get("tokens_out", 0) or 0),
        "month_cost_usd": month_cost,
        "month_unpriced_requests": unpriced,
        "daily_limit": lim["daily_request_limit"],
        "monthly_budget_usd": lim["monthly_budget_usd"],
        "max_tokens_per_request": lim["max_tokens_per_request"],
        "price_note": "Indicatieve schatting, geen officiële Google-prijs.",
    }


__all__ = [
    "check_request", "effective_max_tokens", "record_usage",
    "reserve_request", "settle_request", "release_request",
    "reservation_open", "usage_summary", "limits",
    "DEFAULT_PRICE_IN_PER_MTOK", "DEFAULT_PRICE_OUT_PER_MTOK",
]
