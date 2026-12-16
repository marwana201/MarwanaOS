"""End-to-end update orchestration for the standalone updater process.

Pipeline: verified manifest -> HTTPS download -> SHA-256 -> safe extract ->
backup -> atomic-ish directory swap -> post-install verification -> relaunch
-> rollback on any failure.  User data under %LOCALAPPDATA% is never touched.
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .download_manager import DownloadManager, DownloadError
from .integrity import verify_sha256
from .manifest import ReleaseManifest
from .package import PackageError, extract_package, package_version, validate_archive
from .rollback import RollbackError, create_backup, restore_backup
from .update_checker import newer_than

try:
    from core.boot_marker import MARKER_DIR as _DEFAULT_MARKER_DIR
except Exception:  # pragma: no cover - core always ships with the updater
    _DEFAULT_MARKER_DIR = None


class UpdateEngineError(RuntimeError):
    """Raised when an update cannot be applied safely."""


@dataclass(frozen=True)
class EngineResult:
    success: bool
    message: str
    version: str | None = None


@dataclass
class _CraftSession:
    """Een lopende MarwanaCraft-game plus de update-specifieke state.

    ``extra_seconds`` is de extra grace period (standaard 30s, WP-04)
    die bij het starten van Update Game Mode is bepaald; die geldt
    alleen als de game op het moment van 'klaar voor installatie'
    daadwerkelijk nog draait. Sluit de speler eerder af, dan gaat de
    updater direct verder — de wachttijd is een maximum, geen minimum.
    """
    process: object
    flag_path: Path
    extra_seconds: float


def _default_download(url: str, destination: Path) -> Path:
    return DownloadManager().download(url, destination)


def _pid_exists_snapshot(pid: int) -> bool | None:
    """Check pid existence via a Toolhelp32 snapshot — needs no process access.

    Returns True/False when the snapshot succeeded, None on any failure.
    """
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        TH32CS_SNAPPROCESS = 0x00000002

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == INVALID_HANDLE_VALUE:
            return None
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                return None
            while True:
                if entry.th32ProcessID == pid:
                    return True
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
            return False
        finally:
            kernel32.CloseHandle(snapshot)
    except Exception:
        return None


def _wait_for_pid_exit(pid: int, timeout: float = 60.0, poll: float = 0.25) -> bool:
    """Wait until a process id is gone — fail-safe on uncertain status.

    A failed ``OpenProcess`` is NEVER treated as proof of exit.  Only a
    successful Toolhelp snapshot that no longer lists the pid counts as
    exited; any uncertain state keeps polling until the deadline and then
    reports "not exited" so the caller aborts before touching files.
    """
    if pid <= 0:
        return True
    deadline = time.monotonic() + max(0.0, timeout)
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            try:
                result = kernel32.WaitForSingleObject(handle, int(timeout * 1000))
                return result == 0  # WAIT_OBJECT_0; TIMEOUT/FAILED -> False
            finally:
                kernel32.CloseHandle(handle)

        # OpenProcess failed — never assume "exited".  Even
        # ERROR_INVALID_PARAMETER must be confirmed by a successful
        # snapshot that no longer lists the pid.
        while time.monotonic() < deadline:
            exists = _pid_exists_snapshot(pid)
            if exists is False:
                return True
            time.sleep(poll)
        return False
    except Exception:
        # Process state cannot be determined at all -> fail-safe.
        return False


def _terminate_process(process, grace: float = 5.0) -> bool:
    """Terminate the child process object we launched; True once confirmed dead.

    Order: ``terminate()`` with a bounded wait, then ``kill()`` fallback,
    then re-verify via ``poll()``.  Never touches any other process —
    callers must pass only the Popen-like object returned by ``_launch``.
    Returns False when the process cannot be confirmed exited, so the
    caller can refuse a file-destructive rollback.
    """
    if process is None:
        return True
    poll = getattr(process, "poll", None)
    try:
        if poll is not None and poll() is not None:
            return True  # already exited
    except Exception:
        return False  # cannot determine state -> unsafe

    def _wait_exit() -> bool:
        wait = getattr(process, "wait", None)
        if wait is not None:
            try:
                wait(timeout=grace)
                return True
            except Exception:
                pass
        time.sleep(min(grace, 1.0))
        try:
            return poll() is not None
        except Exception:
            return False

    for method in ("terminate", "kill"):
        fn = getattr(process, method, None)
        if fn is None:
            continue
        try:
            fn()
        except Exception:
            continue
        if _wait_exit():
            return True
    try:
        return poll() is not None
    except Exception:
        return False


def _is_transient_fs_error(error: OSError) -> bool:
    """True for lock-type errors that typically clear once a killed
    process's handles are fully released (WinError 5/32/33 all surface
    as PermissionError on Windows)."""
    return isinstance(error, PermissionError)


def _retry_fs(operation, attempts: int = 30, delay: float = 0.5):
    """Run ``operation`` retrying transient filesystem locks.

    A terminated child can leave briefly-held handles (AV scan, handle
    teardown); observed live as WinError 5 on the immediate post-kill
    rename.  Bounded retry gives the OS time to release them.  Non-
    transient errors propagate immediately.
    """
    last_error = None
    for _ in range(attempts):
        try:
            return operation()
        except OSError as error:
            if not _is_transient_fs_error(error):
                raise
            last_error = error
            time.sleep(delay)
    raise last_error


def _zip_uncompressed_size(package: Path) -> int:
    """Totale uitgepakte grootte van een ZIP (0 bij onleesbare archieven)."""
    import zipfile
    try:
        with zipfile.ZipFile(package) as archive:
            return sum(info.file_size for info in archive.infolist())
    except (OSError, zipfile.BadZipFile):
        return 0


def _ensure_disk_space(path: Path, needed: int) -> None:
    """Fail-vroeg bij onvoldoende schijfruimte (WP-03).

    Wordt voor download én voor extract/swap aangeroepen zodat een volle
    schijf nooit halverwege een update pas uitbreekt tot corruptie.
    """
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return  # schijfruimte niet vast te stellen -> niet blokkeren
    if free < needed:
        raise UpdateEngineError(
            f"Onvoldoende schijfruimte: {free // (1024 * 1024)} MB vrij, "
            f"update heeft ~{needed // (1024 * 1024)} MB nodig."
        )


def _launch_app(executable: Path) -> subprocess.Popen | None:
    try:
        return subprocess.Popen([str(executable)], cwd=str(executable.parent))
    except OSError:
        return None


class UpdateEngine:
    """Applies a verified release package to an installation directory."""

    def __init__(
        self,
        install_dir: Path,
        app_exe_name: str = "MarwanaOS.exe",
        backup_root: Path | None = None,
        work_root: Path | None = None,
        parent_pid: int | None = None,
        startup_timeout: float = 120.0,
        marker_dir: Path | None = None,
        download_fn=None,
        launch_fn=None,
        sleep_fn=time.sleep,
        craft_mode: bool = False,
        craft_launch_fn=None,
        craft_close_timeout: float = 20.0,
        craft_extra_min: float = 30.0,
        craft_extra_max: float = 30.0,
        craft_rng=None,
    ):
        self.install_dir = Path(install_dir)
        self.app_exe = self.install_dir / app_exe_name
        self.backup_root = Path(backup_root) if backup_root else (
            Path.home() / "AppData" / "Local" / "MarwanaOS" / "update-backups"
        )
        self.work_root = Path(work_root) if work_root else Path(tempfile.gettempdir()) / "marwanaos-updates"
        self.parent_pid = parent_pid
        self.startup_timeout = startup_timeout
        self.marker_dir = Path(marker_dir) if marker_dir else (
            Path(_DEFAULT_MARKER_DIR)
            if _DEFAULT_MARKER_DIR is not None
            else Path.home() / "AppData" / "Local" / "MarwanaOS" / "boot-markers"
        )
        self._download = download_fn or _default_download
        self._launch = launch_fn or _launch_app
        self._sleep = sleep_fn
        # Update Game Mode (WP-MARWANACRAFT-UPDATE-MODE-01): optioneel een
        # MarwanaCraft-proces mee laten lopen tijdens download+verificatie.
        self.craft_mode = craft_mode
        self._craft_launch = craft_launch_fn or self._default_craft_launch
        self.craft_close_timeout = craft_close_timeout
        self.craft_extra_min = craft_extra_min
        self.craft_extra_max = craft_extra_max
        self._craft_rng = craft_rng or random.Random()

    # ------------------------------------------------------------------
    # Public entry point used by updater_app.py
    # ------------------------------------------------------------------
    def run(
        self,
        manifest: ReleaseManifest,
        asset_url: str,
        expected_sha256: str,
        current_version: str,
    ) -> EngineResult:
        """Download, verify and apply ``asset_url`` from a verified manifest."""
        if not newer_than(manifest.version, current_version):
            return EngineResult(False, "Refusing downgrade or same-version update.")

        self.work_root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        package = self.work_root / f"marwanaos-{manifest.version}-{stamp}.zip"
        staged = self.work_root / f"staged-{stamp}"
        backup: Path | None = None
        previous_dir: Path | None = None
        parent_waited = False
        launched_process = None
        craft: _CraftSession | None = None

        try:
            # Update Game Mode: MarwanaCraft start zodra de update
            # geverifieerd is — de speler gebruikt de download+verificatie
            # als speeltijd. Faalt de launch stilletjes, dan gaat de
            # update gewoon regulier door.
            craft = self._start_craft(stamp)

            # 1. Download (HTTPS enforced inside DownloadManager).
            self._download(asset_url, package)

            # 2. SHA-256 verification of the downloaded artifact.
            if not package.is_file() or not verify_sha256(package, expected_sha256):
                raise UpdateEngineError("Downloaded package failed SHA-256 verification.")

            # 2b. Vroeg afbreken bij volle schijf: package + staging +
            #     sweep-space op zowel work_root als install-volume.
            pkg_size = package.stat().st_size
            uncompressed = _zip_uncompressed_size(package)
            needed = pkg_size + uncompressed + (512 * 1024 * 1024)
            _ensure_disk_space(self.work_root, needed)
            _ensure_disk_space(self.install_dir, needed)

            # 3. Safe extraction + archive sanity checks.
            staged.mkdir(parents=True, exist_ok=True)
            extract_package(package, staged)
            staged_version = package_version(staged)
            if staged_version and staged_version != manifest.version:
                raise UpdateEngineError(
                    f"Package version mismatch: manifest {manifest.version}, archive {staged_version}."
                )

            # Update Game Mode: de update is klaar voor installatie. De
            # game krijgt hier zijn extra 30s grace period (WP-04) en
            # wordt daarna netjes afgesloten — alles nog vóórdat er ook
            # maar één install-bestand wordt aangeraakt.
            self._finish_craft(craft)
            craft = None

            # 4. Wait for the main application to exit before touching files.
            if self.parent_pid:
                if not _wait_for_pid_exit(self.parent_pid):
                    raise UpdateEngineError("MarwanaOS did not exit in time; update aborted.")
                parent_waited = True

            # 5. Backup current installation (user data lives elsewhere and
            #    is never included).
            backup = create_backup(self.install_dir, self.backup_root)

            # 6. Directory swap on the same volume.  The rename gets the
            #    same transient-lock retry as the rollback paths: a just-
            #    terminated app/craft process or an AV scan can briefly
            #    pin files inside the install dir (observed live as
            #    WinError 5/32 on the immediate post-kill rename).
            previous_dir = self.install_dir.with_name(self.install_dir.name + f".old-{stamp}")
            if previous_dir.exists():
                shutil.rmtree(previous_dir)
            _retry_fs(lambda: self.install_dir.rename(previous_dir))
            try:
                _retry_fs(lambda: shutil.move(str(staged), str(self.install_dir)))
            except Exception:
                # Roll the directory back immediately.
                _retry_fs(lambda: previous_dir.rename(self.install_dir))
                raise

            # 7. Post-install verification.
            if not self.app_exe.is_file():
                raise UpdateEngineError("Installed package is missing MarwanaOS.exe.")
            installed_version = self._read_installed_version()
            if installed_version != manifest.version:
                raise UpdateEngineError(
                    f"Installed version mismatch: expected {manifest.version}, found {installed_version}."
                )

            # 8. Relaunch and verify startup via the boot-marker handshake.
            #    Stale markers are cleared BEFORE launch so a recycled pid can
            #    never satisfy the check; the child then writes a fresh marker
            #    only after its desktop actually started.  A process that
            #    merely stays alive (e.g. on a modal error dialog) never
            #    writes a marker, so it cannot pass as success.
            try:
                for stale in self.marker_dir.glob("boot-ok-*.json"):
                    stale.unlink(missing_ok=True)
            except OSError:
                pass
            process = self._launch(self.app_exe)
            launched_process = process
            if process is None:
                raise UpdateEngineError("MarwanaOS could not be launched after update.")
            child_pid = getattr(process, "pid", None)
            if child_pid is None:
                raise UpdateEngineError("Launched process did not expose a pid.")
            expected_marker = self.marker_dir / f"boot-ok-{child_pid}.json"
            ok, startup_detail = self._wait_for_boot_marker(
                process, expected_marker, manifest.version)
            if not ok:
                raise UpdateEngineError(f"Startup verification failed: {startup_detail}")

            # 9. Success: clean staging leftovers, keep backup for safety.
            shutil.rmtree(staged, ignore_errors=True)
            package.unlink(missing_ok=True)
            if previous_dir and previous_dir.exists():
                shutil.rmtree(previous_dir, ignore_errors=True)
            return EngineResult(
                True, f"Updated to {manifest.version}. {startup_detail}", manifest.version
            )

        except Exception as error:
            # Update afgebroken: een eventuele game wordt netjes
            # afgesloten (save + grace), maar blokkeert de foutafhandeling
            # nooit — hooguit een korte best-effort-wait.
            self._abort_craft(craft)
            # A still-running child holds file locks that would break the
            # rollback's rmtree/rename (observed live: WinError 32).  Only
            # ever terminate the process object THIS engine launched.
            if launched_process is not None and not _terminate_process(launched_process):
                backup_msg = f" Backup preserved at {backup}." if backup else ""
                return EngineResult(
                    False,
                    f"Update failed: {error}. The launched MarwanaOS process "
                    f"could not be terminated; rollback skipped to avoid "
                    f"corrupting the installation.{backup_msg}",
                )
            return self._rollback(error, backup, previous_dir, package, staged,
                                  relaunch=parent_waited or previous_dir is not None)

    # ------------------------------------------------------------------
    def _wait_for_boot_marker(
        self, process, marker: Path, expected_version: str
    ) -> tuple[bool, str]:
        """Poll until the child writes a VALID boot marker, exits, or times out."""
        deadline = time.monotonic() + max(0.0, self.startup_timeout)
        while True:
            exit_code = process.poll()
            if exit_code is not None:
                return False, f"MarwanaOS exited during startup (exit code {exit_code})."
            data = self._valid_marker(marker, getattr(process, "pid", None),
                                      expected_version)
            if data is not None:
                version = data.get("version", "unknown")
                return True, f"Boot marker received from pid {process.pid} (v{version})."
            if time.monotonic() >= deadline:
                return False, (
                    f"No boot marker within {self.startup_timeout:.0f}s; "
                    "the new installation did not reach a working desktop."
                )
            self._sleep(0.4)

    def _valid_marker(
        self, marker: Path, pid: int | None, expected_version: str
    ) -> dict | None:
        """Return the marker payload only when it proves THIS launch.

        Requires: parseable JSON object, matching pid, matching version,
        and a finite timestamp that is neither in the future (beyond a
        small clock-skew margin) nor stale.  Anything else returns None —
        invalid markers can never produce success.
        """
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        if pid is None or data.get("pid") != pid:
            return None
        if data.get("version") != expected_version:
            return None
        ts = data.get("timestamp")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            return None
        if not math.isfinite(ts):
            return None
        now = time.time()
        if ts > now + 30.0:  # future beyond clock-skew margin
            return None
        if now - ts > self.startup_timeout + 60.0:  # stale marker
            return None
        return data

    def _read_installed_version(self) -> str | None:
        for candidate in (
            self.install_dir / "_internal" / "version.json",
            self.install_dir / "version.json",
        ):
            try:
                return json.loads(candidate.read_text(encoding="utf-8")).get("version")
            except Exception:
                continue
        return None

    # ------------------------------------------------------------------
    # Update Game Mode (WP-MARWANACRAFT-UPDATE-MODE-01)
    # ------------------------------------------------------------------
    # MarwanaCraft draait als AFZONDERLIJK proces. Communicatie loopt via
    # een flag-file in work_root: de updater schrijft "close" en de game
    # slaat zijn wereld op en sluit netjes af (poll in de game-loop).
    # Zo blijft de game onafhankelijk van de bestanden die de updater
    # later vervangt — hij is hoe dan ook weg vóór de swap.

    def _craft_flag_path(self, stamp: str) -> Path:
        return self.work_root / f"craft-close-{stamp}.flag"

    def _default_craft_launch(self, flag_path: Path):
        """Start MarwanaCraft als apart proces; None bij onmogelijkheid.

        Frozen: hetzelfde app-exe met --marwanacraft (de game-entry in
        main() omzeilt de single-instance mutex). Source/dev: python
        main.py --marwanacraft. De game schrijft zijn world.json onder
        APP_DATA_DIR — buiten de installatiemap, dus onaangeroerd door
        de swap.
        """
        env = dict(os.environ)
        env["MARWANACRAFT_UPDATE_MODE"] = "1"
        env["MARWANACRAFT_CLOSE_FLAG"] = str(flag_path)
        try:
            if getattr(sys, "frozen", False):
                cmd = [str(self.app_exe), "--marwanacraft"]
                cwd = str(self.app_exe.parent)
            else:
                import importlib.util

                if importlib.util.find_spec("pygame") is None:
                    return None
                root = Path(__file__).resolve().parent.parent
                cmd = [sys.executable, str(root / "main.py"), "--marwanacraft"]
                cwd = str(root)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            return subprocess.Popen(cmd, cwd=cwd, env=env,
                                    creationflags=flags)
        except (OSError, subprocess.SubprocessError):
            return None

    def _start_craft(self, stamp: str) -> _CraftSession | None:
        """Lanceer de game + bepaal de extra grace period (30s, WP-04).

        De extra tijd wordt nu al bepaald, maar geldt pas als de game
        daadwerkelijk startte én bij 'klaar voor installatie' nog draait.
        """
        if not self.craft_mode:
            return None
        try:
            self.work_root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        flag_path = self._craft_flag_path(stamp)
        try:
            flag_path.unlink(missing_ok=True)  # stale flag niet hergebruiken
        except OSError:
            pass
        try:
            process = self._craft_launch(flag_path)
        except Exception:
            process = None
        if process is None:
            return None
        extra = self._craft_rng.uniform(self.craft_extra_min, self.craft_extra_max)
        return _CraftSession(process=process, flag_path=flag_path,
                             extra_seconds=extra)

    @staticmethod
    def _craft_alive(session: _CraftSession | None) -> bool:
        proc = getattr(session, "process", None) if session else None
        if proc is None:
            return False
        try:
            return proc.poll() is None
        except Exception:
            return False  # status onduidelijk -> niet als 'speelt' tellen

    def _request_craft_close(self, session: _CraftSession) -> None:
        try:
            session.flag_path.write_text("close", encoding="utf-8")
        except OSError:
            pass

    def _wait_craft_exit(self, session: _CraftSession,
                         timeout: float, poll: float = 0.25) -> bool:
        deadline = time.monotonic() + max(0.0, timeout)
        while self._craft_alive(session) and time.monotonic() < deadline:
            self._sleep(poll)
        return not self._craft_alive(session)

    def _finish_craft(self, session: _CraftSession | None) -> None:
        """'Klaar voor installatie': 30s grace period + nette game-afsluiting.

        Alle verificatie is dan al achter de rug; de enige resterende
        stap is wachten (parent + game) en pas daarna de swap. De grace
        period wordt dus uitsluitend toegevoegd in een fase waarin de
        updater aantoonbaar kan wachten — nooit ná of tijdens checks.
        De 30s is een maximum: sluit de speler de game eerder, dan gaat
        de updater direct verder (WP-04).
        """
        if session is None or not self._craft_alive(session):
            return
        # FASE 4: grace period — alleen omdat de game echt draait. De
        # grace is een bovengrens: poll tot de game zelf of de
        # periode om is, zodat een eerdere quit de update niet vertraagt.
        if session.extra_seconds > 0:
            #.elapsed wordt gesommeerd uit de sleep-aanroepen zelf in
            # plaats van time.monotonic(): sleep_fn is injectable en
            # tests fake'en die, waardoor een wandklok-deadline oneindig
            # zou kunnen polling.
            elapsed = 0.0
            while elapsed < session.extra_seconds and self._craft_alive(session):
                step = min(0.25, session.extra_seconds - elapsed)
                self._sleep(step)
                elapsed += step
        if not self._craft_alive(session):
            return
        self._request_craft_close(session)
        if self._wait_craft_exit(session, self.craft_close_timeout):
            return
        # Game reageerde niet op de sluitvlag → hard kill. Lukt dat
        # niet, dan zou de swap op een gelockt exe vastlopen: breek nu
        # af, vóórdat er ook maar één install-bestand is aangeraakt.
        if not _terminate_process(session.process, grace=5.0):
            raise UpdateEngineError(
                "MarwanaCraft kon niet worden afgesloten; update "
                "geannuleerd vóór er-bestanden te wijzigen."
            )

    def _abort_craft(self, session: _CraftSession | None) -> None:
        """Update mislukt: game best-effort laten stoppen, nooit blokkerend."""
        if session is None or not self._craft_alive(session):
            return
        self._request_craft_close(session)
        if self._wait_craft_exit(session, 3.0, poll=0.2):
            return
        _terminate_process(session.process, grace=2.0)

    def _rollback(
        self,
        error: Exception,
        backup: Path | None,
        previous_dir: Path | None,
        package: Path,
        staged: Path,
        relaunch: bool = False,
    ) -> EngineResult:
        message = f"Update failed: {error}. Attempting rollback."
        try:
            if previous_dir and previous_dir.exists() and not self.install_dir.exists():
                _retry_fs(lambda: previous_dir.rename(self.install_dir))
            elif backup and backup.exists():
                if self.install_dir.exists():
                    _retry_fs(lambda: shutil.rmtree(self.install_dir))
                _retry_fs(lambda: restore_backup(backup, self.install_dir))
                if previous_dir and previous_dir.exists():
                    _retry_fs(lambda: shutil.rmtree(previous_dir))
            # Relaunch only when the parent actually exited or a swap was
            # attempted; otherwise the app is still running normally.
            if relaunch and self.app_exe.is_file():
                self._launch(self.app_exe)
        except Exception as rollback_error:
            message += f" Rollback also failed: {rollback_error}. Backup kept at {backup}."
        finally:
            shutil.rmtree(staged, ignore_errors=True)
            package.unlink(missing_ok=True)
        return EngineResult(False, message)
