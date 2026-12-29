"""Native Scout controls for the HUD-owned private surface destination library.

The same-account mailbox carries only explicit actions; the HUD owns the file,
session target, verified-body checks, and optimistic revision checks.
"""
import hashlib
import json
import math
import tkinter as tk
from tkinter import ttk,messagebox
from command_ui import style_dialog,BG,PANEL,TEXT,FONT
from hud_desktop import SurfaceClient,management_root

CATEGORIES=("General","Mining","Exploration","Scenic","Colonization","Canyon","Landing site","Racing")

def owner_context(app):
    bridge=getattr(app,"hud_bridge",None)
    if bridge is None:return None
    with bridge.lock:
        state=bridge.state
        if not state or bridge.published is None or not 0<=bridge.clock()-bridge.published<=5:return None
        session,commander=state.get("sessionId"),state.get("commander")
        if not isinstance(session,str) or not session or not isinstance(commander,str) or not commander.strip():return None
        return hashlib.sha256(json.dumps((session,commander.casefold()),ensure_ascii=False).encode("utf-8")).hexdigest()[:32]

class SurfaceDestinationDialog:
    def __init__(self,app):
        self.app=app
        self.closed=False
        self.client=SurfaceClient(management_root())
        self.owner=owner_context(app)
        self.view=None
        self.pending_action=None
        self.rows=[]
        self.editing=None
        self.form_context=None
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):self.window.withdraw()
        self.window.title("Mongrel Scout — Surface destinations")
        self.window.geometry("760x660")
        self.window.minsize(560,540)
        style_dialog(self.window)
        self.status=tk.StringVar(value="Connecting to Advanced HUD…")
        self.body=tk.StringVar(value="Waiting for current body")
        self.target=tk.StringVar(value="No verified target")
        self.mode=tk.StringVar(value="New destination")
        frame=ttk.Frame(self.window,style="Scout.Dialog.TFrame",padding=12)
        frame.pack(fill="both",expand=True)
        def label(var):
            ttk.Label(frame,textvariable=var,style="Scout.Dialog.TLabel",wraplength=690).pack(anchor="w",pady=3)
        label(self.status);label(self.body);label(self.target)
        listing=ttk.Frame(frame,style="Scout.Dialog.TFrame");listing.pack(fill="both",expand=True,pady=8)
        self.listbox=tk.Listbox(listing,bg=PANEL,fg=TEXT,font=(FONT,10),height=7,exportselection=False)
        scroll=ttk.Scrollbar(listing,orient="vertical",command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.listbox.pack(side="left",fill="both",expand=True)
        self.listbox.bind("<<ListboxSelect>>",lambda _:self.buttons())
        group=ttk.Frame(frame,style="Scout.Dialog.TFrame");group.pack(fill="x")
        self.controls={}
        def button(parent,key,title,command):
            item=ttk.Button(parent,text=title,style="Scout.TButton",command=command)
            item.pack(side="left",padx=(0,6),pady=3)
            self.controls[key]=item
        button(group,"refresh","Refresh",self.refresh)
        button(group,"select","Navigate",self.navigate)
        button(group,"edit","Edit",self.edit)
        button(group,"delete","Delete",self.delete)
        button(group,"clear","Clear target",self.clear)
        label(self.mode)
        form=ttk.Frame(frame,style="Scout.Dialog.TFrame");form.pack(fill="x",pady=5)
        form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        self.vars={k:tk.StringVar(value=v) for k,v in {"name":"","latitude":"","longitude":"","arrivalRadius":"25","category":"General","notes":""}.items()}
        self.favorite=tk.BooleanVar(value=False)
        for index,(key,title) in enumerate((("name","Name"),("category","Category"),("latitude","Latitude"),("longitude","Longitude"),("arrivalRadius","Arrival range (m)"),("notes","Notes"))):
            row,col=divmod(index,2);col*=2
            ttk.Label(form,text=title,style="Scout.Dialog.TLabel").grid(row=row,column=col,sticky="w",padx=(0,6),pady=4)
            widget=(ttk.Combobox(form,textvariable=self.vars[key],values=CATEGORIES,state="readonly",style="Scout.Dialog.TCombobox")
                    if key=="category" else ttk.Entry(form,textvariable=self.vars[key]))
            widget.grid(row=row,column=col+1,sticky="ew",padx=(0,12),pady=4)
        ttk.Checkbutton(frame,text="Favorite",variable=self.favorite).pack(anchor="w")
        group=ttk.Frame(frame,style="Scout.Dialog.TFrame");group.pack(fill="x",pady=5)
        button(group,"set","Set temporary target",self.set_target)
        button(group,"save","Save destination",self.save)
        button(group,"reset","Reset form",self.reset)
        ttk.Button(group,text="Close",style="Scout.TButton",command=self.close).pack(side="right")
        ttk.Label(frame,text="Private to the verified commander. Guidance requires a verified fix on the destination body. Refresh to see changes made in HUD Controller.",style="Scout.Dialog.TLabel",wraplength=690).pack(anchor="w",pady=(4,0))
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.refresh()
        self.window.after(250,self.poll)

    def current_row(self):
        selection=self.listbox.curselection()
        return self.rows[selection[0]] if selection and selection[0]<len(self.rows) else None

    def buttons(self):
        busy=self.client.pending is not None
        v=self.view or {}
        ready=not busy and self.owner and v.get("ownerContext")==self.owner and bool(v.get("savedRevision"))
        active=not busy and self.owner and bool(v.get("target"))
        form=not busy and self.owner and self.form_context and self.form_context==v.get("context")
        editing=self.editing is not None
        edit_ok=editing and ready and self.editing["revision"]==v.get("savedRevision")
        flags={"refresh":not busy and self.owner,"select":ready and self.current_row(),"edit":ready and self.current_row(),
               "delete":ready and self.current_row(),"clear":active,"set":form and not editing,
               "save":ready and (edit_ok if editing else form),"reset":not busy}
        for key,value in flags.items():self.controls[key].configure(state="normal" if value else "disabled")
        self.controls["save"].configure(text="Save changes" if editing else "Save destination")

    def reset(self):
        self.editing=None
        self.form_context=(self.view or {}).get("context")
        for key,value in {"name":"","latitude":"","longitude":"","arrivalRadius":"25","category":"General","notes":""}.items():
            self.vars[key].set(value)
        self.favorite.set(False)
        self.mode.set("New destination")
        self.buttons()

    def request(self,action,**fields):
        if self.client.pending or not self.owner or owner_context(self.app)!=self.owner:
            self.status.set("Commander or session changed; refresh.");return
        if action in ("save","update","select","delete"):
            fields["savedRevision"]=(self.view or {}).get("savedRevision")
        if not self.client.send({"action":action,**fields},self.owner):
            self.status.set("Advanced HUD surface controls unavailable. Launch or update Advanced HUD, then refresh.")
        else:
            self.pending_action=action
            self.status.set("Waiting for Advanced HUD confirmation…")
        self.buttons()

    def refresh(self):
        self.request("view")

    def poll(self):
        if self.closed:return
        current=owner_context(self.app)
        if current!=self.owner:
            self.owner=current
            self.client.pending=None
            self.pending_action=None
            self.view=None
            self.rows=[]
            self.listbox.delete(0,"end")
            self.target.set("No verified target")
            self.body.set("Waiting for current body")
            self.reset()
            self.status.set("Commander or session changed. Refresh to load the correct private library.")
        if self.client.pending:
            result=self.client.receive(self.owner)
            if result is not None:
                v=result.get("view")
                if result.get("ok") is True and isinstance(v,dict) and v.get("ownerContext")==self.owner:
                    self.render(v)
                    if self.pending_action in ("save","update"):self.reset()
                else:
                    self.status.set("Not confirmed · "+str(result.get("error","Invalid local response"))[:180])
                    self.view=None
                    self.rows=[]
                    self.listbox.delete(0,"end")
                    self.target.set("Refresh to verify the active target")
                    self.body.set("Refresh to verify the current body")
                    self.reset()
                self.pending_action=None
                self.buttons()
        self.window.after(250,self.poll)

    def render(self,v):
        first=self.view is None
        previous=self.current_row()
        self.view=v
        rows=v.get("savedDestinations")
        self.rows=sorted(rows,key=lambda r:(not r["favorite"],r["name"].casefold())) if isinstance(rows,list) else []
        self.listbox.delete(0,"end")
        for index,row in enumerate(self.rows):
            self.listbox.insert("end",("★ " if row["favorite"] else "")+row["name"]+" · "+row["body"]+" · "+row["category"])
            if previous and previous["id"]==row["id"]:self.listbox.selection_set(index)
        self.body.set("Current body · "+str(v.get("body")) if v.get("context") else "No verified live surface position")
        t=v.get("target")
        g=v.get("guidance")
        self.target.set("Active target · "+t["name"]+" · "+t["body"]+(" · "+g["state"] if g else " · awaiting matching body fix") if t else "No surface target selected")
        self.status.set(v.get("savedProblem") or (str(len(self.rows))+" of 100 saved · last confirmed by Advanced HUD"))
        if first:self.reset()
        if self.editing and self.editing["revision"]!=v.get("savedRevision"):
            self.mode.set("Saved library changed — reset or reopen to edit")
        elif self.form_context!=v.get("context") and not self.editing:
            self.mode.set("Current body changed — reset the form before setting a new target")
        self.buttons()

    def fields(self):
        try:
            fields={key:var.get().strip() for key,var in self.vars.items()}
            for key,lo,hi in (("latitude",-90,90),("longitude",-180,180),("arrivalRadius",1,10000)):
                value=float(fields[key])
                if not math.isfinite(value) or not lo<=value<=hi:raise ValueError()
                fields[key]=value
            fields["favorite"]=bool(self.favorite.get())
            return fields
        except ValueError:
            self.status.set("Enter valid latitude, longitude, and arrival range.")
            return None

    def set_target(self):
        fields=self.fields()
        if fields is not None:
            self.request("set",context=self.form_context,**{k:fields[k] for k in ("name","latitude","longitude","arrivalRadius")})

    def save(self):
        fields=self.fields()
        if fields is None:return
        if not fields["name"]:
            self.status.set("Enter a destination name.");return
        if self.editing:
            if self.editing["revision"]!=(self.view or {}).get("savedRevision"):
                self.status.set("Saved library changed. Refresh and reopen the destination.");return
            self.request("update",id=self.editing["id"],**fields)
        else:self.request("save",context=self.form_context,**fields)

    def edit(self):
        row=self.current_row()
        if row is None:return
        self.editing={"id":row["id"],"revision":self.view["savedRevision"]}
        for key in self.vars:self.vars[key].set(str(row[key]))
        self.favorite.set(row["favorite"])
        self.mode.set("Editing "+row["name"]+" · "+row["body"])
        self.buttons()

    def navigate(self):
        row=self.current_row()
        if row:self.request("select",id=row["id"])

    def delete(self):
        row=self.current_row()
        if row and messagebox.askyesno("Delete saved destination","Delete "+row["name"]+"?",parent=self.window):
            self.request("delete",id=row["id"])

    def clear(self):
        target=(self.view or {}).get("target")
        if target and target.get("id"):self.request("clear",targetId=target["id"])

    def close(self):
        self.closed=True
        self.window.destroy()

def show(app):
    dialog=getattr(app,"surface_destination_dialog",None)
    if dialog is None or dialog.closed:
        dialog=app.surface_destination_dialog=SurfaceDestinationDialog(app)
    else:dialog.window.lift()
    return dialog.window
