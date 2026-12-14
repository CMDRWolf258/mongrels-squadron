"""Desktop-only exploration window. Manual refresh; no production writes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk

from surveyor_view import fetch_surveyor, presentation, TABS

BG="#091017"
PANEL="#111e29"
TEXT="#d9edf5"
ACCENT="#56d7ef"
MUTED="#8ca5b0"

STATUS={"historical_ready":"Historical observations · incomplete replay",
        "invalid_contract":"Incompatible development source",
        "no_publication":"Waiting for standalone publication",
        "stale_publication":"Standalone publication is stale",
        "reader_not_ready":"Journal recovering, shut down or unavailable",
        "connection_unavailable":"Local development connection unavailable"}


class SurveyorDialog:
    def __init__(self,root,endpoint,token,*,fetcher=fetch_surveyor):
        self.window=tk.Toplevel(root)
        self.window.title("Mongrel Surveyor — standalone development")
        self.window.geometry("960x600")
        self.window.minsize(700,420)
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.endpoint,self.token=endpoint,token
        self.fetcher=fetcher
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="StandaloneSurveyorView")
        self.closed=False
        self.future=None
        self.after_id=None
        tk.Label(self.window,text="MONGREL SURVEYOR",bg=BG,fg=ACCENT,
                 font=("Segoe UI",18,"bold")).pack(anchor="w",padx=15,pady=(12,4))
        tk.Label(self.window,text="STANDALONE DEVELOPMENT  /  HISTORICAL ONLY  /  READ-ONLY",
                 bg=BG,fg=MUTED).pack(anchor="w",padx=15)
        notebook=ttk.Notebook(self.window)
        notebook.pack(fill="both",expand=True,padx=15,pady=10)
        self.tables={}
        for name in TABS:
            frame=ttk.Frame(notebook)
            notebook.add(frame,text=name)
            table=ttk.Treeview(frame,columns=("item","value","note"),show="headings")
            for col,title,width in (("item","Observation",260),("value","Value",190),("note","Evidence / context",390)):
                table.heading(col,text=title)
                table.column(col,width=width,minwidth=100)
            scroll=ttk.Scrollbar(frame,orient="vertical",command=table.yview)
            table.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right",fill="y")
            table.pack(side="left",fill="both",expand=True)
            self.tables[name]=table
        self.status=tk.StringVar(value="Press Refresh to read standalone Scout.")
        self.button=ttk.Button(self.window,text="Refresh exploration",command=self.refresh)
        self.button.pack(anchor="w",padx=15)
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=TEXT,wraplength=840,
                 justify="left").pack(anchor="w",padx=15,pady=10)

    def render(self,result):
        rows=presentation(result)
        for name,table in self.tables.items():
            for item in table.get_children():
                table.delete(item)
            for row in rows[name]:
                table.insert("","end",values=row)
        state=(result or {}).get("status")
        text=STATUS.get(state,"No qualified observation")
        if state=="historical_ready":
            text+=" · journal "+str(result["observedAt"])
        self.status.set(text)

    def refresh(self):
        if self.closed or self.future is not None:
            return
        self.render(None)
        self.status.set("Reading standalone Scout…")
        self.button.configure(state="disabled")
        self.future=self.worker.submit(self.fetcher,self.endpoint,self.token)
        self.after_id=self.window.after(100,self.check)

    def check(self):
        self.after_id=None
        if self.closed:
            return
        if not self.future.done():
            self.after_id=self.window.after(100,self.check)
            return
        try:
            result=self.future.result()
        except Exception:
            result={"status":"connection_unavailable"}
        self.future=None
        self.render(result)
        self.status.set(self.status.get()+" · sampled "+datetime.now(timezone.utc).strftime("%H:%M:%S UTC")+" · refresh for new data")
        self.button.configure(state="normal")

    def close(self):
        if self.closed:
            return
        self.closed=True
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.endpoint=self.token=None
        self.window.destroy()
