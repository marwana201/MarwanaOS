"""Calendar and appointment management with MarwanaOS Event Bus integration."""
import customtkinter as ctk
from datetime import date, datetime

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import CalendarEvents, SystemEvents
from core.window_manager import register_window
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    font,
    primary)

MONTHS_NL = ["", "januari", "februari", "maart", "april", "mei", "juni",
             "juli", "augustus", "september", "oktober", "november", "december"]
DAYS_NL = ("ma", "di", "wo", "do", "vr", "za", "zo")


def _month_matrix(year, month):
    """6x7 grid (Mon-first) of day numbers for the given month."""
    import calendar as cal
    weeks = cal.monthcalendar(year, month)
    return weeks


def open_calendar(app):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // AGENDA")
    w.geometry("880x640")
    w.minsize(720, 540)
    w.configure(fg_color=BG)
    register_window(w, "AGENDA")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="calendar", window=w)

    events = read_json("calendar.json", [])
    state = {"year": date.today().year, "month": date.today().month}
    header = ctk.CTkFrame(w, fg_color=BG_DEEPEST, corner_radius=12,
                          border_width=1, border_color=BORDER)
    header.pack(fill="x", padx=18, pady=(18, 12))
    ctk.CTkLabel(header, text="▦", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(14, 8), pady=10)
    label = ctk.CTkLabel(header, font=font("heading", "bold"), text_color=TEXT)
    label.pack(side="left")
    grid = ctk.CTkFrame(w, fg_color="transparent")
    grid.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def persist():
        write_json("calendar.json", events)

    def publish_created(entry):
        contract.publish(
            CalendarEvents.EVENT_CREATED,
            data={"date": entry["date"], "title": entry["title"], "created": entry["created"]},
        )
        contract.publish(
            SystemEvents.NOTIFICATION_DISPATCH,
            data={
                "title": "Afspraak toegevoegd",
                "message": f"{entry['title']} op {entry['date']}",
                "source_app": "Calendar",
                "priority": "normal",
                "category": "calendar",
            },
        )

    def add(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        dialog = ctk.CTkInputDialog(text=f"Afspraak voor {stamp}", title="Nieuwe afspraak")
        from core import text_limits
        text_limits.guard_paste(dialog.entry, "title")
        text = dialog.get_input()
        if text:
            entry = {"date": stamp, "title": text, "created": datetime.now().isoformat()}
            events.append(entry)
            persist()
            render()
            publish_created(entry)

    def day_events(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        return [e for e in events if e.get("date") == stamp]

    def manage_day(day):
        """Click on a day: add when empty, otherwise offer edit/delete."""
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        todays = day_events(day)
        if not todays:
            add(day)
            return
        dialog = ctk.CTkToplevel(w)
        dialog.title(f"Afspraken — {stamp}")
        dialog.geometry("440x340")
        dialog.configure(fg_color=BG)
        dialog.transient(w)
        from ui.motion import animate_popup; animate_popup(dialog)
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(dialog, text=f"{stamp} — {len(todays)} afspraak(pen)",
                     font=font("heading", "bold"), text_color=TEXT).pack(anchor="w", padx=14, pady=(0, 6))

        def refresh():
            for child in frame.winfo_children():
                child.destroy()
            for event in [e for e in events if e.get("date") == stamp]:
                row = ctk.CTkFrame(frame, fg_color=PANEL, corner_radius=10,
                                   border_width=1, border_color=BORDER)
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row, text=event["title"], anchor="w",
                             font=font("small"), text_color=TEXT).pack(side="left", fill="x", expand=True, padx=10, pady=8)
                primary(row, "WIJZIG", lambda ev=event: edit_event(ev, refresh),
                        width=80, height=30, font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=6)
                primary(row, "VERWIJDER", lambda ev=event: remove_event(ev, refresh),
                        kind="danger", width=96, height=30, font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=6)
            primary(frame, "+  Afspraak toevoegen", lambda: (dialog.destroy(), add(day)),
                    kind="accent", height=34, font=font("small", "bold")).pack(fill="x", pady=(8, 0))

        def edit_event(event, done):
            prompt = ctk.CTkInputDialog(text=f"Nieuwe titel voor '{event['title']}'", title="Afspraak wijzigen")
            from core import text_limits
            text_limits.guard_paste(prompt.entry, "title")
            new_title = prompt.get_input()
            if new_title:
                event["title"] = new_title.strip()
                persist()
                render()
                done()

        def remove_event(event, done):
            events.remove(event)
            persist()
            render()
            done()
            if not [e for e in events if e.get("date") == stamp]:
                dialog.destroy()

        refresh()

    def render():
        for x in grid.winfo_children():
            x.destroy()
        label.configure(text=f"{MONTHS_NL[state['month']]} {state['year']}")
        for i, name in enumerate(DAYS_NL):
            ctk.CTkLabel(grid, text=name.upper(), font=font("micro", "bold", mono=True),
                         text_color=MUTED).grid(row=0, column=i, pady=6)
        today = date.today()
        for row, week in enumerate(_month_matrix(state["year"], state["month"]), 1):
            for col, day in enumerate(week):
                if day:
                    titles = [e["title"] for e in day_events(day)]
                    is_today = (day == today.day and state["month"] == today.month
                                and state["year"] == today.year)
                    btn = ctk.CTkButton(
                        grid,
                        text=f"{day}\n" + "\n".join(titles[:2]),
                        anchor="nw",
                        height=72,
                        corner_radius=10,
                        fg_color=PANEL_ACTIVE if is_today else PANEL,
                        hover_color=PANEL_HOVER,
                        border_width=1,
                        border_color=ACCENT if is_today else BORDER,
                        text_color=TEXT,
                        font=font("small"),
                        command=lambda d=day: manage_day(d),
                    )
                    btn.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        for i in range(7):
            grid.grid_columnconfigure(i, weight=1)

    def change(delta):
        state['month'] += delta
        if state['month'] == 0:
            state.update(month=12, year=state['year'] - 1)
        if state['month'] == 13:
            state.update(month=1, year=state['year'] + 1)
        render()

    nav = ctk.CTkFrame(header, fg_color="transparent")
    nav.pack(side="right", padx=12)
    primary(nav, "‹", lambda: change(-1), width=40, height=34,
            font=font("body", "bold"), fg_color="transparent",
            hover_color=PANEL_HOVER, text_color=MUTED).pack(side="left", padx=2)
    primary(nav, "›", lambda: change(1), width=40, height=34,
            font=font("body", "bold"), fg_color="transparent",
            hover_color=PANEL_HOVER, text_color=MUTED).pack(side="left", padx=2)
    primary(nav, "Vandaag", lambda: state.update(
        year=date.today().year, month=date.today().month) or render(),
        width=76, height=34, fg_color="transparent", hover_color=PANEL_HOVER,
        border_width=1, border_color=BORDER, text_color=TEXT,
        font=font("small", "bold")).pack(side="left", padx=(6, 2))
    render()
    return w
