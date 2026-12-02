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

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="marwanaos_pytest_profile_"))
