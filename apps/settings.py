import customtkinter as ctk
from tkinter import filedialog
from pathlib import Path
from PIL import Image

from core.window_manager import register_window
from core.version import get_version
from core.updater import (
    get_latest_version,
    is_update_available
)
from core.config import load_config, save_config
from core.data_store import copy_wallpaper
from core.ai_runtime import AIRuntimeManager


def open_settings(app):

    window = ctk.CTkToplevel(app)

    window.title(
        "MarwanaOS // SETTINGS"
    )

    window.geometry(
        "650x760"
    )

    window.resizable(
        False,
        False
    )

    window.configure(
        fg_color="#090909"
    )

    register_window(
        window,
        "SETTINGS"
    )


    # ========================================================
    # APPEARANCE
    # ========================================================

    appearance_label = ctk.CTkLabel(
        window,
        text="APPEARANCE",
        font=("Arial", 16, "bold"),
        text_color="#FFFFFF"
    )

    appearance_label.pack(
        anchor="w",
        padx=30,
        pady=(25, 10)
    )


    theme_switch = ctk.CTkSwitch(
        window,
        text="Dark Mode"
    )

    theme_switch.select()

    theme_switch.pack(
        anchor="w",
        padx=30,
        pady=10
    )

    ctk.CTkLabel(window, text="LANGUAGE", font=("Arial", 16, "bold"), text_color="#FFFFFF").pack(anchor="w", padx=30, pady=(12, 5))
    language = ctk.StringVar(value=load_config().get("language", "nl"))
    def save_language(value):
        config = load_config(); config["language"] = value; save_config(config)
    ctk.CTkSegmentedButton(window, values=["nl", "en"], variable=language, command=save_language).pack(anchor="w", padx=30, pady=(0, 5))

    # ========================================================
    # PERSONALIZATION
    # ========================================================
    ctk.CTkLabel(window, text="PERSONALIZATION", font=("Arial", 16, "bold"), text_color="#FFFFFF").pack(anchor="w", padx=30, pady=(15, 7))
    personalization = load_config().get("personalization", {})
    wallpaper_mode = ctk.StringVar(value=personalization.get("wallpaper_mode", "fill"))
    wallpaper_status = ctk.CTkLabel(window, text="Default background" if not personalization.get("wallpaper_path") else "Custom background selected", text_color="#8FA9BB")
    wallpaper_status.pack(anchor="w", padx=30, pady=2)
    def apply_wallpaper(path=None):
        config = load_config()
        personal = config.setdefault("personalization", {})
        if path:
            try:
                Image.open(path).verify()
                personal["wallpaper_path"] = str(copy_wallpaper(path))
                wallpaper_status.configure(text="Custom background applied")
            except Exception:
                wallpaper_status.configure(text="Unsupported or damaged image", text_color="#FF8080")
                return
        personal["wallpaper_mode"] = wallpaper_mode.get()
        save_config(config)
        if getattr(app, "desktop", None): app.desktop.reload_wallpaper()
    def choose_wallpaper():
        path = filedialog.askopenfilename(parent=window, title="Choose background", filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp")])
        if path: apply_wallpaper(path)
    def restore_wallpaper():
        config = load_config(); config.setdefault("personalization", {})["wallpaper_path"] = ""; config["personalization"]["wallpaper_mode"] = wallpaper_mode.get(); save_config(config)
        wallpaper_status.configure(text="Default background restored", text_color="#8FA9BB")
        if getattr(app, "desktop", None): app.desktop.reload_wallpaper()
    wallpaper_actions = ctk.CTkFrame(window, fg_color="transparent"); wallpaper_actions.pack(anchor="w", padx=30, pady=4)
    ctk.CTkButton(wallpaper_actions, text="CHOOSE BACKGROUND", width=180, command=choose_wallpaper).pack(side="left", padx=(0, 6))
    ctk.CTkButton(wallpaper_actions, text="RESTORE DEFAULT", width=150, fg_color="#303847", command=restore_wallpaper).pack(side="left")
    ctk.CTkSegmentedButton(window, values=["fill", "fit", "stretch", "center"], variable=wallpaper_mode, command=lambda _value: apply_wallpaper()).pack(anchor="w", padx=30, pady=(2, 6))

    # ========================================================
    # APPEARANCE & MOTION
    # ========================================================
    ctk.CTkLabel(window, text="APPEARANCE & MOTION", font=("Arial", 16, "bold"), text_color="#FFFFFF").pack(anchor="w", padx=30, pady=(18, 8))
    motion = load_config().get("motion", {})
    animations_enabled = ctk.BooleanVar(value=motion.get("enabled", True))
    speed = ctk.StringVar(value=motion.get("speed", "normal"))
    def save_motion(*_args):
        config = load_config()
        config["motion"] = {"enabled": animations_enabled.get(), "speed": speed.get()}
        save_config(config)
    ctk.CTkSwitch(window, text="Enable interface animations", variable=animations_enabled, command=save_motion).pack(anchor="w", padx=30, pady=4)
    ctk.CTkSegmentedButton(window, values=["fast", "normal", "calm"], variable=speed, command=save_motion).pack(anchor="w", padx=30, pady=(4, 8))

    boot = load_config().get("boot", {})
    boot_enabled = ctk.BooleanVar(value=boot.get("enabled", True))
    reduced_motion = ctk.BooleanVar(value=boot.get("reduced_motion", False))
    def save_boot_options():
        config = load_config()
        config["boot"] = {
            "enabled": boot_enabled.get(),
            "reduced_motion": reduced_motion.get(),
        }
        save_config(config)
    ctk.CTkSwitch(window, text="Enable boot animation", variable=boot_enabled,
                  command=save_boot_options).pack(anchor="w", padx=30, pady=2)
    ctk.CTkSwitch(window, text="Reduce boot motion", variable=reduced_motion,
                  command=save_boot_options).pack(anchor="w", padx=30, pady=(2, 6))

    # ========================================================
    # LOCAL AI RUNTIME
    # ========================================================
    ctk.CTkLabel(window, text="LOCAL AI RUNTIME", font=("Arial", 16, "bold"), text_color="#FFFFFF").pack(anchor="w", padx=30, pady=(12, 6))
    ai_options = load_config().get("ai", {})
    runtime_auto = ctk.BooleanVar(value=ai_options.get("auto_start_runtime", True))
    ollama_path = ctk.StringVar(value=ai_options.get("ollama_path", ""))
    runtime_status = ctk.CTkLabel(window, text="Lokale Ollama-status wordt gecontroleerd.", text_color="#8FA9BB", justify="left", wraplength=560)
    def save_ai_options(*_args):
        config = load_config(); ai = config.setdefault("ai", {})
        ai["auto_start_runtime"] = runtime_auto.get(); ai["ollama_path"] = ollama_path.get().strip(); save_config(config)
    ctk.CTkSwitch(window, text="Start AI-runtime automatisch met MarwanaOS", variable=runtime_auto, command=save_ai_options).pack(anchor="w", padx=30, pady=2)
    ctk.CTkEntry(window, textvariable=ollama_path, placeholder_text="Optioneel pad naar ollama.exe", width=430).pack(anchor="w", padx=30, pady=(3, 4))
    ctk.CTkButton(window, text="OPSLAAN AI-PAD", width=150, command=save_ai_options).pack(anchor="w", padx=30, pady=(0, 4))
    runtime_status.pack(anchor="w", padx=30, pady=(0, 5))
    def refresh_runtime():
        runtime_status.configure(text="AI-runtime wordt gecontroleerd…", text_color="#8FA9BB")
        manager = getattr(app, "ai_runtime", None) or AIRuntimeManager()
        def done(ready, status):
            window.after(0, lambda: runtime_status.configure(text=("Ollama API is bereikbaar." if ready else status.get("last_error") or status.get("message")), text_color="#55CC88" if ready else "#CC5555"))
        manager.ensure_running_background(done, force=True)
    ctk.CTkButton(window, text="AI-RUNTIME CONTROLEREN / STARTEN", width=260, command=refresh_runtime).pack(anchor="w", padx=30, pady=(0, 8))


    # ========================================================
    # KEYBOARD SHORTCUTS
    # ========================================================

    shortcut_label = ctk.CTkLabel(
        window,
        text="KEYBOARD SHORTCUT",
        font=("Arial", 16, "bold"),
        text_color="#FFFFFF"
    )

    shortcut_label.pack(
        anchor="w",
        padx=30,
        pady=(20, 10)
    )


    shortcut_value = ctk.CTkLabel(
        window,
        text=app.hotkey_manager.get_shortcut(),
        font=("Consolas", 14),
        text_color="#55CC88"
    )

    shortcut_value.pack(
        anchor="w",
        padx=30,
        pady=(0, 10)
    )


    # ========================================================
    # CHANGE BUTTON
    # ========================================================

    changing = False


    def change_shortcut():

        nonlocal changing

        if changing:
            return

        changing = True

        shortcut_value.configure(
            text="PRESS KEY COMBINATION...",
            text_color="#AAAAAA"
        )

        window.focus_force()


        def capture(event):

            nonlocal changing

            # ------------------------------------------------
            # IGNORE SINGLE MODIFIER KEYS
            # ------------------------------------------------

            if event.keysym in (
                "Alt_L",
                "Alt_R",
                "Control_L",
                "Control_R",
                "Shift_L",
                "Shift_R"
            ):

                return


            # ------------------------------------------------
            # BUILD TKINTER SHORTCUT
            # ------------------------------------------------

            modifiers = []

            if event.state & 0x0004:
                modifiers.append("Control")

            if event.state & 0x0001:
                modifiers.append("Shift")

            if event.state & 0x0008:
                modifiers.append("Alt")


            key = event.keysym


            if modifiers:

                shortcut = (
                    "<"
                    + "-".join(modifiers)
                    + "-"
                    + key
                    + ">"
                )

            else:

                shortcut = (
                    "<"
                    + key
                    + ">"
                )


            # ------------------------------------------------
            # SAVE SHORTCUT
            # ------------------------------------------------

            app.hotkey_manager.set_shortcut(
                shortcut
            )


            shortcut_value.configure(
                text=shortcut,
                text_color="#55CC88"
            )


            window.unbind(
                "<Key>"
            )

            changing = False


        window.bind(
            "<Key>",
            capture
        )


    change_button = ctk.CTkButton(
        window,
        text="CHANGE SHORTCUT",
        width=200,
        height=40,
        corner_radius=8,
        fg_color="#151515",
        hover_color="#252525",
        command=change_shortcut
    )

    change_button.pack(
        anchor="w",
        padx=30,
        pady=5
    )


    # ========================================================
    # UPDATES
    # ========================================================

    updates_label = ctk.CTkLabel(
        window,
        text="UPDATES",
        font=("Arial", 16, "bold"),
        text_color="#FFFFFF"
    )

    updates_label.pack(
        anchor="w",
        padx=30,
        pady=(15, 5)
    )


    update_status = ctk.CTkLabel(
        window,
        text=(
            f"Current version: {get_version()}\n"
            "Update status: NOT CHECKED"
        ),
        justify="left",
        font=("Consolas", 13),
        text_color="#888888"
    )

    update_status.pack(
        anchor="w",
        padx=30,
        pady=(0, 10)
    )


    def check_updates():
        update_button.configure(
            text="CHECKING...",
            state="disabled"
        )
        update_status.configure(
            text="Checking for updates in background...",
            text_color="#8FA9BB"
        )

        from core.auto_update import auto_update_service

        def _on_check_done(status):
            def _apply():
                update_button.configure(
                    text="CHECK FOR UPDATES",
                    state="normal"
                )
                if status.error_message:
                    update_status.configure(
                        text=(
                            f"Could not check for updates.\n"
                            f"{status.error_message}"
                        ),
                        text_color="#CC5555"
                    )
                elif status.is_available:
                    install_button.configure(state="normal")
                    update_status.configure(
                        text=(
                            f"Current version: {status.current_version}\n"
                            f"Latest version:  {status.latest_version}\n\n"
                            f"{(status.release_notes or 'UPDATE AVAILABLE')[:400]}\n\n"
                            "Press INSTALL UPDATE to proceed."
                        ),
                        text_color="#55CC88"
                    )
                else:
                    update_status.configure(
                        text=(
                            f"Current version: {status.current_version}\n"
                            f"Latest version:  {status.latest_version}\n\n"
                            "YOU ARE UP TO DATE"
                        ),
                        text_color="#55CC88"
                    )
            window.after(0, _apply)

        auto_update_service.check_for_updates_async(manual=True, on_complete=_on_check_done)


    update_button = ctk.CTkButton(
        window,
        text="CHECK FOR UPDATES",
        width=250,
        height=40,
        corner_radius=8,
        fg_color="#151515",
        hover_color="#252525",
        command=check_updates
    )

    update_button.pack(
        anchor="w",
        padx=30,
        pady=5
    )


    def install_update():
        from tkinter import messagebox
        from core.auto_update import auto_update_service

        status = auto_update_service.get_last_status()
        if status is None or not status.is_available:
            return

        notes = (status.release_notes or "").strip()
        prompt = (
            f"MarwanaOS {status.latest_version} is ready to install.\n\n"
            f"Current version: {status.current_version}\n"
        )
        if notes:
            prompt += f"\nRelease notes:\n{notes[:800]}\n"
        prompt += "\nMarwanaOS will close, download and verify the update, then restart.\nContinue?"

        if not messagebox.askyesno("Install Update", prompt, parent=window):
            return

        install_button.configure(text="STARTING UPDATER...", state="disabled")
        if auto_update_service.install_update():
            # Give the updater a moment to start, then exit so it can swap files.
            app.after(800, app.destroy)
        else:
            install_button.configure(text="INSTALL UPDATE", state="normal")
            update_status.configure(
                text="Could not start the updater. See logs for details.",
                text_color="#CC5555"
            )


    install_button = ctk.CTkButton(
        window,
        text="INSTALL UPDATE",
        width=250,
        height=40,
        corner_radius=8,
        fg_color="#1d4ed8",
        hover_color="#1e40af",
        state="disabled",
        command=install_update
    )

    install_button.pack(
        anchor="w",
        padx=30,
        pady=(0, 5)
    )


    # ========================================================
    # NOTIFICATIONS
    # ========================================================
    ctk.CTkLabel(window, text="NOTIFICATIONS", font=("Arial", 16, "bold"), text_color="#FFFFFF").pack(anchor="w", padx=30, pady=(15, 6))
    notif_cfg = load_config().get("notifications", {})
    notifs_enabled = ctk.BooleanVar(value=notif_cfg.get("enabled", True))
    notifs_sound = ctk.BooleanVar(value=notif_cfg.get("sound", False))
    notifs_duration = ctk.StringVar(value=str(int(notif_cfg.get("display_duration_seconds", 4.0))))

    def save_notif_settings(*_args):
        cfg = load_config()
        nc = cfg.setdefault("notifications", {})
        nc["enabled"] = notifs_enabled.get()
        nc["sound"] = notifs_sound.get()
        try:
            nc["display_duration_seconds"] = float(notifs_duration.get())
        except ValueError:
            nc["display_duration_seconds"] = 4.0
        save_config(cfg)

    ctk.CTkSwitch(window, text="Toon toastmeldingen", variable=notifs_enabled, command=save_notif_settings).pack(anchor="w", padx=30, pady=2)
    ctk.CTkSwitch(window, text="Meldinggeluid inschakelen (standaard uit)", variable=notifs_sound, command=save_notif_settings).pack(anchor="w", padx=30, pady=2)

    dur_frame = ctk.CTkFrame(window, fg_color="transparent")
    dur_frame.pack(anchor="w", padx=30, pady=(4, 6))
    ctk.CTkLabel(dur_frame, text="Weergaveduur:", font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 10))
    ctk.CTkSegmentedButton(dur_frame, values=["2", "4", "6", "8"], variable=notifs_duration, command=save_notif_settings).pack(side="left")

    # ========================================================
    # SYSTEM INFORMATION
    # ========================================================

    system_label = ctk.CTkLabel(
        window,
        text=(
            "SYSTEM\n\n"
            f"MarwanaOS v{get_version()}\n"
            "Python Engine: ONLINE\n"
            "GUI Engine: ONLINE\n"
            "System Monitor: ONLINE"
        ),
        justify="left",
        font=("Consolas", 13),
        text_color="#888888"
    )

    system_label.pack(
        anchor="w",
        padx=30,
        pady=20
    )

