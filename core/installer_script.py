"""Inno Setup script version injection for MarwanaOS releases.

The canonical template ``installer/MarwanaOS.iss`` is NEVER modified by
this module — it is read, version placeholders are substituted, and the
result is written to an isolated output path (e.g. inside a release
workspace). Existing manual builds keep working unchanged.
"""

from __future__ import annotations

import re
from pathlib import Path

from core.release_config import PROJECT_ROOT
from core.version import is_strict_semver, parse_semver

TEMPLATE_PATH = PROJECT_ROOT / "installer" / "MarwanaOS.iss"

_APP_VERSION_RE = re.compile(r'(#define\s+AppVersion\s+)"[^"]*"')
_APP_VERSION_NUMERIC_RE = re.compile(r'(#define\s+AppVersionNumeric\s+)"[^"]*"')


class InstallerScriptError(RuntimeError):
    """Raised when installer script generation or inspection fails."""


def installer_numeric_version(version: str) -> str:
    """Map a semver string to Inno's 4-component numeric version.

    ``1.0.0-beta.5`` -> ``1.0.0.5``; ``1.0.0`` -> ``1.0.0.0``;
    ``2.1.0-rc.1.2`` -> ``2.1.0.1002`` (numeric prerelease parts folded).
    Non-numeric prerelease tokens are skipped; missing parts pad with 0.
    """
    if not is_strict_semver(version):
        raise InstallerScriptError(f"Invalid version '{version}': expected SemVer X.Y.Z[-prerelease].")
    semver = parse_semver(version.strip())
    parts = [semver.major, semver.minor, semver.patch]
    numeric_prerelease = [p for p in semver.prerelease if isinstance(p, int)]
    # Combine prerelease numbers into a single trailing component when >1.
    if len(numeric_prerelease) == 1:
        parts.append(numeric_prerelease[0])
    elif len(numeric_prerelease) > 1:
        combined = 0
        for number in numeric_prerelease:
            combined = combined * 1000 + number
        parts.append(combined)
    while len(parts) < 4:
        parts.append(0)
    return ".".join(str(part) for part in parts[:4])


def extract_installer_version(script_text: str) -> tuple[str | None, str | None]:
    """Return ``(AppVersion, AppVersionNumeric)`` declared in an .iss script."""
    version_match = _APP_VERSION_RE.search(script_text)
    numeric_match = _APP_VERSION_NUMERIC_RE.search(script_text)
    version = version_match.group(0).split('"')[1] if version_match else None
    numeric = numeric_match.group(0).split('"')[1] if numeric_match else None
    return version, numeric


def render_installer_script(
    version: str,
    *,
    template_path: str | Path | None = None,
    output_path: str | Path,
) -> Path:
    """Generate a version-injected .iss file. The template is never modified.

    Raises InstallerScriptError for invalid versions or a template that does
    not contain exactly one AppVersion/AppVersionNumeric definition.
    """
    version = (version or "").strip()
    if not is_strict_semver(version):
        raise InstallerScriptError(f"Invalid version '{version}': expected SemVer X.Y.Z[-prerelease].")
    semver = parse_semver(version)

    template = Path(template_path) if template_path else TEMPLATE_PATH
    if not template.is_file():
        raise InstallerScriptError(f"Installer template not found: {template}")
    text = template.read_text(encoding="utf-8")

    version_count = len(_APP_VERSION_RE.findall(text))
    numeric_count = len(_APP_VERSION_NUMERIC_RE.findall(text))
    if version_count != 1 or numeric_count != 1:
        raise InstallerScriptError(
            f"Template must define AppVersion and AppVersionNumeric exactly once "
            f"(found {version_count}/{numeric_count})."
        )

    numeric = installer_numeric_version(version)
    rendered = _APP_VERSION_RE.sub(f'#define AppVersion "{version}"', text, count=1)
    rendered = _APP_VERSION_NUMERIC_RE.sub(f'#define AppVersionNumeric "{numeric}"', rendered, count=1)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered, encoding="utf-8")
    return out


def validate_rendered_script(script_path: str | Path, expected_version: str) -> list[str]:
    """Return problems found in a generated .iss (empty list = consistent)."""
    problems: list[str] = []
    path = Path(script_path)
    if not path.is_file():
        return [f"Generated installer script not found: {path}"]
    text = path.read_text(encoding="utf-8")
    version, numeric = extract_installer_version(text)
    if version != expected_version:
        problems.append(f"AppVersion '{version}' != expected '{expected_version}'.")
    expected_numeric = installer_numeric_version(expected_version)
    if numeric != expected_numeric:
        problems.append(f"AppVersionNumeric '{numeric}' != expected '{expected_numeric}'.")
    return problems
