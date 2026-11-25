"""Calendar and appointment management with MarwanaOS Event Bus integration."""
import customtkinter as ctk
from datetime import date, datetime

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import CalendarEvents, SystemEvents
from core.window_manager import register_window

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
    w.geometry("850x620")
    w.configure(fg_color="#09111D")
    register_window(w, "AGENDA")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="calendar", window=w)

    events = read_json("calendar.json", [])
    state = {"year": date.today().year, "month": date.today().month}
    header = ctk.CTkFrame(w, fg_color="#101B2A")
    header.pack(fill="x", padx=16, pady=16)
    label = ctk.CTkLabel(header, font=("Segoe UI", 20, "bold"))
    label.pack(side="left", padx=12)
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
        dialog.geometry("420x320")
        dialog.configure(fg_color="#09111D")
        dialog.transient(w)
        from ui.motion import animate_popup; animate_popup(dialog)
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(dialog, text=f"{stamp} — {len(todays)} afspraak(pen)", font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=14, pady=(0, 6))

        def refresh():
            for child in frame.winfo_children():
                child.destroy()
            for event in [e for e in events if e.get("date") == stamp]:
                row = ctk.CTkFrame(frame, fg_color="#101B2A", corner_radius=8)
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row, text=event["title"], anchor="w").pack(side="left", fill="x", expand=True, padx=10, pady=8)
                ctk.CTkButton(row, text="WIJZIG", width=80, command=lambda ev=event: edit_event(ev, refresh)).pack(side="right", padx=4, pady=6)
                ctk.CTkButton(row, text="VERWIJDER", width=90, fg_color="#5A2630", command=lambda ev=event: remove_event(ev, refresh)).pack(side="right", padx=4, pady=6)
            ctk.CTkButton(frame, text="+ AFSPRAAK TOEVOEGEN", command=lambda: (dialog.destroy(), add(day))).pack(fill="x", pady=(8, 0))

        def edit_event(event, done):
            prompt = ctk.CTkInputDialog(text=f"Nieuwe titel voor '{event['title']}'", title="Afspraak wijzigen")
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
            ctk.CTkLabel(grid, text=name, text_color="#58D6E8").grid(row=0, column=i, pady=4)
        for row, week in enumerate(_month_matrix(state["year"], state["month"]), 1):
            for col, day in enumerate(week):
                if day:
                    titles = [e["title"] for e in day_events(day)]
                    ctk.CTkButton(
                        grid,
                        text=f"{day}\n" + "\n".join(titles[:2]),
                        anchor="nw",
                        height=70,
                        command=lambda d=day: manage_day(d),
                    ).grid(row=row, column=col, sticky="nsew", padx=2, pady=2)
        for i in range(7):
            grid.grid_columnconfigure(i, weight=1)

    def change(delta):
        state['month'] += delta
        if state['month'] == 0:
            state.update(month=12, year=state['year'] - 1)
        if state['month'] == 13:
            state.update(month=1, year=state['year'] + 1)
        render()

    ctk.CTkButton(header, text="‹", width=36, command=lambda: change(-1)).pack(side="right", padx=3)
    ctk.CTkButton(header, text="›", width=36, command=lambda: change(1)).pack(side="right", padx=3)
    render()
    return w
