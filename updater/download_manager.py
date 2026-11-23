"""Temporary, atomic downloads.  Verification is always a caller requirement."""

from pathlib import Path
from urllib.request import Request, urlopen


class DownloadError(RuntimeError):
    pass


class DownloadManager:
    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def download(self, url: str, destination: Path) -> Path:
        if not url.startswith("https://"):
            raise DownloadError("Update downloads must use HTTPS.")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".part")
        try:
            request = Request(url, headers={"User-Agent": "MarwanaOS-Updater/1"})
            with urlopen(request, timeout=self.timeout) as response, temporary.open("wb") as target:
                while chunk := response.read(1024 * 1024):
                    target.write(chunk)
            temporary.replace(destination)
            return destination
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise DownloadError(f"Could not download update: {error}") from error
