"""Sign a MarwanaOS release manifest with Ed25519.

Usage (run OFFLINE on the signing machine — NEVER in the repository):

    python tools/sign_manifest.py --key path/to/private.key --manifest manifest.json

This tool:
  1. Reads the private Ed25519 key from a PEM file.
  2. Loads the unsigned manifest JSON.
  3. Computes the canonical JSON payload via updater.integrity
     (sorted keys, no existing signature) — the same canonicalization the
     client verifier uses.
  4. Signs the payload with Ed25519 and self-verifies before writing.
  5. Writes the signed manifest with an 'ed25519_signature' field.

The private key MUST NEVER be committed to the repository, included in a
release archive, or stored on a network-accessible machine.

Implementation lives in core/release_manifesting.py so the Release Manager
can reuse it as a library. Signing logic is unchanged: identical canonical
payload, identical signature field.
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.release_manifesting import (
    ManifestPipelineError,
    deserialize_manifest,
    load_signing_key,
    public_key_hex,
    sign_manifest_dict,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sign a MarwanaOS release manifest with Ed25519.")
    parser.add_argument("--key", required=True, help="Path to PEM-encoded Ed25519 private key.")
    parser.add_argument("--manifest", required=True, help="Path to unsigned manifest.json.")
    parser.add_argument("--output", default=None, help="Output path (default: overwrite input).")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        print(f"ERROR: Manifest not found: {manifest_path}", file=sys.stderr)
        sys.exit(1)

    try:
        manifest = deserialize_manifest(manifest_path.read_text(encoding="utf-8"))
        key = load_signing_key(args.key)
        signed = sign_manifest_dict(manifest, key)
    except ManifestPipelineError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    output_path = Path(args.output) if args.output else manifest_path
    import json
    output_path.write_text(json.dumps(signed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Manifest signed successfully: {output_path}")
    print(f"Signature: {signed['ed25519_signature']}")
    print(f"Public key: {public_key_hex(key)}")
    print("Verify this matches OFFICIAL_RELEASE_PUBLIC_KEY in updater/integrity.py")


if __name__ == "__main__":
    main()
