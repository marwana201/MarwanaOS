"""MarwanaOS Terminal — functional command runner (cmd.exe based).

Not a full PTY: each entered line runs as ``cmd /c <command>`` and the
combined output is appended to the scrollback. Supports command history
with the Up/Down arrows.
"""
import subprocess
import threading
import queue

import customtkinter as ctk

from core.window_manager import register_window
from ui.design import ACCENT, BG, BG_DEEPEST, BORDER, DANGER, PANEL_HOVER, TEXT, font

PROMPT = "marwana@os:~$"
MAX_OUTPUT = 200_000


def open_terminal(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // TERMINAL")
    window.geometry("860x560")
    window.minsize(560, 360)
    window.configure(fg_color=BG)
    register_window(window, "TERMINAL")

    out_wrap = ctk.CTkFrame(window, fg_color="transparent")
    out_wrap.pack(fill="both", expand=True, padx=14, pady=(14, 6))

    output = ctk.CTkTextbox(
        out_wrap,
        font=font("body", mono=True),
        fg_color=BG_DEEPEST,
        text_color=TEXT,
        state="disabled",
        corner_radius=12,
        border_width=1,
        border_color=BORDER,
    )
    output.pack(side="left", fill="both", expand=True)

    scrollbar = ctk.CTkScrollbar(
        out_wrap, orientation="vertical",
        command=output.yview, fg_color=BG_DEEPEST,
        button_color=PANEL_HOVER, button_hover_color=BORDER,
    )
    scrollbar.pack(side="right", fill="y", padx=(6, 0))
    output.configure(yscrollcommand=scrollbar.set)

    input_row = ctk.CTkFrame(window, fg_color="transparent")
    input_row.pack(fill="x", padx=14, pady=(0, 14))
    ctk.CTkLabel(input_row, text=PROMPT, font=font("body", mono=True),
                 text_color=ACCENT).pack(side="left")
    entry = ctk.CTkEntry(input_row, font=font("body", mono=True), fg_color=BG_DEEPEST,
                         border_color=BORDER, text_color=TEXT, corner_radius=9,
                         border_width=1, height=38)
    entry.pack(side="left", fill="x", expand=True, padx=(8, 8))
    from core import text_limits
    text_limits.guard_paste(entry, "search")

    state = {"history": [], "hindex": -1, "busy": False}
    events = queue.Queue()

    def write(text, color=None):
        output.configure(state="normal")
        output.insert("end", text, ("cmd",) if color is None else (color,))
        output.see("end")
        output.configure(state="disabled")

    output.tag_config("cmd", foreground=TEXT)
    output.tag_config("out", foreground=TEXT)
    output.tag_config("err", foreground=DANGER)
    output.tag_config("dim", foreground="#5A6B7A")

    def print_line(text, tag="out"):
        output.configure(state="normal")
        output.insert("end", text + "\n", (tag,))
        output.see("end")
        output.configure(state="disabled")

    def run_command(command):
        if state["busy"]:
            print_line("Er draait al een opdracht…", "err")
            return
        command = command.strip()
        if not command:
            return
        if command.lower() in ("cls", "clear"):
            output.configure(state="normal")
            output.delete("1.0", "end")
            output.configure(state="disabled")
            return
        if command.lower() in ("exit", "quit"):
            window.destroy()
            return
        state["history"].append(command)
        state["hindex"] = -1
        print_line(f"{PROMPT} {command}", "cmd")
        state["busy"] = True
        entry.configure(state="disabled")

        def worker():
            try:
                proc = subprocess.run(
                    ["cmd", "/c", command],
                    capture_output=True, text=True,
                    timeout=30, errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                combined = (proc.stdout or "") + (proc.stderr or "")
                events.put(("done", proc.returncode, combined[-MAX_OUTPUT:]))
            except subprocess.TimeoutExpired:
                events.put(("done", -1, "[timeout na 30s]"))
            except OSError as error:
                events.put(("done", -1, f"[fout: {error}]"))

        threading.Thread(target=worker, daemon=True).start()
        window.after(60, poll_events)

    def poll_events():
        if not window.winfo_exists():
            return
        try:
            while True:
                kind, code, text = events.get_nowait()
                if kind == "done":
                    for line in text.splitlines() or [""]:
                        print_line(line, "err" if code not in (0, -1) else "out")
                    if code not in (0, -1):
                        print_line(f"[exit code {code}]", "dim")
                    state["busy"] = False
                    entry.configure(state="normal")
                    entry.focus_set()
        except queue.Empty:
            pass
        except Exception:
            pass
        if state["busy"] and window.winfo_exists():
            window.after(60, poll_events)

    def on_enter(_event=None):
        try:
            run_command(entry.get())
            # run_command may destroy the window ("exit") — the entry is
            # gone by now, so only clear it while it still exists.
            if entry.winfo_exists():
                entry.delete(0, "end")
        except Exception:
            pass
        return "break"

    def on_history(event):
        if not entry.winfo_exists():
            return "break"
        try:
            if event.keysym == "Up" and state["history"]:
                if state["hindex"] == -1:
                    state["hindex"] = len(state["history"]) - 1
                else:
                    state["hindex"] = max(0, state["hindex"] - 1)
                entry.delete(0, "end")
                entry.insert(0, state["history"][state["hindex"]])
                return "break"
            if event.keysym == "Down" and state["hindex"] != -1:
                state["hindex"] += 1
                entry.delete(0, "end")
                if state["hindex"] < len(state["history"]):
                    entry.insert(0, state["history"][state["hindex"]])
                else:
                    state["hindex"] = -1
                return "break"
        except Exception:
            pass
        return None

    entry.bind("<Return>", on_enter)
    entry.bind("<Up>", on_history)
    entry.bind("<Down>", on_history)

    print_line("MarwanaOS Terminal — cmd.exe runner", "dim")
    print_line("Typ 'help' voor voorbeeldopdrachten. Escape sluit niet; gebruik exit.", "dim")
    print_line("", "dim")
    entry.focus_set()
    return window
