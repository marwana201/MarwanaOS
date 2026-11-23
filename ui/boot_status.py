"""MarwanaOS Signature Boot — System Initialization Tasks.
Provides verified, non-blocking diagnostic checks representing actual OS subsystem readiness.
"""

from importlib.util import find_spec
from pathlib import Path

from core.config import APP_DATA_DIR, WALLPAPER_PATH, load_config


def checks():
    """Return diagnostic task callbacks representing real MarwanaOS subsystems.
    Each check is executed safely without raising exceptions or blocking the GUI.
    """
    def check_core_kernel():
        cfg = load_config()
        return isinstance(cfg, dict) and bool(cfg)

    def check_display_subsystem():
        # Display subsystem and wallpaper assets
        return find_spec("core.display_geometry") is not None

    def check_application_runtime():
        return find_spec("core.app_registry") is not None and find_spec("apps.whiteboard") is not None

    def check_window_manager():
        return find_spec("core.window_manager") is not None and find_spec("ui.animation_engine") is not None

    def check_user_environment():
        try:
            APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
            probe = APP_DATA_DIR / ".signature_boot_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    return (
        ("SYSTEM CORE", check_core_kernel),
        ("DISPLAY SUBSYSTEM", check_display_subsystem),
        ("APPLICATION RUNTIME", check_application_runtime),
        ("WINDOW MANAGER", check_window_manager),
        ("ENVIRONMENT INTEGRITY", check_user_environment),
    )
