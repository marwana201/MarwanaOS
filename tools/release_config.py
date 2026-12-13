"""Validate a MarwanaOS release configuration (Phase R1).

Usage (from the repository root):

    python tools/release_config.py validate --config release-config.json
    python -m tools.release_config validate --config release-config.json

Read-only: never builds, never contacts GitHub, never publishes.
Exit code 0 = no blocking errors (warnings allowed); 1 = errors found.
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.release_config import ReleaseConfig, config_from_version_json


def _print_issues(issues) -> None:
    for issue in issues:
        print(f"  {issue}")


def main() -> None:
    parser = argparse.ArgumentParser(description="MarwanaOS release configuration tool (R1: validate only).")
    sub = parser.add_subparsers(dest="command", required=True)

    validate_parser = sub.add_parser("validate", help="Validate a release-config JSON file.")
    validate_parser.add_argument("--config", required=True, help="Path to release-config.json.")

    seed_parser = sub.add_parser("seed", help="Print a minimal config seeded from version.json (does not write files).")
    seed_parser.add_argument("--version", default=None, help="Override version (default: version.json).")

    args = parser.parse_args()

    if args.command == "seed":
        config = config_from_version_json(PROJECT_ROOT)
        if args.version:
            config.version = args.version
        import json
        print(json.dumps(config.to_dict(), indent=2))
        return

    # validate
    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"ERROR: Config file not found: {config_path}", file=sys.stderr)
        sys.exit(1)

    try:
        config = ReleaseConfig.load(config_path)
    except Exception as exc:
        print(f"ERROR: Could not parse config: {exc}", file=sys.stderr)
        sys.exit(1)

    issues = config.validate()
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    print(f"Config: {config_path}")
    print(f"Version: {config.version or '(missing)'}  Channel: {config.channel}  Tag: {config.tag_name}")
    print(f"Repo: {config.repository_owner}/{config.repository_name}")
    print(f"Manifest URL: {config.resolved_manifest_url}")
    print(f"Workspace: {config.resolved_workspace_root}")
    print()

    if warnings:
        print(f"Warnings ({len(warnings)}):")
        _print_issues(warnings)
        print()

    if errors:
        print(f"Errors ({len(errors)}):")
        _print_issues(errors)
        print()
        print("CONFIG INVALID — fix errors before any release step.")
        sys.exit(1)

    print("CONFIG VALID" + (f" ({len(warnings)} warning(s))" if warnings else ""))


if __name__ == "__main__":
    main()
