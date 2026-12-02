"""Tamper-evident hash-chained audit log for the MarwanaOS Owner Console.

Phase A of MarwanaOS Connected (local-only). Complements the legacy
``owner_audit.json`` list — which is kept unchanged for compatibility —
with an append-only, hash-chained, monthly-rotated event log.

Layout (derived from the owner audit file location so existing test
monkeypatching of ``core.owner_auth.AUDIT_LOG_FILE`` also redirects the
chain):

    <security>/audit_chain/
        owner_audit_YYYY-MM.jsonl     # one JSON object per line
        state.json                    # {last_seq, last_hash, current_file}

Each entry:

    {"seq": int, "ts": iso, "event": str, "actor": str,
     "details": str, "success": bool, "prev_hash": hex, "hash": hex}

``hash`` is SHA-256 over the canonical JSON (sorted keys, compact
separators, UTF-8) of the entry *without* the ``hash`` field.
``prev_hash`` links to the previous entry's hash; the first entry links
to ``GENESIS_HASH``. The chain continues across monthly file rotations.

SECURITY LIMITATION — read before relying on this:

A hash chain provides *tamper-evidence* against casual modification,
truncation and reordering of entries. It does NOT protect against an
attacker who rewrites the entire chain *and* ``state.json`` consistently,
or who has write access to the security directory in general. Real
assurance requires external or signed checkpoints (e.g. periodically
exporting the head hash to a location the attacker cannot rewrite, or
signing checkpoints with the owner key). That is intentionally out of
scope for Phase A — see docs/connected/SECURITY_AND_PRIVACY.md §5.

No secrets, passwords, tokens, password hashes, private messages or
document content may ever be written here. ``append_event`` sanitizes
``details`` defensively, but callers must still never pass secrets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Iterator

from core.logger import get_logger

logger = get_logger("AuditChain")

CHAIN_DIR_NAME = "audit_chain"
STATE_FILE_NAME = "state.json"
FILE_PREFIX = "owner_audit_"
MAX_DETAIL_LEN = 500

GENESIS_HASH = hashlib.sha256(b"MARWANAOS-OWNER-AUDIT-V2").hexdigest()

_lock = threading.RLock()

# Redact anything that looks like a secret assignment or long token.
_SECRET_ASSIGN_RE = re.compile(
    r"(?i)\b(token|secret|password|passphrase|hash|salt|key)"
    r"([\"'\s]*[:=][\"'\s]*)([^\s,;\"']{4,})"
)
_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")


def _sanitize_details(details: Any) -> str:
    """Best-effort secret scrubber. Callers must still not pass secrets."""
    text = str(details)
    text = _SECRET_ASSIGN_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    text = _LONG_HEX_RE.sub("<redacted>", text)
    if len(text) > MAX_DETAIL_LEN:
        text = text[: MAX_DETAIL_LEN - 1] + "…"
    return text


def _chain_dir(audit_file: str | Path) -> Path:
    return Path(audit_file).resolve().parent / CHAIN_DIR_NAME


def _state_path(chain_dir: Path) -> Path:
    return chain_dir / STATE_FILE_NAME


def _month_filename(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"{FILE_PREFIX}{now.year:04d}-{now.month:02d}.jsonl"


def _canonical(obj: dict[str, Any]) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


# Keys exempt from the entry hash. "hash" is the digest itself; "_file" is
# injected by iter_entries at read time and never exists in stored lines.
# Synthetic unparseable-line records ("_parse_error"/"_raw") are never
# hashed, so they need no exemption — and any "_" field found in a stored
# line is flagged by validate_chain.
_HASH_EXEMPT_KEYS = frozenset({"hash", "_file"})


def _entry_hash(entry: dict[str, Any]) -> str:
    payload = {k: v for k, v in entry.items() if k not in _HASH_EXEMPT_KEYS}
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _read_state(chain_dir: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(_state_path(chain_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_state(chain_dir: Path, state: dict[str, Any]) -> None:
    from core.storage import atomic_write
    atomic_write(_state_path(chain_dir), json.dumps(state, indent=2))


def _last_entry_of_file(path: Path) -> dict[str, Any] | None:
    """Return the last valid JSONL entry of a file, or None."""
    try:
        last = None
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            last = obj
                    except json.JSONDecodeError:
                        continue
        return last
    except OSError:
        return None


def _state_fields_valid(state: dict[str, Any]) -> bool:
    """True when state.json fields have the expected types.

    A parseable but malformed state file must not silently disable the
    chain: callers fall back to ``_recover_state`` which rebuilds the
    head from the actual chain files.
    """
    try:
        int(state.get("last_seq", 0))
    except (TypeError, ValueError):
        return False
    # last_hash must be a real digest string — a missing/null hash would
    # silently restart the chain at genesis and break prev_hash linkage.
    if not isinstance(state.get("last_hash"), str) or not state["last_hash"]:
        return False
    current_file = state.get("current_file")
    if current_file is not None and not isinstance(current_file, str):
        return False
    return True


def _recover_state(chain_dir: Path) -> dict[str, Any]:
    """Rebuild state.json from the chain files when it is missing/corrupt.

    Scans monthly files in name order (YYYY-MM sorts chronologically) and
    trusts the last parseable entry. If nothing is found the chain restarts
    at seq 1 with the genesis hash.
    """
    last_seq = 0
    last_hash = GENESIS_HASH
    current_file = None
    try:
        files = sorted(chain_dir.glob(f"{FILE_PREFIX}*.jsonl"))
    except OSError:
        files = []
    for path in files:
        entry = _last_entry_of_file(path)
        if entry is None:
            continue
        try:
            last_seq = int(entry.get("seq", last_seq))
        except (TypeError, ValueError):
            pass
        last_hash = str(entry.get("hash") or last_hash)
        current_file = path.name
    return {
        "last_seq": last_seq,
        "last_hash": last_hash,
        "current_file": current_file,
    }


def append_event(
    audit_file: str | Path,
    action: str,
    details: str = "",
    success: bool = True,
    actor: str = "owner",
) -> bool:
    """Append one hash-chained audit event. Returns True on success.

    Never raises — audit failure must not break the caller — but logs the
    error. The v1 ``owner_audit.json`` write remains the primary record;
    this chain is the tamper-evident companion.
    """
    try:
        now = datetime.now()
        chain_dir = _chain_dir(audit_file)
        chain_dir.mkdir(parents=True, exist_ok=True)

        with _lock:
            state = _read_state(chain_dir)
            if state is None or not _state_fields_valid(state):
                # Missing, unparseable or malformed state: rebuild the head
                # from the real chain files. Never fabricate — recovery only
                # trusts entries that exist on disk.
                state = _recover_state(chain_dir)

            seq = int(state.get("last_seq", 0)) + 1
            prev_hash = str(state.get("last_hash") or GENESIS_HASH)
            month_file = _month_filename(now)

            entry: dict[str, Any] = {
                "seq": seq,
                "ts": now.isoformat(),
                "event": str(action),
                "actor": str(actor),
                "details": _sanitize_details(details),
                "success": bool(success),
                "prev_hash": prev_hash,
            }
            entry["hash"] = _entry_hash(entry)

            target = chain_dir / month_file
            line = json.dumps(entry, ensure_ascii=False) + "\n"
            # Append is atomic enough for a single small line; fsync for
            # durability parity with core.storage.atomic_write.
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())

            _write_state(chain_dir, {
                "last_seq": seq,
                "last_hash": entry["hash"],
                "current_file": month_file,
            })
        return True
    except Exception as err:  # never break the caller
        logger.error("Audit chain append failed: %s", err)
        return False


def iter_entries(audit_file: str | Path) -> Iterator[dict[str, Any]]:
    """Yield all chain entries across monthly files in order."""
    chain_dir = _chain_dir(audit_file)
    try:
        files = sorted(chain_dir.glob(f"{FILE_PREFIX}*.jsonl"))
    except OSError:
        return
    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        yield {"_parse_error": True, "_raw": line[:200],
                               "_file": path.name}
                        continue
                    if isinstance(obj, dict):
                        obj["_file"] = path.name
                        yield obj
        except OSError:
            continue


@dataclass
class ChainReport:
    ok: bool
    entries: int = 0
    files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    first_seq: int | None = None
    last_seq: int | None = None
    last_hash: str = ""

    def render(self) -> str:
        lines = []
        for e in self.errors[:10]:
            lines.append(f"  [FAIL] {e}")
        if self.ok:
            lines.append(
                f"  [ ok ] Chain intact: {self.entries} entries "
                f"(seq {self.first_seq}..{self.last_seq}).")
        return "\n".join(lines) if lines else "  [ ok ] Chain intact (empty)."


def validate_chain(audit_file: str | Path) -> ChainReport:
    """Verify sequence ordering, prev_hash linkage and entry hashes.

    Detects: unparseable lines, missing entries (seq gaps), reordered
    entries, modified content (hash mismatch) and broken links.
    Does NOT detect a fully rewritten chain+state (see module docstring).
    """
    report = ChainReport(ok=True)
    chain_dir = _chain_dir(audit_file)
    try:
        report.files = sorted(p.name for p in chain_dir.glob(f"{FILE_PREFIX}*.jsonl"))
    except OSError:
        report.files = []

    expected_seq = 1
    prev_entry_hash = GENESIS_HASH

    for entry in iter_entries(audit_file):
        report.entries += 1

        if entry.get("_parse_error"):
            report.ok = False
            report.errors.append(
                f"Unparseable line in {entry.get('_file')}: {entry.get('_raw')}")
            continue

        seq = entry.get("seq")
        try:
            seq_int = int(seq)
        except (TypeError, ValueError):
            report.ok = False
            report.errors.append(f"Entry #{report.entries} has invalid seq: {seq!r}")
            continue

        # Stored entries must not carry unexpected internal "_" fields.
        # "_file" is the only key iter_entries injects onto real records;
        # "_parse_error"/"_raw" exist solely on synthetic records handled
        # above, so any other "_" key here came from the stored line.
        unexpected = sorted(
            k for k in entry
            if str(k).startswith("_") and k != "_file"
        )
        if unexpected:
            report.ok = False
            report.errors.append(
                f"Unexpected internal field(s) {unexpected} at seq {seq_int} "
                f"in {entry.get('_file')} (entry was modified after writing).")

        if seq_int != expected_seq:
            report.ok = False
            report.errors.append(
                f"Sequence break at {entry.get('_file')}: expected seq "
                f"{expected_seq}, found {seq_int} (missing or reordered entries).")
        expected_seq = seq_int + 1

        prev = str(entry.get("prev_hash") or "")
        if prev != prev_entry_hash:
            report.ok = False
            report.errors.append(
                f"prev_hash mismatch at seq {seq_int} in {entry.get('_file')} "
                "(entry removed, reordered or chain rewritten).")

        stored = str(entry.get("hash") or "")
        computed = _entry_hash(entry)
        if stored != computed:
            report.ok = False
            report.errors.append(
                f"Hash mismatch at seq {seq_int} in {entry.get('_file')} "
                "(entry content modified after writing).")

        if report.first_seq is None:
            report.first_seq = seq_int
        report.last_seq = seq_int
        report.last_hash = stored or computed
        prev_entry_hash = stored or computed

    # state.json consistency (informational, not fatal if files verify)
    state = _read_state(chain_dir)
    if state is not None and report.entries:
        try:
            if int(state.get("last_seq", -1)) != (report.last_seq or 0):
                report.errors.append(
                    "state.json last_seq does not match chain head "
                    "(state file altered or chain truncated).")
                report.ok = False
            if str(state.get("last_hash") or "") != report.last_hash:
                report.errors.append(
                    "state.json last_hash does not match chain head.")
                report.ok = False
        except (TypeError, ValueError):
            report.errors.append("state.json is malformed.")
            report.ok = False

    return report


def get_status(audit_file: str | Path) -> dict[str, Any]:
    """Quick status snapshot for dashboards. Never raises."""
    try:
        report = validate_chain(audit_file)
        return {
            "ok": report.ok,
            "entries": report.entries,
            "files": report.files,
            "errors": report.errors[:5],
            "last_seq": report.last_seq,
            "error_count": len(report.errors),
        }
    except Exception as err:
        return {"ok": False, "entries": 0, "files": [],
                "errors": [f"status check failed: {err}"],
                "last_seq": None, "error_count": 1}
