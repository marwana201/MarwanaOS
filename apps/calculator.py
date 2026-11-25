"""Safe scientific calculator with persisted local history."""
import ast,math
import customtkinter as ctk
from core.data_store import read_json,write_json
from core.window_manager import register_window
SAFE={key:getattr(math,key) for key in ("sin","cos","tan","sqrt","log","log10","pi","e","radians")}
def open_calculator(app):
    w=ctk.CTkToplevel(app);w.title("MarwanaOS // REKENMACHINE");w.geometry("480x640");w.configure(fg_color="#09111D");register_window(w,"REKENMACHINE");history=read_json("calculator_history.json",[])
    display=ctk.CTkEntry(w,height=55,font=("Consolas",20));display.pack(fill="x",padx=18,pady=(18,8));result=ctk.CTkLabel(w,text="",font=("Consolas",16),text_color="#58D6E8");result.pack(anchor="e",padx=22)
    def calculate():
        text=display.get().replace("^","**")
        try:
            tree=ast.parse(text,mode="eval")
            if any(isinstance(n,(ast.Attribute,ast.Subscript,ast.Import,ast.Lambda)) for n in ast.walk(tree)):raise ValueError("Niet-ondersteunde uitdrukking")
            value=eval(compile(tree,"<calculator>","eval"),{"__builtins__":{}},SAFE);result.configure(text=f"= {value}");history.insert(0,{"expression":display.get(),"result":str(value)});write_json("calculator_history.json",history[:50])
        except Exception as e:result.configure(text=f"Fout: {e}",text_color="#FF8080")
    grid=ctk.CTkFrame(w,fg_color="transparent");grid.pack(fill="both",expand=True,padx=18,pady=12)
    for i,key in enumerate(("7","8","9","/","4","5","6","*","1","2","3","-","0",".","(","+","sqrt(","sin(","cos(","^","pi","log(",")","=")):
        r,c=divmod(i,4);ctk.CTkButton(grid,text=key,height=48,command=calculate if key=="=" else lambda x=key:display.insert("end",x)).grid(row=r,column=c,sticky="nsew",padx=3,pady=3)
    for i in range(4):grid.grid_columnconfigure(i,weight=1)
    ctk.CTkButton(w,text="WISSEN",command=lambda:display.delete(0,"end")).pack(fill="x",padx=18,pady=(0,14));w.bind("<Return>",lambda e:(calculate(),"break"))
