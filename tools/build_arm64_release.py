"""Create a separate native ARM64 MarwanaOS release on Windows ARM.

Run this with an ARM64 Python installation on the target device.  It refuses
to cross-build from x64, avoiding a release that looks native but is not.
"""
from __future__ import annotations

from pathlib import Path
import platform
import subprocess
import sys
import sysconfig


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist-marwana-chat-arm64"
WORK = ROOT / "build-marwana-chat-arm64"


def main():
    # On Windows on ARM, platform.machine() reports the physical processor even
    # when the current Python process is x64-emulated. PyInstaller follows the
    # Python runtime/bootloader architecture, so inspect its build platform.
    runtime_platform = sysconfig.get_platform().lower()
    if "arm64" not in runtime_platform and "aarch64" not in runtime_platform:
        raise SystemExit("Native ARM64 Python is vereist. Deze x64-omgeving bouwt geen ARM64-release.")
    if DIST.exists() or WORK.exists():
        raise SystemExit("ARM64-releasemap bestaat al; kies eerst een nieuwe map om overschrijven te voorkomen.")
    command = [sys.executable, "-m", "PyInstaller", "MarwanaOS.spec", "--distpath", str(DIST), "--workpath", str(WORK), "--noconfirm"]
    raise SystemExit(subprocess.call(command, cwd=ROOT))


if __name__ == "__main__":
    main()
