import json
import urllib.request

from core.version import get_version, parse_semver


VERSION_URL = (
    "https://raw.githubusercontent.com/"
    "marwana20/MarwanaOS/main/version.json"
)


def get_latest_version():
    """
    Haalt de nieuwste MarwanaOS-versie op vanaf GitHub.
    """

    try:

        with urllib.request.urlopen(
            VERSION_URL,
            timeout=5
        ) as response:

            data = json.loads(
                response.read().decode("utf-8")
            )

        return data.get(
            "version",
            None
        )

    except Exception as error:

        print(
            f"[Updater] Could not check for updates: {error}"
        )

        return None


def compare_versions(latest_version, current_version=None):
    """Return True when a fetched version is strictly newer according to Semantic Versioning."""
    if latest_version is None:
        return False

    current_version = get_version() if current_version is None else current_version

    try:
        current_sem = parse_semver(str(current_version))
        latest_sem = parse_semver(str(latest_version))
        return latest_sem > current_sem
    except Exception as err:
        print(f"[Updater] Invalid version format: {err}")
        return False
