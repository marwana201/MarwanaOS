import customtkinter as ctk
from datetime import date

from core.data_store import read_json, write_json
from core.window_manager import register_window


def open_lesson_planner(app):
    window = ctk.CTkToplevel(app); window.title("MarwanaOS // LESSON PLANNER"); window.geometry("940x650"); window.configure(fg_color="#09111D")
    register_window(window, "LESSON PLANNER")
    lessons = read_json("lessons.json", [])
    selected = {"index": None}
    left = ctk.CTkScrollableFrame(window, width=240, fg_color="#101B2A"); left.pack(side="left", fill="y", padx=(18, 8), pady=18)
    main = ctk.CTkFrame(window, fg_color="transparent"); main.pack(side="left", fill="both", expand=True, padx=(8, 18), pady=18)
    ctk.CTkLabel(main, text="LESSON PLANNER", font=("Segoe UI", 22, "bold")).pack(anchor="w")
    title = ctk.CTkEntry(main, placeholder_text="Lesson title"); title.pack(fill="x", pady=(16, 6))
    lesson_date = ctk.CTkEntry(main, placeholder_text="Date (YYYY-MM-DD)"); lesson_date.insert(0, str(date.today())); lesson_date.pack(fill="x", pady=6)
    goals = ctk.CTkTextbox(main, height=75); goals.pack(fill="x", pady=6); goals.insert("1.0", "Learning goals (one per line)")
    phases = ctk.CTkTextbox(main, height=115); phases.pack(fill="x", pady=6); phases.insert("1.0", "Lesson phases: phase | minutes (one per line)")
    notes = ctk.CTkTextbox(main, height=130); notes.pack(fill="both", expand=True, pady=6); notes.insert("1.0", "Notes")
    def clear():
        selected["index"] = None
        for field in (title, lesson_date): field.delete(0, "end")
        lesson_date.insert(0, str(date.today()))
        for field, hint in ((goals, "Learning goals (one per line)"), (phases, "Lesson phases: phase | minutes (one per line)"), (notes, "Notes")):
            field.delete("1.0", "end"); field.insert("1.0", hint)
    def load(index):
        selected["index"] = index; item = lessons[index]
        title.delete(0, "end"); title.insert(0, item["title"])
        lesson_date.delete(0, "end"); lesson_date.insert(0, item["date"])
        for field, key in ((goals, "goals"), (phases, "phases"), (notes, "notes")):
            field.delete("1.0", "end"); field.insert("1.0", item[key])
    def render():
        for child in left.winfo_children(): child.destroy()
        ctk.CTkButton(left, text="+ NEW LESSON", command=clear).pack(fill="x", pady=(0, 10))
        for index, item in enumerate(lessons):
            ctk.CTkButton(left, text=f"{item['date']}\n{item['title']}", anchor="w", height=52, fg_color="#16263A", command=lambda i=index: load(i)).pack(fill="x", pady=3)
    def save():
        item = {"title": title.get().strip() or "Untitled lesson", "date": lesson_date.get().strip(), "goals": goals.get("1.0", "end-1c"), "phases": phases.get("1.0", "end-1c"), "notes": notes.get("1.0", "end-1c")}
        if selected["index"] is None: lessons.append(item); selected["index"] = len(lessons)-1
        else: lessons[selected["index"]] = item
        write_json("lessons.json", lessons); render()
    def remove():
        if selected["index"] is not None:
            lessons.pop(selected["index"]); write_json("lessons.json", lessons); clear(); render()
    actions = ctk.CTkFrame(main, fg_color="transparent"); actions.pack(fill="x", pady=6)
    ctk.CTkButton(actions, text="SAVE LESSON", command=save).pack(side="left", padx=(0, 8))
    ctk.CTkButton(actions, text="DELETE", fg_color="#5A2630", command=remove).pack(side="left")
    render()
