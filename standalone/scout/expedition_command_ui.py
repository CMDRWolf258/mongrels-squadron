"""PC-only development HUD command dialog; never a controller endpoint."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
import tkinter as tk
from tkinter import ttk,messagebox

from expedition_command_client import prepare,execute

BG="#091017"
TEXT="#d9edf5"
ACCENT="#56d7ef"
ACTIONS={"start":"Start expedition","end":"End expedition",
         "exclude":"Exclude existing system estimates","undo":"Undo system exclusion"}


class CommandSession:
    """GUI-independent one-request state machine with conservative permit TTL."""
    def __init__(self,endpoint,token,*,clock=monotonic,prepare_fn=prepare,execute_fn=execute,worker=None):
        self.endpoint,self.token=endpoint,token
        self.clock=clock
        self.prepare_fn,self.execute_fn=prepare_fn,execute_fn
        self.worker=worker or ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutCommand")
        self.future=None
        self.phase="idle"
        self.preview=None
        self.deadline=None
        self.started=None

    def request(self,action):
        if self.phase!="idle" or action not in ACTIONS:
            return False
        self.started=self.clock()
        self.phase="preparing"
        self.future=self.worker.submit(self.prepare_fn,self.endpoint,self.token,action)
        return True

    def confirm(self):
        if self.phase!="prepared" or self.preview is None:
            return False
        if self.clock()>=self.deadline:
            self.cancel()
            return False
        preview,self.preview=self.preview,None
        self.phase="executing"
        self.future=self.worker.submit(self.execute_fn,self.endpoint,self.token,preview)
        return True

    def cancel(self):
        if self.phase!="prepared":
            return False
        self.preview=self.deadline=None
        self.phase="idle"
        return True

    def poll(self):
        if self.phase=="prepared" and self.clock()>=self.deadline:
            self.cancel()
            return {"status":"expired"}
        if self.future is None or not self.future.done():
            return None
        phase=self.phase
        future,self.future=self.future,None
        try:
            result=future.result()
        except Exception:
            result={"status":"unknown" if phase=="executing" else "rejected"}
        if phase=="preparing" and result.get("status")=="prepared":
            self.deadline=self.started+result["expiresInSeconds"]
            if self.clock()>=self.deadline:
                self.phase="idle"
                return {"status":"expired"}
            self.preview=result
            self.phase="prepared"
            return {k:v for k,v in result.items() if k!="permit"}
        self.preview=self.deadline=None
        if phase=="executing":
            # Require deliberate acknowledgement even for confirmed outcomes.
            self.phase="review"
            return result if result.get("status") in ("executed","rejected","unknown") else {"status":"unknown"}
        self.phase="idle"
        return {"status":"rejected"}

    def acknowledge(self):
        if self.phase!="review":
            return False
        self.phase="idle"
        return True

    def close(self):
        if self.phase in ("preparing","executing","review"):
            return False
        self.preview=self.deadline=None
        self.token=self.endpoint=None
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.phase="closed"
        return True


class ExpeditionCommandDialog:
    def __init__(self,root,endpoint,token,source,lease):
        self.source,self.lease=source,lease
        self.session=CommandSession(endpoint,token)
        self.closed=False
        self.after_id=None
        self.window=tk.Toplevel(root)
        self.window.title("Mongrel HUD — standalone expedition commands")
        self.window.geometry("620x440")
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        tk.Label(self.window,text="STANDALONE EXPEDITION CONTROLS",bg=BG,fg=ACCENT,
                 font=("Segoe UI",15,"bold")).pack(anchor="w",padx=15,pady=12)
        tk.Label(self.window,text="Development only. EDMC controls are blocked while standalone overlays are selected. "
                 "No iPad writes or production reporting.",bg=BG,fg=TEXT,wraplength=570,
                 justify="left").pack(anchor="w",padx=15)
        self.buttons=[]
        for action,name in ACTIONS.items():
            button=ttk.Button(self.window,text=name,command=lambda a=action:self.request(a))
            button.pack(anchor="w",padx=15,pady=3)
            self.buttons.append(button)
        self.status=tk.StringVar(value="Select an action to prepare it. Nothing executes until you confirm.")
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=TEXT,wraplength=570,
                 justify="left").pack(anchor="w",padx=15,pady=12)
        frame=ttk.Frame(self.window)
        frame.pack(anchor="w",padx=15)
        self.confirm_button=ttk.Button(frame,text="Confirm action",command=self.confirm)
        self.cancel_button=ttk.Button(frame,text="Cancel",command=self.cancel)
        self.review_button=ttk.Button(frame,text="Acknowledge result",command=self.review)
        for button in (self.confirm_button,self.cancel_button,self.review_button):
            button.pack(side="left",padx=3)
        self.update_buttons()
        self.after_id=self.window.after(100,self.tick)

    def update_buttons(self):
        phase=self.session.phase
        for button in self.buttons:
            button.configure(state="normal" if phase=="idle" else "disabled")
        for button,wanted in ((self.confirm_button,"prepared"),(self.cancel_button,"prepared"),(self.review_button,"review")):
            button.configure(state="normal" if phase==wanted else "disabled")

    def request(self,action):
        if self.session.request(action):
            self.status.set("Preparing "+ACTIONS[action]+"…")
            self.update_buttons()

    def confirm(self):
        if self.session.confirm():
            self.status.set("Executing once in standalone Scout…")
        else:
            self.status.set("Authorization expired. Prepare a new action.")
        self.update_buttons()

    def cancel(self):
        if self.session.cancel():
            self.status.set("Cancelled. No action executed.")
            self.update_buttons()

    def review(self):
        if self.session.acknowledge():
            self.status.set("Review the latest standalone expedition state before preparing another action.")
            self.update_buttons()

    def tick(self):
        self.after_id=None
        if self.closed:
            return
        result=self.session.poll()
        if result is not None:
            state=result["status"]
            if state=="prepared":
                self.status.set(ACTIONS[result["action"]]+" · Commander: "+result["commander"]+
                                " · System: "+result["system"]+" · Confirm before authorization expires.")
            elif state=="executed":
                self.status.set("Executed in standalone development Scout. Review the refreshed expedition state.")
            elif state=="unknown":
                self.status.set("Outcome UNKNOWN. Check Scout's expedition state before taking further action. Do not retry automatically.")
            elif state=="expired":
                self.status.set("Authorization expired. No action executed.")
            else:
                self.status.set("Request rejected or preparation unavailable. Refresh Scout before another action.")
            self.update_buttons()
        self.after_id=self.window.after(100,self.tick)

    def close(self):
        if self.closed:
            return True
        if not self.session.close():
            messagebox.showwarning("Standalone expedition","Finish the request and acknowledge its result before closing.",parent=self.window)
            return False
        self.closed=True
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        self.source.end_command(self.lease)
        self.lease=None
        self.window.destroy()
        return True
