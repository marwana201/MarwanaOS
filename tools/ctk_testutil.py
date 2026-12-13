"""Gedeelde helper voor CTk-root-creatie in unittest-classes.

Op deze machine (WindowsApps-Python 3.13) faalt ``ctk.CTk()``
af en toe tijdens de Tcl-init met ``init.tcl: no such file or
directory`` — een transient bestandslek-probleem, geen structurele
fout. Een directe retry slaagt altijd (volgende interpreter werkt).

unittest.TestCase-classes kunnen geen pytest-fixtures gebruiken,
daarom staat de helper hier: ``setUp``/``setUpClass`` roept
``new_ctk_root()`` aan i.p.v. ``ctk.CTk()``.
"""
from __future__ import annotations

import time


def new_ctk_root(retries: int = 6, delay: float = 0.3):
    """Maak een CTk-root met retry op transient Tcl-init-fouten."""
    import customtkinter as ctk
    last = None
    for attempt in range(retries):
        try:
            return ctk.CTk()
        except Exception as exc:  # TclError e.d. — transient
            last = exc
            time.sleep(delay * (attempt + 1))
    raise last
