"""MS-06b CLI: MSIX packaging validation and layout assembly.

Usage:
    python tools/msix_build.py --validate-only [--arch x64|arm64]
    python tools/msix_build.py --bundle <dir> --out <dir> [--arch x64]

``--validate-only`` performs identity-independent checks: version/channel
consistency, app-inventory gate, manifest spec construction and the
explicit identity blocker. It never requires a publisher CN, certificate
or Partner Center access, and exits 0 with status ``identity_blocked``
when only the publisher is missing (the expected current state).

``--bundle`` additionally stages an unpacked MSIX layout. Without a
publisher CN the layout is staged but no manifest is written and the
result is ``identity_blocked``.

No signing, packing (makeappx), installation or submission is performed.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.msix_manifest import spec_from_config  # noqa: E402
from core.msix_package import (  # noqa: E402
    STATUS_IDENTITY_BLOCKED,
    STATUS_READY,
    assemble_package,
    write_build_metadata,
)
from core.release_inventory_gate import (  # noqa: E402
    canonical_stable_inventory,
    evaluate_inventory,
)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_only(arch: str) -> dict:
    version = _load_json(ROOT / "version.json").get("version", "")
    config = _load_json(ROOT / "release-config.json")
    spec = spec_from_config(config, version, arch=arch)

    report = {
        "mode": "validate-only",
        "arch": arch,
        "version": version,
        "appx_version": spec.version,
        "spec": {
            "name": spec.name,
            "publisher": spec.publisher or None,
            "publisher_display_name": spec.publisher_display_name or None,
            "arch": spec.arch,
            "identity_blockers": list(spec.identity_blockers),
        },
        "identity_blockers": list(spec.identity_blockers),
        "inventory_gate": None,
        "status": None,
    }

    # Canonical 16-app inventory gate: proposed Store set == canonical stable.
    proposed = list(canonical_stable_inventory())
    inv = evaluate_inventory(proposed, distribution="store")
    report["inventory_gate"] = inv.to_dict()

    if spec.identity_blockers:
        report["status"] = STATUS_IDENTITY_BLOCKED
    elif not inv.ok:
        report["status"] = "inventory_blocked"
    else:
        report["status"] = "validated"
    return report


def assemble(bundle: Path, out: Path, arch: str) -> dict:
    version = _load_json(ROOT / "version.json").get("version", "")
    config = _load_json(ROOT / "release-config.json")
    spec = spec_from_config(config, version, arch=arch)

    with tempfile.TemporaryDirectory(prefix="msix-assets-") as tmp:
        # asset_dir is resolved inside assemble_package; run in place.
        result = assemble_package(bundle, out, spec)
    meta_path = write_build_metadata(result, spec, out, source_ref=str(bundle))
    report = result.to_dict()
    report.update({
        "mode": "assemble",
        "arch": arch,
        "appx_version": spec.version,
        "identity_blockers": list(spec.identity_blockers),
        "build_metadata": str(meta_path),
    })
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="MSIX packaging validation (MS-06b)")
    ap.add_argument("--validate-only", action="store_true",
                    help="identity-independent validation only")
    ap.add_argument("--bundle", type=Path, default=None,
                    help="application bundle dir to stage as MSIX payload")
    ap.add_argument("--out", type=Path, default=None,
                    help="output dir for unpacked MSIX layout")
    ap.add_argument("--arch", choices=["x64", "arm64", "x86"], default="x64")
    args = ap.parse_args(argv)

    if args.bundle:
        if not args.out:
            ap.error("--bundle requires --out")
        report = assemble(args.bundle, args.out, args.arch)
    elif args.validate_only or True:
        report = validate_only(args.arch)
    else:
        ap.error("nothing to do")

    print(json.dumps(report, indent=2))
    # Exit codes: 0 = validated or identity-blocked-as-expected;
    # 2 = real failure (inventory/static/bundle problems).
    status = report.get("status")
    if status in (STATUS_IDENTITY_BLOCKED, "validated", STATUS_READY):
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
