"""Native, argument-free Inara settings and local payload preview."""
import json
import tkinter as tk
from tkinter import messagebox, ttk
from command_theme import ACCENT, BG, FONT, MUTED, PANEL, TEXT


def show(app):
    current=getattr(app,"inara_window",None)
    if current is not None and current.winfo_exists():
        current.deiconify()
        current.lift()
        return current
    feed=app.inara
    win=tk.Toplevel(app.root)
    app.inara_window=win
    win.title("Mongrel Scout — Inara")
    win.configure(bg=BG,padx=18,pady=14)
    win.geometry("670x590")
    win.minsize(470,450)
    win.columnconfigure(0,weight=1)
    win.rowconfigure(7,weight=1)

    def label(row,text,color=MUTED,size=10):
        widget=tk.Label(win,text=text,anchor="w",justify="left",font=(FONT,size),
                        bg=BG,fg=color,wraplength=595)
        widget.grid(row=row,column=0,sticky="ew",pady=3)
        return widget

    label(0,"Inara  /  Commander sync",ACCENT,15)
    account=label(1,"",TEXT)
    active=feed.view(True)
    info=label(2,("Choose what to send directly to Inara. Your key stays in Windows protected storage. "
                  "Disable other Inara publishers for this commander before connecting." if active["available"] else
                  "Local preview only. Inara must approve Mongrel Scout before live reporting. "
                  "No API key is needed. Nothing here is sent to Inara or the squadron."))
    flags={}
    boxes=[]
    for row,group,title in ((3,"travel","Flight log · location, jumps, carrier travel and docking"),
                            (4,"progress","Progress · ranks, engineers and major-faction reputation")):
        flags[group]=tk.BooleanVar(win,value=group in (active["groups"] or ("travel",)))
        box=ttk.Checkbutton(win,text=title,variable=flags[group])
        box.grid(row=row,column=0,sticky="w",pady=2)
        boxes.append(box)
    status=label(5,"",ACCENT)
    help_line=label(6,"Only new Live journal events qualify. Preview shows the latest 16 projected events.")
    frame=tk.Frame(win,bg=BG)
    frame.grid(row=7,column=0,sticky="nsew",pady=6)
    log=tk.Text(frame,bg=PANEL,fg=TEXT,font=("Consolas",10),wrap="word",relief="flat",
                padx=10,pady=8,state="disabled",width=42,height=4)
    scroll=ttk.Scrollbar(frame,orient="vertical",command=log.yview)
    log.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    log.pack(fill="both",expand=True)
    key=None
    if active["available"]:
        keyrow=tk.Frame(win,bg=BG)
        keyrow.grid(row=8,column=0,sticky="ew",pady=4)
        tk.Label(keyrow,text="Personal Inara API key",bg=BG,fg=TEXT).pack(side="left")
        key=ttk.Entry(keyrow,show="•",exportselection=False)
        key.pack(side="left",fill="x",expand=True,padx=(10,0))
    actions=tk.Frame(win,bg=BG)
    actions.grid(row=9,column=0,sticky="ew",pady=5)
    groups=lambda:tuple(k for k,v in flags.items() if v.get())
    prior=None
    old_identity=active["identity"]

    def error():
        messagebox.showinfo("Inara","Check the current commander and select at least one category. "
                            "After a connection attempt, wait a minute before retrying.",parent=win)

    def start():
        if old_identity is None and not messagebox.askyesno("Preview next commander?",
                "Show new events from the next Live commander on this PC? This preview stays in memory and sends nothing.",parent=win):
            return
        if not feed.start_preview(old_identity,groups()):
            error()
        refresh()

    def connect():
        scope=groups()
        if not scope or not old_identity or not key.get().strip():
            return error()
        secret=key.get().strip()
        key.delete(0,"end")
        if not messagebox.askyesno("Link this commander to Inara?",
                "Check the personal Inara profile for "+old_identity[0]+" and store the key on this PC? "
                "Scout will send the commander name, Frontier ID and new "+", ".join(scope)+
                " events directly to Inara. This continues after restarting Scout. Preview events are discarded.",
                parent=win):
            return
        if not feed.connect(old_identity,secret,scope):
            error()
        refresh()

    def stop():
        state=feed.view(True)
        if state["bound"] and not messagebox.askyesno("Disconnect Inara?",
                "Remove the saved key and discard pending events? A request already sent may still finish.",parent=win):
            return
        feed.disconnect()
        if key is not None:
            key.delete(0,"end")
        refresh()

    preview=ttk.Button(actions,text="Start local preview",command=start)
    preview.pack(side="left",padx=2)
    if key is not None:
        link=ttk.Button(actions,text="Verify & connect",command=connect)
        link.pack(side="left",padx=2)
    remove=ttk.Button(actions,text="Stop preview",command=stop)
    remove.pack(side="left",padx=2)
    ttk.Button(actions,text="Close",command=win.destroy).pack(side="right")

    def refresh():
        nonlocal prior,old_identity
        data=feed.view(True)
        if data==prior:
            return
        prior=data
        identity=data["identity"]
        if old_identity!=identity and key is not None:
            key.delete(0,"end")
        old_identity=identity
        linked=data["bound"]
        account.configure(text=("Current CMDR  "+identity[0] if identity else "Start Elite and load a Live commander.")+
                            ("   ·   Linked to "+linked[0] if linked else ""))
        status.configure(text=data["status"])
        locked=bool(linked or data["previewing"] or data["verifying"])
        for box in boxes:
            box.configure(state="disabled" if locked else "normal")
        preview.configure(state="disabled" if locked else "normal")
        if key is not None:
            link.configure(state="disabled" if locked or not identity else "normal")
            key.configure(state="disabled" if locked or not identity else "normal")
        remove.configure(text="Disconnect" if linked else "Stop preview" if data["previewing"] else
                         "Cancel" if data["verifying"] else "Remove key",
                         state="normal" if locked or data["issue"] else "disabled")
        content="Start a preview, then jump or dock for a flight log example. Historical journal entries are skipped."
        if data["previewing"]:
            content=("Waiting for new events in the selected categories…" if identity else
                     "Load a Live commander in Elite. This preview stops when that commander changes.")
        if data["events"]:
            content="\n\n".join(json.dumps(row,indent=2,ensure_ascii=False) for row in reversed(data["events"]))
        if linked:
            content=("Accepted    "+str(data["sent"])+"\nWarnings    "+str(data["warnings"])+
                     "\nQueued      "+str(data["pending"])+"\nUnsent      "+str(data["dropped"])+
                     "\nLast confirmed    "+(data["lastSuccess"] or "None this run"))
        log.configure(state="normal")
        log.delete("1.0","end")
        log.insert("1.0",content)
        log.configure(state="disabled")
        log.yview_moveto(0)

    def poll():
        refresh()
        win.after(900,poll)

    def resize(event):
        if event.widget==win:
            for widget in (info,status,help_line,account):
                widget.configure(wraplength=max(300,event.width-50))
    win.bind("<Configure>",resize)
    poll()
    return win
