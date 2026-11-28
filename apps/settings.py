import copy
import os
import sys
import platform
from pathlib import Path
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image

from core.window_manager import register_window
from core.version import get_version
from core.config import DEFAULT_CONFIG, CONFIG_FILE, last_config_error, load_config, save_config
from core.data_store import copy_wallpaper
from core.ai_runtime import AIRuntimeManager
from core.i18n import tr
from ui.design import BORDER, MUTED, TEXT, font, primary, style_entry, style_scroll


def open_settings(app):

    def T(key, **values):
        return tr("settings." + key, **values)

    window = ctk.CTkToplevel(app)

    window.title(
        "MarwanaOS // " + T("window_title")
    )

    window.geometry(
        "940x660"
    )

    window.configure(
        fg_color="#0A1018"
    )

    register_window(
        window,
        "SETTINGS"
    )

    # ========================================================
    # SHARED HELPERS
    # ========================================================

    def save_section(section_name, values):
        config = load_config()
        config[section_name] = values
        save_config(config)

    def switch_row(parent, text, variable, command):
        ctk.CTkSwitch(
            parent,
            text=text,
            variable=variable,
            command=command
        ).pack(
            anchor="w",
            padx=20,
            pady=3
        )

    def sublabel(parent, text):
        ctk.CTkLabel(
            parent,
            text=text,
            font=font("small", "bold"),
            text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(10, 2))

    def segmented(parent, options, variable, command, **kwargs):
        """Segmented button whose labels are translated; `variable` keeps the raw config value."""
        labels = {value: label for value, label in options}
        display = ctk.StringVar(value=labels.get(variable.get(), variable.get()))

        def on_pick(label):
            for value, option_label in options:
                if option_label == label:
                    variable.set(value)
                    if command:
                        command(value)
                    return

        return ctk.CTkSegmentedButton(
            parent, values=[label for _, label in options],
            variable=display, command=on_pick, **kwargs
        )

    active_capture = {"fn": None}  # ensures only one shortcut capture is live

    def shortcut_editor(parent, label, current_getter, apply_fn, default_key, validate_fn=None):
        """One shortcut row: current value + change/reset buttons with capture."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(4, 6))

        value_label = ctk.CTkLabel(
            row, text=current_getter(),
            font=("Consolas", 14), text_color="#4CC38A"
        )
        value_label.pack(side="left")

        ctk.CTkLabel(
            row, text=label, font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(side="left", padx=(12, 0))

        state = {"changing": False}

        def finish_capture(cancelled=False):
            state["changing"] = False
            if active_capture["fn"] is finish_capture:
                active_capture["fn"] = None
            window.unbind("<Key>")
            window.unbind("<Escape>")
            if cancelled:
                value_label.configure(text=current_getter(), text_color="#4CC38A")

        def capture(event):
            if event.keysym in (
                "Alt_L", "Alt_R", "Control_L", "Control_R",
                "Shift_L", "Shift_R"
            ):
                return
            if event.keysym == "Escape":
                finish_capture(cancelled=True)
                return

            modifiers = []
            if event.state & 0x0004:
                modifiers.append("Control")
            if event.state & 0x0001:
                modifiers.append("Shift")
            if event.state & 0x0008:
                modifiers.append("Alt")

            key = event.keysym
            shortcut = "<" + ("-".join(modifiers) + "-" if modifiers else "") + key + ">"

            if validate_fn is not None:
                problem = validate_fn(shortcut)
                if problem:
                    value_label.configure(text=problem, text_color="#FF6B6B")
                    return

            apply_fn(shortcut)
            finish_capture()
            value_label.configure(text=current_getter(), text_color="#4CC38A")

        def start_capture():
            if state["changing"]:
                return
            if active_capture["fn"]:
                active_capture["fn"](cancelled=True)
            state["changing"] = True
            active_capture["fn"] = finish_capture
            value_label.configure(
                text=T("press_combo"), text_color="#8FA9BB"
            )
            window.focus_force()
            window.bind("<Key>", capture)
            window.bind("<Escape>", lambda _e: finish_capture(cancelled=True))

        def reset_default():
            apply_fn(DEFAULT_CONFIG[default_key])
            value_label.configure(text=current_getter(), text_color="#4CC38A")

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right")
        ctk.CTkButton(
            btns, text=T("change_shortcut"), width=140, height=32,
            fg_color="#111B28", hover_color="#182636",
            command=start_capture
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("reset_default"), width=110, height=32,
            fg_color="#1D3145", hover_color="#28536F",
            command=reset_default
        ).pack(side="left")

    def validate_main_shortcut(shortcut):
        try:
            app.hotkey_manager.parse_shortcut(shortcut)
        except ValueError:
            return T("invalid_shortcut", shortcut=shortcut)
        if shortcut != app.hotkey_manager.get_shortcut() and not app.hotkey_manager.is_shortcut_available(shortcut):
            return T("unavailable_shortcut", shortcut=shortcut)
        return None

    def apply_main_shortcut(shortcut):
        app.hotkey_manager.set_shortcut(shortcut)

    def apply_palette_shortcut(shortcut):
        config = load_config()
        config["palette_hotkey"] = shortcut
        save_config(config)
        if hasattr(app, "rebind_palette_hotkey"):
            app.rebind_palette_hotkey()


    # ========================================================
    # LAYOUT: NAV + CONTENT
    # ========================================================

    root = ctk.CTkFrame(window, fg_color="transparent")
    root.pack(fill="both", expand=True, padx=10, pady=10)

    nav = ctk.CTkFrame(root, width=210, fg_color="#070B12", corner_radius=14,
                      border_width=1, border_color=BORDER)
    nav.pack(side="left", fill="y")
    nav.pack_propagate(False)

    search_var = ctk.StringVar()
    search_box = ctk.CTkEntry(
        nav,
        textvariable=search_var,
        placeholder_text=T("search_placeholder"),
        width=180,
        height=36
    )
    style_entry(search_box, font=font("small"))
    search_box.pack(anchor="w", padx=12, pady=(14, 6))

    nav_buttons = {}
    current_page = {"key": None}

    content_area = ctk.CTkFrame(root, fg_color="transparent")
    content_area.pack(side="left", fill="both", expand=True, padx=(10, 0))

    scroll = ctk.CTkScrollableFrame(content_area, fg_color="transparent")
    style_scroll(scroll)
    scroll.pack(fill="both", expand=True)

    pages = {}

    def page_frame(key):
        frame = ctk.CTkFrame(scroll, fg_color="transparent")
        pages[key] = frame
        return frame

    def select_page(key):
        if current_page["key"] == key:
            return
        current_page["key"] = key
        for page_key, frame in pages.items():
            if page_key == key:
                frame.pack(fill="both", expand=True, padx=10, pady=(4, 16))
            else:
                frame.pack_forget()
        for nav_key, button in nav_buttons.items():
            if nav_key == key:
                button.configure(fg_color="#1D3145", text_color="#FFFFFF")
            else:
                button.configure(fg_color="transparent", text_color="#8FA9BB")
        try:
            scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass


    # ========================================================
    # CATEGORY BUILDERS
    # ========================================================

    def build_home(p):
        ctk.CTkLabel(
            p, text=T("home_title"), font=font("title", "bold"), text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            p, text=T("home_desc"), font=font("body"),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 12))

        info = ctk.CTkFrame(p, fg_color="#111B28", corner_radius=12)
        info.pack(fill="x", padx=20, pady=4)
        ctk.CTkLabel(
            info,
            text=(
                f"MarwanaOS v{get_version()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Platform: {platform.platform()}"
            ),
            justify="left", font=("Consolas", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=14)

        config_error = last_config_error()
        if config_error:
            ctk.CTkLabel(
                info,
                text=f"{T('config_warning')}\n{T('error')}: {config_error}",
                justify="left", font=("Consolas", 12), text_color="#FF6B6B"
            ).pack(anchor="w", padx=20, pady=(0, 14))

        # ---- Quick stats card ----
        stats = ctk.CTkFrame(p, fg_color="#111B28", corner_radius=12)
        stats.pack(fill="x", padx=20, pady=4)
        try:
            from core.notification_service import notification_service
            unread = notification_service.get_unread_count()
        except Exception:
            unread = "—"
        try:
            cfg_now = load_config()
            fav_count = len(cfg_now.get("favorites", []))
            recent_count = len(cfg_now.get("recent_apps", []))
        except Exception:
            fav_count = recent_count = "—"
        try:
            from core.config import APP_DATA_DIR
            backups = sorted((APP_DATA_DIR / "backups").glob("*.mbak"),
                             key=lambda f: f.stat().st_mtime, reverse=True)
            last_backup = backups[0].stat().st_mtime if backups else None
            import datetime as _dt
            last_backup_txt = (_dt.datetime.fromtimestamp(last_backup).strftime("%Y-%m-%d %H:%M")
                               if last_backup else T("never"))
        except Exception:
            last_backup_txt = "—"
        ctk.CTkLabel(
            stats,
            text=(
                f"{T('stat_unread')}: {unread}\n"
                f"{T('stat_favorites')}: {fav_count}   {T('stat_recent')}: {recent_count}\n"
                f"{T('stat_last_backup')}: {last_backup_txt}"
            ),
            justify="left", font=("Consolas", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=14)

    def build_appearance(p):
        sublabel(p, T("language"))
        language = ctk.StringVar(value=load_config().get("language", "nl"))

        def save_language(value):
            config = load_config()
            config["language"] = value
            save_config(config)

        segmented(
            p,
            [("nl", T("lang_nl")), ("en", T("lang_en"))],
            language, save_language
        ).pack(anchor="w", padx=20, pady=(0, 8))

        personalization = load_config().get("personalization", {})
        wallpaper_mode = ctk.StringVar(value=personalization.get("wallpaper_mode", "fill"))
        wallpaper_status = ctk.CTkLabel(
            p,
            text=T("wallpaper_default") if not personalization.get("wallpaper_path") else T("wallpaper_custom"),
            text_color="#8FA9BB"
        )
        wallpaper_status.pack(anchor="w", padx=20, pady=2)

        def apply_wallpaper(path=None):
            config = load_config()
            personal = config.setdefault("personalization", {})
            if path:
                try:
                    Image.open(path).verify()
                    personal["wallpaper_path"] = str(copy_wallpaper(path))
                    wallpaper_status.configure(text=T("wallpaper_applied"))
                except Exception:
                    wallpaper_status.configure(text=T("wallpaper_broken"), text_color="#FF6B6B")
                    return
            personal["wallpaper_mode"] = wallpaper_mode.get()
            save_config(config)
            if getattr(app, "desktop", None):
                app.desktop.reload_wallpaper()

        def choose_wallpaper():
            path = filedialog.askopenfilename(
                parent=window,
                title=T("choose_background"),
                filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp")]
            )
            if path:
                apply_wallpaper(path)

        def restore_wallpaper():
            config = load_config()
            config.setdefault("personalization", {})["wallpaper_path"] = ""
            config["personalization"]["wallpaper_mode"] = wallpaper_mode.get()
            save_config(config)
            wallpaper_status.configure(text=T("wallpaper_restored"), text_color="#8FA9BB")
            if getattr(app, "desktop", None):
                app.desktop.reload_wallpaper()

        wallpaper_actions = ctk.CTkFrame(p, fg_color="transparent")
        wallpaper_actions.pack(anchor="w", padx=20, pady=4)
        ctk.CTkButton(
            wallpaper_actions, text=T("choose_background"), width=180, command=choose_wallpaper
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            wallpaper_actions, text=T("restore_default"), width=150,
            fg_color="#1D3145", command=restore_wallpaper
        ).pack(side="left")
        segmented(
            p,
            [(v, T("wallpaper_" + v)) for v in ("fill", "fit", "stretch", "center")],
            wallpaper_mode, lambda _value: apply_wallpaper()
        ).pack(anchor="w", padx=20, pady=(2, 6))

        sublabel(p, T("motion"))
        motion = load_config().get("motion", {})
        animations_enabled = ctk.BooleanVar(value=motion.get("enabled", True))
        speed = ctk.StringVar(value=motion.get("speed", "normal"))

        def save_motion(*_args):
            save_section("motion", {
                "enabled": animations_enabled.get(),
                "speed": speed.get()
            })

        switch_row(p, T("animations_enabled"), animations_enabled, save_motion)
        segmented(
            p,
            [(v, T("speed_" + v)) for v in ("fast", "normal", "calm")],
            speed, save_motion
        ).pack(anchor="w", padx=20, pady=(4, 6))

        sublabel(p, T("boot"))
        boot = load_config().get("boot", {})
        boot_enabled = ctk.BooleanVar(value=boot.get("enabled", True))
        reduced_motion = ctk.BooleanVar(value=boot.get("reduced_motion", False))

        def save_boot_options():
            save_section("boot", {
                "enabled": boot_enabled.get(),
                "reduced_motion": reduced_motion.get()
            })

        switch_row(p, T("boot_enabled"), boot_enabled, save_boot_options)
        switch_row(p, T("reduced_motion"), reduced_motion, save_boot_options)

        sublabel(p, T("accessibility"))
        text_scale = ctk.StringVar(
            value=str(load_config().get("accessibility", {}).get("text_scale", 1.0))
        )

        def save_text_scale(value):
            config = load_config()
            config.setdefault("accessibility", {})["text_scale"] = float(value)
            save_config(config)
            ctk.set_widget_scaling(float(value))

        ctk.CTkLabel(
            p, text=T("interface_scale"), font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=(2, 4))
        segmented(
            p,
            [("1.0", "100%"), ("1.15", "115%"), ("1.3", "130%")],
            text_scale, save_text_scale
        ).pack(anchor="w", padx=20, pady=(0, 10))

        sublabel(p, T("accent_color"))
        accent_status = ctk.CTkLabel(
            p, text=T("accent_restart_note"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        )
        accent_status.pack(anchor="w", padx=20, pady=(0, 6))

        ACCENT_PRESETS = [
            "#58D6E8", "#4A90E2", "#4CC38A",
            "#7C3AED", "#FF9800", "#EC407A",
        ]
        swatch_row = ctk.CTkFrame(p, fg_color="transparent")
        swatch_row.pack(anchor="w", padx=20, pady=(0, 6))

        def pick_accent(color):
            config = load_config()
            config.setdefault("personalization", {})["accent_color"] = color
            save_config(config)
            accent_status.configure(text=T("accent_saved", color=color))

        for color in ACCENT_PRESETS:
            ctk.CTkButton(
                swatch_row, text="", width=36, height=36,
                fg_color=color, hover_color=color,
                border_width=1, border_color="#333333",
                command=lambda c=color: pick_accent(c)
            ).pack(side="left", padx=(0, 6))

    def build_ai(p):
        ai_options = load_config().get("ai", {})
        runtime_auto = ctk.BooleanVar(value=ai_options.get("auto_start_runtime", True))
        ollama_path = ctk.StringVar(value=ai_options.get("ollama_path", ""))
        ai_context = ctk.StringVar(value=str(ai_options.get("context_size", 2048)))
        ai_keep_alive = ctk.StringVar(value=ai_options.get("keep_alive", "5m"))
        ai_mode = ctk.StringVar(value=ai_options.get("last_mode", "Balanced+ Mode"))
        ai_preload = ctk.BooleanVar(value=ai_options.get("preload_model", False))
        ai_token_budget = ctk.StringVar(value=str(ai_options.get("history_token_budget", 1600)))

        def save_ai_options(*_args):
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["auto_start_runtime"] = runtime_auto.get()
            ai["ollama_path"] = ollama_path.get().strip()
            try:
                ai["context_size"] = int(ai_context.get())
            except ValueError:
                ai["context_size"] = 2048
            ai["keep_alive"] = ai_keep_alive.get()
            ai["preload_model"] = ai_preload.get()
            try:
                ai["history_token_budget"] = max(200, int(ai_token_budget.get()))
            except (TypeError, ValueError):
                ai["history_token_budget"] = 1600
            save_config(config)

        def save_ai_mode(mode):
            config = load_config()
            config.setdefault("ai", {})["last_mode"] = mode
            save_config(config)

        switch_row(p, T("ai_auto_start"), runtime_auto, save_ai_options)

        ctk.CTkEntry(
            p, textvariable=ollama_path,
            placeholder_text=T("ollama_path_placeholder"), width=430
        ).pack(anchor="w", padx=20, pady=(3, 4))
        ctk.CTkButton(
            p, text=T("save_ai_path"), width=150, command=save_ai_options
        ).pack(anchor="w", padx=20, pady=(0, 4))

        ai_row = ctk.CTkFrame(p, fg_color="transparent")
        ai_row.pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkLabel(ai_row, text=T("context_size"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row, values=["1024", "2048", "4096", "8192"],
            variable=ai_context, command=lambda _v: save_ai_options(), width=110
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(ai_row, text=T("keep_alive"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row, values=["1m", "5m", "15m", "30m"],
            variable=ai_keep_alive, command=lambda _v: save_ai_options(), width=110
        ).pack(side="left")

        ai_row2 = ctk.CTkFrame(p, fg_color="transparent")
        ai_row2.pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkLabel(ai_row2, text=T("history_budget"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row2, values=["512", "900", "1400", "2000", "3000"],
            variable=ai_token_budget, command=lambda _v: save_ai_options(), width=100
        ).pack(side="left", padx=(0, 16))
        switch_row(p, T("preload_model"), ai_preload, save_ai_options)

        ctk.CTkLabel(
            p, text=T("default_model_mode"), font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=(4, 2))
        ctk.CTkOptionMenu(
            p, values=["Potato Mode", "Balanced Mode", "Balanced+ Mode", "Ultra Mode"],
            variable=ai_mode, command=save_ai_mode, width=220
        ).pack(anchor="w", padx=20, pady=(0, 6))

        runtime_status = ctk.CTkLabel(
            p,
            text=T("runtime_unchecked"),
            text_color="#8FA9BB", justify="left", wraplength=560
        )
        runtime_status.pack(anchor="w", padx=20, pady=(0, 5))

        def refresh_runtime():
            runtime_status.configure(text=T("runtime_checking"), text_color="#8FA9BB")
            manager = getattr(app, "ai_runtime", None) or AIRuntimeManager()

            def done(ready, status):
                try:
                    if window.winfo_exists():
                        window.after(0, lambda: runtime_status.configure(
                            text=(T("runtime_ok") if ready else status.get("last_error") or status.get("message")),
                            text_color="#4CC38A" if ready else "#FF6B6B"
                        ))
                except Exception:
                    pass

            manager.ensure_running_background(done, force=True)

        ctk.CTkButton(
            p, text=T("check_runtime"), width=260, command=refresh_runtime
        ).pack(anchor="w", padx=20, pady=(0, 8))

        sublabel(p, T("marwana_chat"))
        ctk.CTkLabel(
            p, text=T("chat_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        def open_chat():
            from apps.marwana_chat import open_marwana_chat
            open_marwana_chat(app)

        ctk.CTkButton(
            p, text=T("open_marwana_chat"), width=220, height=36,
            fg_color="#111B28", hover_color="#182636",
            command=open_chat
        ).pack(anchor="w", padx=20, pady=(0, 6))

    def build_notifications(p):
        notif_cfg = load_config().get("notifications", {})
        notifs_enabled = ctk.BooleanVar(value=notif_cfg.get("enabled", True))
        notifs_sound = ctk.BooleanVar(value=notif_cfg.get("sound", False))
        notifs_duration = ctk.StringVar(value=str(int(notif_cfg.get("display_duration_seconds", 4.0))))
        notif_history = ctk.BooleanVar(value=notif_cfg.get("keep_history", True))
        notif_max_history = ctk.StringVar(value=str(notif_cfg.get("max_history", 100)))
        notif_retention = ctk.StringVar(value=str(notif_cfg.get("retention_days", 7)))
        notif_max_visible = ctk.StringVar(value=str(notif_cfg.get("max_visible_toasts", 4)))
        notif_position = ctk.StringVar(value=notif_cfg.get("position", "top-right"))
        notif_toast_size = ctk.StringVar(value=notif_cfg.get("toast_size", "normal"))
        quiet = notif_cfg.get("quiet_hours", {}) or {}
        q_enabled = ctk.BooleanVar(value=quiet.get("enabled", False))
        q_start = ctk.StringVar(value=str(quiet.get("start", "08:00")))
        q_end = ctk.StringVar(value=str(quiet.get("end", "15:15")))
        q_weekdays = ctk.BooleanVar(value=quiet.get("weekdays_only", True))
        q_schedule = ctk.BooleanVar(value=quiet.get("follow_schedule", False))
        notif_min_priority = ctk.StringVar(value=notif_cfg.get("min_priority", "low"))
        notif_sound_type = ctk.StringVar(value=notif_cfg.get("sound_type", "SystemNotification"))

        def save_notif_settings(*_args):
            cfg = load_config()
            nc = cfg.setdefault("notifications", {})
            nc["enabled"] = notifs_enabled.get()
            nc["sound"] = notifs_sound.get()
            try:
                nc["display_duration_seconds"] = float(notifs_duration.get())
            except ValueError:
                nc["display_duration_seconds"] = 4.0
            nc["keep_history"] = notif_history.get()
            try:
                nc["max_history"] = max(1, int(notif_max_history.get()))
            except ValueError:
                nc["max_history"] = 100
            try:
                nc["retention_days"] = max(1, int(notif_retention.get()))
            except ValueError:
                nc["retention_days"] = 7
            try:
                nc["max_visible_toasts"] = max(1, min(10, int(notif_max_visible.get())))
            except (TypeError, ValueError):
                nc["max_visible_toasts"] = 4
            nc["position"] = notif_position.get()
            nc["toast_size"] = notif_toast_size.get()
            nc["quiet_hours"] = {
                "enabled": q_enabled.get(),
                "start": q_start.get().strip() or "08:00",
                "end": q_end.get().strip() or "15:15",
                "weekdays_only": q_weekdays.get(),
                "follow_schedule": q_schedule.get(),
            }
            nc["min_priority"] = notif_min_priority.get()
            nc["sound_type"] = notif_sound_type.get()
            save_config(cfg)

        switch_row(p, T("show_toasts"), notifs_enabled, save_notif_settings)
        switch_row(p, T("notif_sound"), notifs_sound, save_notif_settings)
        switch_row(p, T("keep_history"), notif_history, save_notif_settings)

        dur_frame = ctk.CTkFrame(p, fg_color="transparent")
        dur_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(dur_frame, text=T("display_duration"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 10))
        ctk.CTkSegmentedButton(
            dur_frame, values=["2", "4", "6", "8"],
            variable=notifs_duration, command=save_notif_settings
        ).pack(side="left")

        history_frame = ctk.CTkFrame(p, fg_color="transparent")
        history_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(history_frame, text=T("max_history"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 6))
        ctk.CTkEntry(
            history_frame, textvariable=notif_max_history, width=70
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(history_frame, text=T("retention_days"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 6))
        ctk.CTkEntry(
            history_frame, textvariable=notif_retention, width=70
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            history_frame, text=T("save"), width=70, command=save_notif_settings
        ).pack(side="left")

        toast_frame = ctk.CTkFrame(p, fg_color="transparent")
        toast_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(toast_frame, text=T("max_visible_toasts"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 6))
        ctk.CTkEntry(
            toast_frame, textvariable=notif_max_visible, width=50
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(toast_frame, text=T("position"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        segmented(
            toast_frame,
            [(v, T("pos_" + v.replace("-", "_"))) for v in ("top-right", "top-left", "bottom-right", "bottom-left")],
            notif_position, save_notif_settings
        ).pack(side="left")
        ctk.CTkButton(
            toast_frame, text=T("save"), width=70, command=save_notif_settings
        ).pack(side="left", padx=(10, 0))

        size_frame = ctk.CTkFrame(p, fg_color="transparent")
        size_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(size_frame, text=T("toast_size"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        segmented(
            size_frame,
            [(v, T("size_" + v)) for v in ("compact", "normal", "large")],
            notif_toast_size, save_notif_settings
        ).pack(side="left")

        # ---- Quiet hours (Focus mode during lessons) ----
        sublabel(p, T("quiet_hours"))
        ctk.CTkLabel(
            p, text=T("quiet_hours_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))
        switch_row(p, T("quiet_enabled"), q_enabled, save_notif_settings)

        q_frame = ctk.CTkFrame(p, fg_color="transparent")
        q_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(q_frame, text=T("quiet_start"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 6))
        ctk.CTkEntry(q_frame, textvariable=q_start, width=70).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(q_frame, text=T("quiet_end"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 6))
        ctk.CTkEntry(q_frame, textvariable=q_end, width=70).pack(side="left", padx=(0, 16))
        ctk.CTkButton(q_frame, text=T("save"), width=70, command=save_notif_settings).pack(side="left")
        switch_row(p, T("weekdays_only"), q_weekdays, save_notif_settings)
        switch_row(p, T("follow_schedule"), q_schedule, save_notif_settings)

        # ---- Minimum priority + sound type ----
        prio_frame = ctk.CTkFrame(p, fg_color="transparent")
        prio_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(prio_frame, text=T("min_priority"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        segmented(
            prio_frame,
            [(v, T("prio_" + v)) for v in ("low", "normal", "high", "critical")],
            notif_min_priority, save_notif_settings
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(prio_frame, text=T("sound_type"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            prio_frame, width=180,
            values=["SystemNotification", "SystemExclamation", "SystemAsterisk", "SystemHand"],
            variable=notif_sound_type, command=lambda _v: save_notif_settings()
        ).pack(side="left")

        # ---- Custom notification sound file ----
        sound_row = ctk.CTkFrame(p, fg_color="transparent")
        sound_row.pack(anchor="w", padx=20, pady=(4, 6))
        sound_file = ctk.StringVar(value=notif_cfg.get("sound_file", ""))

        def save_sound_file():
            cfg = load_config()
            cfg.setdefault("notifications", {})["sound_file"] = sound_file.get().strip()
            save_config(cfg)

        ctk.CTkLabel(sound_row, text=T("sound_file"), font=("Segoe UI", 12), text_color="#8FA9BB").pack(side="left", padx=(0, 8))
        ctk.CTkEntry(sound_row, textvariable=sound_file, width=220,
                     placeholder_text=T("sound_file_placeholder")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(sound_row, text=T("browse"), width=70, command=lambda: sound_file.set(
            filedialog.askopenfilename(parent=window, title=T("sound_file"),
                                        filetypes=[("WAV", "*.wav")]) or sound_file.get()
        ) or save_sound_file()).pack(side="left", padx=(0, 6))
        ctk.CTkButton(sound_row, text=T("save"), width=70, command=lambda: (save_sound_file(),)).pack(side="left")

        # ---- Clear history ----
        history_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color="#4CC38A")
        history_status.pack(anchor="w", padx=20, pady=(6, 0))

        def clear_history():
            from core.notification_service import notification_service
            count = notification_service.clear_history()
            history_status.configure(text=T("history_cleared", count=count))

        ctk.CTkButton(
            p, text=T("clear_history"), width=220, height=32,
            fg_color="#1D3145", hover_color="#28536F", command=clear_history
        ).pack(anchor="w", padx=20, pady=(4, 6))

        # ---- Per-app notification filters ----
        sublabel(p, T("app_filters"))

        filters_box = ctk.CTkFrame(p, fg_color="transparent")
        filters_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_app_filters():
            for child in filters_box.winfo_children():
                child.destroy()
            filters = load_config().get("notifications", {}).get("app_filters", {})
            if not filters:
                ctk.CTkLabel(
                    filters_box, text=T("no_filters"),
                    font=("Segoe UI", 11), text_color="#5E7386"
                ).pack(anchor="w", pady=2)
            for app_name, allowed in list(filters.items()):
                row = ctk.CTkFrame(filters_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                var = ctk.BooleanVar(value=bool(allowed))

                def toggle(name=app_name, v=var):
                    cfg = load_config()
                    cfg.setdefault("notifications", {}).setdefault("app_filters", {})[name] = bool(v.get())
                    save_config(cfg)

                ctk.CTkSwitch(row, text=app_name, variable=var, command=toggle, width=50).pack(side="left")
                ctk.CTkButton(
                    row, text="✕", width=28, height=24, fg_color="transparent",
                    hover_color="#3A1E24", text_color="#FF6B6B",
                    command=lambda n=app_name: remove_filter(n)
                ).pack(side="right")

            add_row = ctk.CTkFrame(filters_box, fg_color="transparent")
            add_row.pack(fill="x", pady=(6, 2))
            new_app = ctk.StringVar()
            ctk.CTkEntry(add_row, textvariable=new_app, placeholder_text=T("app_name_placeholder"), width=180).pack(side="left", padx=(0, 6))

            def add_filter():
                name = new_app.get().strip()
                if not name:
                    return
                cfg = load_config()
                cfg.setdefault("notifications", {}).setdefault("app_filters", {})[name] = True
                save_config(cfg)
                new_app.set("")
                render_app_filters()

            ctk.CTkButton(add_row, text=T("add_filter"), width=110, command=add_filter).pack(side="left")

        def remove_filter(name):
            cfg = load_config()
            cfg.get("notifications", {}).get("app_filters", {}).pop(name, None)
            save_config(cfg)
            render_app_filters()

        render_app_filters()

    def build_apps(p):
        fav_box = ctk.CTkFrame(p, fg_color="transparent")
        fav_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        registry = getattr(app, "registry", None)
        all_app_names = [item.name for item in getattr(registry, "apps", ())]

        def render_favorites():
            for child in fav_box.winfo_children():
                child.destroy()
            favorites = load_config().get("favorites", [])
            if not favorites:
                ctk.CTkLabel(
                    fav_box, text=T("no_favorites"),
                    font=("Segoe UI", 11), text_color="#5E7386"
                ).pack(anchor="w", pady=2)
            for name in favorites:
                row = ctk.CTkFrame(fav_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text="★ " + name, font=("Segoe UI", 11), text_color="#EAF3F8").pack(side="left")
                ctk.CTkButton(
                    row, text="✕", width=28, height=24, fg_color="transparent",
                    hover_color="#3A1E24", text_color="#FF6B6B",
                    command=lambda n=name: remove_favorite(n)
                ).pack(side="right")

            add_row = ctk.CTkFrame(fav_box, fg_color="transparent")
            add_row.pack(fill="x", pady=(6, 2))
            choices = [n for n in all_app_names if n not in favorites]
            pick = ctk.StringVar(value="")
            menu = ctk.CTkOptionMenu(add_row, values=choices or ["—"], variable=pick, width=200)
            menu.pack(side="left", padx=(0, 6))

            def add_favorite():
                name = pick.get()
                if not name or name == "—":
                    return
                cfg = load_config()
                items = cfg.get("favorites", [])
                if name not in items:
                    cfg["favorites"] = [*items, name]
                    save_config(cfg)
                render_favorites()

            ctk.CTkButton(add_row, text=T("add_favorite"), width=110, command=add_favorite).pack(side="left")

        def remove_favorite(name):
            cfg = load_config()
            cfg["favorites"] = [n for n in cfg.get("favorites", []) if n != name]
            save_config(cfg)
            render_favorites()

        render_favorites()

        recent = load_config().get("recent_apps", [])
        recent_frame = ctk.CTkFrame(p, fg_color="transparent")
        recent_frame.pack(anchor="w", padx=20, pady=(8, 4), fill="x")
        ctk.CTkLabel(
            recent_frame, text=T("recent_apps") + ":", font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(side="left", padx=(0, 10))
        recent_label = ctk.CTkLabel(
            recent_frame,
            text=", ".join(recent) if recent else T("none"),
            font=("Segoe UI", 11), text_color="#5E7386"
        )
        recent_label.pack(side="left", padx=(0, 10))

        def clear_recent():
            cfg = load_config()
            cfg["recent_apps"] = []
            save_config(cfg)
            recent_label.configure(text=T("none"))

        ctk.CTkButton(
            recent_frame, text=T("clear_recent"), width=110, height=28,
            fg_color="#1D3145", hover_color="#28536F", command=clear_recent
        ).pack(side="right")

    def build_privacy(p):
        ctk.CTkLabel(
            p, text=T("display_guard_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        def open_display_guard():
            from apps.display_guard import open_display_guard as _open
            _open(app)

        ctk.CTkButton(
            p, text=T("open_display_guard"), width=220, height=36,
            fg_color="#111B28", hover_color="#182636",
            command=open_display_guard
        ).pack(anchor="w", padx=20, pady=(0, 6))

    def build_shortcuts(p):
        shortcut_editor(
            p, T("main_hotkey"),
            lambda: app.hotkey_manager.get_shortcut(),
            apply_main_shortcut,
            "hotkey",
            validate_main_shortcut
        )
        shortcut_editor(
            p, T("palette_hotkey"),
            lambda: load_config().get("palette_hotkey", "<Control-space>"),
            apply_palette_shortcut,
            "palette_hotkey"
        )

        sublabel(p, T("all_shortcuts"))
        shortcut_rows = [
            (app.hotkey_manager.get_shortcut(), T("sc_toggle")),
            (load_config().get("palette_hotkey", "<Control-space>"), T("sc_palette")),
            ("Ctrl+N", T("sc_notifications")),
            ("F11", T("sc_fullscreen")),
            ("Ctrl+,", T("sc_chat_settings")),
            ("Ctrl+/", T("sc_chat_help")),
            ("Ctrl+M (10s)", T("sc_craft_hold")),
            ("↑ ↑ ↓ ↓ ← → ← → B A", T("sc_konami")),
        ]
        for keys, desc in shortcut_rows:
            row = ctk.CTkFrame(p, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=1)
            ctk.CTkLabel(
                row, text=keys, font=("Consolas", 11),
                text_color="#4CC38A", width=170, anchor="w"
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=desc, font=("Segoe UI", 11),
                text_color="#8FA9BB", anchor="w"
            ).pack(side="left", fill="x", expand=True)

    def build_updates(p):
        updates_cfg = load_config().get("updates", {})
        auto_check_updates = ctk.BooleanVar(value=updates_cfg.get("auto_check_on_startup", True))
        update_channel = ctk.StringVar(value=updates_cfg.get("channel", "stable"))

        def save_update_options(*_args):
            config = load_config()
            upd = config.setdefault("updates", {})
            upd["auto_check_on_startup"] = auto_check_updates.get()
            upd["channel"] = update_channel.get()
            save_config(config)

        switch_row(p, T("auto_check_updates"), auto_check_updates, save_update_options)
        ctk.CTkLabel(
            p, text=T("release_channel"), font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=(4, 2))
        ctk.CTkOptionMenu(
            p, values=["stable", "beta"], variable=update_channel,
            command=lambda _v: save_update_options(), width=160
        ).pack(anchor="w", padx=20, pady=(0, 8))

        update_status = ctk.CTkLabel(
            p,
            text=(
                f"{T('current_version')}: {get_version()}\n"
                f"{T('update_status')}: {T('not_checked')}"
            ),
            justify="left",
            font=("Consolas", 13),
            text_color="#8FA9BB"
        )
        update_status.pack(anchor="w", padx=20, pady=(0, 10))

        def check_updates():
            update_button.configure(text=T("checking"), state="disabled")
            update_status.configure(text=T("checking_background"), text_color="#8FA9BB")

            from core.auto_update import auto_update_service

            def _on_check_done(status):
                def _apply():
                    update_button.configure(text=T("check_updates"), state="normal")
                    if status.error_message:
                        update_status.configure(
                            text=f"{T('check_failed')}\n{status.error_message}",
                            text_color="#FF6B6B"
                        )
                    elif status.is_available:
                        install_button.configure(state="normal")
                        update_status.configure(
                            text=(
                                f"{T('current_version')}: {status.current_version}\n"
                                f"{T('latest_version')}:  {status.latest_version}\n\n"
                                f"{(status.release_notes or T('update_available'))[:400]}\n\n"
                                f"{T('press_install')}"
                            ),
                            text_color="#4CC38A"
                        )
                    else:
                        update_status.configure(
                            text=(
                                f"{T('current_version')}: {status.current_version}\n"
                                f"{T('latest_version')}:  {status.latest_version}\n\n"
                                f"{T('up_to_date')}"
                            ),
                            text_color="#4CC38A"
                        )
                try:
                    if window.winfo_exists():
                        window.after(0, _apply)
                except Exception:
                    pass

            auto_update_service.check_for_updates_async(manual=True, on_complete=_on_check_done)

        update_button = ctk.CTkButton(
            p,
            text=T("check_updates"),
            width=250, height=40, corner_radius=8,
            fg_color="#111B28", hover_color="#182636",
            command=check_updates
        )
        update_button.pack(anchor="w", padx=20, pady=5)

        def install_update():
            from core.auto_update import auto_update_service

            status = auto_update_service.get_last_status()
            if status is None or not status.is_available:
                return

            notes = (status.release_notes or "").strip()
            prompt = (
                f"MarwanaOS {status.latest_version} {T('ready_to_install')}\n\n"
                f"{T('current_version')}: {status.current_version}\n"
            )
            if notes:
                prompt += f"\n{T('release_notes')}:\n{notes[:800]}\n"
            prompt += f"\n{T('updater_warning')}\n{T('continue')}"

            if not messagebox.askyesno(T("install_update"), prompt, parent=window):
                return

            install_button.configure(text=T("starting_updater"), state="disabled")
            if auto_update_service.install_update():
                # Give the updater a moment to start, then exit so it can swap files.
                app.after(800, app.destroy)
            else:
                install_button.configure(text=T("install_update"), state="normal")
                update_status.configure(text=T("updater_failed"), text_color="#FF6B6B")

        install_button = primary(
            p,
            T("install_update"),
            install_update,
            kind="accent",
            width=250, height=40,
            state="disabled",
        )
        install_button.pack(anchor="w", padx=20, pady=(0, 5))

        def show_release_notes():
            from core.config import PROJECT_ROOT
            candidates = []
            if getattr(sys, "frozen", False):
                candidates.append(Path(sys.executable).resolve().parent / "RELEASE_NOTES.md")
            candidates.append(PROJECT_ROOT / "RELEASE_NOTES.md")
            path = next((p for p in candidates if p.is_file()), None)

            dlg = ctk.CTkToplevel(window)
            dlg.title("MarwanaOS // " + T("release_notes"))
            dlg.geometry("680x560")
            dlg.minsize(520, 420)
            dlg.configure(fg_color="#0A1018")
            dlg.transient(window)
            from ui.motion import animate_popup
            animate_popup(dlg)

            if path is None:
                ctk.CTkLabel(
                    dlg, text=T("release_notes_missing"),
                    font=font("small"), text_color=MUTED,
                    justify="left", wraplength=560
                ).pack(anchor="w", padx=20, pady=20)
                return

            try:
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                content = ""
            box = ctk.CTkTextbox(
                dlg, font=("Segoe UI", 11), wrap="word",
                fg_color="#0A1018", text_color="#EAF3F8"
            )
            box.pack(fill="both", expand=True, padx=14, pady=(14, 10))
            box.insert("1.0", content or T("release_notes_missing"))
            box.configure(state="disabled")

        ctk.CTkButton(
            p,
            text=T("release_notes"),
            width=250, height=36, corner_radius=8,
            fg_color="#111B28", hover_color="#182636",
            command=show_release_notes
        ).pack(anchor="w", padx=20, pady=(4, 5))

    def _autostart_command():
        import sys as _sys
        if getattr(_sys, "frozen", False):
            return f'"{_sys.executable}"'
        from core.config import PROJECT_ROOT
        pythonw = Path(_sys.executable).with_name("pythonw.exe")
        exe = str(pythonw) if pythonw.exists() else _sys.executable
        return f'"{exe}" "{PROJECT_ROOT / "main.py"}"'

    def build_panels(p):
        ctk.CTkLabel(
            p, text=T("panels_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 10))

        panels = [
            (T("panel_chat"), T("panel_chat_desc"),
             lambda: __import__("apps.marwana_chat", fromlist=["open_marwana_chat"]).open_marwana_chat(app)),
            (T("panel_guard"), T("panel_guard_desc"),
             lambda: __import__("apps.display_guard", fromlist=["open_display_guard"]).open_display_guard(app)),
        ]
        for title, desc, opener in panels:
            card = ctk.CTkFrame(p, fg_color="#111B28", corner_radius=12)
            card.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(card, text=title, font=("Segoe UI", 13, "bold"),
                         text_color="#FFFFFF").pack(anchor="w", padx=16, pady=(10, 0))
            ctk.CTkLabel(card, text=desc, font=("Segoe UI", 11),
                         text_color="#8FA9BB", justify="left", wraplength=560
                         ).pack(anchor="w", padx=16, pady=(0, 6))
            ctk.CTkButton(
                card, text=T("open"), width=120, height=30,
                fg_color="#111B28", hover_color="#182636", command=opener
            ).pack(anchor="w", padx=16, pady=(0, 12))

    def build_system(p):
        ctk.CTkLabel(
            p,
            text=(
                f"MarwanaOS v{get_version()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Platform: {platform.platform()}\n"
                f"Config: {CONFIG_FILE}"
            ),
            justify="left",
            font=("Consolas", 12),
            text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=(8, 10))

        sublabel(p, T("startup"))
        autostart_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color="#8FA9BB")
        autostart_status.pack(anchor="w", padx=20, pady=(0, 4))

        RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

        def autostart_enabled():
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH)
                try:
                    winreg.QueryValueEx(key, "MarwanaOS")
                    return True
                except FileNotFoundError:
                    return False
                finally:
                    winreg.CloseKey(key)
            except Exception:
                return False

        autostart_var = ctk.BooleanVar(value=autostart_enabled())

        def toggle_autostart():
            try:
                import winreg
                key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH)
                if autostart_var.get():
                    winreg.SetValueEx(key, "MarwanaOS", 0, winreg.REG_SZ, _autostart_command())
                    autostart_status.configure(text=T("autostart_on"), text_color="#4CC38A")
                else:
                    try:
                        winreg.DeleteValue(key, "MarwanaOS")
                    except FileNotFoundError:
                        pass
                    autostart_status.configure(text=T("autostart_off"), text_color="#8FA9BB")
                winreg.CloseKey(key)
            except Exception as err:
                autostart_status.configure(text=str(err), text_color="#FF6B6B")

        switch_row(p, T("start_with_windows"), autostart_var, toggle_autostart)

        minimized_var = ctk.BooleanVar(
            value=bool(load_config().get("startup", {}).get("minimized")))

        def toggle_minimized():
            cfg = load_config()
            cfg.setdefault("startup", {})["minimized"] = minimized_var.get()
            save_config(cfg)

        switch_row(p, T("start_minimized"), minimized_var, toggle_minimized)
        ctk.CTkLabel(
            p, text=T("start_minimized_desc"), font=("Segoe UI", 10),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        shortcut_status = ctk.CTkLabel(
            p, text="", font=("Segoe UI", 11), text_color="#8FA9BB")
        shortcut_status.pack(anchor="w", padx=20, pady=(0, 4))

        def create_start_menu_shortcut():
            import subprocess as _sp
            project_dir = str(Path(__file__).resolve().parent.parent)
            main_py = os.path.join(project_dir, "main.py")
            if not os.path.isfile(main_py):
                shortcut_status.configure(
                    text="main.py niet gevonden", text_color="#FF6B6B")
                return
            frozen = bool(getattr(sys, "frozen", False))
            if frozen:
                target = sys.executable
                arguments = ""
            else:
                target = sys.executable.replace("python.exe", "pythonw.exe")
                if not os.path.isfile(target):
                    target = sys.executable
                arguments = f'"{main_py}"'
            shortcut_dir = os.path.join(
                os.environ.get("APPDATA", os.path.expanduser("~")),
                "Microsoft", "Windows", "Start Menu", "Programs")
            lnk = os.path.join(shortcut_dir, "MarwanaOS.lnk")
            ps = (
                "$ws=New-Object -ComObject WScript.Shell;"
                f"$s=$ws.CreateShortcut('{lnk}');"
                f"$s.TargetPath='{target}';"
                f"$s.Arguments='{arguments}';"
                f"$s.WorkingDirectory='{project_dir}';"
                "$s.Save()"
            )
            try:
                _sp.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    check=True, capture_output=True, timeout=15)
                shortcut_status.configure(
                    text=T("shortcut_created"), text_color="#4CC38A")
            except Exception as err:
                shortcut_status.configure(
                    text=str(err), text_color="#FF6B6B")

        def _shortcut_row(parent):
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(
                row, text=T("start_menu_shortcut"), font=("Segoe UI", 12),
                text_color="#E6F1F8"
            ).pack(side="left")
            ctk.CTkButton(
                row, text=T("create"), width=90, height=30,
                font=("Segoe UI", 11), fg_color="#1B3A4B",
                hover_color="#2A4E63", command=create_start_menu_shortcut
            ).pack(side="right")
        _shortcut_row(p)

        # ---- User profiles ----
        sublabel(p, T("profiles"))
        ctk.CTkLabel(
            p, text=T("profiles_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        import json as _json
        from core.config import APP_DATA_DIR
        PROFILES_FILE = APP_DATA_DIR / "profiles.json"

        def load_profiles():
            try:
                data = _json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}

        def save_profiles(data):
            try:
                from core.storage import write_json as _atomic_write_json
                _atomic_write_json(PROFILES_FILE, data, indent=2)
            except Exception:
                pass

        profile_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color="#4CC38A")
        profile_status.pack(anchor="w", padx=20, pady=(0, 4))
        profile_box = ctk.CTkFrame(p, fg_color="transparent")
        profile_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_profiles():
            for child in profile_box.winfo_children():
                child.destroy()
            profiles = load_profiles()
            if not profiles:
                ctk.CTkLabel(profile_box, text=T("no_profiles"),
                             font=("Segoe UI", 11), text_color="#5E7386").pack(anchor="w", pady=2)
            for name in profiles:
                row = ctk.CTkFrame(profile_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text=name, font=("Segoe UI", 12),
                             text_color="#FFFFFF").pack(side="left")
                ctk.CTkButton(
                    row, text=T("use_profile"), width=90, height=26,
                    fg_color="#111B28", hover_color="#182636",
                    command=lambda n=name: use_profile(n)
                ).pack(side="right", padx=(4, 0))
                ctk.CTkButton(
                    row, text="✕", width=28, height=26, fg_color="transparent",
                    hover_color="#3A1E24", text_color="#FF6B6B",
                    command=lambda n=name: (profiles.pop(n, None), save_profiles(profiles), render_profiles())
                ).pack(side="right")

        def use_profile(name):
            profiles = load_profiles()
            if name in profiles:
                save_config(copy.deepcopy(profiles[name]))
                profile_status.configure(text=T("profile_loaded", name=name), text_color="#4CC38A")

        def save_current_profile():
            name = profile_name.get().strip()
            if not name:
                return
            profiles = load_profiles()
            profiles[name] = copy.deepcopy(load_config())
            save_profiles(profiles)
            profile_name.set("")
            profile_status.configure(text=T("profile_saved", name=name))
            render_profiles()

        profile_row = ctk.CTkFrame(profile_box, fg_color="transparent")
        profile_row.pack(fill="x", pady=(6, 2))
        profile_name = ctk.StringVar()
        ctk.CTkEntry(profile_row, textvariable=profile_name,
                     placeholder_text=T("profile_name_placeholder"), width=180).pack(side="left", padx=(0, 6))
        ctk.CTkButton(profile_row, text=T("save_profile"), width=120,
                      command=save_current_profile).pack(side="left")
        render_profiles()

        # ---- Log level ----
        sublabel(p, T("log_level"))
        log_level = ctk.StringVar(
            value=str(load_config().get("logging", {}).get("level", "info"))
        )

        def save_log_level(_v=None):
            config = load_config()
            config.setdefault("logging", {})["level"] = log_level.get()
            save_config(config)
            ctk.CTkLabel(
                p, text=T("log_level_restart"), font=("Segoe UI", 11),
                text_color="#8FA9BB"
            ).pack(anchor="w", padx=20, pady=(0, 8))

        segmented(
            p,
            [("debug", "DEBUG"), ("info", "INFO"), ("warning", "WARNING")],
            log_level, save_log_level
        ).pack(anchor="w", padx=20, pady=(0, 8))

    def build_data(p):
        ctk.CTkLabel(
            p, text=T("data_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 10))

        data_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color="#4CC38A")
        data_status.pack(anchor="w", padx=20, pady=(0, 6))

        # ---- Scheduled backups ----
        backups_cfg = load_config().get("backups", {})
        auto_backup = ctk.StringVar(value=str(backups_cfg.get("auto", "off")))

        def save_auto_backup(_v=None):
            config = load_config()
            config.setdefault("backups", {})["auto"] = auto_backup.get()
            save_config(config)

        ctk.CTkLabel(
            p, text=T("auto_backup"), font=("Segoe UI", 12), text_color="#8FA9BB"
        ).pack(anchor="w", padx=20, pady=(4, 2))
        segmented(
            p,
            [("off", T("backup_off")), ("daily", T("backup_daily")), ("weekly", T("backup_weekly"))],
            auto_backup, save_auto_backup
        ).pack(anchor="w", padx=20, pady=(0, 8))

        # ---- Restore snapshots ----
        sublabel(p, T("restore_backups"))
        restore_box = ctk.CTkFrame(p, fg_color="transparent")
        restore_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_backups():
            for child in restore_box.winfo_children():
                child.destroy()
            from core.config import APP_DATA_DIR
            files = sorted((APP_DATA_DIR / "backups").glob("*.mbak"),
                           key=lambda f: f.stat().st_mtime, reverse=True)[:10]
            if not files:
                ctk.CTkLabel(restore_box, text=T("no_backups"),
                             font=("Segoe UI", 11), text_color="#5E7386").pack(anchor="w", pady=2)
                return
            for path in files:
                row = ctk.CTkFrame(restore_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text=path.name, font=("Consolas", 11),
                             text_color="#8FA9BB").pack(side="left")
                ctk.CTkButton(
                    row, text=T("restore"), width=90, height=26,
                    fg_color="#111B28", hover_color="#182636",
                    command=lambda f=path: do_restore(f)
                ).pack(side="right")

        def do_restore(path):
            if not messagebox.askyesno(
                T("restore"), T("restore_confirm", name=path.name), parent=window
            ):
                return
            try:
                from core.backup import BackupManager
                from core.config import APP_DATA_DIR
                ok, msg = BackupManager().restore_snapshot(path, APP_DATA_DIR)
                data_status.configure(
                    text=(T("restored_ok") if ok else T("restored_failed", error=msg)),
                    text_color="#4CC38A" if ok else "#FF6B6B"
                )
            except Exception as err:
                data_status.configure(text=str(err), text_color="#FF6B6B")

        render_backups()

        def make_backup():
            try:
                from core.backup import BackupManager
                from core.ai_lab import CHAT_FILE
                from core.chat_sessions import SESSIONS_FILE
                from core.config import APP_DATA_DIR
                sources = [
                    path for path in [
                        CONFIG_FILE,
                        APP_DATA_DIR / "notifications.json",
                        SESSIONS_FILE,
                        CHAT_FILE,
                    ]
                    if path.exists()
                ]
                if not sources:
                    data_status.configure(text=T("backup_failed"), text_color="#FF6B6B")
                    return
                result = BackupManager().create_snapshot(sources, label="manual", max_retention=10)
                if result:
                    data_status.configure(text=T("backup_done", name=result.name))
                else:
                    data_status.configure(text=T("backup_failed"), text_color="#FF6B6B")
            except Exception as err:
                data_status.configure(text=str(err), text_color="#FF6B6B")

        def export_config():
            path = filedialog.asksaveasfilename(
                parent=window, title=T("export_config"),
                defaultextension=".json",
                filetypes=[("JSON", "*.json")]
            )
            if not path:
                return
            try:
                import shutil
                shutil.copy2(CONFIG_FILE, path)
                data_status.configure(text=T("export_done", name=Path(path).name))
            except OSError as err:
                data_status.configure(text=str(err), text_color="#FF6B6B")

        def import_config():
            path = filedialog.askopenfilename(
                parent=window, title=T("import_config"),
                filetypes=[("JSON", "*.json")]
            )
            if not path:
                return
            if not messagebox.askyesno(T("import_config"), T("import_confirm"), parent=window):
                return
            try:
                import shutil
                safety = CONFIG_FILE.parent / "marwanaos.pre-import.json"
                if CONFIG_FILE.exists():
                    shutil.copy2(CONFIG_FILE, safety)
                shutil.copy2(path, CONFIG_FILE)
                data_status.configure(text=T("import_done"), text_color="#4CC38A")
                messagebox.showinfo(T("import_config"), T("import_done"), parent=window)
            except OSError as err:
                data_status.configure(text=str(err), text_color="#FF6B6B")

        def wipe_chats():
            if not messagebox.askyesno(
                T("wipe_chats"), T("wipe_chats_confirm"), parent=window
            ):
                return
            try:
                import core.chat_sessions as chat_sessions
                chat_sessions._write({"version": 1, "sessions": []})
                data_status.configure(text=T("chats_wiped"))
            except Exception as err:
                data_status.configure(text=str(err), text_color="#FF6B6B")

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.pack(anchor="w", padx=20, pady=(0, 6))
        ctk.CTkButton(
            btns, text=T("backup_now"), width=200, height=36,
            fg_color="#111B28", hover_color="#182636", command=make_backup
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("export_config"), width=200, height=36,
            fg_color="#111B28", hover_color="#182636", command=export_config
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("import_config"), width=200, height=36,
            fg_color="#111B28", hover_color="#182636", command=import_config
        ).pack(side="left")

        ctk.CTkButton(
            p, text=T("wipe_chats"), width=220, height=34,
            fg_color="#3A1E24", hover_color="#4A242E",
            command=wipe_chats
        ).pack(anchor="w", padx=20, pady=(10, 20))

    def build_diagnostics(p):
        ctk.CTkLabel(
            p, text=T("diagnostics_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 6))

        log_box = ctk.CTkTextbox(
            p, height=360,
            font=("Consolas", 11),
            fg_color="#0A1018", text_color="#8FA9BB",
            corner_radius=8
        )
        log_box.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        log_box.configure(state="disabled")

        diag_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color="#8FA9BB")
        diag_status.pack(anchor="w", padx=20, pady=(0, 4))

        def refresh_logs():
            from core.logger import MAIN_LOG_FILE
            log_box.configure(state="normal")
            log_box.delete("1.0", "end")
            try:
                lines = MAIN_LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
                tail = lines[-300:]
                log_box.insert("1.0", "\n".join(tail) if tail else T("logs_empty"))
                diag_status.configure(text=T("logs_loaded", count=len(tail)))
            except OSError:
                log_box.insert("1.0", T("logs_empty"))
                diag_status.configure(text=T("logs_missing"))
            log_box.configure(state="disabled")

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.pack(anchor="w", padx=20, pady=(0, 16))
        ctk.CTkButton(
            btns, text=T("refresh_logs"), width=140, height=32,
            fg_color="#111B28", hover_color="#182636", command=refresh_logs
        ).pack(side="left", padx=(0, 6))

        def open_log_folder():
            import os
            from core.logger import LOG_DIR
            try:
                os.startfile(str(LOG_DIR))
            except OSError:
                pass

        ctk.CTkButton(
            btns, text=T("open_log_folder"), width=160, height=32,
            fg_color="#111B28", hover_color="#182636", command=open_log_folder
        ).pack(side="left")

        refresh_logs()

    def build_danger(p):
        ctk.CTkLabel(
            p, text=T("danger_desc"), font=("Segoe UI", 11),
            text_color="#8FA9BB", justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 6))

        def reset_all_settings():
            if not messagebox.askyesno(
                T("reset_all"),
                T("reset_confirm"),
                parent=window
            ):
                return
            save_config(copy.deepcopy(DEFAULT_CONFIG))
            messagebox.showinfo(
                T("reset_all"),
                T("reset_done"),
                parent=window
            )
            window.destroy()

        ctk.CTkButton(
            p,
            text=T("reset_all_button"),
            width=280, height=38, corner_radius=8,
            fg_color="#4A242E", hover_color="#5A2B36",
            command=reset_all_settings
        ).pack(anchor="w", padx=20, pady=(0, 20))


    # ========================================================
    # CATEGORIES
    # ========================================================

    CATEGORIES = [
        ("home", T("nav_home"), T("home_desc"), "home overzicht status",
         build_home),
        ("appearance", T("appearance"), T("appearance_desc"),
         "language wallpaper background motion boot animation", build_appearance),
        ("ai", T("nav_ai"), T("ai_desc"), "ollama model runtime context chat",
         build_ai),
        ("notifications", T("notifications"), T("notifications_desc"),
         "toast alerts sound history filters", build_notifications),
        ("apps", T("nav_apps"), T("pinned_apps_desc"), "favorites pinned recent launch",
         build_apps),
        ("privacy", T("nav_privacy"), T("display_guard_desc"), "privacy power monitor security",
         build_privacy),
        ("panels", T("nav_panels"), T("panels_desc"), "app settings panels chat guard",
         build_panels),
        ("shortcuts", T("shortcuts"), T("shortcuts_desc"), "hotkey keyboard palette command",
         build_shortcuts),
        ("updates", T("updates"), T("updates_desc"), "version upgrade",
         build_updates),
        ("system", T("system"), T("system_desc"), "info diagnostics version",
         build_system),
        ("diagnostics", T("nav_diagnostics"), T("diagnostics_desc"),
         "logs errors troubleshooting crash", build_diagnostics),
        ("data", T("nav_data"), T("data_desc"), "backup export import chats storage",
         build_data),
        ("danger", T("danger"), T("danger_desc"), "reset factory defaults delete",
         build_danger),
    ]

    CATEGORY_ICONS = {
        "home": "🏠", "appearance": "🎨", "ai": "◉", "notifications": "🔔",
        "apps": "▦", "privacy": "🛡", "panels": "🧩", "shortcuts": "⌨", "updates": "⟳",
        "system": "ℹ", "diagnostics": "📋", "data": "💾", "danger": "⚠",
    }

    for key, _title, _desc, _keywords, builder in CATEGORIES:
        page_frame(key)
        builder(pages[key])

    # ========================================================
    # NAV BUTTONS + SEARCH
    # ========================================================

    category_info = {
        key: (title, (title + " " + desc + " " + keywords).casefold())
        for key, title, desc, keywords, _builder in CATEGORIES
    }

    for key, title, _desc, _keywords, _builder in CATEGORIES:
        icon = CATEGORY_ICONS.get(key, "")
        button = ctk.CTkButton(
            nav,
            text=f"{icon}  {title}" if icon else title,
            anchor="w",
            height=38,
            corner_radius=8,
            fg_color="transparent",
            hover_color="#111B28",
            text_color="#8FA9BB",
            font=("Segoe UI", 12),
            command=lambda k=key: select_page(k)
        )
        button.pack(fill="x", padx=8, pady=1)
        nav_buttons[key] = button

    def apply_search(*_args):
        query = search_var.get().casefold().strip()
        visible = [
            key for key, (_title, haystack) in category_info.items()
            if not query or query in haystack
        ]
        # Re-pack nav buttons in category order so filtering keeps the layout.
        for key in category_info:
            nav_buttons[key].pack_forget()
            if key in visible:
                nav_buttons[key].pack(fill="x", padx=8, pady=1)
        if current_page["key"] not in visible:
            if visible:
                select_page(visible[0])
            else:
                for frame in pages.values():
                    frame.pack_forget()

    search_var.trace_add("write", apply_search)

    select_page("home")
