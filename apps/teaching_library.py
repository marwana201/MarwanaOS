import os
import subprocess
import customtkinter as ctk
from tkinter import filedialog
from core.data_store import read_json, write_json
from core.window_manager import register_window

def open_teaching_library(app):
    window=ctk.CTkToplevel(app); window.title("MarwanaOS // TEACHING LIBRARY"); window.geometry("850x620"); window.configure(fg_color="#09111D"); register_window(window,"TEACHING LIBRARY")
    records=read_json("library.json",[]); search=ctk.CTkEntry(window,placeholder_text="Search materials"); search.pack(fill="x",padx=22,pady=(20,8)); frame=ctk.CTkScrollableFrame(window,fg_color="#101B2A"); frame.pack(fill="both",expand=True,padx=22,pady=8)
    def render(*_):
        for child in frame.winfo_children(): child.destroy()
        query=search.get().casefold()
        for record in records:
            if query and query not in (record["name"]+record.get("category","")).casefold(): continue
            def open_file(path=record["path"]):
                if os.path.exists(path): os.startfile(path)
            ctk.CTkButton(frame,text=f"{'★ ' if record.get('favorite') else ''}{record['name']}\n{record.get('category','Uncategorized')}",anchor="w",height=52,command=open_file).pack(fill="x",pady=3)
    def add():
        paths=filedialog.askopenfilenames(parent=window,title="Add teaching materials")
        for path in paths: records.append({"name":os.path.basename(path),"path":path,"category":"Teaching material","favorite":False})
        write_json("library.json",records);render()
    search.bind("<KeyRelease>",render); ctk.CTkButton(window,text="ADD MATERIAL",command=add).pack(anchor="w",padx=22,pady=(0,16)); render()
