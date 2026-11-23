"""Replaceable release metadata providers; GitHub Releases is one provider."""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .manifest import ReleaseManifest


class ReleaseProviderError(RuntimeError):
    pass


class ManifestNotFoundError(ReleaseProviderError):
    """The signed manifest URL returned 404 — it has not been published yet."""


class GitHubReleaseProvider:
    """Fetches a manifest asset from a GitHub release over HTTPS.

    ``manifest_url`` is explicit to avoid inferring trust from release filenames.
    """

    def __init__(self, manifest_url: str, timeout: int = 10, public_key_hex: str | None = None):
        self.manifest_url, self.timeout = manifest_url, timeout
        self.public_key_hex = public_key_hex

    def get_manifest(self) -> ReleaseManifest:
        if not self.manifest_url.startswith("https://"):
            raise ReleaseProviderError("Release manifest source must use HTTPS.")
        request = Request(self.manifest_url, headers={"User-Agent": "MarwanaOS-Updater/1"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return ReleaseManifest.from_dict(
                    json.loads(response.read().decode("utf-8")),
                    public_key_hex=self.public_key_hex,
                )
        except HTTPError as error:
            if error.code == 404:
                raise ManifestNotFoundError(
                    "Signed release manifest has not been published yet."
                ) from error
            raise ReleaseProviderError(
                f"Could not retrieve release manifest: HTTP {error.code}"
            ) from error
        except (OSError, ValueError, json.JSONDecodeError) as error:
            raise ReleaseProviderError(f"Could not retrieve release manifest: {error}") from error
