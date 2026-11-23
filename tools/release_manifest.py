"""Generate an unsigned MarwanaOS release manifest (updater_manifest.json).

This produces the manifest that is LATER signed offline with
tools/sign_manifest.py using the official Ed25519 private key. The private
key is never needed for this step and must never be stored in the repository,
a build, or CI secrets.

Usage (from the repository root, after the release ZIP exists):

    python tools/release_manifest.py \
        --asset release/MarwanaOS-1.0.0-beta.1-win-x64.zip \
        --architecture x64 \
        --download-base-url https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.1/ \
        --channel beta \
        --output updater_manifest.json

Then sign it OFFLINE:

    python tools/sign_manifest.py --key <offline-private-key.pem> --manifest updater_manifest.json

The signed manifest is committed to the default branch; the updater fetches it
from raw.githubusercontent.com. Release assets must already be published at
the --download-base-url when users receive the update notification.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

SHA256_CHUNK = 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(SHA256_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate an unsigned MarwanaOS updater manifest.")
    parser.add_argument("--version", default=None, help="Release version (default: version.json).")
    parser.add_argument("--channel", choices=["beta", "stable"], default="beta")
    parser.add_argument("--asset", action="append", required=True,
                        help="Path to a release asset ZIP. Repeat for multiple architectures.")
    parser.add_argument("--architecture", action="append", default=None,
                        help="Architecture per --asset, in the same order (default: x64).")
    parser.add_argument("--download-base-url", required=True,
                        help="Public base URL where assets will be downloadable (must end with /).")
    parser.add_argument("--release-notes", default="",
                        help="Release notes text shown to users in the update dialog.")
    parser.add_argument("--release-notes-file", default=None,
                        help="Path to a file containing release notes (overrides --release-notes).")
    parser.add_argument("--minimum-version", default=None,
                        help="Optional minimum installed version required for this update.")
    parser.add_argument("--output", default="updater_manifest.json")
    args = parser.parse_args()

    if args.version:
        version = args.version.strip()
    else:
        version_file = Path("version.json")
        if not version_file.is_file():
            print("ERROR: version.json not found and --version not given.", file=sys.stderr)
            sys.exit(1)
        version = json.loads(version_file.read_text(encoding="utf-8"))["version"].strip()

    architectures = args.architecture or ["x64"] * len(args.asset)
    if len(architectures) != len(args.asset):
        print("ERROR: --architecture count must match --asset count.", file=sys.stderr)
        sys.exit(1)

    base_url = args.download_base_url if args.download_base_url.endswith("/") else args.download_base_url + "/"
    if not base_url.startswith("https://"):
        print("ERROR: --download-base-url must use HTTPS.", file=sys.stderr)
        sys.exit(1)

    notes = args.release_notes
    if args.release_notes_file:
        notes = Path(args.release_notes_file).read_text(encoding="utf-8")

    assets = []
    for asset_path, architecture in zip(args.asset, architectures):
        path = Path(asset_path)
        if not path.is_file():
            print(f"ERROR: Asset not found: {path}", file=sys.stderr)
            sys.exit(1)
        filename = path.name
        assets.append({
            "architecture": architecture,
            "url": base_url + filename,
            "sha256": sha256_file(path),
            "filename": filename,
        })
        print(f"  {architecture}: {filename}  sha256={assets[-1]['sha256'][:16]}…")

    manifest = {
        "version": version,
        "channel": args.channel,
        "release_notes": notes,
        "assets": assets,
    }
    if args.minimum_version:
        manifest["minimum_version"] = args.minimum_version

    out = Path(args.output)
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote unsigned manifest: {out}")
    print("Next: sign OFFLINE with tools/sign_manifest.py, then commit to the default branch.")


if __name__ == "__main__":
    main()
