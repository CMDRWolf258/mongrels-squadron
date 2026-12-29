"""Native Scout bookmark manager. Only the desktop may read or mutate its library."""
import sqlite3
import tkinter as tk
from tkinter import ttk,messagebox

from command_ui import style_dialog,BG,PANEL,TEXT,FONT
from personal_bookmarks import BookmarkStore,CATEGORIES,matches,observed_location,owner_key,category_choices

ERRORS=(OSError,sqlite3.Error,ValueError,TypeError,tk.TclError)


def scope_for(app):
    snap=app.last_snapshot
    if app.closed or not isinstance(snap,dict) or snap.get("journalClock") or snap.get("replayingPriorPart"):
        return None
    scope=app.deck_journal_scope()
    if scope is None:
        return None
    try:
        owner_key(scope[1])
    except (ValueError,TypeError):
        return None
    return scope


class BookmarkDialog:
    def __init__(self,app):
        self.app=app
        self.closed=False
        self.scope=None
        self.store=None
        self.rows=[]
        self.editing=None
        self.capture=None
        self.sync_service=getattr(app,"bookmark_sync",None)
        self.sync_serial=None
        self.conflict_window=None
        self.squad_window=None
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):self.window.withdraw()
        self.window.title("Mongrel Scout — Personal bookmarks")
        self.window.geometry(f"{min(900,int(self.window.winfo_screenwidth()*.92))}x{min(740,int(self.window.winfo_screenheight()*.85))}")
        self.window.minsize(620,560)
        style_dialog(self.window)
        frame=ttk.Frame(self.window,style="Scout.Dialog.TFrame",padding=10)
        frame.pack(fill="both",expand=True)
        self.status=tk.StringVar(value="Waiting for commander journal")
        self.detail=tk.StringVar(value="")
        self.mode=tk.StringVar(value="New bookmark")
        label=lambda parent,text:ttk.Label(parent,text=text,style="Scout.Dialog.TLabel")
        label(frame,"Personal bookmarks").pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Scout.Dialog.TLabel",wraplength=760).pack(anchor="w",pady=(2,6))
        bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");bar.pack(fill="x")
        self.query=tk.StringVar();self.category=tk.StringVar(value="All categories")
        self.kind=tk.StringVar(value="All locations");self.favorites=tk.BooleanVar(value=False)
        label(bar,"Search").pack(side="left")
        ttk.Entry(bar,textvariable=self.query,width=18).pack(side="left",fill="x",expand=True,padx=5)
        self.category_filter=ttk.Combobox(bar,textvariable=self.category,values=("All categories",*CATEGORIES),state="readonly",width=15,style="Scout.Dialog.TCombobox")
        self.category_filter.pack(side="left",padx=3)
        ttk.Combobox(bar,textvariable=self.kind,values=("All locations","System","Body"),state="readonly",width=13,style="Scout.Dialog.TCombobox").pack(side="left",padx=3)
        ttk.Checkbutton(bar,text="Favorites",variable=self.favorites).pack(side="left",padx=3)
        table=ttk.Frame(frame,style="Scout.Dialog.TFrame");table.pack(fill="both",expand=True,pady=6)
        self.tree=ttk.Treeview(table,columns=("favorite","name","system","body","category"),show="headings",selectmode="browse",height=7)
        for key,title,width in (("favorite","★",35),("name","Bookmark",180),("system","System",220),("body","Body",190),("category","Category",100)):
            self.tree.heading(key,text=title);self.tree.column(key,width=width,minwidth=35,stretch=key!="favorite")
        y=ttk.Scrollbar(table,orient="vertical",command=self.tree.yview);x=ttk.Scrollbar(table,orient="horizontal",command=self.tree.xview)
        self.tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        self.tree.grid(row=0,column=0,sticky="nsew");y.grid(row=0,column=1,sticky="ns");x.grid(row=1,column=0,sticky="ew")
        table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
        self.tree.bind("<<TreeviewSelect>>",lambda _:self.selected())
        self.tree.bind("<Double-1>",lambda _:self.edit())
        self.controls={}
        def button(parent,key,title,command):
            widget=ttk.Button(parent,text=title,style="Scout.TButton",command=command)
            widget.pack(side="left",padx=(0,5),pady=2)
            self.controls[key]=widget
        group=ttk.Frame(frame,style="Scout.Dialog.TFrame");group.pack(fill="x")
        button(group,"copy_system","Copy system",lambda:self.copy("system"))
        button(group,"copy_body","Copy body",lambda:self.copy("body"))
        button(group,"edit","Edit",self.edit)
        button(group,"delete","Delete",self.delete)
        button(group,"refresh","Refresh",self.refresh)
        sync_bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");sync_bar.pack(fill="x",pady=(1,3))
        button(sync_bar,"sync_toggle","Enable private sync",self.toggle_sync)
        button(sync_bar,"sync_now","Sync now",self.sync_now)
        button(sync_bar,"sync_review","Review conflicts",self.review_conflicts)
        squad_bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");squad_bar.pack(fill="x")
        button(squad_bar,"squad_browse","Squad bookmarks",self.open_squad)
        button(squad_bar,"squad_share","Share selected with squad",lambda:self.open_squad(share=True))
        self.sync_status=tk.StringVar(value="Cross-PC sync disabled")
        ttk.Label(frame,textvariable=self.sync_status,style="Scout.Dialog.TLabel",wraplength=760).pack(anchor="w")
        ttk.Label(frame,textvariable=self.detail,style="Scout.Dialog.TLabel",wraplength=760).pack(anchor="w",pady=(2,4))
        ttk.Label(frame,textvariable=self.mode,style="Scout.Dialog.TLabel").pack(anchor="w")
        form=ttk.Frame(frame,style="Scout.Dialog.TFrame");form.pack(fill="x",pady=4)
        form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        self.vars={k:tk.StringVar(value="General" if k=="category" else "") for k in ("system","body","name","category")}
        self.favorite=tk.BooleanVar(value=False)
        self.inputs=[]
        for i,(key,title) in enumerate((("system","System name"),("body","Full body name (optional)"),("name","Bookmark name"),("category","Category"))):
            row,col=divmod(i,2);col*=2
            label(form,title).grid(row=row,column=col,sticky="w",padx=(0,4),pady=3)
            if key in ("body","category"):
                widget=ttk.Combobox(form,textvariable=self.vars[key],values=CATEGORIES if key=="category" else (),state="normal",style="Scout.Dialog.TCombobox")
                if key=="body":self.body_entry=widget
                else:self.category_entry=widget
            else:widget=ttk.Entry(form,textvariable=self.vars[key])
            widget.grid(row=row,column=col+1,sticky="ew",padx=(0,6),pady=3)
            self.inputs.append((widget,"normal"))
        label(form,"Notes").grid(row=2,column=0,sticky="nw",pady=3)
        self.notes=tk.Text(form,height=3,wrap="word",bg=PANEL,fg=TEXT,insertbackground=TEXT,font=(FONT,10),relief="flat")
        self.notes.grid(row=2,column=1,columnspan=3,sticky="ew",pady=3)
        self.inputs.append((self.notes,"normal"))
        check=ttk.Checkbutton(frame,text="Favorite",variable=self.favorite)
        check.pack(anchor="w");self.inputs.append((check,"normal"))
        group=ttk.Frame(frame,style="Scout.Dialog.TFrame");group.pack(fill="x")
        button(group,"current","Use current system",self.use_current)
        button(group,"save","Save bookmark",self.save)
        button(group,"new","New / clear form",self.reset)
        ttk.Button(group,text="Close",style="Scout.TButton",command=self.close).pack(side="right")
        label(frame,"Copy a system to paste into the galaxy map or HUD route planner. No route is started automatically.").pack(anchor="w",pady=3)
        for var in (self.query,self.category,self.kind,self.favorites):
            var.trace_add("write",lambda *_:self.display())
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.sync()
        self.window.after(300,self.poll)

    def poll(self):
        if self.closed:return
        self.sync()
        self.window.after(300,self.poll)

    def sync(self):
        scope=scope_for(self.app)
        if scope!=self.scope:
            self.close_squad()
            self.close_conflicts()
            self.sync_serial=None
            self.scope=scope
            self.store=None
            self.rows=[]
            self.update_categories()
            self.reset()
            self.query.set("");self.category.set("All categories");self.kind.set("All locations");self.favorites.set(False)
            self.detail.set("")
            if scope is not None:
                self.refresh()
            else:
                self.status.set("Commander journal unavailable. Private library hidden.")
            self.display()
        elif scope is None:
            self.status.set("Read a complete commander journal to unlock personal bookmarks.")
        service=self.sync_service
        if service is not None and scope is not None and service.scope==scope:
            if self.sync_serial!=service.serial:
                self.sync_serial=service.serial
                if self.store is not None:self.refresh()
            self.sync_status.set(service.message)
        else:
            self.sync_status.set("Cross-PC sync waiting for commander" if scope is None else "Cross-PC sync disabled")
        self.buttons()

    def allowed(self):
        # Recheck authority immediately before each read/write/copy, not just on a timer.
        if self.closed or scope_for(self.app)!=self.scope or self.scope is None:
            self.sync()
            return False
        return True

    def refresh(self):
        if not self.allowed():return
        try:
            store=BookmarkStore(self.app.preferences_root,self.scope[1])
            rows=store.list()
            self.store,self.rows=store,rows
            self.status.set(f"{self.scope[1]} · {len(rows)} bookmarks · Personal library")
        except ERRORS:
            self.store=None;self.rows=[]
            self.status.set("Bookmark library could not be read. Saved data was not replaced.")
        self.update_categories()
        self.display()

    def update_categories(self):
        options=category_choices(self.rows)
        self.category_filter.configure(values=("All categories",*options))
        self.category_entry.configure(values=options)
        if self.category.get() not in ("All categories",*options):self.category.set("All categories")

    def display(self):
        selected=self.tree.selection()
        prior=selected[0] if selected else None
        self.tree.delete(*self.tree.get_children())
        category=self.category.get();kind=self.kind.get()
        for row in self.rows:
            if matches(row,self.query.get(),"" if category=="All categories" else category,"" if kind=="All locations" else kind,self.favorites.get()):
                self.tree.insert("","end",iid=row["id"],values=("★" if row["favorite"] else "",row["name"],row["system"],row["body"] or "—",row["category"]))
                if row["id"]==prior:self.tree.selection_set(prior)
        self.selected()

    def row(self):
        sel=self.tree.selection()
        return next((row for row in self.rows if sel and row["id"]==sel[0]),None)

    def selected(self):
        row=self.row()
        if row:
            identity=("Journal system and body ID saved" if row["bodyId"] is not None else "Journal system ID saved" if row["address"] else "Manual location")
            self.detail.set(identity+(" · "+row["notes"][:140].replace("\n"," ") if row["notes"] else ""))
        else:self.detail.set("")
        self.buttons()

    def buttons(self):
        row=self.row()
        active=self.scope is not None and self.store is not None
        service=self.sync_service
        sync_active=bool(active and service is not None and service.scope==self.scope)
        sync_enabled=bool(sync_active and service.enabled)
        for k,v in self.controls.items():
            if k=="sync_toggle":
                enabled=sync_active and (service.enabled or service.pending is None)
                v.configure(text="Disable private sync" if sync_enabled else "Enable private sync")
            elif k=="sync_now":
                enabled=sync_enabled and service.pending is None
            elif k=="sync_review":
                enabled=sync_enabled and service.conflict_count>0
                v.configure(text=f"Review conflicts ({service.conflict_count})" if sync_enabled and service.conflict_count else "Review conflicts")
            else:
                enabled=(self.scope is not None if k=="refresh" else active and (row is not None if k in ("edit","delete","copy_system","squad_share") else bool(row and row["body"]) if k=="copy_body" else True))
            v.configure(state="normal" if enabled else "disabled")
        for widget,state in self.inputs:
            widget.configure(state=state if active else "disabled")

    def reset(self):
        self.editing=None;self.capture=None
        for key,var in self.vars.items():var.set("General" if key=="category" else "")
        self.favorite.set(False);self.body_entry.configure(values=())
        self.notes.configure(state="normal");self.notes.delete("1.0","end")
        self.mode.set("New bookmark")
        self.buttons()

    def use_current(self):
        if not self.allowed() or self.store is None:return
        loc=observed_location(self.app.last_snapshot)
        if loc is None:
            self.status.set("No matching current-system journal arrival. Enter the location manually.")
            return
        if self.editing is not None:
            self.status.set("Choose New / clear form before capturing a different location.")
            return
        self.capture=loc
        self.vars["system"].set(loc["system"]);self.vars["body"].set("")
        self.body_entry.configure(values=sorted(loc["bodies"],key=str.casefold))
        self.status.set("Captured current system. Optional: choose a Surveyor body or type its full name.")

    def edit(self):
        if not self.allowed():return
        row=self.row()
        if row is None:return
        self.reset()
        self.editing=(row["id"],row["revision"])
        for key,var in self.vars.items():var.set(row[key])
        self.notes.insert("1.0",row["notes"]);self.favorite.set(row["favorite"])
        self.mode.set("Editing "+row["name"])

    def save(self):
        if not self.allowed() or self.store is None:return
        fields={k:v.get() for k,v in self.vars.items()}
        fields.update(notes=self.notes.get("1.0","end-1c"),favorite=self.favorite.get())
        try:
            ident,rev=self.editing or (None,None)
            row=self.store.save(fields,ident=ident,revision=rev,capture=self.capture)
            self.reset();self.refresh()
            if self.tree.exists(row["id"]):self.tree.selection_set(row["id"]);self.tree.see(row["id"])
            self.status.set("Saved "+row["name"])
        except ValueError as exc:self.status.set(str(exc))
        except ERRORS:self.status.set("Bookmark could not be saved. Existing records were retained.")

    def delete(self):
        if not self.allowed() or self.store is None:return
        row=self.row()
        if row is None or not messagebox.askyesno("Delete bookmark","Delete "+row["name"]+"?",parent=self.window):return
        # The commander may change while the confirmation window is open.
        if not self.allowed() or self.store is None or self.row()!=row:return
        try:
            self.store.delete(row["id"],row["revision"])
            if self.editing and self.editing[0]==row["id"]:self.reset()
            self.refresh();self.status.set("Bookmark deleted")
        except ValueError as exc:self.status.set(str(exc))
        except ERRORS:self.status.set("Bookmark could not be deleted.")

    def copy(self,key):
        if not self.allowed():return
        row=self.row()
        if row and row[key] and self.store is not None:
            try:
                if not any(r["id"]==row["id"] and r["revision"]==row["revision"] for r in self.store.list()):
                    self.refresh();self.status.set("Bookmark changed. Select it again.");return
                self.app.copy_route_system(row[key])
                self.status.set(("System" if key=="system" else "Body")+" name copied to clipboard")
            except ERRORS:self.status.set("Bookmark or clipboard unavailable")

    def toggle_sync(self):
        service=self.sync_service
        if not self.allowed() or service is None or service.scope!=self.scope:return
        scope=self.scope
        if service.enabled:
            if messagebox.askyesno("Disable cross-PC sync",
                "Stop future bookmark exchanges on this PC? Local and website copies are retained. A request already sent may finish.",
                parent=self.window) and self.allowed() and self.scope==scope:
                service.disable(scope);self.close_conflicts()
        elif service.pending is None:
            if messagebox.askyesno("Enable private bookmark sync",
                "Synchronize this commander's current and future system/body bookmarks, notes, favorites, edits and deletions with the same verified website account on your other PCs?\n\n"
                "Website database operators can access the stored copies. This does not share bookmarks with the squadron, enable activity reporting or sync surface coordinates. Disable at any time to stop future exchanges on this PC.",
                parent=self.window) and self.allowed() and self.scope==scope:
                service.enable(scope)
        self.sync()

    def sync_now(self):
        if self.allowed() and self.sync_service is not None:
            self.sync_service.wake(self.scope)
            self.sync()

    def close_conflicts(self):
        if self.conflict_window is not None:
            try:self.conflict_window.destroy()
            except tk.TclError:pass
            self.conflict_window=None

    def review_conflicts(self):
        service=self.sync_service
        if not self.allowed() or service is None or not service.enabled:return
        self.close_conflicts()
        try:rows=service.review(self.scope)
        except ERRORS:
            self.sync_status.set("Bookmark conflicts could not be read.");return
        if not rows:return
        scope=self.scope
        win=self.conflict_window=tk.Toplevel(self.window)
        win.title("Mongrel Scout — Review private bookmark conflicts")
        win.geometry(f"{min(850,int(win.winfo_screenwidth()*.92))}x{min(540,int(win.winfo_screenheight()*.85))}")
        win.minsize(580,430);style_dialog(win)
        win.protocol("WM_DELETE_WINDOW",self.close_conflicts)
        frame=ttk.Frame(win,style="Scout.Dialog.TFrame",padding=10);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Choose which version to retain. Neither version is overwritten until you decide.",
                  style="Scout.Dialog.TLabel",wraplength=750).pack(anchor="w",pady=(0,6))
        choices=tk.Listbox(frame,height=5,bg=PANEL,fg=TEXT,exportselection=False,font=(FONT,10))
        choices.pack(fill="x")
        for c in rows:
            r=c["local"] or c["remote"]
            choices.insert("end",r["system"]+(" · "+r["body"] if r["body"] else "") if r else "Deleted bookmark")
        pair=ttk.Frame(frame,style="Scout.Dialog.TFrame");pair.pack(fill="both",expand=True,pady=6)
        widgets=[]
        for title in ("This PC","Website / other PC"):
            col=ttk.Frame(pair,style="Scout.Dialog.TFrame");col.pack(side="left",fill="both",expand=True,padx=3)
            ttk.Label(col,text=title,style="Scout.Dialog.TLabel").pack(anchor="w")
            text=tk.Text(col,width=32,height=10,wrap="word",bg=PANEL,fg=TEXT,font=(FONT,10),relief="flat")
            scrollbar=ttk.Scrollbar(col,orient="vertical",command=text.yview)
            scrollbar.pack(side="right",fill="y");text.configure(yscrollcommand=scrollbar.set)
            text.pack(fill="both",expand=True);widgets.append(text)
        status=tk.StringVar(value="")
        ttk.Label(frame,textvariable=status,style="Scout.Dialog.TLabel",wraplength=740).pack(anchor="w")
        def selected():
            i=choices.curselection()
            return rows[i[0]] if i else None
        def describe(r):
            if r is None:return "Deleted / not present"
            return ("Name: "+r["name"]+"\nSystem: "+r["system"]+"\nBody: "+(r["body"] or "—")+
                    "\nCategory: "+r["category"]+"\nFavorite: "+("Yes" if r["favorite"] else "No")+
                    "\nSystem address: "+str(r["address"] or "Unverified")+"\nBody ID: "+str(r["bodyId"] if r["bodyId"] is not None else "Unverified")+
                    "\nCoordinates: "+str(r["coordinates"] or "Unverified")+"\n\nNotes:\n"+(r["notes"] or "—"))
        def display(_=None):
            c=selected()
            if c is None:return
            for widget,r in zip(widgets,(c["local"],c["remote"])):
                widget.configure(state="normal");widget.delete("1.0","end");widget.insert("1.0",describe(r));widget.configure(state="disabled")
        def resolve(keep):
            c=selected()
            if c is None or not self.allowed() or self.scope!=scope or self.conflict_window is not win:return
            msg=("Keep this PC's version and submit it against the reviewed website revision?" if keep else
                 "Replace this PC's version with the reviewed website version?")
            if (c["local"] if keep else c["remote"]) is None:
                msg+=" This keeps the deletion/absence."
            if not messagebox.askyesno("Resolve bookmark conflict",msg,parent=win):return
            if not self.allowed() or self.scope!=scope or self.conflict_window is not win:return
            try:
                service.resolve(scope,c,keep);self.refresh();self.close_conflicts();self.review_conflicts()
            except ERRORS:
                status.set("Conflict changed or sync is active. Close and reopen to refresh; nothing was overwritten.")
        controls=ttk.Frame(frame,style="Scout.Dialog.TFrame");controls.pack(fill="x")
        ttk.Button(controls,text="Keep this PC",style="Scout.TButton",command=lambda:resolve(True)).pack(side="left",padx=3)
        ttk.Button(controls,text="Use website version",style="Scout.TButton",command=lambda:resolve(False)).pack(side="left",padx=3)
        ttk.Button(controls,text="Close",style="Scout.TButton",command=self.close_conflicts).pack(side="right")
        choices.bind("<<ListboxSelect>>",display);choices.selection_set(0);display()

    def open_squad(self,share=False):
        if not self.allowed() or self.store is None:return
        draft=self.row() if share else None
        if share and draft is None:return
        from squad_bookmark_ui import SquadBookmarkDialog
        self.close_squad()
        self.squad_window=SquadBookmarkDialog(self,draft)

    def close_squad(self):
        if self.squad_window is not None:
            self.squad_window.close();self.squad_window=None

    def close(self):
        self.closed=True
        self.close_squad()
        self.close_conflicts()
        self.window.destroy()


def show(app):
    prior=getattr(app,"personal_bookmark_dialog",None)
    if prior is None or prior.closed:
        prior=app.personal_bookmark_dialog=BookmarkDialog(app)
    else:
        prior.sync();prior.window.lift()
    return prior.window
