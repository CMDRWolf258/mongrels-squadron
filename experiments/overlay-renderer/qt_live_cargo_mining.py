"""Read-only cargo and mining panels in the shared experimental Qt renderer."""
import json
import time
from decimal import Decimal, ROUND_HALF_UP
from qt_live_mining import MiningPanel

LISTS={"cargo":("items","missionNeeds","stolenItems"),"miningSession":("refined","surfacePickups")}
FIELDS={"cargo":("cargoState","hold","free","limpets"),"miningSession":("miningState","elapsed","refined","rate","output","revenue","refinedSource")}

def instrument_html(root,kind):
    if kind not in LISTS: raise ValueError("invalid_instrument")
    html=(root/"experiments/overlay-renderer/cargo-mining-showcase.html").read_text(encoding="utf-8")
    other="Mining session preview" if kind=="cargo" else "Cargo hold preview"
    marker='<section class="panel" aria-label="'+other+'">'
    if html.count(marker)!=1: raise ValueError("missing_section")
    html=html.replace(marker,marker[:-1]+' hidden>')
    start=html.index("window.cargoMiningFixture=")
    end=html.index("</script>",start)
    replacement="""window.renderFittedInstrument=function(frame){
      const kind=KIND, keys=KEYS, fields=FIELDS, d=frame[kind];
      const counts=Object.fromEntries(keys.map(k=>[k,d?.[k]?.length||0]));
      const flight=kind==="cargo"?frame.logisticsFlight:null;
      let flightCount=Math.min(6,flight?.rows?.length||0);
      const fits=()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1;
      while(true){
        const data=d?{...d}:null;
        if(data)for(const k of keys)if(Array.isArray(d[k])){
          data[k]=d[k].slice(0,counts[k]);
          data[k+"Omitted"]=(d[k+"Omitted"]||0)+d[k].length-counts[k];
        }
        window.renderCargoMining(data?{...frame,[kind]:data}:frame,flightCount);
        if(fits()||(!d&&!flight))break;
        // Reduce the longest list first; retain source order and explicit counts.
        const key=keys.reduce((a,b)=>counts[b]>counts[a]?b:a,keys[0]);
        // Preserve at least one proposed commodity when possible. On very
        // small windows only, the final row may be omitted with its count.
        if(flightCount>1&&flightCount>counts[key]){flightCount--;continue;}
        if(counts[key]){counts[key]--;continue;}
        if(flightCount){flightCount--;continue;}
        break;
      }
      const groupText=document.getElementById(kind==="cargo"?"cargoRows":"miningRows");
      return JSON.stringify({...Object.fromEntries(fields.map(k=>[k,document.getElementById(k).textContent])),
          fits:fits(),counts,flight:kind==="cargo"?{
              visible:!document.getElementById("flightBrief").hidden,
              title:document.getElementById("flightTitle").textContent,
              stage:document.getElementById("flightStage").textContent,
              origin:document.getElementById("flightOrigin").textContent,
              destination:document.getElementById("flightDestination").textContent,
              carrier:document.getElementById("flightCarrier").textContent,
              carrierVisible:!document.getElementById("flightCarrierWrap").hidden,
              first:document.getElementById("flightFirst").textContent,
              total:document.getElementById("flightTotal").textContent,
              hold:document.getElementById("flightHold").textContent,
              warning:document.getElementById("flightHold").dataset.warning,
              omitted:document.getElementById("flightOmitted").textContent,
              rows:[...document.querySelectorAll("#flightRows .row")].map(r=>[r.firstElementChild.firstChild.textContent,r.querySelector(".detail")?.textContent||"",r.lastElementChild.textContent])
          }:null,omissions:[...groupText.querySelectorAll(":scope > .detail")].map(e=>e.textContent)});
    };
    window.renderFittedInstrument({schema:1,connected:false});
"""
    replacement=replacement.replace("KIND",json.dumps(kind)).replace("KEYS",json.dumps(LISTS[kind])).replace("FIELDS",json.dumps(FIELDS[kind]))
    return (html[:start]+replacement+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>","[hidden]{display:none!important}.row strong{max-width:100%;overflow-wrap:anywhere}.row{grid-template-columns:minmax(0,1fr) minmax(0,45%)}\n</style>")

def projection(frame,kind):
    d=frame.get(kind)
    if kind=="cargo" and isinstance(d,dict) and d.get("mode")=="FOOT":d=None
    if frame.get("connected") is not True:return {"schema":1,"connected":False}
    result={"schema":1,"connected":True}
    if isinstance(d,dict):result[kind]=d
    if kind=="cargo" and isinstance(frame.get("logisticsFlight"),dict):result["logisticsFlight"]=frame["logisticsFlight"]
    return result if len(result)>2 else {"schema":1,"connected":False}

def qty(value,suffix=""):
    if value is None: return "—"
    return format(Decimal(str(value)).quantize(Decimal("0.1"),rounding=ROUND_HALF_UP),",.1f").rstrip("0").rstrip(".")+suffix

def expected(frame,kind):
    d=frame.get(kind)
    if kind=="cargo":
        if not d: return dict.fromkeys(FIELDS[kind],"—")|{"cargoState":"STANDBY" if frame.get("logisticsFlight") else "OFFLINE"}
        used,capacity=d["used"],d.get("capacity")
        # Match the actual cargo template for observed manifests, qualified
        # transfers, and lower-bound observations. A contradictory expected
        # label would reject a correctly rendered frame and retire ALL windows.
        partial=d.get("partial") is True
        state="LAST KNOWN HOLD" if d.get("lastObserved") is True else "KNOWN SHIP CARGO" if partial else "TRANSFER TRACKED" if d.get("transferTracked") is True else "OBSERVED HOLD"
        hold=("≥ " if partial else "")+qty(used)+(" / "+qty(capacity," t") if capacity is not None else " t")
        return {"cargoState":state,"hold":hold,"free":qty(d.get("free")," t"),"limpets":qty(d.get("limpets")," t")}
    if not d: return dict.fromkeys(FIELDS[kind],"—")|{"miningState":"OFFLINE","refinedSource":""}
    h,rem=divmod(d["elapsedSeconds"],3600)
    m,s=divmod(rem,60)
    revenue=d.get("revenuePerHour")
    ship,surface=d.get("shipRefinedTons"),d.get("surfaceRefinedTons")
    source=""
    if type(ship) is int and type(surface) is int and ship>=0 and surface>=0 and ship+surface==d["refinedTons"] and ship+surface>0:
        source=" · ".join(v for v in ("SHIP "+qty(ship," t") if ship else "",
                                     "SURFACE "+qty(surface," t") if surface else "") if v)
    return {"miningState":"ACTIVE" if d["status"]=="active" else "LAST SESSION",
        "elapsed":f"{h:02d}:{m:02d}:{s:02d}","refined":qty(d["refinedTons"]," t"),
        "rate":qty(d.get("refinedPerHour")," t/h"),"refinedSource":source,
        "output":qty(d.get("outputValue")," Cr") if d.get("priceSource") else "—",
        "revenue":qty(revenue," Cr/h")+" · estimated" if d.get("priceSource") and revenue is not None else "—"}

FLIGHT_STAGES={"acquisition":"ACQUIRE MISSING CARGO","loading":"LOAD CARRIER","unloading":"UNLOAD CARRIER","direct":"DIRECT DELIVERY","delivery":"DELIVER STAGED STOCK"}

def expected_flight(data,shown):
    if not data:
        return {"visible":False,"title":"","stage":"","origin":"","destination":"","carrier":"",
                "carrierVisible":False,"first":"","total":"","hold":"","warning":"false","omitted":"","rows":[]}
    obs=data.get("observation")
    over=max(0,data["firstLoadTotal"]-obs["free"]) if obs is not None else None
    hold=("Verified free "+qty(obs["free"]," t")+(" · "+qty(over," t")+" over free space if all added" if over else
          " · Proposed load fits additional space")) if obs is not None else "Cargo comparison unavailable · verify in Scout."
    missing=len(data["rows"])-shown
    return {"visible":True,"title":data["title"],"stage":FLIGHT_STAGES[data["stage"]],
            "origin":data["origin"] or ("Multiple sources possible" if data["stage"]=="acquisition" else "Not specified"),
            "destination":data["destination"] or "Not specified","carrier":data["carrier"],"carrierVisible":bool(data["carrier"]),
            "first":"FIRST LOAD "+qty(data["firstLoadTotal"]," t"),"total":"STAGE "+qty(data["stageTotal"]," t"),
            "hold":hold,"warning":str(over is not None and over>0).lower(),
            "omitted":f"{missing} more planned commodities · see Scout" if missing else "",
            "rows":[[r["commodity"],qty(r["aboard"]," t")+" physically aboard" if obs is not None else "Aboard unknown",
                     qty(r["tons"]," t")+" proposed"] for r in data["rows"][:shown]]}

def cargo_mining_scope(frame,kind):
    projected=projection(frame,kind)
    d=projected.get(kind)
    flight=projected.get("logisticsFlight")
    flight_scope=(flight["copiedAt"],flight["stage"],flight["title"],flight["origin"],flight["destination"]) if flight else None
    quality=tuple((d or {}).get(k) is True for k in ("lastObserved","transferTracked","partial")) if kind=="cargo" else None
    return (frame.get("currentSystem"),(d or {}).get("status"),(d or {}).get("system"),quality,flight_scope) if (d or flight) else None

class InstrumentPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded: return
        projected=projection(frame,self.kind)
        d=projected.get(self.kind)
        flight=projected.get("logisticsFlight")
        flight_scope=(flight["copiedAt"],flight["stage"],flight["title"],flight["origin"],flight["destination"]) if flight else None
        if self.kind=="cargo":
            # Hide the prior plan on a replace, clear or disconnect rather
            # than showing ghosted stale quantities during an async DOM update.
            prior=getattr(self,"flight_scope",None)
            changed=prior!=flight_scope
            self.flight_scope=flight_scope
        else:changed=False
        scope=cargo_mining_scope(frame,self.kind)
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=changed)
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown(self.kind+"_render_timeout",True)
            return
        signature=(projected,scope)
        if signature==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderFittedInstrument(JSON.parse("+json.dumps(raw)+"))"
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                if type(observed.get("fits")) is not bool or any(observed.get(k)!=v for k,v in expected(projected,self.kind).items()):
                    raise ValueError("instrument_render_mismatch")
                if self.kind=="cargo":
                    display=observed["flight"]
                    shown=len(display["rows"])
                    if shown>min(6,len((flight or {}).get("rows",[]))) or display!=expected_flight(flight,shown):
                        raise ValueError("flight_brief_render_mismatch")
                counts=observed["counts"]
                omissions=[]
                for k in LISTS[self.kind]:
                    n=counts[k]
                    rows=(d or {}).get(k,[])
                    if type(n) is not int or not 0<=n<=len(rows): raise ValueError("invalid_count")
                    omitted=(d or {}).get(k+"Omitted",0)+len(rows)-n
                    if omitted: omissions.append(f"{omitted} additional rows not shown")
                if sorted(omissions)!=sorted(observed["omissions"]): raise ValueError("unreported_rows")
            except (ValueError,TypeError,AttributeError,KeyError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            latest=self.box.current()
            same=projection(latest,self.kind)==projected and latest.get("currentSystem")==frame.get("currentSystem")
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and cargo_mining_scope(latest,self.kind)==scope)
            self.report(event=self.kind+"_frame",visible=self.widget.isVisible(),ghost=self.ghost,counts=counts,
                        **({"flightVisible":bool(flight),"flightRowCount":len(observed["flight"]["rows"]),
                            "flightWarning":observed["flight"]["warning"]=="true"} if self.kind=="cargo" else {}),
                        **expected(projected,self.kind))
        self.page.runJavaScript(script,0,done)

class CargoPanel(InstrumentPanel):
    kind="cargo"
    title="Mongrel HUD | Advanced Cargo Preview"
    template=staticmethod(lambda root:instrument_html(root,"cargo"))

class MiningSessionPanel(InstrumentPanel):
    kind="miningSession"
    title="Mongrel HUD | Advanced Mining Session Preview"
    template=staticmethod(lambda root:instrument_html(root,"miningSession"))
