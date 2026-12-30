"""Backpack replaces cargo presentation only within the On-foot profile."""
import json,time
from qt_live_mining import MiningPanel
from backpack_frame import TITLES

def backpack_html(root):
    html=(root/"experiments/overlay-renderer/onfoot-backpack.html").read_text(encoding="utf-8")
    start=html.index("window.backpackFixture=");end=html.index("</script>",start)
    return (html[:start]+"renderBackpack({connected:false});\n"+html[end:]).replace(
        '<div class="preview">SYNTHETIC PREVIEW</div>',"")

def projection(frame):
    data=frame.get("cargo")
    if frame.get("connected") is True and isinstance(data,dict) and data.get("mode")=="FOOT":
        return {"schema":1,"connected":True,"cargo":data}
    return {"schema":1,"connected":False}

def display_rows(rows):
    return [[TITLES[r["category"]],r["name"],r["count"],r["missionCount"]] for r in rows]

def backpack_scope(frame):
    data=projection(frame).get("cargo")
    return (frame.get("currentSystem"),data["state"]) if data else None

class BackpackPanel(MiningPanel):
    kind="cargo"
    title="Mongrel HUD | On-foot Backpack"
    template=staticmethod(backpack_html)

    def on_load(self,ok):
        if not ok:self.shutdown("backpack_page_load_failed",True);return
        self.loaded=True;self.page.setVisible(True)
        self.report(event="cargo_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        projected=projection(frame);data=projected.get("cargo")
        # Changes in quantities should not hide the window. Unverified
        # context, waiting state and disconnection clear the old display.
        scope=backpack_scope(frame)
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=True)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown("backpack_render_timeout",True)
            return
        signature=(projected,scope)
        if signature==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        def done(raw):
            self.pending=False
            if self.box.closed:self.hide();return
            try:
                observed=json.loads(raw)
                state=data["state"] if data else "OFFLINE"
                fitted=state=="OBSERVED"
                totals=data["totals"] if fitted else []
                rows=display_rows(data["items"]) if fitted else []
                shown=observed["rows"]
                omitted=observed["omitted"]
                if (not isinstance(shown,list) or len(shown)>len(rows) or shown!=rows[:len(shown)]
                        or type(omitted) is not int or omitted!=(data["itemsOmitted"] if fitted else 0)+len(rows)-len(shown)
                        or observed["title"]!="ON-FOOT BACKPACK" or observed["mode"]!="FOOT" or observed["state"]!=state
                        or observed["total"]!=(sum(r["count"] for r in totals) if fitted else None)
                        or observed["missionTotal"]!=(sum(r["missionCount"] for r in totals) if fitted else None)
                        or observed["totals"]!=[[TITLES[r["category"]],r["count"],r["missionCount"]] for r in totals]
                        or observed["capacity"]!=("Capacity unverified" if fitted else "")
                        or type(observed["fits"]) is not bool):
                    raise ValueError("backpack_render_mismatch")
            except (ValueError,TypeError,KeyError,AttributeError):
                self.shutdown("backpack_invalid_render",True);return
            latest=self.box.current()
            same=projection(latest)==projected and latest.get("currentSystem")==frame.get("currentSystem")
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and backpack_scope(latest)==scope)
            self.report(event="cargo_frame",visible=self.widget.isVisible(),mode="FOOT",state=state,
                        total=observed["total"],missionTotal=observed["missionTotal"],totals=observed["totals"],rows=shown,omitted=omitted)
        self.page.runJavaScript("renderBackpack(JSON.parse("+json.dumps(raw)+"))",0,done)
