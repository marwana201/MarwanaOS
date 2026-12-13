import json
from pathlib import Path
import re
import sys
from typing import NamedTuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)) / "version.json"

_STRICT_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


def is_strict_semver(version_str: str) -> bool:
    """Return True only for full SemVer 2.0.0 strings (X.Y.Z[-pre][+build]).

    Unlike :func:`parse_semver` — which has a lenient fallback for loose
    inputs like ``"1.0"`` — this never accepts partial versions. Release
    tooling must use this for validation gates.
    """
    cleaned = (version_str or "").strip()
    if cleaned.startswith(("v", "V")):
        cleaned = cleaned[1:]
    return bool(_STRICT_SEMVER_RE.match(cleaned))


class SemVer(NamedTuple):
    major: int
    minor: int
    patch: int
    prerelease: tuple[str | int, ...] = ()
    build: tuple[str, ...] = ()

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            base += "-" + ".".join(str(p) for p in self.prerelease)
        if self.build:
            base += "+" + ".".join(self.build)
        return base

    def __lt__(self, other: "SemVer") -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented

        # 1. Compare major, minor, patch
        if (self.major, self.minor, self.patch) != (other.major, other.minor, other.patch):
            return (self.major, self.minor, self.patch) < (other.major, other.minor, other.patch)

        # 2. Compare prerelease
        # SemVer 2.0.0 Rule 9: Normal version has higher precedence than a pre-release version
        # e.g., 1.0.0-beta.1 < 1.0.0
        if self.prerelease and not other.prerelease:
            return True
        if not self.prerelease and other.prerelease:
            return False
        if not self.prerelease and not other.prerelease:
            return False

        # Both have pre-release identifiers: compare dot-separated identifiers from left to right
        for p1, p2 in zip(self.prerelease, other.prerelease):
            if p1 == p2:
                continue
            # Numeric identifiers always have lower precedence than alphanumeric
            p1_is_int = isinstance(p1, int)
            p2_is_int = isinstance(p2, int)
            if p1_is_int and p2_is_int:
                return p1 < p2
            if p1_is_int and not p2_is_int:
                return True
            if not p1_is_int and p2_is_int:
                return False
            # Both string
            return str(p1) < str(p2)

        # A larger set of pre-release fields has a higher precedence than a smaller set
        return len(self.prerelease) < len(other.prerelease)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return False
        return (self.major, self.minor, self.patch, self.prerelease) == (
            other.major,
            other.minor,
            other.patch,
            other.prerelease,
        )

    def __gt__(self, other: "SemVer") -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return other < self

    def __le__(self, other: "SemVer") -> bool:
        return self < other or self == other

    def __ge__(self, other: "SemVer") -> bool:
        return self > other or self == other


def parse_semver(version_str: str) -> SemVer:
    """Parse a semantic version string into a SemVer object.

    Complies with Semantic Versioning 2.0.0 specification.
    Handles optional leading 'v'.
    """
    cleaned = version_str.strip()
    if cleaned.startswith("v") or cleaned.startswith("V"):
        cleaned = cleaned[1:]

    pattern = r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
    match = re.match(pattern, cleaned)
    if not match:
        # Fallback for simple loose integer versions like '0.4' or '2'
        parts = cleaned.split("-", 1)
        nums = [int(p) for p in re.findall(r"\d+", parts[0])]
        major = nums[0] if len(nums) > 0 else 0
        minor = nums[1] if len(nums) > 1 else 0
        patch = nums[2] if len(nums) > 2 else 0
        prerelease: tuple[str | int, ...] = ()
        if len(parts) > 1:
            pre_parts = parts[1].split(".")
            prerelease = tuple(int(p) if p.isdigit() else p for p in pre_parts)
        return SemVer(major, minor, patch, prerelease)

    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3))

    prerelease_str = match.group(4)
    prerelease: tuple[str | int, ...] = ()
    if prerelease_str:
        tokens = prerelease_str.split(".")
        prerelease = tuple(int(tok) if tok.isdigit() else tok for tok in tokens)

    build_str = match.group(5)
    build: tuple[str, ...] = ()
    if build_str:
        build = tuple(build_str.split("."))

    return SemVer(major, minor, patch, prerelease, build)


def get_version() -> str:
    """Return the configured MarwanaOS version string."""
    try:
        with open(VERSION_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data.get("version", "1.0.0-beta.1")
    except Exception as error:
        print(f"[MarwanaOS] Version error: {error}")
        return "1.0.0-beta.1"
