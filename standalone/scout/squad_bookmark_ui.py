"""On-demand authenticated squad bookmarks, separate from personal sync."""
import tkinter as tk
from tkinter import ttk,messagebox
from queue import SimpleQueue
from threading import Thread
from time import monotonic
from command_ui import style_dialog,PANEL,TEXT,FONT
from personal_bookmarks import CATEGORIES, BookmarkStore, clean
from personal_bookmark_ui import scope_for
from squad_bookmarks import exchange,make_share,save_copy,ERROR_MESSAGES,UNAVAILABLE,CONTEXT
from website_credentials import CredentialStore

class SquadBookmarkDialog:
    def __init__(self,parent,draft=None):
        self.parent=parent;self.app=parent.app;self.scope=parent.scope
        self.credentials=CredentialStore(self.app.preferences_root);self.credential_revision=self.credentials.revision()
        self.closed=False;self.pending=False;self.actor=None;self.rows=[];self.results=SimpleQueue()
        self.cursor="";self.history=[];self.next_cursor="";self.more=False;self.filters={};self.verified=0
        self.draft=draft;self.editor=None
        self.window=tk.Toplevel(parent.window);self.window.title("Mongrel Scout — Squadron bookmarks")
        self.window.geometry(f"{min(930,int(self.window.winfo_screenwidth()*.92))}x{min(650,int(self.window.winfo_screenheight()*.85))}")
        self.window.minsize(650,470);style_dialog(self.window)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        frame=ttk.Frame(self.window,style="Scout.Dialog.TFrame",padding=10);frame.pack(fill="both",expand=True)
        self.status=tk.StringVar(value="Verifying squadron membership…")
        ttk.Label(frame,textvariable=self.status,style="Scout.Dialog.TLabel",wraplength=810).pack(anchor="w",pady=4)
        bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");bar.pack(fill="x")
        self.query=tk.StringVar();self.category=tk.StringVar(value="All categories");self.kind=tk.StringVar(value="All locations")
        ttk.Entry(bar,textvariable=self.query).pack(side="left",fill="x",expand=True,padx=3)
        ttk.Combobox(bar,textvariable=self.category,values=("All categories",*CATEGORIES,"BGS","Logistics"),width=15).pack(side="left",padx=3)
        ttk.Combobox(bar,textvariable=self.kind,values=("All locations","System","Body"),state="readonly",width=13).pack(side="left",padx=3)
        self.controls={}
        def button(box,key,label,command):
            w=ttk.Button(box,text=label,style="Scout.TButton",command=command);w.pack(side="left",padx=3,pady=3);self.controls[key]=w
        button(bar,"search","Search / refresh",self.search)
        table=ttk.Frame(frame,style="Scout.Dialog.TFrame");table.pack(fill="both",expand=True,pady=6)
        self.tree=ttk.Treeview(table,columns=("name","system","body","category","contributor"),show="headings",selectmode="browse")
        for k,title,w in (("name","Bookmark",160),("system","System",195),("body","Body",160),("category","Category",120),("contributor","Shared by",125)):
            self.tree.heading(k,text=title);self.tree.column(k,width=w,minwidth=70)
        sy=ttk.Scrollbar(table,orient="vertical",command=self.tree.yview);sx=ttk.Scrollbar(table,orient="horizontal",command=self.tree.xview)
        self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.tree.grid(row=0,column=0,sticky="nsew");sy.grid(row=0,column=1,sticky="ns");sx.grid(row=1,column=0,sticky="ew")
        table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
        self.tree.bind("<<TreeviewSelect>>",lambda _:self.selected())
        self.detail=tk.Text(frame,height=5,wrap="word",bg=PANEL,fg=TEXT,font=(FONT,10),state="disabled")
        self.detail.pack(fill="x")
        bar=ttk.Frame(frame,style="Scout.Dialog.TFrame");bar.pack(fill="x")
        for k,label,fn in (("prev","Previous",self.previous),("next","Next",self.next),("copy","Copy system",self.copy),("save","Save personal copy",self.save),("edit","Edit shared",self.edit),("delete","Delete shared",self.delete)):
            button(bar,k,label,fn)
        ttk.Button(frame,text="Close",style="Scout.TButton",command=self.close).pack(anchor="e")
        self.search();self.window.after(200,self.poll)

    def guard(self):
        return not self.closed and scope_for(self.app)==self.scope and self.credentials.revision()==self.credential_revision

    def ready(self):
        return self.guard() and not self.pending and self.actor is not None and monotonic()-self.verified<120

    def request(self,action,**fields):
        if not self.guard() or self.pending or (action!="list" and not self.ready()):return
        command={"action":action,"expectedCommander":self.scope[1],**fields}
        if action!="list":command["expectedOwnerId"]=self.actor["ownerId"]
        self.pending=True;self.status.set("Contacting squad library…");self.buttons()
        def worker():
            try:self.results.put((command,exchange(self.app.preferences_root,command,self.guard),None))
            except Exception as exc:
                known=set(ERROR_MESSAGES.values())|{UNAVAILABLE,CONTEXT,"Current squad membership and a matching website token are required.","Save a bound website token in Scout first."}
                self.results.put((command,None,str(exc) if isinstance(exc,ValueError) and str(exc) in known else UNAVAILABLE))
        Thread(target=worker,daemon=True,name="ScoutSquadBookmarks").start()

    def poll(self):
        if self.closed:return
        if not self.guard():self.close();return
        if not self.results.empty():
            command,value,error=self.results.get_nowait();self.pending=False
            if error:
                self.actor=None;self.rows=[];self.more=False;self.close_editor();self.render()
                self.status.set(error+" Refresh to try again.")
            else:
                self.actor=value;self.verified=monotonic()
                if command["action"]=="list":
                    self.rows=value["rows"];self.next_cursor=value["nextCursor"];self.more=value["more"];self.render()
                    self.status.set(f'{value["commander"]} · {value["role"].replace("_"," ").title()} · {len(self.rows)} bookmarks on this page')
                    if self.draft is not None:
                        draft=self.draft;self.draft=None;self.compose(draft,True)
                else:
                    self.close_editor();self.search()
        elif self.actor is not None and not self.pending and not self.ready():
            self.actor=None;self.rows=[];self.more=False;self.close_editor();self.render()
            self.status.set("Membership check expired. Refresh the squad library.")
        self.buttons();self.window.after(200,self.poll)

    def search(self):
        if self.pending or not self.guard():return
        try:
            self.filters={"query":clean(self.query.get(),160),"category":"" if self.category.get()=="All categories" else clean(self.category.get(),40),
                "kind":{"All locations":"","System":"system","Body":"body"}[self.kind.get()]}
        except (ValueError,KeyError):self.status.set("Check search fields.");return
        self.cursor="";self.history=[];self.request("list",cursor="",**self.filters)

    def next(self):
        if not self.ready() or not self.more:return
        self.history.append(self.cursor);self.cursor=self.next_cursor;self.request("list",cursor=self.cursor,**self.filters)

    def previous(self):
        if not self.ready() or not self.history:return
        self.cursor=self.history.pop();self.request("list",cursor=self.cursor,**self.filters)

    def render(self):
        self.tree.delete(*self.tree.get_children())
        for v in self.rows:
            r=v["row"];self.tree.insert("","end",iid=v["key"],values=(r["name"],r["system"],r["body"] or "—",r["category"],v["contributor"]))
        self.selected()

    def selected(self):
        v=self.row();self.detail.configure(state="normal");self.detail.delete("1.0","end")
        if v:
            r=v["row"]
            self.detail.insert("1.0",f'Shared by {v["contributor"]} · {r["system"]} {r["body"]}\nSystem address: {r["address"] or "Not supplied"} · Body ID: {r["bodyId"] if r["bodyId"] is not None else "Not supplied"}\nReported galaxy coordinates: {r["coordinates"] or "Not supplied"}\n{r["notes"]}')
        self.detail.configure(state="disabled");self.buttons()

    def row(self):
        sel=self.tree.selection()
        return next((r for r in self.rows if sel and r["key"]==sel[0]),None)

    def buttons(self):
        r=self.row();ready=self.ready()
        for k,w in self.controls.items():
            enabled=(not self.pending if k=="search" else ready and self.more if k=="next" else ready and bool(self.history) if k=="prev"
                else ready and r is not None and (r["canEdit"] if k in ("edit","delete") else True))
            w.configure(state="normal" if enabled else "disabled")

    def copy(self):
        r=self.row()
        if self.ready() and r:self.app.copy_route_system(r["row"]["system"]);self.status.set("System copied. No route was activated.")

    def save(self):
        r=self.row()
        if not self.ready() or not r:return
        if not messagebox.askyesno("Save personal copy","Save this location and its shared notes to your private bookmarks? Reported coordinate identity will not be treated as verified.",parent=self.window):return
        if not self.ready() or self.row()!=r:return
        try:save_copy(BookmarkStore(self.app.preferences_root,self.scope[1]),r);self.parent.refresh();self.status.set("Personal copy saved.")
        except ValueError as exc:self.status.set(str(exc))
        except Exception:self.status.set("Personal copy could not be saved; existing bookmarks retained.")

    def edit(self):
        r=self.row()
        if self.ready() and r and r["canEdit"]:self.compose(r,False)

    def delete(self):
        r=self.row()
        if not self.ready() or not r or not r["canEdit"]:return
        if messagebox.askyesno("Delete shared bookmark","Remove this bookmark from the squad library? Personal copies are unaffected.",parent=self.window) and self.ready() and self.row()==r:
            self.request("delete",key=r["key"],revision=r["revision"])

    def compose(self,item,sharing):
        self.close_editor();r=item if sharing else item["row"]
        win=self.editor=tk.Toplevel(self.window);win.title("Review squad sharing" if sharing else "Edit squad bookmark");style_dialog(win)
        win.protocol("WM_DELETE_WINDOW",self.close_editor)
        f=ttk.Frame(win,padding=12,style="Scout.Dialog.TFrame");f.pack(fill="both",expand=True)
        ttk.Label(f,text=r["system"]+(" · "+r["body"] if r["body"] else ""),wraplength=510,style="Scout.Dialog.TLabel").pack(anchor="w")
        ttk.Label(f,text="Everyone in the squad can read this. Private notes and favorites are not included.",wraplength=510,style="Scout.Dialog.TLabel").pack(anchor="w",pady=5)
        name=tk.StringVar(value=r["name"]);cat=tk.StringVar(value=r["category"]);identity=tk.BooleanVar(value=True)
        for title,var in (("Shared name",name),("Category",cat)):
            ttk.Label(f,text=title,style="Scout.Dialog.TLabel").pack(anchor="w")
            ttk.Entry(f,textvariable=var,width=55).pack(fill="x")
        if sharing:
            ttk.Checkbutton(f,text="Include saved system address, body ID and galaxy coordinates",variable=identity).pack(anchor="w",pady=5)
            ttk.Label(f,text=f'{r["address"] or "No system address"} · {r["bodyId"] if r["bodyId"] is not None else "No body ID"} · {r["coordinates"] or "No coordinates"}',wraplength=510,style="Scout.Dialog.TLabel").pack(anchor="w")
        ttk.Label(f,text="Shared notes",style="Scout.Dialog.TLabel").pack(anchor="w")
        notes=tk.Text(f,width=55,height=6,wrap="word",bg=PANEL,fg=TEXT,font=(FONT,10));notes.pack(fill="both",expand=True)
        if not sharing:notes.insert("1.0",r["notes"])
        status=tk.StringVar();ttk.Label(f,textvariable=status,wraplength=510,style="Scout.Dialog.TLabel").pack(anchor="w")
        def submit():
            if not self.ready() or self.editor is not win:return
            try:
                if sharing:
                    current=next((x for x in self.parent.store.list() if x["id"]==r["id"] and x["revision"]==r["revision"]),None)
                    if current is None:status.set("Personal bookmark changed. Close and reopen sharing.");return
                    value=make_share(current,notes.get("1.0","end-1c"),name=name.get(),category=cat.get(),include_identity=identity.get())
                    self.request("share",row=value)
                else:
                    meta=make_share(r,notes.get("1.0","end-1c"),name=name.get(),category=cat.get())
                    self.request("edit",key=item["key"],revision=item["revision"],metadata={k:meta[k] for k in ("name","category","notes")})
                self.close_editor()
            except ValueError as exc:status.set(str(exc))
            except Exception:status.set("Bookmark could not be prepared.")
        ttk.Button(f,text="Share with squad" if sharing else "Save shared changes",command=submit,style="Scout.TButton").pack(side="left",pady=5)
        ttk.Button(f,text="Cancel",command=self.close_editor,style="Scout.TButton").pack(side="right")

    def close_editor(self):
        if self.editor is not None:
            self.editor.destroy();self.editor=None

    def close(self):
        if self.closed:return
        self.closed=True;self.close_editor();self.window.destroy()
