"""Sign a MarwanaOS release manifest with Ed25519.

Usage (run OFFLINE on the signing machine — NEVER in the repository):

    python tools/sign_manifest.py --key path/to/private.key --manifest manifest.json

This tool:
  1. Reads the private Ed25519 key from a PEM file.
  2. Loads the unsigned manifest JSON.
  3. Computes a canonical JSON payload (sorted keys, no existing signature).
  4. Signs the payload with Ed25519.
  5. Writes the signed manifest with an 'ed25519_signature' field.

The private key MUST NEVER be committed to the repository, included in a
release archive, or stored on a network-accessible machine.

To generate a keypair for the first time:

    python -c "
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives import serialization
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    with open('marwanaos_release.key', 'wb') as f:
        f.write(priv.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    print('Public key (hex):', pub.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw).hex())
    print('Update OFFICIAL_RELEASE_PUBLIC_KEY in updater/integrity.py with the hex above.')
    print('Store marwanaos_release.key SECURELY OFFLINE. Never commit it.')
    "
"""

import argparse
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Sign a MarwanaOS release manifest with Ed25519.")
    parser.add_argument("--key", required=True, help="Path to PEM-encoded Ed25519 private key.")
    parser.add_argument("--manifest", required=True, help="Path to unsigned manifest.json.")
    parser.add_argument("--output", default=None, help="Output path (default: overwrite input).")
    args = parser.parse_args()

    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        print("ERROR: 'cryptography' package is required. Install with: pip install cryptography", file=sys.stderr)
        sys.exit(1)

    key_path = Path(args.key)
    if not key_path.is_file():
        print(f"ERROR: Private key not found: {key_path}", file=sys.stderr)
        sys.exit(1)

    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        print(f"ERROR: Manifest not found: {manifest_path}", file=sys.stderr)
        sys.exit(1)

    # Load private key
    private_key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(private_key, ed25519.Ed25519PrivateKey):
        print("ERROR: Key is not an Ed25519 private key.", file=sys.stderr)
        sys.exit(1)

    # Load manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Remove any existing signature
    manifest.pop("ed25519_signature", None)
    manifest.pop("signature", None)

    # Canonical payload
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")

    # Sign
    signature = private_key.sign(payload)
    manifest["ed25519_signature"] = signature.hex()

    # Verify before writing
    public_key = private_key.public_key()
    public_key.verify(signature, payload)

    # Write
    output_path = Path(args.output) if args.output else manifest_path
    output_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    pub_hex = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    print(f"Manifest signed successfully: {output_path}")
    print(f"Signature: {manifest['ed25519_signature']}")
    print(f"Public key: {pub_hex}")
    print(f"Verify this matches OFFICIAL_RELEASE_PUBLIC_KEY in updater/integrity.py")


if __name__ == "__main__":
    main()
