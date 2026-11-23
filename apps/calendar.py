"""Calendar and appointment management with MarwanaOS Event Bus integration."""
import calendar
from datetime import date, datetime
import customtkinter as ctk
from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import CalendarEvents, SystemEvents
from core.window_manager import register_window


def open_calendar(app):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // CALENDAR")
    w.geometry("850x620")
    w.configure(fg_color="#09111D")
    register_window(w, "CALENDAR")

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

    def add(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        dialog = ctk.CTkInputDialog(text=f"Appointment for {stamp}", title="New appointment")
        text = dialog.get_input()
        if text:
            entry = {
                "date": stamp,
                "title": text,
                "created": datetime.now().isoformat(),
            }
            events.append(entry)
            write_json("calendar.json", events)
            render()

            # Publish event through AppContract
            contract.publish(
                CalendarEvents.EVENT_CREATED,
                data={
                    "date": entry["date"],
                    "title": entry["title"],
                    "created": entry["created"],
                },
            )
            contract.publish(
                SystemEvents.NOTIFICATION_DISPATCH,
                data={
                    "title": "Calendar Event Added",
                    "message": f"{entry['title']} on {entry['date']}",
                    "source_app": "Calendar",
                    "priority": "normal",
                    "category": "calendar",
                },
            )

    def render():
        for x in grid.winfo_children():
            x.destroy()
        label.configure(text=f"{calendar.month_name[state['month']]} {state['year']}")
        for i, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            ctk.CTkLabel(grid, text=name, text_color="#58D6E8").grid(row=0, column=i, pady=4)
        for row, week in enumerate(calendar.monthcalendar(state['year'], state['month']), 1):
            for col, day in enumerate(week):
                if day:
                    stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
                    titles = [e['title'] for e in events if e['date'] == stamp]
                    ctk.CTkButton(
                        grid,
                        text=f"{day}\n" + "\n".join(titles[:2]),
                        anchor="nw",
                        height=70,
                        command=lambda d=day: add(d),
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
