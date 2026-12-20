"""MS-06b: safe store-migration executor (copy / verify / rollback).

Implements the MS-03-validated copy-then-verify pattern as a reusable,
deterministic module. It operates ONLY on explicitly supplied source and
destination roots — typically synthetic test trees. It refuses to touch
the real ``%LOCALAPPDATA%\\MarwanaOS`` user data directory unless the
caller passes ``allow_user_data_dir=True``, which production code must
never do without a dedicated owner-authorized migration flow.

DPAPI blobs and WebView2 profiles are copied byte-for-byte; nothing is
decrypted. The source tree is never modified. On any verification
failure the partial destination is removed (rollback) and the source is
reported intact.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

REAL_DATA_DIRNAME = "MarwanaOS"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inventory(root: Path) -> dict[str, str]:
    inv = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            inv[str(p.relative_to(root)).replace("\\", "/")] = _sha256(p)
    return inv


def _is_real_user_data_dir(path: Path) -> bool:
    try:
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        return path.resolve() == (local / REAL_DATA_DIRNAME).resolve()
    except Exception:
        return False


@dataclass
class MigrationResult:
    status: str  # "completed" | "preflight_failed" | "verify_failed"
    files_copied: int = 0
    bytes_copied: int = 0
    mismatches: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    dst_removed_on_rollback: bool = False
    src_preserved: bool = True

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "files_copied": self.files_copied,
            "bytes_copied": self.bytes_copied,
            "mismatch_count": len(self.mismatches),
            "blockers": self.blockers,
            "dst_removed_on_rollback": self.dst_removed_on_rollback,
            "src_preserved": self.src_preserved,
        }


def run_copy_verify_migration(
    src_root: Path,
    dst_root: Path,
    *,
    allow_user_data_dir: bool = False,
    preserve_empty_dirs: bool = True,
) -> MigrationResult:
    """Copy ``src_root`` to ``dst_root`` then verify SHA-256 per file.

    Preflight: source must exist and be a directory; destination must not
    already exist (no merge, no overwrite of user data). Copy, then
    verify every file checksum. Any mismatch triggers rollback of the
    destination tree.
    """
    result = MigrationResult(status="preflight_failed")
    src_root = Path(src_root)
    dst_root = Path(dst_root)

    if not src_root.is_dir():
        result.blockers.append(f"SRC-MISSING: {src_root}")
        return result
    if _is_real_user_data_dir(src_root) and not allow_user_data_dir:
        result.blockers.append(
            "SRC-IS-REAL-USER-DATA: refusing to migrate "
            "%LOCALAPPDATA%\\MarwanaOS without explicit authorization")
        return result
    if dst_root.exists():
        result.blockers.append(
            f"DST-EXISTS: refusing to overwrite {dst_root}")
        return result

    # Preflight inventory (source checksums before copy).
    src_inv = _inventory(src_root)
    if not src_inv:
        result.blockers.append("SRC-EMPTY: no files to migrate")
        return result

    # Copy phase.
    dst_root.mkdir(parents=True)
    copied = 0
    total_bytes = 0
    try:
        for rel, digest in src_inv.items():
            s = src_root / rel
            d = dst_root / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
            copied += 1
            total_bytes += s.stat().st_size
        if preserve_empty_dirs:
            for p in sorted(src_root.rglob("*")):
                if p.is_dir():
                    (dst_root / p.relative_to(src_root)).mkdir(
                        parents=True, exist_ok=True)
    except Exception as exc:  # copy failure -> rollback
        result.status = "verify_failed"
        result.blockers.append(f"COPY-ERROR: {exc}")
        shutil.rmtree(dst_root, ignore_errors=True)
        result.dst_removed_on_rollback = True
        return result

    # Verify phase.
    dst_inv = _inventory(dst_root)
    result.mismatches = [
        rel for rel, digest in src_inv.items()
        if dst_inv.get(rel) != digest
    ]
    result.files_copied = copied
    result.bytes_copied = total_bytes

    if result.mismatches:
        result.status = "verify_failed"
        shutil.rmtree(dst_root, ignore_errors=True)
        result.dst_removed_on_rollback = True
        return result

    result.status = "completed"
    return result
