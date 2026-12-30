"""Output-only logistics window. Never computes delivery quantities or writes Raven."""
import json
import time
from qt_live_mining import MiningPanel

def logistics_html(root):
    html=(root/"experiments/overlay-renderer/logistics-showcase.html").read_text(encoding="utf-8")
    start=html.index("window.logisticsFixture=")
    end=html.index("</script>",start)
    # Keep the original source totals and account for every hidden row.
    # This is display-only fitting, not a new Raven calculation.
    replacement="""window.renderFittedLogistics=function(frame){
      const d=frame.logistics;
      let rows=d?.rows?.length||0, projects=d?.projects?.length||0;
      const fits=()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1;
      while(true){
        const view=d?{...frame,logistics:{...d,
          rows:d.rows.slice(0,rows),projects:d.projects.slice(0,projects),
          rowsOmitted:d.rowsOmitted+d.rows.length-rows,
          projectsOmitted:d.projectsOmitted+d.projects.length-projects}}:frame;
        window.renderLogistics(view,false);
        if(fits()||!d||(!rows&&projects<=1)) break;
        if(rows>1) rows--;
        else if(projects>1) projects--;
        else rows--;
      }
      const fitted=fits();
      if(fitted)animateLogistics(frame);
      else {previousLogistics=null;clearLogisticsMotion();}
      return JSON.stringify({
        state:document.getElementById('state').textContent,
        remaining:document.getElementById('remaining').textContent,
        collectionTrips:document.getElementById('collectionTrips').textContent,
        deliveryTrips:document.getElementById('deliveryTrips').textContent,
        tripBasis:document.getElementById('tripBasis').textContent,
        rows,projects,fits:fitted,
        notice:document.getElementById('notice').textContent,
        projectText:document.getElementById('projects').textContent
      });
    };
    window.renderFittedLogistics({schema:1,connected:false});
"""
    return (html[:start]+replacement+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>",".manifest{grid-template-columns:minmax(0,1fr) repeat(var(--cols,1),minmax(43px,.38fr))}.num{white-space:normal;overflow-wrap:anywhere}.project small{overflow-wrap:anywhere}@media(min-width:490px){.manifest{grid-template-columns:minmax(0,1fr) repeat(var(--cols,1),minmax(88px,.38fr))}}\n</style>")

def projection(frame):
    d=frame.get("logistics")
    if isinstance(d,dict) and (frame.get("connected") is True or d.get("state")=="SAVED / UNVERIFIED"):
        return {"schema":1,"connected":frame["connected"],"logistics":d}
    return {"schema":1,"connected":False}

def expected(frame):
    d=frame.get("logistics",{})
    def fmt(key,unit=""):
        value=d.get(key)
        return f"{value:,}"+unit if value is not None else "—"
    basis=f"Ship capacity: {d['capacity']:,} t per load" if d.get("capacity") else ""
    return {"state":d.get("state","OFFLINE"),"remaining":fmt("remaining"," t"),"tripBasis":basis,
            "collectionTrips":fmt("collectionTrips"),"deliveryTrips":fmt("deliveryTrips")}

def logistics_scope(frame):
    d=projection(frame).get("logistics")
    return (d["state"],tuple((p["name"],p.get("system"),p.get("buildType")) for p in d["projects"]),
            d["projectsOmitted"],d["showShip"],d["showCarrier"]) if d else None

class LogisticsPanel(MiningPanel):
    title="Mongrel HUD | Advanced Logistics Preview"
    template=staticmethod(logistics_html)

    def on_load(self,ok):
        if not ok:
            self.shutdown("logistics_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event="logistics_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded: return
        projected=projection(frame)
        d=projected.get("logistics")
        scope=logistics_scope(frame)
        self.begin_presentation(frame,"logistics",scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown("logistics_render_timeout",True)
            return
        if projected==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderFittedLogistics(JSON.parse("+json.dumps(raw)+"))"
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                if type(observed.get("fits")) is not bool or any(observed.get(k)!=v for k,v in expected(projected).items()):
                    raise ValueError("logistics_render_mismatch")
                rows,projects=observed["rows"],observed["projects"]
                if type(rows) is not int or type(projects) is not int: raise ValueError("invalid_counts")
                if d:
                    if not (0<=rows<=len(d["rows"]) and 1<=projects<=len(d["projects"])):
                        raise ValueError("invalid_manifest_counts")
                    omitted=d["rowsOmitted"]+len(d["rows"])-rows
                    missing=d["projectsOmitted"]+len(d["projects"])-projects
                    if omitted and f"{omitted} additional material rows not shown." not in observed["notice"]:
                        raise ValueError("unreported_rows")
                    if missing and f"+ {missing} ADDITIONAL PROJECTS" not in observed["projectText"]:
                        raise ValueError("unreported_projects")
                elif rows or projects:
                    raise ValueError("offline_manifest")
            except (ValueError,TypeError,AttributeError,KeyError):
                self.shutdown("logistics_invalid_render",True)
                return
            latest=self.box.current()
            same=projection(latest)==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            self.finish_presentation("logistics",same,scope,same_scope=scope is not None and logistics_scope(latest)==scope)
            self.report(event="logistics_frame",visible=self.widget.isVisible(),rows=rows,projects=projects,**expected(projected))
        self.page.runJavaScript(script,0,done)
