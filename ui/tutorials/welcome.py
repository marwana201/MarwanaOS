"""Welcome & update-introduction dialogs (Phase 5 pilot UI).

Minimal CTk presentation for the coordinator's decision.  All text via
tr() i18n keys; choices persist through coordinator -> progress.  The
dialogs never launch apps or steal focus beyond normal toplevel rules.
"""
from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from core.tutorials import coordinator
from ui.tutorials import _style


def _shell(title_key: str, width: int = 420, height: int = 300):
    win = ctk.CTkToplevel()
    win.title(tr(title_key))
    win.geometry(f"{width}x{height}+80+80")
    win.configure(**_style.surface_kwargs())
    win.attributes("-topmost", True)
    return win


def _button_row(win, items):
    row = ctk.CTkFrame(win, fg_color="transparent")
    row.pack(fill="x", padx=18, pady=(8, 16))
    for label_key, command, primary in items:
        if primary:
            kwargs = {"fg_color": _style.accent(),
                      "hover_color": _style.accent_hover(),
                      "text_color": "#FFFFFF"}
        else:
            kwargs = _style.secondary_kwargs()
        btn = ctk.CTkButton(
            row, text=tr(label_key), height=36,
            font=("Segoe UI", 11, "bold" if primary else "normal"),
            command=command, **kwargs)
        btn.pack(side="left", expand=True, fill="x", padx=4)
    return row


def show_welcome(on_done=None):
    """First-use invitation: Full Tour / Short Tour / Not now."""
    win = _shell("tutorial.welcome.title")
    body = ctk.CTkLabel(
        win, text=tr("tutorial.welcome.body"), font=("Segoe UI", 12),
        text_color=_style.MUTED, wraplength=380, justify="left")
    body.pack(fill="both", expand=True, padx=18, pady=(18, 6))
    note = ctk.CTkLabel(
        win, text=tr("tutorial.welcome.note"), font=("Segoe UI", 10),
        text_color=_style.MUTED, wraplength=380, justify="left")
    note.pack(fill="x", padx=18)

    def finish(choice):
        try:
            coordinator.choose_onboarding(choice)
        finally:
            win.destroy()
            if on_done:
                on_done(choice)

    _button_row(win, [
        ("tutorial.welcome.full", lambda: finish("full"), True),
        ("tutorial.welcome.short", lambda: finish("short"), False),
        ("tutorial.welcome.skip", lambda: finish("skip"), False),
    ])
    win.protocol("WM_DELETE_WINDOW", lambda: finish("skip"))
    return win


def _apply_first_run_choices(language: str, appearance: str) -> None:
    """Persisteer de first-run keuzes en pas ze direct toe."""
    try:
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["language"] = language
        cfg["appearance"] = appearance
        save_config(cfg)
    except Exception:
        pass
    try:
        import customtkinter as _ctk
        _ctk.set_appearance_mode("light" if appearance == "light" else "dark")
    except Exception:
        pass
    try:
        from core.i18n import reload_translations
        reload_translations()
    except Exception:
        pass


def show_first_run(on_done=None):
    """Compacte eerste-start: taal + thema + korte intro.

    De keuzes landen in config["language"] / config["appearance"] —
    exact dezelfde sleutels als Settings > Appearance, dus er wordt
    niets dubbelgevraagd. ``on_done(accepted)`` wordt bij beide knoppen
    aangeroepen; ``accepted=False`` betekent 'overslaan'.
    """
    win = _shell("tutorial.firstrun.title", 460, 380)
    win.resizable(False, False)

    ctk.CTkLabel(
        win, text=tr("tutorial.firstrun.body"), font=("Segoe UI", 12),
        text_color=_style.MUTED, wraplength=400, justify="left"
    ).pack(fill="x", padx=18, pady=(18, 10))

    cfg = {}
    try:
        from core.config import load_config
        cfg = load_config()
    except Exception:
        pass
    lang_var = ctk.StringVar(value="en" if str(
        cfg.get("language", "nl")).lower().startswith("en") else "nl")
    theme_var = ctk.StringVar(value="light" if str(
        cfg.get("appearance", "dark")).lower() == "light" else "dark")

    def _reopen():
        """Herbouw de dialoog in de nieuw gekozen taal."""
        win.destroy()
        show_first_run(on_done=on_done)

    def _choice_row(label_key, variable, options, on_change=None):
        """options: [(waarde, i18n-sleutel), ...]"""
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(6, 0))
        ctk.CTkLabel(
            row, text=tr(label_key), font=("Segoe UI", 11, "bold"),
            text_color=_style.TEXT, width=90, anchor="w"
        ).pack(side="left")
        value_map = {tr(key): value for value, key in options}
        key_map = {value: tr(key) for value, key in options}
        seg = ctk.CTkSegmentedButton(
            row, values=list(value_map.keys()),
            font=("Segoe UI", 11), height=30,
            selected_color=_style.accent(),
            selected_hover_color=_style.accent_hover())
        seg.set(key_map.get(variable.get(), list(value_map.keys())[0]))

        def _on_pick(label):
            variable.set(value_map.get(label, label))
            if on_change:
                on_change()

        seg.configure(command=_on_pick)
        seg.pack(side="left", fill="x", expand=True)

    _choice_row("tutorial.firstrun.language", lang_var, [
        ("nl", "tutorial.firstrun.lang_nl"),
        ("en", "tutorial.firstrun.lang_en"),
    ], on_change=lambda: (
        _apply_first_run_choices(lang_var.get(), theme_var.get()),
        _reopen()))
    _choice_row("tutorial.firstrun.theme", theme_var, [
        ("dark", "tutorial.firstrun.theme_dark"),
        ("light", "tutorial.firstrun.theme_light"),
    ])

    def finish(accepted):
        _apply_first_run_choices(lang_var.get(), theme_var.get())
        win.destroy()
        if on_done:
            on_done(accepted)

    _button_row(win, [
        ("tutorial.firstrun.start", lambda: finish(True), True),
        ("tutorial.firstrun.skip", lambda: finish(False), False),
    ])
    win.protocol("WM_DELETE_WINDOW", lambda: finish(False))
    return win


def show_update_intro(releases, on_done=None):
    """Coalesced update introduction for one or more pending releases.

    Lists each release title + highlights; one choice applies to all —
    the user is never interrupted twice for the same boot.
    """
    win = _shell("tutorial.update.title", 460, 340)
    scroll = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=14, pady=(14, 6))
    for rel in releases:
        ctk.CTkLabel(scroll, text=tr(rel.title_key),
                     font=("Segoe UI", 12, "bold"),
                     text_color=_style.TEXT, anchor="w").pack(fill="x", pady=(8, 2))
        ctk.CTkLabel(scroll, text=tr(rel.intro_key),
                     font=("Segoe UI", 11), text_color=_style.MUTED,
                     wraplength=410, justify="left",
                     anchor="w").pack(fill="x")
        for h in rel.highlights[:4]:
            ctk.CTkLabel(scroll, text="• " + tr(h),
                         font=("Segoe UI", 10), text_color=_style.MUTED,
                         wraplength=410, justify="left",
                         anchor="w").pack(fill="x")

    versions = [r.version for r in releases]

    def finish(choice):
        try:
            coordinator.choose_update_intro(versions, choice)
        finally:
            win.destroy()
            if on_done:
                on_done(choice)

    _button_row(win, [
        ("tutorial.update.full", lambda: finish("full"), True),
        ("tutorial.update.short", lambda: finish("short"), False),
        ("tutorial.update.skip", lambda: finish("skip"), False),
    ])
    win.protocol("WM_DELETE_WINDOW", lambda: finish("skip"))
    return win
