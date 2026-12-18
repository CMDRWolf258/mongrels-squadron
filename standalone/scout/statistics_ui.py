"""Manual closed-session statistics dialog; isolated from the live reader."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import tkinter as tk
from tkinter import ttk,messagebox
from activity_statistics import scan,summarize
from command_ui import style_dialog,BG,PANEL,TEXT,MUTED,SILVER,FONT

class StatisticsDialog:
    def __init__(self,app,scope):
        self.app=app
        self.scope=scope
        self.closed=False
        self.cancel=Event()
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):
            self.window.withdraw()
        self.window.title("Mongrel Scout — Historical statistics")
        self.window.geometry("680x550")
        self.window.minsize(560,420)
        style_dialog(self.window)
        self.status=tk.StringVar(value="Scanning verified closed journal sessions…")
        ttk.Label(self.window,textvariable=self.status,style="Scout.Dialog.TLabel",wraplength=540).pack(anchor="w",padx=16,pady=12)
        controls=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
        controls.pack(fill="x",padx=16)
        self.period=tk.StringVar(value="30")
        field=ttk.Combobox(controls,textvariable=self.period,values=("7","30","90"),width=8,
            state="readonly",style="Scout.Dialog.TCombobox")
        ttk.Label(controls,text="UTC calendar days",style="Scout.Dialog.TLabel").pack(side="left",padx=(0,8))
        field.pack(side="left")
        field.bind("<<ComboboxSelected>>",lambda _:self.render())
        self.output=tk.Text(self.window,bg=PANEL,fg=TEXT,font=(FONT,11),wrap="word",relief="flat",height=15,state="disabled")
        self.output.pack(fill="both",expand=True,padx=16,pady=12)
        ttk.Button(self.window,text="Close",style="Scout.TButton",command=self.close).pack(pady=(0,12))
        self.result=None
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutHistory")
        folder,session,commander,version=scope
        self.future=self.executor.submit(scan,folder,session,commander,version,cancelled=self.cancel.is_set)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.after(150,self.poll)

    def poll(self):
        if self.closed:
            return
        if not self.future.done():
            self.window.after(150,self.poll)
            return
        try:
            self.result=self.future.result()
        except Exception:
            self.status.set("Historical scan unavailable. Check the journal folder and try again.")
            return
        self.render()

    def render(self):
        if self.result is None:
            return
        result=self.result
        days=int(self.period.get())
        totals=summarize(result,days)
        self.status.set(self.scope[2]+" — "+str(result["sessions"])+" verified closed sessions scanned; "+str(result["skipped"])+" skipped."
            +(" File or byte limit reached." if result["limited"] else "")
            +" Current session excluded. Coverage is not lifetime history.")
        rows=[f"Last {days} UTC calendar days", "", "CATEGORY   /   OBSERVED RECORDS   /   QUALIFIED AMOUNT"]
        suffix={"Trade":" Cr profit","Combat":" Cr","Exploration":" Cr","Colonization":" t","Mining":" t","Exobiology":" Cr","Missions":""}
        for category,total in totals.items():
            value=total["qualifiedValue"]
            formatted=f"{value:,}"+suffix[category] if value is not None else "—"
            rows.append(f"{category}:  {total['count']:,} records  |  {formatted}")
        rows.extend(["","Only closed, matching-commander/version journals with valid continuity are included.",
            "Trade and mission context is evaluated independently per session. Missing files and unverified amounts are excluded; not squadron payouts.",
            "Scan completed as of "+result["asOf"][:19]+" UTC."])
        self.output.configure(state="normal")
        self.output.delete("1.0","end")
        self.output.insert("end","\n".join(rows))
        self.output.configure(state="disabled")

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.cancel.set()
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.window.destroy()

def scope_for(app):
    snapshot=getattr(app,"last_snapshot",None) or {}
    history=snapshot.get("commanderActivity") or {}
    sessions=history.get("sessions") or []
    obs=snapshot.get("observation") or {}
    if not sessions or not obs.get("commander") or not obs.get("game_version"):
        return None
    return (app.directory,sessions[0]["session"],obs["commander"],obs["game_version"])

def show(app):
    scope=scope_for(app)
    if scope is None:
        messagebox.showinfo("Historical statistics","Read a complete current commander journal first.",parent=app.root)
        return
    dialog=getattr(app,"statistics_dialog",None)
    if dialog is not None and not dialog.closed:
        if dialog.scope==scope:
            dialog.window.lift()
            return
        dialog.close()
    app.statistics_dialog=StatisticsDialog(app,scope)
