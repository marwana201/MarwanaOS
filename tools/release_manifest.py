"""Generate an unsigned MarwanaOS release manifest (updater_manifest.json).

This produces the manifest that is LATER signed offline with
tools/sign_manifest.py using the official Ed25519 private key. The private
key is never needed for this step and must never be stored in the repository,
a build, or CI secrets.

Usage (from the repository root, after the release ZIP exists):

    python tools/release_manifest.py \
        --asset release/MarwanaOS-1.0.0-beta.1-win-x64.zip \
        --architecture x64 \
        --installer release/MarwanaOS-Setup-1.0.0-beta.1.exe \
        --download-base-url https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.1/ \
        --channel beta \
        --output updater_manifest.json

Then sign it OFFLINE:

    python tools/sign_manifest.py --key <offline-private-key.pem> --manifest updater_manifest.json

The signed manifest is committed to the default branch; the updater fetches it
from raw.githubusercontent.com. Release assets must already be published at
the --download-base-url when users receive the update notification.

Implementation lives in core/release_manifesting.py so the Release Manager
can reuse it as a library.
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.release_manifesting import (
    AssetInput,
    ManifestPipelineError,
    installer_asset_for_file,
    manifest_for_files,
    serialize_manifest,
)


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
    parser.add_argument("--installer", action="append", default=None,
                        help="Path to a setup installer (.exe). Repeat for multiple "
                             "installers. Emitted under installer_assets[] — NEVER "
                             "inside assets[] (R6B schema, same as the Release Manager).")
    parser.add_argument("--installer-architecture", action="append", default=None,
                        help="Informational architecture per --installer, same order "
                             "(default: none — installers are not arch-unique packages).")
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

    notes = args.release_notes
    if args.release_notes_file:
        notes = Path(args.release_notes_file).read_text(encoding="utf-8")

    installer_entries = None
    if args.installer:
        inst_archs = args.installer_architecture or [None] * len(args.installer)
        if len(inst_archs) != len(args.installer):
            print("ERROR: --installer-architecture count must match --installer count.",
                  file=sys.stderr)
            sys.exit(1)
        try:
            installer_entries = [
                installer_asset_for_file(
                    path, download_base_url=args.download_base_url,
                    architecture=arch, version=version)
                for path, arch in zip(args.installer, inst_archs)]
        except ManifestPipelineError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)

    try:
        manifest = manifest_for_files(
            version=version,
            channel=args.channel,
            asset_files=[AssetInput(Path(asset), arch) for asset, arch in zip(args.asset, architectures)],
            download_base_url=args.download_base_url,
            release_notes=notes,
            minimum_version=args.minimum_version,
            installer_assets=installer_entries,
        )
    except ManifestPipelineError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    for asset in manifest["assets"]:
        print(f"  {asset['architecture']}: {asset['filename']}  sha256={asset['sha256'][:16]}…")
    for inst in manifest.get("installer_assets", []):
        print(f"  installer: {inst['filename']}  sha256={inst['sha256'][:16]}…")

    out = Path(args.output)
    out.write_text(serialize_manifest(manifest), encoding="utf-8")
    print(f"Wrote unsigned manifest: {out}")
    print("Next: sign OFFLINE with tools/sign_manifest.py, then commit to the default branch.")


if __name__ == "__main__":
    main()
