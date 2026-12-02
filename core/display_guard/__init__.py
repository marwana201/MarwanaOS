"""Display Guard Complete+ — read-only display engine.

Fase 1.1 foundation: monitor inventory, topology snapshots and recovery
*state* management. Nothing in this package ever calls SetDisplayConfig,
ChangeDisplaySettingsEx or DisplaySwitch.exe — it only observes.
"""
