"""Owner-scoped local report review. No report is resent by this interface."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import tkinter as tk
from tkinter import ttk,messagebox

from live_reporting import ReviewIdentity,review_live_reports,reconcile_live_report
from website_credentials import CredentialStore
from website_identity import journal_identity

def review_scope(app):
    if (getattr(app,"closed",False) or getattr(app,"reporting_owned",False)
            or getattr(app,"reporting_action",None) is not None):
        return None
    commander=journal_identity(app.last_snapshot)
    at=app.last_poll_at
    if not commander or at is None or not 0<=(datetime.now(timezone.utc)-at).total_seconds()<=5:
        return None
    return (app.generation,commander,str(app.directory.resolve()))

def review_operation(root,scope,guard,selection=None,*,store_factory=CredentialStore,identity_factory=ReviewIdentity):
    token,state=store_factory(root).load()
    if state!="loaded" or not token:
        raise PermissionError("Saved website credential required")
    identity=identity_factory(token,scope[1])
    if not guard():
        raise PermissionError("Review scope changed")
    if selection is not None:
        report,disposition=selection
        reconcile_live_report(root,identity,scope[2],report["id"],report["payloadHash"],disposition,confirmed=True)
    return review_live_reports(root,identity,scope[2])

class ReportReviewDialog:
    def __init__(self,app):
        self.app=app
        self.closed=False
        self.future=None
        self.after_id=None
        self.scope=None
        self.rows=[]
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutReportReview")
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):
            self.window.withdraw()
        from command_ui import style_dialog
        style_dialog(self.window)
        self.window.title("Mongrel Scout — outstanding reports")
        self.window.geometry("840x560")
        self.window.minsize(720,480)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Review outstanding website reports",font=("Segoe UI",16,"bold")).pack(anchor="w",padx=12,pady=10)
        ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Stop independent reporting first. Verify an uncertain report against the website before deciding. Marking received is your assertion, not a server receipt; abandoning a report does not award credit. Neither action resends anything.",
                  wraplength=750,justify="left").pack(anchor="w",padx=12)
        self.status=tk.StringVar(value="Refresh using the saved website credential and current journal commander.")
        ttk.Label(self.window,style="Scout.Dialog.TLabel",textvariable=self.status,wraplength=750).pack(anchor="w",padx=12,pady=8)
        from command_ui import PANEL,TEXT,SURFACE,ACCENT,BORDER
        listing=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
        listing.pack(fill="both",expand=True,padx=12,pady=4)
        self.list=tk.Listbox(listing,height=12,exportselection=False,bg=PANEL,fg=TEXT,
            selectbackground=SURFACE,selectforeground=ACCENT,highlightbackground=BORDER,
            highlightcolor=ACCENT,highlightthickness=1,relief="flat")
        scroll=ttk.Scrollbar(listing,orient="vertical",command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.list.pack(side="left",fill="both",expand=True)
        self.list.bind("<<ListboxSelect>>",lambda _:self.show_selection())
        self.detail=tk.StringVar(value="")
        ttk.Label(self.window,style="Scout.Dialog.TLabel",textvariable=self.detail,wraplength=750,justify="left").pack(anchor="w",padx=12,pady=5)
        controls=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
        controls.pack(anchor="w",padx=12,pady=8)
        self.buttons=[]
        for label,command in (("Refresh",self.refresh),("Mark verified received",lambda:self.resolve("operator_confirmed_received")),("Do not send",lambda:self.resolve("operator_abandoned"))):
            button=ttk.Button(controls,style="Scout.TButton",text=label,command=command)
            button.pack(side="left",padx=(0,6))
            self.buttons.append(button)

    def selected(self):
        indices=self.list.curselection()
        return self.rows[indices[0]] if len(indices)==1 and indices[0]<len(self.rows) else None

    def show_selection(self):
        row=self.selected()
        self.detail.set(" | ".join(str(row[k]) for k in ("timestamp","event","system","station","amount","commodity","count","total","reason") if row and row.get(k) is not None))

    def guard(self,scope):
        return not self.closed and review_scope(self.app)==scope

    def begin(self,scope,selection=None):
        self.scope=scope
        for button in self.buttons:
            button.configure(state="disabled")
        self.status.set("Verifying website identity and reading local reports…")
        self.future=self.worker.submit(review_operation,self.app.preferences_root,scope,lambda:self.guard(scope),selection)
        self.after_id=self.window.after(100,self.poll)

    def refresh(self):
        if self.closed or self.future is not None:
            return
        scope=review_scope(self.app)
        if scope is None:
            self.status.set("Stop reporting and wait for a current journal commander.")
            return
        self.begin(scope)

    def resolve(self,disposition):
        if self.closed or self.future is not None:
            return
        row=self.selected()
        scope=self.scope
        if row is None or scope is None or not self.guard(scope):
            self.status.set("Select a report and refresh if your journal scope changed.")
            return
        prompt=("Confirm that you checked the website and verified this exact report was received."
                if disposition=="operator_confirmed_received" else
                "Confirm that Scout should never send this report. This does not award credit or undo a server submission.")
        if not messagebox.askyesno("Resolve selected report",prompt,parent=self.window):
            return
        if self.guard(scope):
            self.begin(scope,(dict(row),disposition))

    def poll(self):
        self.after_id=None
        if self.closed:
            return
        if not self.future.done():
            self.after_id=self.window.after(100,self.poll)
            return
        try:
            rows=self.future.result()
            if not self.guard(self.scope):
                raise PermissionError("Review scope changed")
            self.rows=rows
            self.status.set(f"{len(rows)} outstanding local reports shown (maximum 300). Refresh after resolving any.")
        except Exception:
            self.rows=[]
            self.status.set("Review unavailable. Check saved credential, journal scope and reporting ownership, then refresh.")
        self.future=None
        self.list.delete(0,"end")
        self.detail.set("")
        for row in self.rows:
            self.list.insert("end"," | ".join(str(row.get(k) or "—") for k in ("timestamp","kind","state","system","amount")))
        for button in self.buttons:
            button.configure(state="normal")

    def close(self):
        if self.closed:
            return
        self.closed=True
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.window.destroy()
