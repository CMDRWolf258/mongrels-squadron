"""Output-only combat instruments, sharing the existing Qt application."""
import json
import time
from qt_live_mining import MiningPanel

def combat_html(root,kind):
    if kind not in ("own","target"):
        raise ValueError("invalid_combat_panel")
    html=(root/"experiments/overlay-renderer/ship-combat-showcase.html").read_text(encoding="utf-8")
    start=html.index('<section class="panel" aria-label="Bounties preview">')
    end=html.index("</section>",start)+len("</section>")
    html=html[:start]+html[end:]
    remove="Target preview" if kind=="own" else "Own ship preview"
    start=html.index('<section class="panel" aria-label="'+remove+'">')
    end=html.index("</section>",start)+len("</section>")
    html=html[:start]+html[end:]
    if kind=="target":
        start=html.index('for(const [i,name] of ["SYS","ENG","WEP"].entries())')
        end=html.index("function renderShipCombat",start)
        html=html[:start]+html[end:]
        start=html.index("  const own=live&&")
        end=html.index("  const t=live&&",start)
    else:
        start=html.index("  const t=live&&")
        end=html.index("\n}\nwindow.renderShipCombat",start)
    html=html[:start]+html[end:]
    start=html.index("function renderBounties")
    end=html.index("</script>",start)
    html=html[:start]+"renderShipCombat({schema:1,connected:false});\n"+html[end:]
    return html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace("</style>",
        ".name{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n</style>")

def project(frame,kind):
    data=frame.get(kind)
    if frame.get("connected") is True and isinstance(data,dict):
        return {"schema":1,"connected":True,kind:data}
    return {"schema":1,"connected":False}

def expected_fuel(ship,status):
    """Independently verify displayed quantities from the bounded frame."""
    from decimal import Decimal, ROUND_HALF_UP
    import math
    def valid(v):
        return type(v) in (int,float) and math.isfinite(v) and 0<=v<=2**53-1
    def fmt(v):
        return f"{Decimal(str(v)).quantize(Decimal('0.1'),rounding=ROUND_HALF_UP):,.1f}"
    main,reserve,capacity=status.get("fuelMain"),status.get("fuelReserve"),ship.get("fuelCapacity")
    cap=valid(capacity) and capacity>0
    full=cap and main==capacity
    gauge=cap and valid(main) and main<=capacity
    pct=("100%" if full else f"{math.floor(min(99,100*main/capacity)+.5)}%") if gauge else "—"
    tank=(("≈" if not full and fmt(main)==fmt(capacity) else "")+f"{fmt(main)}/{fmt(capacity)} t" if gauge else f"{fmt(main)} t" if valid(main)
          else f"—/{fmt(capacity)} t" if cap else "—")
    total=f"{fmt(main+reserve)} t" if valid(main) and valid(reserve) and valid(main+reserve) else "—"
    return {"fuelPercent":pct,"fuelTank":tank,"fuelTotal":total,
            "fuelReserve":f"{fmt(reserve)} t" if valid(reserve) else "—"}

def expected(frame,kind):
    data=frame.get(kind)
    if not data:
        return "OFFLINE","—",None
    if kind=="own":
        if data.get("verifiedOnFoot") is True:
            return "ON FOOT",data["foot"]["location"],None
        ship=data["ship"]
        return data["telemetryMode"],ship.get("name") or ship.get("type"),(
            "up" if ship.get("shieldsUp") is True else "down" if ship.get("shieldsUp") is False else "unknown")
    return "OBSERVED",data.get("pilotName") or data.get("ship"),None

def combat_scope(frame,kind):
    data=project(frame,kind).get(kind)
    if not data:return None
    system=frame.get("currentSystem")
    if kind=="target":
        # An unnamed target cannot be identified by ship type alone.
        pilot=data.get("pilotName")
        return (system,pilot,data.get("ship")) if pilot else None
    if data.get("verifiedOnFoot") is True:
        return (system,"foot",data["foot"]["location"])
    ship=data["ship"]
    return (system,"ship",data.get("telemetryMode"),ship.get("name"),ship.get("type"))

def loadout_scope(frame):
    data=project(frame,"targetLoadout").get("targetLoadout")
    return (frame.get("currentSystem"),data.get("mode"),data.get("state"),data.get("pilotName"),data.get("ship")) if data else None

class CombatPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.alert_pending=False
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def present_alert(self):
        if (self.kind!="target" or not self.alert_pending or self.pending
                or not self.widget.isVisible() or self.ghost or self.body is None):
            return
        latest=self.box.current()
        if self.last!=(project(latest,self.kind),latest.get("currentSystem")):
            return
        # Run only after the verified native window has been shown. A hidden
        # viewport returns "waiting" and retries without consuming this alert.
        self.pending,self.started=True,time.monotonic()
        def done(status):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            self.alert_pending=status=="waiting"
            if status in ("animated","reduced-motion"):
                self.report(event="target_alert",status=status,
                            visible=self.widget.isVisible(),ghost=self.ghost)
            elif status not in ("none","waiting"):
                self.report(event="target_alert_unavailable")
        self.page.runJavaScript("presentTargetAlert()",0,done)

    def tick(self,frame):
        if not self.loaded:
            return
        projected=project(frame,self.kind)
        data=projected.get(self.kind)
        state,name,shield=expected(projected,self.kind)
        scope=combat_scope(frame,self.kind)
        # Real target identity changes clear the old target; ordinary shield,
        # scan-stage, vitals and equipment updates do not restart visibility.
        unknown=self.kind=="target" and data and scope is None
        if unknown:scope=(frame.get("currentSystem"),"unknown",data.get("ship"))
        changed=scope!=self.body or (unknown and self.last!=(projected,frame.get("currentSystem")))
        self.begin_presentation(frame,self.kind,changed,strict=self.kind=="target")
        if self.pending:
            if time.monotonic()-self.started>2:
                self.shutdown(self.kind+"_render_timeout",True)
            return
        signature=(projected,frame.get("currentSystem"))
        if signature==self.last:
            self.present_alert()
            return
        self.page.setVisible(True)
        self.pending,self.started=True,time.monotonic()
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderShipCombat(JSON.parse("+json.dumps(raw)+"),true)"
        name_id="shipName" if self.kind=="own" else "targetName"
        script+=f"""; JSON.stringify({{
            state:document.getElementById('{self.kind}State').textContent,
            name:document.getElementById('{name_id}').textContent,
            shield:document.getElementById('shieldValue')?.dataset.state??null,
            fuelPercent:document.getElementById('fuelPercent')?.textContent??null,
            fuelTank:document.getElementById('fuelTank')?.textContent??null,
            fuelTotal:document.getElementById('fuel')?.textContent??null,
            fuelReserve:document.getElementById('fuelReserve')?.textContent??null,
            pipWidths:Array.from(document.querySelectorAll('.pip-bar b'),e=>e.style.width),
            footVisible:document.getElementById('footVitals')?.hidden===false,
            shipVisible:document.getElementById('shipFlight')?.hidden===false,
            footMeters:["health","oxygen"].map(k=>{{
                const track=document.getElementById(k+'Track');
                return [document.getElementById(k+'Value')?.textContent??null,
                    track?.querySelector('b')?.style.width??null,track?.dataset.known??null,
                    track?.dataset.warning??null];
            }}),
            footWeapon:document.getElementById('footWeapon')?.textContent??null,
            footNotice:document.getElementById('footNotice')?.textContent??null,
            ownNotice:document.getElementById('ownNotice')?.textContent??null,
            warnings:["massLockWarning","silentWarning","lowFuelWarning","overheatWarning"].map(k=>document.getElementById(k)?.hidden===false),
            warningBar:document.getElementById('ownWarningBar')?.hidden===false,
            alertPending:targetAlertPending(),
            legalStatus:document.getElementById('legalStatus')?.textContent??null,
            targetTitle:document.getElementById('targetTitle')?.textContent??null,
            targetShip:document.getElementById('targetShip')?.textContent??null,
            targetLegalVisible:document.getElementById('targetLegal')?.hidden===false,
            axVisible:document.getElementById('axDetails')?.hidden===false,
            axReferenceVisible:document.getElementById('axReference')?.hidden===false,
            axSpeedVisible:document.getElementById('axSpeedCell')?.hidden===false,
            axSwarmVisible:document.getElementById('axSwarmCell')?.hidden===false,
            axValues:['axScan','axHearts','axSpeed','axSwarm'].map(k=>document.getElementById(k)?.textContent??null),
            subsystem:document.getElementById('subsystem')?.textContent??null,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1
        }})"""
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                if self.kind=="own":
                    import math
                    ship=(data or {}).get("ship",{})
                    status=(data or {}).get("status",{})
                    fuel=expected_fuel(ship,status)
                    pips=status.get("pips")
                    bars=[str(int(max(0,min(1,pip-j))*100))+"%" for pip in (pips if pips is not None else [0,0,0]) for j in range(4)]
                    if any(observed.get(key)!=value for key,value in fuel.items()) or observed.get("pipWidths")!=bars:
                        raise ValueError("combat_gauge_mismatch")
                    warnings_visible=[state=="OBSERVED" and status.get(k) is True for k in ("massLocked","silentRunning","lowFuel","overheating")]
                    if observed.get("warnings")!=warnings_visible or observed.get("warningBar") is not any(warnings_visible):
                        raise ValueError("ship_warning_mismatch")
                    on_foot=bool(data and data.get("verifiedOnFoot") is True)
                    foot=data.get("foot",{}) if on_foot else {}
                    meters=[]
                    for key,warning in (("health","lowHealth"),("oxygen","lowOxygen")):
                        v=foot.get(key)
                        pct=math.floor(100*v+.5) if v is not None else None
                        meters.append([f"{pct}%" if pct is not None else "—",f"{pct or 0}%",
                            "true" if pct is not None else "false","true" if foot.get(warning) is True else "false"])
                    warnings=[("LOW HEALTH" if foot.get("lowHealth") is True else ""),
                              ("LOW OXYGEN" if foot.get("lowOxygen") is True else ""),
                              ("EXTREME HEAT" if foot.get("veryHot") is True else "HOT" if foot.get("hot") is True else ""),
                              ("EXTREME COLD" if foot.get("veryCold") is True else "COLD" if foot.get("cold") is True else "")]
                    if (data and data.get("assumedMothership") is True
                            and observed.get("ownNotice")!="Last known mothership · awaiting ship observation."):
                        raise ValueError("retained_mothership_notice_mismatch")
                    from presentation_labels import display_label
                    if (on_foot and observed.get("footWeapon")!=display_label("weapon",foot.get("selectedWeapon") or "—")):
                        raise ValueError("on_foot_weapon_label_mismatch")
                    if (observed.get("footVisible") is not on_foot or observed.get("shipVisible") is on_foot
                            or observed.get("footMeters")!=meters
                            or observed.get("footNotice")!=" · ".join(v for v in warnings if v)):
                        raise ValueError("on_foot_gauge_mismatch")
                if self.kind=="target":
                    row=data or {}
                    ax=row.get("ax")
                    ref=(ax or {}).get("reference",{})
                    speed,swarm,hearts=(ref.get(k) for k in ("speedMps","swarmTotal","heartTotal"))
                    scan=row.get("scanStage")
                    values=[f"{scan} / 3" if ax and scan is not None else "—",
                            str(hearts) if hearts is not None else "—",
                            f"{speed} m/s" if speed is not None else "—",
                            str(swarm) if swarm is not None else "—"]
                    if (observed.get("targetTitle")!=("AX TARGET INTEL" if ax else "TARGET INTELLIGENCE")
                            or observed.get("targetLegalVisible") is not (not bool(ax))
                            or observed.get("axVisible") is not bool(ax)
                            or observed.get("axReferenceVisible") is not bool(ref)
                            or observed.get("axSpeedVisible") is not (speed is not None)
                            or observed.get("axSwarmVisible") is not (swarm is not None)
                            or observed.get("axValues")!=values
                            or observed.get("subsystem")!=row.get("subsystem",{}).get("name","—")
                            or ax and (observed.get("targetShip")!=ax["type"] or observed.get("alertPending") is not False)):
                        raise ValueError("ax_target_mismatch")
                if (observed.get("state")!=state or observed.get("name")!=name
                        or type(observed.get("fits")) is not bool
                        or type(observed.get("alertPending")) is not bool
                        or self.kind=="target" and observed.get("legalStatus")!=str((data or {}).get("legalStatus") or "—").strip().upper()
                        or self.kind=="own" and observed.get("shield")!=(shield or "unknown")):
                    raise ValueError("combat_render_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            self.alert_pending=self.kind=="target" and observed["alertPending"]
            latest=self.box.current()
            same=project(latest,self.kind)==projected and latest.get("currentSystem")==frame.get("currentSystem")
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and not unknown and combat_scope(latest,self.kind)==scope)
            vitals=({"healthPercent":observed["footMeters"][0][0],"oxygenPercent":observed["footMeters"][1][0],"footWeapon":observed["footWeapon"]}
                    if self.kind=="own" and state=="ON FOOT" else {})
            if self.kind=="own" and data and data.get("assumedMothership") is True:
                vitals["assumedMothership"]=True
            target_fields=({"axTarget":observed["axVisible"],"targetTitle":observed["targetTitle"],
                            "axShip":observed["name"] if observed["axVisible"] else None,
                            "axValues":observed["axValues"]}
                           if self.kind=="target" else {})
            fuel_fields=({key:observed[key] for key in ("fuelTank","fuelTotal","fuelReserve")} if self.kind=="own" else {})
            if self.kind=="own":fuel_fields.update(silentRunning=observed["warnings"][1],massLocked=observed["warnings"][0])
            self.report(event=self.kind+"_frame",state=state,visible=self.widget.isVisible(),fuelPercent=observed["fuelPercent"],ghost=self.ghost,**fuel_fields,**vitals,**target_fields)
            if same:
                self.present_alert()
        self.page.runJavaScript(script,0,done)

class OwnShipPanel(CombatPanel):
    kind="own"
    title="Mongrel HUD | Advanced Ship Preview"
    template=staticmethod(lambda root:combat_html(root,"own"))

class TargetPanel(CombatPanel):
    kind="target"
    title="Mongrel HUD | Advanced Target Preview"
    template=staticmethod(lambda root:combat_html(root,"target"))

def bounty_html(root):
    html=(root/"experiments/overlay-renderer/ship-combat-showcase.html").read_text(encoding="utf-8")
    for label in ("Own ship preview","Target preview"):
        start=html.index('<section class="panel" aria-label="'+label+'">')
        end=html.index("</section>",start)+len("</section>")
        html=html[:start]+html[end:]
    start=html.index('for(const [i,name] of ["SYS","ENG","WEP"].entries())')
    end=html.index("function renderBounties",start)
    html=html[:start]+html[end:]
    start=html.index("window.shipCombatFixture=")
    end=html.index("</script>",start)
    return (html[:start]+"renderBounties({schema:1,connected:false});\n"+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "")

def bounty_scope(frame):
    b=project(frame,"bounties").get("bounties")
    return (frame.get("currentSystem"),(b.get("controllingFaction") or {}).get("name")) if b else None

class BountyPanel(MiningPanel):
    kind="bounties"
    title="Mongrel HUD | Advanced Bounties"
    template=staticmethod(bounty_html)

    def on_load(self,ok):
        if not ok: self.shutdown("bounties_page_load_failed",True);return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event="bounties_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        projected=project(frame,self.kind)
        b=projected.get(self.kind)
        scope=bounty_scope(frame)
        self.begin_presentation(frame,self.kind,scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown("bounties_render_timeout",True)
            return
        if projected==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="renderBounties(JSON.parse("+json.dumps(raw)+"))"
        script+="; JSON.stringify({state:document.getElementById('bountyState').textContent,values:['voucherTotal','voucherEarned','voucherKills','voucherLast'].map(k=>document.getElementById(k).textContent),faction:['voucherFaction','factionUnclaimed','factionEarned'].map(k=>document.getElementById(k).textContent),fits:document.documentElement.scrollWidth<=innerWidth+1&&document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1})"
        def done(raw):
            self.pending=False
            if self.box.closed:self.hide();return
            try:
                observed=json.loads(raw)
                expected=[f"{b[k]:,}"+(" Cr" if k!="runKills" else "") for k in ("unclaimed","runEarned","runKills","last")] if b else ["—"]*4
                faction=(b or {}).get("controllingFaction")
                expected_faction=[faction["name"],f"{faction['unclaimed']:,} Cr",f"{faction['runEarned']:,} Cr"] if faction else ["—"]*3
                if observed.get("state")!=("OBSERVED" if b else "OFFLINE") or observed.get("values")!=expected or observed.get("faction")!=expected_faction or type(observed.get("fits")) is not bool:
                    raise ValueError("bounty render mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown("bounties_invalid_render",True);return
            latest=self.box.current()
            same=project(latest,self.kind)==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and bounty_scope(latest)==scope)
            self.report(event="bounties_frame",visible=self.widget.isVisible(),values=observed["values"])
        self.page.runJavaScript(script,0,done)


def loadout_html(root):
    html=(root/"experiments/overlay-renderer/target-loadout.html").read_text(encoding="utf-8")
    start=html.index("renderLoadout({connected:true")
    end=html.index("</script>",start)
    return (html[:start]+"renderLoadout({connected:false});\n"+html[end:]).replace(
        '<div class="preview">SYNTHETIC PREVIEW</div>',"")

class TargetLoadoutPanel(MiningPanel):
    kind="targetLoadout"
    title="Mongrel HUD | Advanced Target Loadout"
    template=staticmethod(loadout_html)

    def on_load(self,ok):
        if not ok: self.shutdown("target_loadout_page_load_failed",True);return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        projected=project(frame,self.kind)
        data=projected.get(self.kind)
        scope=loadout_scope(frame)
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=True)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown(self.kind+"_render_timeout",True)
            return
        signature=(projected,frame.get("currentSystem"))
        if signature==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        def done(raw):
            self.pending=False
            if self.box.closed:self.hide();return
            try:
                observed=json.loads(raw)
                expected_rows=[[k,r["name"],r["count"]] for k,rows in (data or {}).get("groups",{}).items() for r in rows]
                totals=[[k,sum(r["count"] for r in rows)] for k,rows in (data or {}).get("groups",{}).items() if rows]
                mode=(data or {}).get("mode")
                expected_mode=mode if mode in ("AX","FOOT") else "TARGET"
                expected_title={"AX":"AX EQUIPMENT","FOOT":"ON-FOOT EQUIPMENT","TARGET":"TARGET LOADOUT"}[expected_mode]
                foot_rows=[[r["slot"],r["name"],r["grade"],r["mods"]] for r in
                    ([data["suit"],*data["weapons"]] if mode=="FOOT" and data.get("state")=="FITTED" else [])]
                omitted=observed["omitted"]
                maximum=len(foot_rows)-1 if foot_rows else len(expected_rows)
                if (type(omitted) is not int or not 0<=omitted<=maximum
                        or observed["rows"]!=(expected_rows[:len(expected_rows)-omitted] if expected_rows else []) or observed["totals"]!=totals
                        or observed["footRows"]!=(foot_rows[:len(foot_rows)-omitted] if foot_rows else [])
                        or observed["mode"]!=expected_mode
                        or observed["title"]!=expected_title
                        or observed["hardpoints"]!=("SHIP HARDPOINTS · "+("DEPLOYED" if data["hardpointsDeployed"] else "RETRACTED")
                            if (data or {}).get("mode")=="AX" and type(data.get("hardpointsDeployed")) is bool else "")
                        or observed["state"]!=((data or {}).get("state") or "STANDBY")
                        or observed["pilot"]!=((data or {}).get("pilotName") or "—")
                        or observed["ship"]!=((data or {}).get("ship") or "")
                        or type(observed["fits"]) is not bool):
                    raise ValueError("loadout_render_mismatch")
            except (ValueError,TypeError,AttributeError,KeyError):
                self.shutdown(self.kind+"_invalid_render",True);return
            latest=self.box.current()
            same=(project(latest,self.kind),latest.get("currentSystem"))==signature
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and loadout_scope(latest)==scope)
            self.report(event=self.kind+"_frame",state=observed["state"],mode=observed["mode"],title=observed["title"],hardpoints=observed["hardpoints"],visible=self.widget.isVisible(),rows=observed["rows"],footRows=observed["footRows"],omitted=omitted)
        self.page.runJavaScript("renderLoadout(JSON.parse("+json.dumps(raw)+"))",0,done)
