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
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):self.window.withdraw()
        self.window.title("Mongrel Scout — Personal bookmarks")
        self.window.geometry(f"{min(900,int(self.window.winfo_screenwidth()*.92))}x{min(690,int(self.window.winfo_screenheight()*.85))}")
        self.window.minsize(620,520)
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
            self.status.set(f"{self.scope[1]} · {len(rows)} bookmarks · Local to this PC")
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
        for k,v in self.controls.items():
            enabled=(self.scope is not None if k=="refresh" else active and (row is not None if k in ("edit","delete","copy_system") else bool(row and row["body"]) if k=="copy_body" else True))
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
        if row and row[key]:
            try:
                self.app.copy_route_system(row[key])
                self.status.set(("System" if key=="system" else "Body")+" name copied to clipboard")
            except tk.TclError:self.status.set("Clipboard unavailable")

    def close(self):
        self.closed=True
        self.window.destroy()


def show(app):
    prior=getattr(app,"personal_bookmark_dialog",None)
    if prior is None or prior.closed:
        prior=app.personal_bookmark_dialog=BookmarkDialog(app)
    else:
        prior.sync();prior.window.lift()
    return prior.window
