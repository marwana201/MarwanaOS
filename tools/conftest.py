"""Pytest bootstrap: isolate every test run from the real user profile.

``core.config`` resolves ``APP_DATA_DIR`` from ``MARWANAOS_DATA_DIR``
once, at import time. Test modules that don't set the variable
(e.g. ``test_math_studio.py``) used to bind the REAL
``%LOCALAPPDATA%\\MarwanaOS`` profile whenever pytest collected them
first — leaking test writes (e.g. lesson_controller preferences) into
the user's actual ``marwanaos.json`` and making results depend on
collection order.

Setting the variable here — conftest is imported before any test
module — guarantees the profile is always a temp dir. Individual test
modules may still override it with their own ``_TMP``; all such
overrides point at temp dirs, never the real profile.
"""

import os
import tempfile

import pytest

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="marwanaos_pytest_profile_"))

_SESSION_PROFILE = os.environ["MARWANAOS_DATA_DIR"]


@pytest.fixture(autouse=True)
def _isolated_profile_dir(request):
    """Point ``MARWANAOS_DATA_DIR`` at the running test module's profile.

    ``core.config.data_root()`` resolves the variable at call time.
    Pytest imports ALL test modules during collection before any test
    runs, so the import-time ``os.environ[...] = _TMP`` assignments of
    every module overwrite each other — the last import wins and every
    module's tests would share one foreign profile.  Re-applying the
    module's own ``_TMP`` (the convention every isolating test module
    uses) before each test restores the isolation those modules were
    written for.  Modules without ``_TMP`` get the session profile.
    """
    module_tmp = getattr(getattr(request, "module", None), "_TMP", None)
    if module_tmp is not None:
        os.environ["MARWANAOS_DATA_DIR"] = str(module_tmp)
    else:
        os.environ["MARWANAOS_DATA_DIR"] = _SESSION_PROFILE
    yield


@pytest.fixture(scope="session", autouse=True)
def tk_root():
    """Één gedeelde withdrawn CTk-root voor de hele pytest-sessie.

    Windows-Python's Tcl-ingang kan na ``destroy()`` van de LAATSTE
    interpreter geen nieuwe ``CTk()`` meer initialiseren
    (``init.tcl``/``auto.tcl``-fout — reproduceerbaar in pytest).
    Deze autouse session-fixture houdt dus altijd ≥1 interpreter
    levend: modules met een eigen root (unittest-classes die hem
    destroyen, visible/mainloop-tests) blijven veilig, en GUI-modules
    kunnen ``tk_root`` zelf hergebruiken.

    Autouse zodat óók sessies die alleen "vreemde" GUI-modules
    bevatten (test_toast_shutdown e.d.) een keeper hebben. Faalt de
    creatie (geen display), dan yield None — GUI-tests falen dan
    zoals voorheen, niet-GUI-tests worden niet geschaad.
    """
    try:
        import time
        import customtkinter as ctk
        root = None
        last = None
        # WindowsApps-Python kan transient init.tcl-fouten geven bij
        # interpreter-creatie; retry is billijk (volgende poging werkt).
        for attempt in range(6):
            try:
                root = ctk.CTk()
                break
            except Exception as exc:
                last = exc
                time.sleep(0.3 * (attempt + 1))
        if root is None:
            raise last
        root.withdraw()
    except Exception:
        yield None
        return
    yield root
    try:
        root.destroy()
    except Exception:
        pass
