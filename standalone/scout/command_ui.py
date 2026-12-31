"""Mongrel Command: native Windows/Tk desktop shell.

The dashboard is presentation only; all actions use Desktop's existing
qualification, confirmation, credential and shutdown paths.
"""
import tkinter as tk
from tkinter import ttk
from datetime import datetime,timezone
from operations_view import project
from app_support import build_label

from command_theme import (BG,RAIL,PANEL,SURFACE,BORDER,ACCENT,HOVER,PRESSED,TEXT,MUTED,SILVER,FONT,
                           configure_theme,scale)
COLORS={"good":"#68d5ac","warn":"#f2ca78","muted":MUTED,"accent":ACCENT}

def style_dialog(window):
    return configure_theme(window)

class CommandShell:
    def __init__(self,app,version,capable):
        self.app=app
        self.capable=capable
        self.values={}
        self.tones={}
        self._display_values={}
        self._display_colors={}
        self.pages={}
        self.nav={}
        self.metric_grids=[]
        self.page_scroll={}
        self.current_page=None
        self.layout_width=None
        root=app.root
        # Fit the monitor rather than forcing a DPI-scaled window off screen.
        root.geometry(f"{min(scale(root,1140),int(root.winfo_screenwidth()*.92))}x{min(scale(root,790),int(root.winfo_screenheight()*.86))}")
        root.minsize(min(scale(root,880),int(root.winfo_screenwidth()*.9)),min(scale(root,600),int(root.winfo_screenheight()*.8)))
        root.configure(bg=BG)
        configure_theme(root)
        self.px=lambda v:scale(root,v)
        body=tk.Frame(root,bg=BG)
        body.pack(fill="both",expand=True)
        rail=tk.Frame(body,bg=RAIL,width=self.px(210))
        rail.pack(side="left",fill="y")
        rail.pack_propagate(False)
        brand=tk.Frame(rail,bg=RAIL,padx=16,pady=12)
        brand.pack(fill="x")
        mark=tk.Canvas(brand,width=46,height=43,bg=RAIL,highlightthickness=0)
        mark.pack(anchor="w")
        mark.create_polygon(3,3,23,10,43,3,37,28,23,40,9,28,outline=ACCENT,fill="#162b40",width=2)
        mark.create_line(11,14,23,23,35,14,fill=SILVER,width=2)
        mark.create_line(15,27,23,34,31,27,fill=ACCENT,width=2)
        self.label(brand,"MONGREL",size=15,bold=True,bg=RAIL).pack(anchor="w",pady=(6,0))
        self.label(brand,"S C O U T",size=10,color=ACCENT,bg=RAIL).pack(anchor="w")
        self.label(rail,"COMMAND CENTER",size=9,color=MUTED,bg=RAIL).pack(anchor="w",padx=17,pady=(3,6))
        self.nav_labels={}
        self.nav_indicators={}
        icons={"Dashboard":"◈","Connections":"⊞","Reporting":"≡","Exploration":"◎","Mining":"◇","Navigation":"➤","Activity":"▤","Settings":"⚙"}
        for idx,page in enumerate(("Dashboard","Connections","Reporting","Exploration","Mining","Navigation","Activity","Settings"),1):
            row=tk.Frame(rail,bg=RAIL)
            row.pack(fill="x",padx=self.px(8),pady=self.px(2))
            indicator=tk.Frame(row,bg=RAIL,width=self.px(3))
            indicator.pack(side="left",fill="y")
            button=tk.Button(row,text=f"{icons[page]}   {page}",anchor="w",relief="flat",bd=0,
                padx=self.px(12),pady=self.px(7),bg=RAIL,fg=SILVER,activebackground=HOVER,
                activeforeground=TEXT,font=(FONT,11),highlightthickness=1,
                highlightbackground=RAIL,highlightcolor=ACCENT,takefocus=True,command=lambda p=page:self.show(p))
            button.pack(side="left",fill="x",expand=True)
            button.bind("<Enter>",lambda _,p=page:self.paint_nav(p,True))
            button.bind("<Leave>",lambda _,p=page:self.paint_nav(p,False))
            self.nav[page]=button
            self.nav_indicators[page]=indicator
            self.nav_labels[page]=f"{icons[page]}   {page}"
        bottom=tk.Frame(rail,bg=RAIL,padx=16,pady=9)
        bottom.pack(side="bottom",fill="x")
        self.label(bottom,version,size=10,color=SILVER,bg=RAIL).pack(anchor="w")
        self.build_label=self.label(bottom,build_label(),size=9,color=ACCENT,bg=RAIL,wrap=160)
        self.build_label.pack(anchor="w",pady=(2,0))
        self.label(bottom,"REPORTING CANDIDATE" if capable else "DEVELOPMENT CHANNEL",
                   size=8,color=MUTED,bg=RAIL).pack(anchor="w",pady=(3,0))
        self.label(bottom,"REGIMENT OF IMPERIAL\nMONGRELS",size=9,color=MUTED,bg=RAIL).pack(anchor="w",pady=(5,0))
        work=tk.Frame(body,bg=BG)
        work.pack(side="left",fill="both",expand=True)
        header=tk.Frame(work,bg=BG,padx=23,pady=12)
        header.pack(fill="x")
        heading=tk.Frame(header,bg=BG)
        heading.pack(side="left",fill="x",expand=True)
        self.page_title=self.label(heading,"Dashboard",size=22,bold=True)
        self.page_title.pack(anchor="w")
        self.label(heading,"MONGREL COMMAND  /  OPERATIONS",size=9,color=MUTED).pack(anchor="w")
        self.health=self.dynamic(header,"health",size=10,bold=True,color=MUTED,wrap=190)
        self.health.pack(side="right",padx=(10,0))
        tk.Frame(work,bg=BORDER,height=1).pack(fill="x")
        footer=tk.Frame(work,bg=RAIL,padx=16,pady=9)
        footer.pack(side="bottom",fill="x")
        self.label(footer,"LOCAL SCOUT  •  ",size=9,color=ACCENT,bg=RAIL).pack(side="left")
        app.settings_text=tk.StringVar(value="")
        tk.Label(footer,textvariable=app.settings_text,fg=SILVER,bg=RAIL,
                 font=(FONT,9),anchor="w",justify="left",wraplength=600).pack(side="left",fill="x",expand=True)
        host=tk.Frame(work,bg=BG)
        host.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(host,bg=BG,highlightthickness=0,bd=0)
        scroll=ttk.Scrollbar(host,orient="vertical",command=self.canvas.yview,style="Scout.Vertical.TScrollbar")
        scroll.pack(side="right",fill="y")
        self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.content=tk.Frame(self.canvas,bg=BG,padx=23,pady=18)
        self.window=self.canvas.create_window((0,0),window=self.content,anchor="nw")
        self.canvas.bind("<Configure>",self.resize_content)
        self.content.bind("<Configure>",lambda _:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<MouseWheel>",self.wheel)
        for name in self.nav:
            self.pages[name]=tk.Frame(self.content,bg=BG)
        self.build_dashboard()
        self.build_connections()
        self.build_reporting()
        self.build_exploration()
        self.build_mining()
        self.build_navigation()
        self.build_activity()
        self.show("Dashboard")

    def resize_content(self,event):
        self.canvas.itemconfigure(self.window,width=event.width)
        self.layout_for_width(event.width)

    def layout_for_width(self,width):
        # Reflow rather than shrinking text; leave sufficient space for long values.
        columns=2 if width<760 else 3
        if self.layout_width==columns:
            return
        self.layout_width=columns
        for grid,cards,preferred in self.metric_grids:
            actual=min(preferred,columns)
            for col in range(preferred):
                grid.columnconfigure(col,weight=1 if col<actual else 0,uniform="metrics" if col<actual else "")
            for i,card in enumerate(cards):
                card.grid_configure(row=i//actual,column=i%actual)

    def wheel(self,event):
        self.canvas.yview_scroll(-int(event.delta/120),"units")
        return "break"

    def bind_page_wheel(self):
        # Bind only shell content, never global wheel events from dialogs.
        def bind_tree(widget):
            # Native list and text widgets keep their own scroll and combo selection.
            if widget.winfo_class() in ("Listbox","Text","TCombobox","Treeview","Scrollbar","TScrollbar"):
                return
            widget.bind("<MouseWheel>",self.wheel,add="+")
            for child in widget.winfo_children():
                bind_tree(child)
        bind_tree(self.content)

    def label(self,parent,text="",*,size=11,color=TEXT,bold=False,bg=BG,wrap=0):
        return tk.Label(parent,text=text,bg=bg,fg=color,font=(FONT,size,"bold" if bold else "normal"),
                        anchor="w",justify="left",wraplength=wrap)

    def dynamic(self,parent,key,*,size=12,bold=False,color=TEXT,bg=BG,wrap=0):
        var=tk.StringVar(value="—")
        widget=tk.Label(parent,textvariable=var,bg=bg,fg=color,
                        font=(FONT,size,"bold" if bold else "normal"),anchor="w",justify="left",wraplength=wrap)
        self.values.setdefault(key,[]).append(var)
        self.tones.setdefault(key,[]).append(widget)
        # If a later native widget binds the same key, refresh it too.
        self._display_values.pop(key,None)
        self._display_colors.pop(key,None)
        return widget

    def put(self,key,value,tone=None):
        display=str(value)
        if self._display_values.get(key)!=display:
            for var in self.values.get(key,[]):
                var.set(display)
            self._display_values[key]=display
        if tone:
            color=COLORS.get(tone,TEXT)
            if self._display_colors.get(key)!=color:
                for widget in self.tones.get(key,[]):
                    widget.configure(fg=color)
                self._display_colors[key]=color

    def paint_nav(self,page,hover=False):
        selected=page==self.current_page
        color=HOVER if hover else SURFACE if selected else RAIL
        self.nav[page].configure(bg=color,fg=ACCENT if selected else TEXT if hover else SILVER,
                                 highlightbackground=color)
        self.nav_indicators[page].configure(bg=ACCENT if selected else BORDER if hover else RAIL)

    def show(self,page):
        if page==self.current_page:
            return
        if self.current_page is not None:
            self.page_scroll[self.current_page]=self.canvas.yview()[0]
        self.current_page=page
        for name,panel in self.pages.items():
            panel.pack_forget()
            self.paint_nav(name)
        self.pages[page].pack(fill="both",expand=True)
        self.page_title.configure(text=page)
        self.canvas.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.yview_moveto(self.page_scroll.get(page,0))

    def section(self,parent,title,description=None):
        header=tk.Frame(parent,bg=BG)
        header.pack(fill="x",pady=(self.px(14),self.px(4)))
        tk.Frame(header,bg=ACCENT,width=self.px(3)).pack(side="left",fill="y",padx=(0,self.px(8)))
        self.label(header,title,size=13,bold=True).pack(side="left")
        tk.Frame(header,bg=BORDER,height=1).pack(side="left",fill="x",expand=True,padx=(12,0))
        if description:
            self.label(parent,description,size=10,color=MUTED,wrap=610).pack(anchor="w",pady=(0,7))

    def panel(self,parent):
        return tk.Frame(parent,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,bd=0,padx=self.px(13),pady=self.px(9))

    def action(self,parent,label,fn,primary=False):
        return ttk.Button(parent,text=label,style="Scout.Primary.TButton" if primary else "Scout.TButton",command=fn)

    def cards(self,parent,items,columns=3):
        grid=tk.Frame(parent,bg=BG)
        grid.pack(fill="x",pady=4)
        for col in range(columns):
            grid.columnconfigure(col,weight=1,uniform="metrics")
        card_widgets=[]
        for i,(label,key,detail) in enumerate(items):
            card=self.panel(grid)
            card.grid(row=i//columns,column=i%columns,sticky="nsew",padx=4,pady=4)
            card_widgets.append(card)
            self.label(card,label.upper(),size=9,color=MUTED,bg=PANEL,bold=True,wrap=170).pack(anchor="w")
            self.dynamic(card,key,size=19,bold=True,bg=PANEL,wrap=170).pack(anchor="w",pady=(5,3))
            if detail:
                self.label(card,detail,size=9,color=MUTED,bg=PANEL,wrap=170).pack(anchor="w")
        self.metric_grids.append((grid,card_widgets,columns))
        return grid

    def service_grid(self,parent,labels):
        grid=tk.Frame(parent,bg=BG)
        grid.pack(fill="x",pady=3)
        for col in range(2):
            grid.columnconfigure(col,weight=1,uniform="services")
        for i,label in enumerate(labels):
            card=self.panel(grid)
            card.grid(row=i//2,column=i%2,sticky="nsew",padx=4,pady=4)
            top=tk.Frame(card,bg=PANEL)
            top.pack(fill="x")
            self.label(top,label,size=10,color=SILVER,bg=PANEL,bold=True).pack(side="left")
            status=tk.Frame(card,bg=PANEL)
            status.pack(fill="x",pady=(3,2))
            self.dynamic(status,"dot:"+label,size=11,bold=True,bg=PANEL).pack(side="left",padx=(0,6))
            self.dynamic(status,"svc:"+label,size=15,bold=True,bg=PANEL,wrap=245).pack(side="left",fill="x",expand=True)
            self.dynamic(card,"detail:"+label,size=9,color=MUTED,bg=PANEL,wrap=245).pack(anchor="w")
        return grid

    def build_dashboard(self):
        p=self.pages["Dashboard"]
        hero=self.panel(p)
        hero.pack(fill="x")
        tk.Frame(hero,bg=ACCENT,height=2).pack(fill="x",pady=(0,10))
        self.label(hero,"COMMANDER  /  CURRENT SESSION",size=9,color=ACCENT,bold=True,bg=PANEL).pack(anchor="w")
        self.dynamic(hero,"commander",size=25,bold=True,bg=PANEL,wrap=600).pack(anchor="w",pady=(2,5))
        line=tk.Frame(hero,bg=PANEL)
        line.pack(fill="x")
        for title,key in (("VESSEL","ship"),("STAR SYSTEM","system")):
            box=tk.Frame(line,bg=PANEL)
            box.pack(side="left",expand=True,fill="x",padx=(0,12))
            self.label(box,title,size=9,color=MUTED,bg=PANEL).pack(anchor="w")
            self.dynamic(box,key,size=13,bold=True,bg=PANEL,wrap=250).pack(anchor="w",pady=2)
        self.section(p,"Operations status")
        self.service_grid(p,("Journal","HUD bridge","Website reporting","Raven Colonial"))
        self.section(p,"Report queue")
        self.cards(p,[("Pending","pending","Not yet acknowledged"),("Needs review","review","Unresolved or uncertain"),("Acknowledged","acknowledged","Local recorded receipts")])
        bar=tk.Frame(p,bg=BG)
        bar.pack(fill="x",pady=3)
        self.dynamic(bar,"reportDetail",size=9,color=MUTED,wrap=440).pack(side="left",fill="x",expand=True)
        self.action(bar,"Open reporting",lambda:self.show("Reporting"),primary=True).pack(side="right")
        self.section(p,"Most recent journal observation")
        strip=self.panel(p)
        strip.pack(fill="x")
        self.dynamic(strip,"event",size=13,bold=True,bg=PANEL).pack(anchor="w")
        self.dynamic(strip,"eventTime",size=9,color=MUTED,bg=PANEL).pack(anchor="w")
        line=tk.Frame(strip,bg=PANEL)
        line.pack(fill="x",pady=(5,0))
        self.label(line,"Reader result age: ",size=9,color=MUTED,bg=PANEL).pack(side="left")
        self.dynamic(line,"age",size=9,color=SILVER,bg=PANEL).pack(side="left")

    def build_connections(self):
        p=self.pages["Connections"]
        self.section(p,"Service connections","Local service status is not confirmation of receipt by HUD, iPad or remote servers.")
        self.service_grid(p,("Journal","HUD bridge","Squadron feed","Raven Colonial","Surveyor","Scout Link"))
        controls=self.panel(p)
        controls.pack(fill="x",pady=12)
        app=self.app
        app.hud_button=self.action(controls,"Cancel HUD restore" if app.restore_pending else "Connect HUD",app.toggle_hud_bridge)
        app.hud_button.pack(anchor="w",pady=3)
        self.action(controls,"Website identity & credentials",app.show_website).pack(anchor="w",pady=3)
        self.action(controls,"Raven connection & credentials",app.show_raven_connection).pack(anchor="w",pady=3)
        if hasattr(app,"inara"):
            from inara_ui import show as show_inara
            self.section(p,"Inara","Personal commander updates · independent of website and EDDN reporting.")
            app.inara_status=tk.StringVar(value=app.inara.view()["status"])
            tk.Label(p,textvariable=app.inara_status,bg=BG,fg=MUTED,wraplength=590).pack(anchor="w")
            self.action(p,"Manage Inara",lambda:show_inara(app)).pack(anchor="w",pady=4)
        if hasattr(app,"eddn"):
            self.section(p,"Community data (EDDN)","Optional public Live Elite observations; independent of squadron reporting.")
            app.eddn_status=tk.StringVar(value=app.eddn.view()["status"])
            tk.Label(p,textvariable=app.eddn_status,bg=BG,fg=MUTED,wraplength=590).pack(anchor="w")
            app.eddn_button=self.action(p,"Manage EDDN sharing",app.toggle_eddn)
            app.eddn_button.pack(anchor="w",pady=4)
            app.eddn_market=tk.StringVar(value="")
            tk.Label(p,textvariable=app.eddn_market,bg=BG,fg=MUTED,wraplength=590).pack(anchor="w")
            tk.Label(p,text="Extra observations include scanner signals, settlements, docking decisions and carrier bartender offers.",
                     bg=BG,fg=MUTED,wraplength=590).pack(anchor="w")
            app.eddn_extra_button=self.action(p,"Enable extra observations",app.toggle_eddn_extra)
            app.eddn_extra_button.pack(anchor="w",pady=4)
            app.eddn_codex=tk.StringVar(value="")
            tk.Label(p,textvariable=app.eddn_codex,bg=BG,fg=MUTED,wraplength=590,justify="left").pack(anchor="w")
            app.eddn_codex_button=self.action(p,"Enable Codex sharing",app.toggle_eddn_codex)
            app.eddn_codex_button.pack(anchor="w",pady=4)

        self.section(p,"Recovery guidance","These are suggested next steps, not automatic repairs. Times are source observations, not proof of delivery.")
        for label,time_label in (("Journal","Last journal event"),("HUD bridge",None),("Squadron feed","Last verified read"),("Raven Colonial","Requirements updated"),("Surveyor",None),("Scout Link",None)):
            self.recovery_card(p,label,time_label)

    def recovery_card(self,parent,label,time_label=None):
        card=self.panel(parent)
        card.pack(fill="x",pady=3)
        self.label(card,label,size=10,bold=True,bg=PANEL,color=SILVER).pack(anchor="w")
        self.dynamic(card,"recovery:"+label,size=10,bg=PANEL,wrap=590).pack(anchor="w",pady=(4,0))
        if time_label:
            self.label(card,time_label,size=9,bg=PANEL,color=MUTED).pack(anchor="w",pady=(5,0))
            self.dynamic(card,"evidence:"+label,size=9,bg=PANEL,color=SILVER).pack(anchor="w")

    def build_reporting(self):
        p=self.pages["Reporting"]
        self.section(p,"Website activity reporting","Only explicitly authorized reporting can submit. The counters describe local outbox records, not squadron payouts.")
        self.service_grid(p,("Website reporting","Raven Colonial"))
        self.cards(p,[("Pending","pending",None),("Needs review","review",None),("Acknowledged","acknowledged",None)])
        self.dynamic(p,"reportDetail",size=10,color=MUTED).pack(anchor="w",pady=4)
        self.action(p,"Manage website reporting",self.app.show_website).pack(anchor="w",pady=4)
        self.action(p,"Review outstanding reports",self.app.show_report_review).pack(anchor="w",pady=4)
        self.action(p,"Station market & CSV",self.show_station_market).pack(anchor="w",pady=4)
        self.action(p,"Station ships & modules",self.show_station_inventory).pack(anchor="w",pady=4)
        self.action(p,"Manage Raven reporting",self.app.show_raven_connection).pack(anchor="w",pady=4)
        self.section(p,"Recovery guidance")
        self.recovery_card(p,"Website reporting")
        self.recovery_card(p,"Raven Colonial","Requirements updated")

    def build_exploration(self):
        p=self.pages["Exploration"]
        self.section(p,"Surveyor","Persistent ledger totals are shown only for a qualified current system. Existing expedition actions remain in HUD and the iPad controller.")
        self.service_grid(p,("Surveyor",))
        self.cards(p,[("Known bodies","exploration1",None),("Mapped bodies","exploration2",None),("Confirmed sales","exploration3","Lifetime ledger sales")])
        self.app.persistent_surveyor_button=self.action(p,"Enable persistent Surveyor",self.app.toggle_persistent_surveyor)
        self.app.persistent_surveyor_button.pack(anchor="w",pady=10)

    def build_mining(self):
        p=self.pages["Mining"]
        self.section(p,"Local mining session","Fresh journal activity only. Estimated credits depend on observed market evidence.")
        self.cards(p,[("Session","mining0",None),("Refined","mining1",None),("Refining rate","mining2",None),("Output value","mining3","Estimate, not sales"),("Cargo aboard","cargo",None),("Cargo capacity","capacity",None)])
        self.label(p,"Shared deposit and center tools remain in the HUD controller.",size=10,color=MUTED,wrap=600).pack(anchor="w",pady=10)

    def build_navigation(self):
        p=self.pages["Navigation"]
        self.section(p,"Route Director","Current verified route progress. Plot, activate and cancel routes from the existing HUD controller.")
        self.action(p,"Personal bookmarks",self.show_bookmarks).pack(anchor="w",pady=(0,6))
        self.action(p,"Race courses",self.show_race_courses).pack(anchor="w",pady=(0,6))
        self.service_grid(p,("Navigation","Scout Link"))
        self.cards(p,[("Destination","navigation0",None),("Next waypoint","navigation1",None)],columns=2)
        self.cards(p,[("Remaining targets","navigation2",None),("Completion","navigation3",None)],columns=2)

    def build_activity(self):
        p=self.pages["Activity"]
        self.section(p,"Commander activity","Local journal observations only. Not squadron rewards or a complete lifetime ledger.")
        self.action(p,"Historical statistics (7 / 30 / 90 days)",self.show_statistics).pack(anchor="w",pady=(0,6))
        controls=tk.Frame(p,bg=BG)
        controls.pack(fill="x",pady=(4,8))
        style_dialog(self.app.root)
        self.activity_session=tk.StringVar(value="")
        self.activity_category=tk.StringVar(value="All categories")
        self.activity_session_box=ttk.Combobox(controls,textvariable=self.activity_session,
            style="Scout.Dialog.TCombobox",state="readonly",width=27)
        self.activity_session_box.pack(side="left",padx=(0,8))
        categories=("All categories","Missions","Trade","Combat","Exploration","Colonization","Mining","Exobiology")
        category_box=ttk.Combobox(controls,textvariable=self.activity_category,
            values=categories,style="Scout.Dialog.TCombobox",state="readonly",width=17)
        category_box.pack(side="left")
        for field in (self.activity_session_box,category_box):
            field.bind("<<ComboboxSelected>>",lambda _:self.render_activity())
        self.activity_status=self.dynamic(p,"activityStatus",size=10,color=MUTED,wrap=590)
        self.activity_status.pack(anchor="w",pady=(2,8))
        self.cards(p,[("Observed records","activityCount","Retained rows"),("Qualified trade profit","activityTrade","Journal candidate Cr"),("Voucher redemptions","activityCombat","Journal candidate Cr"),
                      ("Exploration sales","activityExploration","Journal candidate Cr"),("Construction contributions","activityColonization","Observed candidate tonnes"),("Missions completed","activityMissions","Observed events"),
                      ("Refinery output","activityMining","Observed tonnes"),("Exobiology sales","activityExobiology","Observed base + bonus Cr")])
        self.section(p,"Activity timeline","Amounts require local evidence. Unverified events remain visible without amounts.")
        panel=self.panel(p)
        panel.pack(fill="x",pady=4)
        self.activity_list=tk.Listbox(panel,height=13,bg=PANEL,fg=TEXT,
            selectbackground=SURFACE,selectforeground=ACCENT,highlightthickness=0,
            relief="flat",font=(FONT,10),exportselection=False)
        scroll=ttk.Scrollbar(panel,orient="vertical",command=self.activity_list.yview)
        self.activity_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.activity_list.pack(side="left",fill="both",expand=True)
        self.activity_list.bind("<<ListboxSelect>>",lambda _:self.activity_selection())
        self.dynamic(p,"activityDetail",size=10,color=SILVER,wrap=590).pack(anchor="w",pady=6)
        self.activity_history=None
        self.activity_rows=[]
        self.render_activity()

    def show_race_courses(self):
        from race_course_ui import show
        show(self.app)

    def show_bookmarks(self):
        from personal_bookmark_ui import show
        show(self.app)

    def show_station_market(self):
        from market_export_ui import show
        show(self.app)

    def show_station_inventory(self):
        from station_inventory_ui import show
        show(self.app)

    def show_statistics(self):
        from statistics_ui import show
        show(self.app)

    def set_activity(self,history):
        if history==self.activity_history:
            return
        old_commander=(self.activity_history or {}).get("commander")
        old_session=self.activity_session.get()
        self.activity_history=history
        sessions=(history or {}).get("sessions",[])
        keys=[s["session"] for s in sessions]
        self.activity_session_box.configure(values=keys)
        if old_commander!=(history or {}).get("commander") or self.activity_session.get() not in keys:
            self.activity_session.set(keys[0] if keys else "")
        self.render_activity(preserve=old_commander==(history or {}).get("commander")
                             and old_session==self.activity_session.get())

    def render_activity(self,preserve=False):
        history=self.activity_history or {}
        session=next((s for s in history.get("sessions",[]) if s["session"]==self.activity_session.get()),None)
        selection=self.activity_list.curselection()
        previous=self.activity_rows[selection[0]] if preserve and len(selection)==1 and selection[0]<len(self.activity_rows) else None
        previous_scroll=self.activity_list.yview()[0] if preserve else 0
        self.activity_list.delete(0,"end")
        self.activity_rows=[]
        self.put("activityDetail","Select an observation to view its details.")
        def formatted(value,suffix=""):
            return f"{value:,}"+suffix if type(value) is int else "—"
        if session is None:
            self.put("activityStatus","Waiting for a complete local journal observation.")
            for key in ("Count","Trade","Combat","Exploration","Colonization","Missions","Mining","Exobiology"):
                self.put("activity"+key,"—")
            return
        self.put("activityStatus",history["commander"]+"  ·  "+("Closed journal session" if session["closed"] else "Current journal session")
            +"  ·  "+str(len(session["rows"]))+" retained records"
            +("  ·  "+str(session["omitted"])+" older rows omitted" if session.get("omitted") else ""))
        self.put("activityCount",formatted(len(session["rows"])))
        for category,suffix in (("Trade"," Cr"),("Combat"," Cr"),("Exploration"," Cr"),("Colonization"," t"),("Missions",""),("Mining"," t"),("Exobiology"," Cr")):
            total=session["totals"][category]
            value=total["count"] if category=="Missions" else total["qualifiedValue"]
            self.put("activity"+category,formatted(value,suffix))
        category=self.activity_category.get()
        self.activity_rows=[row for row in reversed(session["rows"]) if category=="All categories" or row["category"]==category]
        for row in self.activity_rows:
            value=formatted(row["value"]," "+row["unit"]) if row["value"] is not None else "—"
            self.activity_list.insert("end",row["time"][11:19]+" UTC  |  "+row["category"]+"  |  "+row["system"]+"  |  "+value)
        if previous is not None and self.activity_rows.count(previous)==1:
            index=self.activity_rows.index(previous)
            self.activity_list.selection_set(index)
            self.activity_list.activate(index)
            self.activity_selection()
            self.activity_list.yview_moveto(previous_scroll)

    def activity_selection(self):
        selected=self.activity_list.curselection()
        if len(selected)!=1 or selected[0]>=len(self.activity_rows):
            return
        row=self.activity_rows[selected[0]]
        self.put("activityDetail",row["event"]+"  ·  "+row["time"]+"  ·  "+(row["station"] or "Station unknown")
                 +"  ·  "+row["status"].replace("_"," ")
                 +("  ·  "+row["detail"] if row.get("detail") else "")
                 +(f"  ·  Base {row['base']:,} Cr + bonus {row['bonus']:,} Cr" if row.get("base") is not None and row.get("bonus") is not None else ""))

    def refresh(self,snapshot,bridge,age):
        self.set_activity((snapshot or {}).get("commanderActivity") if type(age) in (int,float) and 0<=age<=5 else None)
        action=getattr(self.app,"reporting_action",None)
        v=project(snapshot,bridge,bridge_open=self.app.hud_bridge is not None,
                  reporting_capable=self.capable,age=age,reporting_action=action[0] if action else None,
                  restore_pending=getattr(self.app,"restore_pending",False))
        self.put("health",*v["health"])
        for key in ("commander","ship","system","pending","review","acknowledged","age","cargo","capacity","event","eventTime","reportDetail"):
            self.put(key,v[key])
        for row in v["services"]:
            self.put("svc:"+row["label"],row["state"],row["tone"])
            self.put("dot:"+row["label"],"●",row["tone"])
            self.put("detail:"+row["label"],row["detail"])
            self.put("recovery:"+row["label"],row["recovery"])
            self.put("evidence:"+row["label"],row["evidence"])
        for key in ("mining","exploration","navigation"):
            for idx,value in enumerate(v[key]):
                self.put(key+str(idx),value)
