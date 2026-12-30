"""Native Scout course authoring and local practice. No HUD target writes."""
from copy import deepcopy
import sqlite3
import time
import tkinter as tk
from tkinter import ttk,messagebox

from command_ui import style_dialog
from personal_bookmark_ui import scope_for
from personal_bookmarks import observed_location
from race_courses import (RaceCourseStore,VEHICLES,AIRCRAFT,LAYOUTS,DEFAULT_RADIUS,MAX_CHECKPOINTS,
                          FIELDS,identity,same_body,normalize,preview,new_checkpoint,
                          qualified_fix,capture_checkpoint,angular_distance)
from race_runtime import RaceRun,prepare_course
from race_guidance import target_for
from inventory import stamp
from datetime import datetime,timezone

SHIP_GATE_RADIUS=500

DATUM_LABELS={"":"Not set","terrain":"Terrain (AGL)","radius":"Planet radius"}
LABEL_DATUM={v:k for k,v in DATUM_LABELS.items()}

ERRORS=(OSError,sqlite3.Error,ValueError,TypeError,KeyError,OverflowError,tk.TclError)


def current_race_fix(app,scope):
    bridge=getattr(app,"hud_bridge",None)
    if scope is None or scope!=scope_for(app) or bridge is None:return None
    reader=getattr(bridge,"race_observation",None)
    if reader is None:return None
    fix=reader()
    if scope!=scope_for(app) or bridge is not getattr(app,"hud_bridge",None):return None
    observed=observed_location(app.last_snapshot)
    if (not fix or not isinstance(fix.get("commander"),str) or fix["commander"].casefold()!=scope[1].casefold()
            or not observed or fix["systemAddress"]!=observed["address"] or fix["system"]!=observed["system"]):return None
    return fix


def observed_fighter(app):
    dashboard=(app.last_snapshot or {}).get("dashboard") or {}
    when=stamp(dashboard.get("timestamp"))
    flags=dashboard.get("Flags")
    return (dashboard.get("status")=="observed" and when is not None
            and 0<=(datetime.now(timezone.utc)-when).total_seconds()<=5
            and type(flags) is int and bool(flags&(1<<25)))


def capture_unavailable(app,scope,state=None,age=None,*,authoring=False):
    """Explain rejection using observed status only; no new capture authority."""
    if scope is None or scope!=scope_for(app):
        return "Waiting for verified commander journal. Stay in position and retry after Scout recovers."
    if observed_fighter(app):
        return "Elite has not supplied a verified fighter position for this body. Wait for a complete fighter Status.json report; do not use the mothership position."
    if not observed_location(app.last_snapshot):
        return "Waiting for verified current-system journal identity. Let Scout finish reading the journal."
    if getattr(app,"hud_bridge",None) is None or not isinstance(state,dict) or type(age) not in (int,float) or not 0<=age<=5:
        return "Scout/HUD surface feed is unavailable or stale. Confirm both programs are running."
    read=state.get("surfaceRead") or {};raw=state.get("surfaceMining") or {}
    when=stamp(raw.get("surfaceObservedAt"))
    if not authoring and when is not None and (datetime.now(timezone.utc)-when).total_seconds()>5:
        return "Elite's last position is over 5 seconds old. Waiting for a fresh Status.json update."
    return {
        "status_read_gap":"Status.json is temporarily unreadable. Stay in position and retry after the next update.",
        "surface_mode_changed":"Surface flight is not qualified. Leave supercruise/glide and use the matching ship, fighter or SRV.",
        "qualified":"Position report is available but race vehicle or current journal identity could not be verified.",
        "body_not_current":"Status body does not match the current journal body. Wait for Scout to verify it.",
        "surface_timestamp_unqualified":"Surface timestamp is not current. If it persists, check Windows clock sync.",
        "surface_fields_missing":"Elite has not supplied a complete body/latitude/longitude fix. Wait for a complete position update.",
        "older_surface_sample":"Waiting for a new position rather than an older Status.json sample.",
        "small_clock_lead":"Game surface timestamp is ahead of the PC clock. Check Windows clock sync, then retry.",
        "journal_scope_unavailable":"No verified surface journal context. Wait for Scout to verify the current body.",
    }.get(read.get("reason"),"Surface position is not verified. Check the current body and Scout/HUD connection.")


def current_fix(app,scope):
    """Explicit editor capture; return a verified fix or a specific error."""
    bridge=getattr(app,"hud_bridge",None)
    if scope is None or scope!=scope_for(app) or bridge is None:return None,capture_unavailable(app,scope)
    author=getattr(bridge,"race_capture_observation",None)
    if callable(author):
        fix=author()
        if scope!=scope_for(app) or bridge is not getattr(app,"hud_bridge",None):return None,capture_unavailable(app,scope)
        observed=observed_location(app.last_snapshot)
        if (fix and isinstance(fix.get("commander"),str) and fix["commander"].casefold()==scope[1].casefold()
                and observed and fix["systemAddress"]==observed["address"] and fix["system"]==observed["system"]):
            return fix,None
        # Do not fall back to display data or a live sample that bypasses the
        # new authoring restrictions. Read the rejection detail only.
        state,age=bridge.read_state()
        return None,capture_unavailable(app,scope,state,age,authoring=True)
    # Compatibility/test bridges lacking the explicit read can only use fresh
    # direct fixes. The production bridge always supports the authoring read.
    fix=current_race_fix(app,scope)
    if fix is not None:return fix,None
    state,age=bridge.read_state()
    if scope!=scope_for(app) or bridge is not getattr(app,"hud_bridge",None):return None,capture_unavailable(app,scope)
    if observed_fighter(app):return None,capture_unavailable(app,scope,state,age)
    fix=qualified_fix(state,age,scope[1])
    observed=observed_location(app.last_snapshot)
    if not fix or not observed or fix["systemAddress"]!=observed["address"] or fix["system"]!=observed["system"]:
        return None,capture_unavailable(app,scope,state,age)
    return fix,None


def report_age_text(fix):
    age=fix.get("reportedAgeSeconds",0)
    if age<5:return ""
    if age<60:return f"Game report {int(age)} s old."
    return f"Game report {int(age//60)} min {int(age%60)} s old."


def same_report(left,right):
    """Revalidate the scope and reported coordinates after a confirmation.

    A newer timestamp with unchanged coordinates is fine (fuel can update).
    """
    fields=("scopeToken","vehicle","systemAddress","system","body","planetRadius",
            "latitude","longitude","altitude","altitudeDatum")
    return all(left.get(k)==right.get(k) for k in fields)


def distance_text(m):
    return "—" if m is None else f"{m/1000:.2f} km" if m>=1000 else f"{m:.0f} m"


def telemetry_quality_text(quality):
    def seconds(t):return "—" if t is None else f"{t:.2f} s"
    if not quality["segments"]:
        return "Telemetry quality · waiting for a new observable fix."
    text=(f'Telemetry quality · {quality["segments"]} fix interval{"s" if quality["segments"]!=1 else ""} · '
          f'mean {seconds(quality["meanFixGap"])} / max {seconds(quality["maxFixGap"])} · '
          f'{quality["movingSegments"]} position changes · max span {distance_text(quality["maxPositionSpan"])}')
    if quality["maxMotionGap"] is not None:
        text+=f' · max motion gap {seconds(quality["maxMotionGap"])} (includes stops)'
    if quality["reacquisitions"]:
        text+=f' · {quality["reacquisitions"]} approach reacquisitions'
    if quality["crossings"]:
        text+=(f'\nGate crossings {quality["crossings"]} · largest crossing gap {seconds(quality["maxCrossingGap"])} · '
               f'sample span {distance_text(quality["maxCrossingSpan"])} · '
               f'{quality["wideCrossings"]} wider than gate diameter (interpolated)')
    return text


class RaceCourseDialog:
    def __init__(self,app):
        self.app=app;self.closed=False;self.scope=None;self.store=None
        self.courses=[];self.course=None;self.points=[];self.radius_evidence=None
        self.run=None;self.best=None;self.run_saved=False
        self.paused_edit=None;self._restore_selection=None;self._summary_pending=False
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):self.window.withdraw()
        self.window.title("Mongrel Scout — Race courses")
        self.window.geometry(f"{min(1000,int(self.window.winfo_screenwidth()*.94))}x{min(780,int(self.window.winfo_screenheight()*.9))}")
        self.window.minsize(760,670);style_dialog(self.window)
        frame=ttk.Frame(self.window,style="Scout.Dialog.TFrame",padding=10);frame.pack(fill="both",expand=True)
        self.status=tk.StringVar(value="Waiting for commander journal")
        self.body=tk.StringVar(value="No course open")
        self.summary=tk.StringVar(value="")
        self.practice=tk.StringVar(value="Open a saved course to practice.")
        self.quality=tk.StringVar(value="")
        self.controls={};self.course_inputs=[];self.point_inputs=[]
        def label(parent,title):return ttk.Label(parent,text=title,style="Scout.Dialog.TLabel")
        def button(parent,key,title,cmd):
            b=ttk.Button(parent,text=title,style="Scout.TButton",command=cmd);b.pack(side="left",padx=(0,5),pady=2);self.controls[key]=b
        ttk.Label(frame,textvariable=self.status,style="Scout.Dialog.TLabel",wraplength=720).pack(anchor="w")
        top=ttk.Frame(frame,style="Scout.Dialog.TFrame");top.pack(fill="x",pady=3)
        button(top,"new","New on current body",self.new)
        button(top,"open","Open",self.open_selected)
        button(top,"delete","Delete course",self.delete)
        button(top,"refresh","Refresh library",self.refresh)
        ttk.Button(top,text="Close",style="Scout.TButton",command=self.close).pack(side="right")
        table=ttk.Frame(frame,style="Scout.Dialog.TFrame");table.pack(fill="x",pady=3)
        self.library=ttk.Treeview(table,columns=("name","vehicle","body","count"),show="headings",height=4,selectmode="browse")
        for k,t,w in (("name","Course",210),("vehicle","Vehicle",80),("body","Body",310),("count","Checkpoints",90)):
            self.library.heading(k,text=t);self.library.column(k,width=w,minwidth=55,stretch=k in ("name","body"))
        y=ttk.Scrollbar(table,orient="vertical",command=self.library.yview);self.library.configure(yscrollcommand=y.set)
        self.library.pack(side="left",fill="x",expand=True);y.pack(side="right",fill="y")
        self.library.bind("<<TreeviewSelect>>",lambda _:self.buttons())
        self.library.bind("<Double-1>",lambda _:self.open_selected())
        ttk.Label(frame,textvariable=self.body,style="Scout.Dialog.TLabel",wraplength=720).pack(anchor="w",pady=4)
        form=ttk.Frame(frame,style="Scout.Dialog.TFrame");form.pack(fill="x")
        form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        self.vars={k:tk.StringVar(value=v) for k,v in {"name":"","vehicle":"Ship","layout":"Point-to-point","laps":"1","notes":""}.items()}
        for i,(k,title) in enumerate((("name","Course name"),("vehicle","Vehicle"),("layout","Layout"),("laps","Laps"),("notes","Notes"))):
            row,col=divmod(i,2);col*=2
            label(form,title).grid(row=row,column=col,sticky="w",padx=(0,5),pady=2)
            opts=VEHICLES if k=="vehicle" else LAYOUTS if k=="layout" else None
            w=ttk.Combobox(form,textvariable=self.vars[k],values=opts,state="readonly",style="Scout.Dialog.TCombobox") if opts else ttk.Entry(form,textvariable=self.vars[k])
            w.grid(row=row,column=col+1,columnspan=3 if k=="notes" else 1,sticky="ew",padx=(0,6),pady=2)
            self.course_inputs.append((w,"readonly" if opts else "normal",k))
        self.vars["layout"].trace_add("write",lambda *_:self.on_layout())
        self.vars["laps"].trace_add("write",lambda *_:self.update_summary())
        self.vars["vehicle"].trace_add("write",lambda *_:self.vehicle_changed())
        for k in ("name","notes"):self.vars[k].trace_add("write",lambda *_:self.schedule_summary())
        ttk.Label(frame,textvariable=self.summary,style="Scout.Dialog.TLabel",wraplength=720).pack(anchor="w",pady=4)
        table=ttk.Frame(frame,style="Scout.Dialog.TFrame");table.pack(fill="both",expand=True,pady=2)
        self.checkpoints=ttk.Treeview(table,columns=("index","name","lat","lon","radius","height","leg"),show="headings",height=5,selectmode="browse")
        for k,t,w in (("index","#",40),("name","Checkpoint",155),("lat","Latitude",90),("lon","Longitude",90),("radius","Range",75),("height","Altitude",125),("leg","From previous",105)):
            self.checkpoints.heading(k,text=t);self.checkpoints.column(k,width=w,minwidth=36,stretch=k=="name")
        y=ttk.Scrollbar(table,orient="vertical",command=self.checkpoints.yview);self.checkpoints.configure(yscrollcommand=y.set)
        self.checkpoints.pack(side="left",fill="both",expand=True);y.pack(side="right",fill="y")
        self.checkpoints.bind("<<TreeviewSelect>>",lambda _:self.choose_point())
        entry=ttk.Frame(frame,style="Scout.Dialog.TFrame");entry.pack(fill="x",pady=3)
        self.point_vars={k:tk.StringVar(value=v) for k,v in {"name":"","latitude":"","longitude":"","radius":str(DEFAULT_RADIUS),"altitude":"","altitudeDatum":"Not set"}.items()}
        for i,(k,title) in enumerate((("name","Checkpoint name"),("latitude","Latitude"),("longitude","Longitude"),("radius","Range (m)"),("altitude","Altitude (m)"),("altitudeDatum","Height reference"))):
            row,col=divmod(i,2);col*=2;entry.columnconfigure(col+1,weight=1)
            label(entry,title).grid(row=row,column=col,sticky="w",padx=(0,5),pady=2)
            w=(ttk.Combobox(entry,textvariable=self.point_vars[k],values=tuple(DATUM_LABELS.values()),state="readonly",
                             style="Scout.Dialog.TCombobox") if k=="altitudeDatum" else ttk.Entry(entry,textvariable=self.point_vars[k]))
            w.grid(row=row,column=col+1,sticky="ew",padx=(0,6),pady=2);self.point_inputs.append((w,"readonly" if k=="altitudeDatum" else "normal"))
        bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");bar.pack(fill="x")
        button(bar,"add","Add manual",self.add_manual)
        button(bar,"capture","Capture checkpoint",self.capture)
        button(bar,"apply","Apply to selected",self.apply_point)
        button(bar,"up","Move up",lambda:self.move(-1))
        button(bar,"down","Move down",lambda:self.move(1))
        button(bar,"remove","Remove",self.remove)
        bottom=ttk.Frame(frame,style="Scout.Dialog.TFrame");bottom.pack(fill="x",pady=3)
        button(bottom,"save","Save course",self.save)
        button(bottom,"arm","Arm practice",self.arm)
        button(bottom,"abort","Abort practice",self.abort)
        ttk.Label(frame,textvariable=self.practice,style="Scout.Dialog.TLabel",wraplength=720).pack(anchor="w",pady=(2,4))
        ttk.Label(frame,textvariable=self.quality,style="Scout.Dialog.TLabel",wraplength=720).pack(anchor="w",pady=(0,4))
        for v in self.point_vars.values():v.trace_add("write",lambda *_:self.schedule_summary())
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.poll()

    def poll(self):
        if self.closed:return
        scope=scope_for(self.app)
        # An explicit journal generation or a different verified commander
        # invalidates the transient edit. A mere read gap must not erase it.
        if self.paused_edit is not None and (
                getattr(self.app,"generation",self.paused_edit["scope"][0])!=self.paused_edit["scope"][0]
                or scope is not None and scope!=self.paused_edit["scope"]):
            self.paused_edit=None
            if scope is None:self.status.set("Journal source changed. Previous draft was not restored.")
        if scope!=self.scope:
            if (scope is None and self.scope is not None and self.course is not None
                    and not self.app.closed and getattr(self.app,"generation",self.scope[0])==self.scope[0]):
                self.pause_edit()
            elif scope is not None and self.scope is not None:
                self.paused_edit=None
            if self.run:self.run.abort("Commander or journal changed.")
            self.scope=scope;self.store=None;self.courses=[]
            self.clear_course();self.render_library()
            if scope is not None:self.refresh()
            else:self.status.set("Waiting for commander journal. Course editing paused; private data hidden." if self.paused_edit
                                 else "Commander journal unavailable. Private courses hidden.")
        if self.run and self.run.active:
            fix=None
            try:
                fix=current_race_fix(self.app,self.scope)
                context=getattr(getattr(self.app,"hud_bridge",None),"race_context_token",None)
                expected=self.run.pending_scope if self.run.pending_scope is not None else self.run.token
                if callable(context) and context()!=expected:
                    self.run.abort("Body, vehicle or journal session changed — re-arm.")
                else:self.run.update(fix,time.monotonic())
            except ERRORS:self.run.abort("Position unavailable — re-arm.")
            if self.run.phase=="finished" and not self.run_saved:
                self.run_saved=True
                try:
                    if scope_for(self.app)==self.scope and self.run.elapsed>0:
                        self.best=self.store.record_best(self.run.course["id"],self.run.course["revision"],self.run.elapsed)
                except ERRORS:self.run.reason+=" Time not saved."
            self.publish_guidance()
            self.render_practice(fix)
        self.buttons()
        # A faster active UI consumer uses the bridge's existing direct
        # read cache. Idle course authoring retains its previous cadence.
        self.window.after(100 if self.run and self.run.active else 300,self.poll)

    def pause_edit(self):
        """Keep one detached edit in memory, never in an unverified UI."""
        i=self.point_index()
        self.paused_edit={"scope":self.scope,"course":deepcopy(self.course),
                          "points":deepcopy(self.points),"radius":deepcopy(self.radius_evidence),
                          "fields":{k:v.get() for k,v in self.vars.items()},
                          "pointFields":{k:v.get() for k,v in self.point_vars.items()},
                          "selected":self.points[i]["id"] if i is not None else None,
                          "dirty":self.dirty(),"aborted":bool(self.run and self.run.active)}

    def restore_edit(self):
        paused=self.paused_edit
        if (paused is None or self.store is None or self.scope is None or self.course is not None
                or scope_for(self.app)!=self.scope or paused["scope"]!=self.scope):return
        self.load_course(paused["course"])
        self.points=paused["points"];self.radius_evidence=paused["radius"]
        for k,v in paused["fields"].items():self.vars[k].set(v)
        # Preserve un-applied text as well as captured checkpoints. The
        # Treeview emits a queued selection event while we restore its row.
        self._restore_selection=paused["selected"]
        self.render_points(paused["selected"])
        for k,v in paused["pointFields"].items():self.point_vars[k].set(v)
        if self.course.get("id") and self.library.exists(self.course["id"]):
            self.library.selection_set(self.course["id"])
        self.status.set("Course restored after journal verification. "+
                        ("Practice stopped; re-arm when ready." if paused["aborted"]
                         else "Unsaved edits retained; save before closing."))
        self.paused_edit=None
        self.buttons()

    def publish_guidance(self,clear=False):
        writer=getattr(getattr(self.app,"hud_bridge",None),"publish_race_guidance",None)
        if callable(writer):
            writer(None if clear or scope_for(self.app)!=self.scope else target_for(self.run))

    def allowed(self):
        if self.closed or self.scope is None or scope_for(self.app)!=self.scope:
            self.status.set("Waiting for verified commander journal. Editing is paused.")
            return False
        return not (self.run and self.run.active)

    def on_layout(self):
        if self.vars["layout"].get()=="Point-to-point":self.vars["laps"].set("1")
        self.buttons();self.update_summary()

    def schedule_summary(self):
        if self.closed or self._summary_pending:return
        self._summary_pending=True
        def update():
            self._summary_pending=False
            if not self.closed:self.update_summary();self.buttons()
        self.window.after_idle(update)

    def gate_radius(self):
        return SHIP_GATE_RADIUS if self.vars["vehicle"].get() in AIRCRAFT else DEFAULT_RADIUS

    def vehicle_changed(self):
        if hasattr(self,"point_vars") and self.point_index() is None and self.point_vars["radius"].get() in (str(DEFAULT_RADIUS),str(SHIP_GATE_RADIUS)):
            self.point_vars["radius"].set(str(self.gate_radius()))
        self.update_summary()

    def fields(self):
        laps=int(self.vars["laps"].get()) if self.vars["layout"].get()=="Circuit" else 1
        return {"name":self.vars["name"].get(),"vehicle":self.vars["vehicle"].get(),
                "layout":self.vars["layout"].get(),"laps":laps,"notes":self.vars["notes"].get(),"checkpoints":deepcopy(self.points)}

    def point_pending(self):
        i=self.point_index()
        if i is None:return False
        try:return self.point(self.points[i]["id"])!=self.points[i]
        except ERRORS:return True

    def dirty(self):
        if self.course is None:return False
        if self.point_pending():return True
        if not self.course.get("id"):return True
        try:return normalize(self.fields())!={k:self.course[k] for k in FIELDS} or self.radius_evidence is not None
        except ERRORS:return True

    def discard_ok(self):
        scope=self.scope
        return (not self.dirty() or messagebox.askyesno("Discard course changes?","Unsaved course changes will be discarded.",parent=self.window)) and self.allowed() and scope==self.scope

    def refresh(self):
        if not self.allowed():return
        try:
            store=RaceCourseStore(self.app.preferences_root,self.scope[1])
            self.courses=store.list();self.store=store;self.render_library()
            self.status.set(f"{self.scope[1]} · {len(self.courses)} private courses")
            self.restore_edit()
        except ERRORS:
            self.store=None;self.courses=[];self.render_library()
            self.status.set("Course library unavailable. Saved data was not replaced.")
        self.buttons()

    def render_library(self):
        prior=self.library.selection();prior=prior[0] if prior else None
        self.library.delete(*self.library.get_children())
        for c in self.courses:
            self.library.insert("","end",iid=c["id"],values=(c["name"],c["vehicle"],c["body"],len(c["checkpoints"])))
        if prior and self.library.exists(prior):self.library.selection_set(prior)

    def selected_course(self):
        sel=self.library.selection()
        return next((c for c in self.courses if sel and c["id"]==sel[0]),None)

    def clear_course(self):
        self.publish_guidance(clear=True)
        self._restore_selection=None
        self.course=None;self.points=[];self.radius_evidence=None
        self.run=None;self.best=None;self.render_practice()
        self.body.set("No course open")
        for k,v in {"name":"","vehicle":"Ship","layout":"Point-to-point","laps":"1","notes":""}.items():self.vars[k].set(v)
        self.clear_point();self.render_points()

    def load_course(self,c):
        self.publish_guidance(clear=True)
        self._restore_selection=None
        self.course=deepcopy(c);self.points=deepcopy(c["checkpoints"]);self.radius_evidence=None
        self.run=None;self.best=None
        if c.get("id"):
            try:self.best=self.store.best(c["id"],c["revision"])
            except ERRORS:self.best=None
        self.render_practice()
        self.body.set(f'{c["body"]} · {c["systemAddress"]} · planetary radius {distance_text(c["planetRadius"])}')
        for k in self.vars:self.vars[k].set(str(c[k]))
        self.clear_point();self.render_points();self.buttons()

    def new(self):
        if not self.allowed() or self.store is None or not self.discard_ok():return
        try:
            fix,reason=current_fix(self.app,self.scope)
            if fix is None:raise ValueError(reason)
            self.load_course({**identity(fix),"name":"New course","vehicle":fix.get("vehicle","Ship"),"layout":"Point-to-point","laps":1,"notes":"","checkpoints":[]})
            self.status.set(("New course on current body. Click Capture current at the start; no motion needed. Then capture the next location and save. "+report_age_text(fix)).strip())
        except ERRORS as exc:self.status.set(str(exc) if isinstance(exc,ValueError) else "Surface fix unavailable.")

    def open_selected(self):
        c=self.selected_course()
        if not c or not self.allowed() or not self.discard_ok():return
        if c!=self.selected_course():return
        self.load_course(c);self.status.set("Editing "+c["name"])

    def delete(self):
        c=self.selected_course();scope=self.scope
        if not c or not self.allowed() or self.store is None:return
        if not messagebox.askyesno("Delete course","Delete "+c["name"]+"?",parent=self.window):return
        if not self.allowed() or self.scope!=scope or c!=self.selected_course():return
        try:
            self.store.delete(c["id"],c["revision"])
            if self.course and self.course.get("id")==c["id"]:self.clear_course()
            self.refresh();self.status.set("Course deleted")
        except ERRORS:self.status.set("Course changed or could not be deleted. Refresh the library.")

    def point_index(self):
        sel=self.checkpoints.selection()
        return next((i for i,p in enumerate(self.points) if sel and p["id"]==sel[0]),None)

    def choose_point(self):
        i=self.point_index()
        if i is not None and self.points[i]["id"]==self._restore_selection:
            # Selection remains on the restored row: keep the exact typed
            # values until the pilot changes selection or loads a course.
            self.buttons();return
        self._restore_selection=None
        if i is not None:
            for k,v in self.point_vars.items():
                p=self.points[i]
                v.set(DATUM_LABELS[p.get("altitudeDatum","")] if k=="altitudeDatum" else str(p.get(k,"")))
        self.buttons()

    def clear_point(self):
        for k,v in {"name":"","latitude":"","longitude":"","radius":str(self.gate_radius()),"altitude":"","altitudeDatum":"Not set"}.items():self.point_vars[k].set(v)

    def point(self,ident=None):
        v=self.point_vars
        datum=LABEL_DATUM[v["altitudeDatum"].get()]
        altitude=float(v["altitude"].get()) if datum else None
        if not datum and v["altitude"].get().strip():raise ValueError("Choose a height reference or clear altitude.")
        return new_checkpoint(v["name"].get(),float(v["latitude"].get()),float(v["longitude"].get()),float(v["radius"].get()),ident,
                              altitude=altitude,datum=datum or None)

    def add_manual(self):
        if not self.allowed() or self.course is None:return
        try:self.append_point(self.point())
        except ERRORS:self.status.set("Enter valid coordinates, range (1–10,000 m), and optional height + reference.")

    def capture(self):
        if not self.allowed() or self.course is None:return
        try:
            fix,reason=current_fix(self.app,self.scope)
            if fix is None:raise ValueError(reason)
            course=self.course;scope=self.scope;bridge=getattr(self.app,"hud_bridge",None)
            # A busy/stationary game may leave a valid report unchanged. For
            # genuinely old reports ask once on this explicit capture rather
            # than require motion. Revalidate after the modal event loop.
            if fix.get("reportedAgeSeconds",0)>30:
                height=f" · {fix['altitude']:.0f} m ({fix['altitudeDatum']})" if "altitude" in fix else ""
                if not messagebox.askyesno("Use last reported position?",
                        f"{report_age_text(fix)}\n{fix['body']}\n"
                        f"{fix['latitude']:.6f}, {fix['longitude']:.6f}{height}\n\n"
                        "Are you still at this position? Capture it as the checkpoint?",
                        parent=self.window):
                    self.status.set("Capture cancelled. No checkpoint added.")
                    return
                if not self.allowed() or self.course is not course or self.scope!=scope or bridge is not getattr(self.app,"hud_bridge",None):return
                latest,reason=current_fix(self.app,scope)
                if latest is None or not same_report(fix,latest):
                    raise ValueError(reason or "Reported position changed. Capture again at your intended position.")
                fix=latest
            name=self.point_vars["name"].get().strip()
            selected=self.point_index()
            if not name or (selected is not None and name==self.points[selected]["name"]):
                name="Start" if not self.points else f"Checkpoint {len(self.points)+1}"
            p=capture_checkpoint(self.course,fix,name,float(self.point_vars["radius"].get()))
            if self.course["planetRadius"] is None and fix["planetRadius"] is not None:self.radius_evidence=fix
            self.append_point(p)
            detail=report_age_text(fix)
            if self.vars["vehicle"].get() in AIRCRAFT and p.get("altitude") is None:
                self.status.set(("Checkpoint captured without altitude. Edit height/reference or recapture when available. "+detail).strip())
            elif detail:
                self.status.set("Checkpoint added from latest reported position. "+detail+" Save course to keep changes.")
        except ERRORS as exc:self.status.set(str(exc) if isinstance(exc,ValueError) else "Fresh matching surface fix unavailable.")

    def append_point(self,p):
        if len(self.points)>=MAX_CHECKPOINTS:raise ValueError("Checkpoint limit reached.")
        if self.points and angular_distance(self.points[-1],p)<=1e-12:
            raise ValueError("This is the same position as the last checkpoint. Edit that checkpoint or capture at the next location.")
        self.points.append(p);self.render_points(p["id"])
        self.status.set(f"Checkpoint {len(self.points)} added. Fly/drive to the next location, or save course.")

    def apply_point(self):
        i=self.point_index()
        if not self.allowed() or i is None or self.course is None:return
        try:
            p=self.point(self.points[i]["id"]);self.points[i]=p;self.render_points(p["id"])
            self.status.set("Checkpoint edited. Save course to keep changes.")
        except ERRORS:self.status.set("Enter valid checkpoint fields.")

    def move(self,delta):
        i=self.point_index()
        if not self.allowed() or i is None or not 0<=i+delta<len(self.points):return
        if self.point_pending():
            self.status.set("Apply checkpoint edits before reordering.");return
        p=self.points.pop(i);self.points.insert(i+delta,p);self.render_points(p["id"])

    def remove(self):
        i=self.point_index()
        if not self.allowed() or i is None:return
        self.points.pop(i);self.clear_point();self.render_points()

    def render_points(self,select=None):
        self.checkpoints.delete(*self.checkpoints.get_children())
        model=self.update_summary()
        legs=(model or {}).get("legs")
        for i,p in enumerate(self.points):
            leg=distance_text(legs[i-1]) if i and legs is not None else "—"
            height=f'{p["altitude"]:.0f} m {"AGL" if p["altitudeDatum"]=="terrain" else "radius"}' if "altitudeDatum" in p else "—"
            self.checkpoints.insert("","end",iid=p["id"],values=(i+1,p["name"] or f"Checkpoint {i+1}",f'{p["latitude"]:.6f}',f'{p["longitude"]:.6f}',distance_text(p["radius"]),height,leg))
        if select and self.checkpoints.exists(select):
            self.checkpoints.selection_set(select);self.checkpoints.see(select)
            self._restore_selection=None;self.choose_point()
            self._restore_selection=select
        else:self._restore_selection=None
        self.buttons()

    def update_summary(self):
        if not hasattr(self,"summary"):return None
        if not self.course:self.summary.set("");return None
        try:
            fields=self.fields()
            # Preview is read-only; leave temporary invalid names/duplicates
            # editable while requiring full validation at Save.
            r=self.course["planetRadius"] if self.radius_evidence is None else self.radius_evidence["planetRadius"]
            model=preview({**fields,"planetRadius":r})
            try:
                prepare_course({**identity(self.course),"planetRadius":r,**fields})
                readiness="Ready for practice" if not self.dirty() else "Save to practice"
            except ERRORS as exc:
                readiness="Draft — "+(str(exc) if isinstance(exc,ValueError) else "finish course setup")
            text=f'{len(self.points)}/{MAX_CHECKPOINTS} checkpoints · '+readiness
            text+=" · Approx. "+distance_text(model["totalDistance"])
            if model["overlapLegs"]:text+=" · Overlapping checkpoint ranges: "+", ".join(map(str,model["overlapLegs"]))
            if fields["vehicle"] in AIRCRAFT and any("altitudeDatum" not in p for p in self.points):text+=" · Flight gates need height + reference"
            if self.point_pending():text+=" · Unapplied checkpoint fields"
            self.summary.set(text)
            return model
        except ERRORS:self.summary.set("Enter a valid lap count.");return None

    def buttons(self):
        if not hasattr(self,"checkpoints"):return
        racing=self.run is not None and self.run.active
        active=self.scope is not None and self.store is not None and not racing
        editing=active and self.course is not None
        row=self.selected_course();i=self.point_index()
        for k,b in self.controls.items():
            enabled=(self.scope is not None if k=="refresh" else active if k=="new" else active and row is not None if k in ("open","delete")
                     else editing and len(self.points)<MAX_CHECKPOINTS if k in ("add","capture") else editing and i is not None and i>0 if k=="up"
                     else editing and i is not None and i+1<len(self.points) if k=="down" else editing and i is not None if k in ("apply","remove") else editing)
            if k=="arm":
                enabled=editing and bool(self.course.get("id")) and not self.dirty()
                if enabled:
                    try:prepare_course(self.course)
                    except ERRORS:enabled=False
            elif k=="abort":enabled=racing
            elif racing:enabled=False
            b.configure(state="normal" if enabled else "disabled")
        for widget,state,k in self.course_inputs:
            widget.configure(state=state if editing and (k!="laps" or self.vars["layout"].get()=="Circuit") else "disabled")
        for w,state in self.point_inputs:w.configure(state=state if editing else "disabled")

    def save(self):
        if not self.allowed() or self.store is None or self.course is None:return
        try:
            if self.point_pending():
                course=self.course;scope=self.scope
                if not messagebox.askyesno("Unapplied checkpoint edits",
                        "The selected checkpoint fields have unapplied changes. Save the course without those changes?",
                        parent=self.window):return
                if not self.allowed() or self.course is not course or self.scope!=scope or self.store is None:return
            c=self.store.save(self.fields(),body_fix=self.course,ident=self.course.get("id"),revision=self.course.get("revision"),radius_evidence=self.radius_evidence)
            self.load_course(c);self.refresh()
            if self.library.exists(c["id"]):self.library.selection_set(c["id"])
            self.status.set("Saved "+c["name"])
        except ERRORS as exc:self.status.set(str(exc) if isinstance(exc,ValueError) else "Course could not be saved; existing data retained.")

    def render_practice(self,fix=None):
        best=f" · PB {self.best:.2f} s (estimated)" if self.best is not None else ""
        if not self.run:
            self.practice.set(("Saved-course practice · keep this window open (minimize is fine)" if self.course and self.course.get("id")
                               else "Open a saved course to practice.")+best)
            self.quality.set("")
            return
        r=self.run
        elapsed=f" · {r.elapsed:.2f} s" if r.elapsed is not None else ""
        last_lap=f" · Last lap {r.laps[-1]:.2f} s" if r.laps else ""
        next_gate=(f" · Next {r.next_index+1}/{len(r.gates)}: {r.gates[r.next_index][0]['name'] or 'Checkpoint'}"
                   if r.active else "")
        if r.active and r.course["vehicle"] in AIRCRAFT:
            target=r.gates[r.next_index][0]
            next_gate+=f' @ {target["altitude"]:.0f} m {DATUM_LABELS[target["altitudeDatum"]]}'
            if fix and "altitudeDatum" in fix:
                next_gate+=f' · Live {fix["altitude"]:.0f} m {DATUM_LABELS[fix["altitudeDatum"]]}'
        estimate=" · Terrain-relative gates (estimated)" if any(p.get("altitudeDatum")=="terrain" for p in r.course["checkpoints"]) and r.course["vehicle"] in AIRCRAFT else ""
        self.practice.set(f"{r.phase.title()} · Lap {r.lap}/{r.course['laps']}{elapsed}{next_gate}{last_lap}{best}{estimate} · {r.reason}")
        self.quality.set(telemetry_quality_text(r.telemetry_quality()))

    def arm(self):
        if not self.allowed() or self.store is None or self.course is None or self.dirty():return
        try:
            fresh=next((c for c in self.store.list() if c["id"]==self.course["id"] and c["revision"]==self.course["revision"]),None)
            if fresh is None:raise ValueError("Course changed. Reopen before practice.")
            live=current_race_fix(self.app,self.scope)
            approach=None
            if live is None:
                approach,reason=current_fix(self.app,self.scope)
                if approach is None:raise ValueError(reason)
            self.run=RaceRun(fresh,live,approach=approach);self.run_saved=False
            self.publish_guidance()
            self.render_practice();self.buttons()
            self.status.set("Practice armed. Enable the Surface Navigation HUD overlay; approach the start gate from behind.")
        except ERRORS as exc:self.status.set(str(exc) if isinstance(exc,ValueError) else "Practice could not be armed.")

    def abort(self):
        if self.run:self.run.abort();self.publish_guidance(clear=True);self.render_practice();self.buttons()

    def close(self):
        if self.closed:return
        if self.run and self.run.active:
            if not messagebox.askyesno("Abort practice?","Closing the race window ends this practice session.",parent=self.window):return
            self.abort()
        if self.scope is not None and self.dirty() and not self.discard_ok():return
        if self.paused_edit and self.paused_edit["dirty"]:
            if not messagebox.askyesno("Discard paused edit?","A course draft is paused while journal verification is unavailable. Closing discards it. Continue?",parent=self.window):return
        self.paused_edit=None
        self.publish_guidance(clear=True)
        self.closed=True;self.window.destroy()


def show(app):
    prior=getattr(app,"race_course_dialog",None)
    if prior is None or prior.closed:prior=app.race_course_dialog=RaceCourseDialog(app)
    else:prior.window.lift()
    return prior.window
