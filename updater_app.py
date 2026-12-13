"""MarwanaOS-Updater — standalone signed-release update process.

Runs independently of the main application.  Re-fetches and re-verifies the
signed release manifest itself; command-line arguments only point at the
manifest and never authorize an install by themselves.

Usage (normally launched by MarwanaOS, never by hand for production):

    MarwanaOS-Updater.exe --install-dir "C:\\Program Files\\MarwanaOS" ^
        --manifest-url "https://.../updater_manifest.json" ^
        --parent-pid 1234

Test/isolated mode (local manifest + package, test public key):

    python updater_app.py --install-dir <dir> --manifest <file.json> ^
        --package <file.zip> --public-key-hex <hex> --current-version 1.0.0-beta.1
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from core.version import get_version
from updater.integrity import OFFICIAL_RELEASE_PUBLIC_KEY
from updater.manifest import ManifestError, ReleaseManifest
from updater.orchestrator import UpdateEngine, UpdateEngineError
from updater.release_provider import GitHubReleaseProvider
from updater.update_checker import binary_architecture, normalized_architecture


def _log(line: str) -> None:
    message = f"[MarwanaOS-Updater] {line}"
    print(message, flush=True)
    try:
        from datetime import datetime

        log_path = Path(tempfile.gettempdir()) / "marwanaos-updater.log"
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now().isoformat()} {message}\n")
    except Exception:
        pass


def _single_instance() -> bool:
    """Prevent concurrent updater processes via a named mutex (Windows)."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # ERROR_ALREADY_EXISTS -> another updater holds the mutex.
        handle = kernel32.CreateMutexW(None, False, "Global\\MarwanaOSUpdaterSingleton")
        if not handle:
            return True
        return kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return False


def _load_manifest(args) -> ReleaseManifest:
    if args.manifest:
        data = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        return ReleaseManifest.from_dict(
            data, public_key_hex=args.public_key_hex or OFFICIAL_RELEASE_PUBLIC_KEY
        )
    provider = GitHubReleaseProvider(
        args.manifest_url, timeout=args.timeout, public_key_hex=args.public_key_hex
    )
    return provider.get_manifest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MarwanaOS signed update engine.")
    parser.add_argument("--install-dir", required=True, help="Installation directory to update.")
    parser.add_argument("--app-exe", default="MarwanaOS.exe")
    parser.add_argument("--manifest-url", default=None, help="HTTPS URL of the signed manifest.")
    parser.add_argument("--manifest", default=None, help="Local manifest JSON (testing).")
    parser.add_argument("--package", default=None, help="Local package ZIP (testing).")
    parser.add_argument("--public-key-hex", default=None,
                        help="Override verification key (isolated testing only).")
    parser.add_argument("--current-version", default=None)
    parser.add_argument("--parent-pid", type=int, default=None)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--startup-timeout", type=float, default=None,
                        help="Seconds to wait for the new build's boot marker.")
    parser.add_argument("--verify-delay", type=float, default=None,
                        help="Deprecated alias for --startup-timeout.")
    parser.add_argument("--backup-root", default=None)
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--marwanacraft", dest="marwanacraft", action="store_true",
                        default=True,
                        help="Update Game Mode: MarwanaCraft spelen tijdens de update (default).")
    parser.add_argument("--no-marwanacraft", dest="marwanacraft", action="store_false",
                        help="Update Game Mode uitschakelen voor deze run.")
    args = parser.parse_args(argv)

    # --startup-timeout wins when both are given; default 120s.
    startup_timeout = args.startup_timeout
    if startup_timeout is None:
        startup_timeout = args.verify_delay
    if startup_timeout is None:
        startup_timeout = 120.0

    install_dir = Path(args.install_dir)
    if not install_dir.is_dir():
        _log(f"Install directory not found: {install_dir}")
        return 2

    if _single_instance():
        _log("Another updater instance is already running; exiting.")
        return 3

    current_version = args.current_version or _installed_version(install_dir) or get_version()

    try:
        manifest = _load_manifest(args)
    except (ManifestError, OSError, ValueError) as error:
        _log(f"Manifest verification failed: {error}")
        return 4

    arch = binary_architecture() or normalized_architecture()
    asset = manifest.asset_for(arch) if arch else None
    if asset is None:
        _log(f"No release asset for architecture {arch!r}.")
        return 5

    engine_kwargs = dict(
        install_dir=install_dir,
        app_exe_name=args.app_exe,
        parent_pid=args.parent_pid,
        startup_timeout=startup_timeout,
        backup_root=Path(args.backup_root) if args.backup_root else None,
        work_root=Path(args.work_root) if args.work_root else None,
        craft_mode=args.marwanacraft,
    )

    if args.package:
        # Isolated/test mode: use a local package but still require the
        # manifest's recorded SHA-256 to match.
        import shutil

        def _local_download(_url: str, destination: Path) -> Path:
            shutil.copyfile(args.package, destination)
            return destination

        engine = UpdateEngine(download_fn=_local_download, **engine_kwargs)
        result = engine.run(manifest, asset.url, asset.sha256, current_version)
    else:
        engine = UpdateEngine(**engine_kwargs)
        result = engine.run(manifest, asset.url, asset.sha256, current_version)

    _log(result.message)
    return 0 if result.success else 1


def _installed_version(install_dir: Path) -> str | None:
    for candidate in (
        install_dir / "_internal" / "version.json",
        install_dir / "version.json",
    ):
        try:
            return json.loads(candidate.read_text(encoding="utf-8")).get("version")
        except Exception:
            continue
    return None


if __name__ == "__main__":
    sys.exit(main())
