import customtkinter as ctk
from ui.focus import schedule_focus


class CommandPalette(ctk.CTkToplevel):
    def __init__(self, master, registry):
        super().__init__(master)
        self.registry = registry
        self.title("MarwanaOS Command Palette")
        self.geometry("620x440")
        self.resizable(False, False)
        self.configure(fg_color="#0B0B0B")
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        ctk.CTkLabel(self, text="COMMAND PALETTE", font=("Consolas", 13, "bold"), text_color="#777777").pack(anchor="w", padx=24, pady=(22, 8))
        self.query = ctk.CTkEntry(self, placeholder_text="Search apps…", height=42, font=("Arial", 15))
        self.query.pack(fill="x", padx=24)
        self.query.bind("<KeyRelease>", self.refresh)
        self.query.bind("<Escape>", lambda _event: self.destroy())
        self.results = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.results.pack(fill="both", expand=True, padx=16, pady=14)
        self.refresh()
        self._focus_job = schedule_focus(self.query, 50)

    def refresh(self, _event=None):
        for child in self.results.winfo_children():
            child.destroy()
        matches = self.registry.search(self.query.get())
        if not matches:
            ctk.CTkLabel(self.results, text="No matching command", text_color="#888888").pack(pady=20)
        for definition in matches:
            ctk.CTkButton(self.results, text=f"{definition.icon}  {definition.name}\n     {definition.description}", anchor="w", height=58, fg_color="#151515", hover_color="#252525", command=lambda item=definition: self.launch(item)).pack(fill="x", pady=3)

    def launch(self, definition):
        self.destroy()
        self.registry.launch(definition)
