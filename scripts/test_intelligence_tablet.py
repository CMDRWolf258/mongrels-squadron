"""Optional offline Chromium check. Install Playwright and its Chromium for this test only."""
from pathlib import Path
import shutil
import sys
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "downloads/mongrel-hud/controller.html").read_text(encoding="utf-8")
SIZES = [(1024, 768), (820, 1180), (1180, 820), (768, 1024)]
# Synthetic fixture, never included in the packaged controller.
SUMMARY = {
    "ok": True,
    "store": {"ready": True, "enabled": True, "count": 120, "counts": {"crime": 2},
              "systems": 15, "bodies": 24, "stations": 40, "sources": {}, "reports": 3,
              "bytes": 524288, "limit": 67108864, "days": 90, "research": ["Contact mapping"],
              "lastEvent": "CrimeBountyPayoff", "lastStamp": "2026-12-11T00:01:09Z",
              "scan": {"state": "scanning", "files": 17, "total": 30, "lines": 23400}},
    "health": [{"name": label, "state": state} for label, state in [
        ("EDMC journal", "stale"), ("Scout", "connected"), ("HUD", "connected"),
        ("iPad controller", "connected"), ("Local storage", "connected"), ("Evidence", "connected"),
        ("Journal scan", "scanning"), ("Raven adapter", "disabled"), ("Spansh", "connected"),
        ("EDData", "TLS validation failed"), ("Raven", "unknown"), ("Ardent Insight", "not configured")]]
}


def check_overlay_layout(browser):
    """Exercise the real isolated Studio HTML without game or network access."""
    sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
    from studio_preview import preview_html,TEMPLATES
    from studio_layout import default_panel
    screenshots=ROOT/"hud-profile-screenshots"
    screenshots.mkdir(exist_ok=True)
    for key in ("exobiology","bodyIntelligence","miningSession","carrier"):
        panel=default_panel()
        panel["motion"]="off"
        html=preview_html(ROOT,key,panel)
        page=browser.new_page(viewport={"width":360,"height":1000})
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.route("**/*",lambda route:route.fulfill(content_type="text/html",body=html)
                   if route.request.resource_type=="document" else route.abort())
        page.goto("http://localhost:43858/")
        visible=page.locator("section:not([hidden])")
        assert visible.count()==1
        if key=="miningSession":
            page.evaluate("""()=>{
                const f=structuredClone(window.cargoMiningFixture);
                f.miningSession.shipRefinedTons=165;f.miningSession.surfaceRefinedTons=55;
                window.layoutFixture=f;renderCargoMining(f);
            }""")
            assert page.locator("#refinedSource").inner_text()=="SHIP 165 t · SURFACE 55 t"
            assert page.locator("#refinedBreakdown").is_visible()
            assert page.locator("#refinedShipBar").evaluate("e=>e.style.width")=="75%"
        elif key=="bodyIntelligence":
            assert page.locator("#bodyClass").inner_text()=="High Metal Content Body"
            assert page.locator("#bodySignals").get_attribute("data-detected")=="true"
        elif key=="exobiology":
            assert page.locator("#bioSamples").inner_text()=="2 / 3"
            assert page.locator("#bioSegments [data-filled=true]").count()==2
        else:
            assert page.locator("#progress").inner_text()=="7 / 18"
            assert page.locator("#evidence").inner_text()=="ESTIMATED / UNVERIFIED"
            assert page.locator("#route").get_attribute("data-qualified-route")=="true"
        for width in (300,360,500):
            page.set_viewport_size({"width":width,"height":1000})
            result=visible.evaluate("""pane=>{
                const r=pane.getBoundingClientRect();
                return {width:document.documentElement.scrollWidth,
                    panel:[r.left,r.right,r.bottom],
                    outside:[...pane.querySelectorAll("strong,.label,.detail,.scope,.headline,.next,.bio-roster-entry")]
                    .filter(e=>{const v=e.getBoundingClientRect();return v.width>0&&v.height>0&&
                      (v.left<r.left-1||v.right>r.right+1)}).map(e=>e.id||e.className)};
            }""")
            assert result["width"] <= width and result["panel"][0]>=0 and result["panel"][1]<=width+1 and not result["outside"],(key,width,result)
            if width==360:visible.screenshot(path=str(screenshots/f"overlay-{key}.png"))
        if key=="miningSession":
            page.evaluate("()=>{const f=structuredClone(window.layoutFixture);f.miningSession.shipRefinedTons=164;renderCargoMining(f)}")
            assert page.locator("#refinedBreakdown").is_hidden()
            page.evaluate("()=>renderCargoMining({schema:1,connected:false})")
            assert page.locator("#refinedBreakdown").is_hidden() and page.locator("#rate").inner_text()=="—"
        elif key=="bodyIntelligence":
            page.evaluate("()=>renderSurveyInstruments({schema:1,connected:false})")
            assert page.locator("#bodySignals").get_attribute("data-detected")=="false"
        elif key=="exobiology":
            page.evaluate("()=>renderSurveyInstruments({schema:1,connected:false})")
            assert page.locator("#bioSegments").is_hidden()
        else:
            page.evaluate("()=>renderCarrier({schema:1,connected:false})")
            assert page.locator("#progress").inner_text()=="—"
            assert page.locator("#route").get_attribute("data-qualified-route")=="false"
            assert page.locator("#bar").evaluate("e=>e.style.width")=="0%"
        assert not errors,(key,errors)
        page.close()
    print("Four actual Studio previews: 300/360/500px fit, qualified graphics and offline clearing passed.")

def check_mfd_shell(browser):
    """Real MFD geometry, explicit focus/return and saved placement authority."""
    page=browser.new_page(viewport={"width":390,"height":844},has_touch=True)
    page.set_default_timeout(8000)
    errors=[]
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    html=HTML.replace("pollState();setInterval(pollState,1000);",
        "window.mfdTest={fixture(next,report){state=next;dataReport=report;renderFlightLink(state)},layout(){return JSON.stringify(dataLayout)}};")
    page.route("**/*",lambda route:route.fulfill(content_type="text/html",body=html)
               if route.request.resource_type=="document" else route.abort())
    page.goto("http://localhost:43858/")
    page.evaluate("""()=>{
      document.querySelector("#pair").style.display="none";
      window.fetch=async()=>({ok:true,json:async()=>({ok:true})});
      const system={name:"NGC 2546 Sector UZ-G d10-16",address:"123"};
      window.mfdTest.fixture({connected:true,profile:"navigation",scout:{
        system,ship:{name:"Fixture long range ship",type:"Caspian Explorer"},
        navigation:{active:true,destination:"Diaba",nextSystem:"Next star",remainingTargets:12}}},
        {address:"123",name:system.name,status:"available",fetchedAt:Date.now()/1000,
         data:{...system,security:"High",population:12000000,updatedAt:new Date().toISOString(),
         factions:[],stations:[],bodies:[]}});
    }""")
    page.tap("#dataTabButton")
    assert page.locator("#dataTitleSystem").inner_text()=="SYSTEM DIRECTORY"
    assert page.locator("#dataAuto").inner_text()=="AUTO · ROUTE"
    assert page.locator("#dataAuto").get_attribute("aria-pressed")=="true"
    assert "ROUTE STATUS" in page.locator("#dataOps").inner_text()

    def geometry():
        return page.evaluate("""()=>{
          const g=document.querySelector('#dataGrid'),r=g.getBoundingClientRect();
          const panels=[...g.querySelectorAll(':scope>.data-panel')].filter(e=>getComputedStyle(e).display!=='none')
           .map(e=>{const b=e.getBoundingClientRect();return {id:e.id,left:b.left,right:b.right,top:b.top,bottom:b.bottom,
             header:e.querySelector('.data-panel-head').scrollWidth<=e.querySelector('.data-panel-head').clientWidth+1,
             actions:[...e.querySelectorAll('.data-panel-actions button')].filter(n=>getComputedStyle(n).display!=='none')
               .every(n=>{const z=n.getBoundingClientRect();return z.width>=44&&z.height>=44&&z.left>=b.left&&z.right<=b.right})}});
          return {mode:getComputedStyle(g).display,left:r.left,right:r.right,scrollWidth:g.scrollWidth,clientWidth:g.clientWidth,
             doc:document.documentElement.scrollWidth,panels};
        }""")
    screenshots=ROOT/"hud-profile-screenshots"
    screenshots.mkdir(exist_ok=True)
    original=page.evaluate("mfdTest.layout()")
    keys=["dataPanelSystem","dataPanelTarget","dataPanelContact","dataPanelOps"]
    for width,height in [(320,768),(390,844),(768,1024),(1024,768)]:
        page.set_viewport_size({"width":width,"height":height})
        g=geometry()
        assert g["scrollWidth"]<=g["clientWidth"]+1 and g["doc"]<=width+1,g
        assert all(p["header"] and p["actions"] for p in g["panels"]),g
        assert len(g["panels"])==4,g
        # Avoid mid-word wrapping in both directory and the manual task tabs.
        split=page.locator("#dataNativeSystem .data-section-tabs button,#dataShip,#dataExplore,#dataRoute,#dataCargo").evaluate_all(
            """els=>els.flatMap(e=>{const r=document.createRange();r.selectNodeContents(e);
            const lines=[...r.getClientRects()].filter(b=>b.width>0).length;
            return lines===1&&e.scrollWidth<=e.clientWidth+1?[]:[{id:e.id,lines,scroll:e.scrollWidth,width:e.clientWidth}]})""")
        assert not split,(width,split,g)
        if width<=620:
            assert g["mode"]=="flex",g
            assert page.locator("#dataTarget").evaluate("e=>getComputedStyle(e).overscrollBehaviorY")=="auto"
            assert page.locator("#dataNativeSystem").evaluate("e=>getComputedStyle(e).overscrollBehaviorY")=="auto"
            ordered=sorted(g["panels"],key=lambda p:p["top"])
            assert [p["id"] for p in ordered]==keys,g
            assert max(p["left"] for p in ordered)-min(p["left"] for p in ordered)<2,g
            assert all(b["top"]>=a["bottom"]-1 for a,b in zip(ordered,ordered[1:])),g
            # Sparse fixtures should not occupy an entire tall viewport.
            assert ordered[0]["bottom"]-ordered[0]["top"]<=320,g
        else:
            assert g["mode"]=="grid",g
            assert page.locator("#dataTarget").evaluate("e=>getComputedStyle(e).overscrollBehaviorY")=="contain"
            a,b,c,d=g["panels"]
            assert abs(a["top"]-b["top"])<2 and abs(c["top"]-d["top"])<2 and b["left"]>a["left"] and d["left"]>c["left"],g
        assert page.evaluate("mfdTest.layout()")==original
        page.screenshot(path=str(screenshots/f"mfd-shell-{width}.png"))

    page.set_viewport_size({"width":390,"height":844})
    page.locator("#dataExpandOps").scroll_into_view_if_needed()
    prior=page.locator("#dataGrid").evaluate("e=>e.scrollTop")
    assert prior>0
    page.tap("#dataExpandOps")
    assert page.locator("#dataExpandOps").inner_text()=="RETURN"
    assert page.locator("#dataExpandOps").get_attribute("aria-pressed")=="true"
    assert page.locator("#dataHideOps").is_hidden()
    assert [p["id"] for p in geometry()["panels"]]==["dataPanelOps"]
    assert page.locator("#dataGrid").evaluate("e=>e.scrollTop")==0
    page.tap("#dataExpandOps")
    assert page.locator("#dataExpandOps").inner_text()=="FOCUS"
    assert page.locator("#dataGrid").evaluate("e=>e.scrollTop")>=prior-2
    assert page.evaluate("mfdTest.layout()")==original
    # Explicit hide and primary selection still use the existing layout model.
    page.locator("#dataHideContact").scroll_into_view_if_needed()
    page.tap("#dataHideContact")
    page.tap("#dataLayoutOpen")
    page.select_option("#dataPrimary","Target")
    page.tap("#dataLayoutClose")
    assert page.locator("#dataPanelContact").is_hidden()
    g=geometry()
    assert sorted(g["panels"],key=lambda p:p["top"])[0]["id"]=="dataPanelTarget"
    custom=page.evaluate("mfdTest.layout()")
    page.set_viewport_size({"width":1024,"height":768})
    g=geometry()
    target=next(p for p in g["panels"] if p["id"]=="dataPanelTarget")
    system=next(p for p in g["panels"] if p["id"]=="dataPanelSystem")
    assert target["left"]<system["left"] and target["bottom"]>system["bottom"],g
    assert page.evaluate("mfdTest.layout()")==custom
    # The layout action names follow a module that has been reassigned.
    page.tap("#dataLayoutOpen")
    page.select_option("#dataModuleOps","materials")
    page.tap("#dataLayoutClose")
    assert "MATERIAL" in page.locator("#dataTitleOps").inner_text()
    assert "Material" in page.locator("#dataExpandOps").get_attribute("aria-label")
    assert "Material" in page.locator("#dataHideOps").get_attribute("aria-label")
    assert not errors,errors
    page.close()
    print("MFD shell: 320/390 phone stack, 768/1024 quadrants, 44px actions, auto mode, focus/return scroll, saved-order and dynamic module names passed.")

def check():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(has_touch=True)
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        # Supply just the document and the paired local command response. No network access.
        page.route("**/*", lambda route: route.fulfill(content_type="text/html",
                   body=HTML.replace("pollState();setInterval(pollState,1000);",
                                     "window.presentationTest={dataBody,dataStation,dataStateChips,setSourceFixture(next,report){state=next;dataReport=report},renderMaterials,renderTraders,renderOdyssey,refreshOdysseyFixture(){odysseyAttempt=0;return refreshOdyssey()},materialScopeTest(session,connected){state.scout.sessionId=session;state.connected=connected;materialAttempt=0;renderMaterials()}};")) if
                   route.request.resource_type == "document" else route.abort())
        page.goto("http://localhost:43858/")
        page.evaluate("""summary=>{
            document.querySelector("#pair").style.display="none";
            window.calls=[];
            window.fetch=async (path,options)=>{
                calls.push([path,JSON.parse(options.body).action]);
                return {ok:true,json:async()=>summary};
            }
        }""", SUMMARY)
        page.tap("#intelTabButton")
        page.wait_for_selector("#intelCheck11")
        for width, height in SIZES:
            page.set_viewport_size({"width": width, "height": height})
            metrics = page.evaluate("""() => ({
                viewport:[innerWidth,innerHeight],
                document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],
                outside:[...document.querySelectorAll('#intelTab button, #intelTab summary')].filter(e=>{
                    if (!e.getClientRects().length) return false;
                    const r=e.getBoundingClientRect();
                    return r.height<44 || r.left<0 || r.right>innerWidth+.5;
                }).map(e=>e.id||e.textContent)
            })""")
            assert metrics["document"][0]<=width and metrics["document"][1]<=height and not metrics["outside"], metrics
        page.tap("#intelCheck9 summary")
        page.tap("#intelResearch summary")
        page.tap("#intelRefresh")
        assert page.locator("#intelCheck9").evaluate("e=>e.open")
        assert page.locator("#intelResearch").evaluate("e=>e.open")
        page.tap("#intelExport")
        page.tap("#intelCancel")
        page.tap("#hudTabButton")
        assert page.locator("#intelTab").is_hidden() and page.locator("#hudTab").is_visible()
        assert page.evaluate("calls") == [["/api/intelligence", action] for action in
                                          ("status", "status", "export", "cancel")]
        # Source inspection uses precisely the report received on this controller.
        # Opening the diagnostic card must never trigger a provider refresh.
        page.evaluate("""()=>{
            const stamp=new Date(Date.now()-2*86400000).toISOString();
            const system={name:"Test system",address:"123"};
            window.presentationTest.setSourceFixture({connected:true,scout:{system}},
              {name:system.name,address:system.address,status:"available",source:"Spansh",
                fetchedAt:Date.now()/1000,data:{...system,population:6350000000,updatedAt:stamp,
                    bgsFields:{population:{source:"EliteHub Vault",updatedAt:stamp}},
                    stations:[{name:"Long station identifier for source checking",servicesSource:"Spansh + EDData",servicesUpdatedAt:stamp}],
                    bodies:[{name:"Test A",source:"Local Surveyor",updatedAt:stamp}],factions:[]}});
        }""")
        page.tap("#intelTabButton")
        assert page.locator("#intelDisplaySourceRows").is_hidden()
        calls_before=page.evaluate("calls.length")
        page.tap("#intelDisplaySources > summary")
        page.wait_for_selector("#intelDisplaySourceRows",state="visible")
        expect(page.locator("#intelDisplaySourceRows")).to_contain_text("Population")
        assert "EliteHub Vault" in page.locator("#intelDisplaySourceRows").inner_text()
        assert "Retrieved" in page.locator("#intelDisplaySourceRows").inner_text()
        page.tap("#intelDirectorySources > summary")
        expect(page.locator("#intelDirectorySourceRows")).to_contain_text("Spansh + EDData")
        assert "Local Surveyor" in page.locator("#intelDirectorySourceRows").inner_text()
        page.fill("#intelSourceFilter","test a")
        assert "Long station identifier" not in page.locator("#intelDirectorySourceRows").inner_text()
        assert "Test A" in page.locator("#intelDirectorySourceRows").inner_text()
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        assert page.evaluate("calls.length")==calls_before
        page.tap("#intelRefresh")
        assert page.locator("#intelDisplaySources").evaluate("e=>e.open")
        assert page.locator("#intelDirectorySources").evaluate("e=>e.open")
        assert page.locator("#intelSourceFilter").input_value()=="test a"
        page.tap("#hudTabButton")
        # Use the actual Data Display render functions, preserving game names and
        # raw data while qualifying compact row layout. The fixture is synthetic.
        for width in (320, 768, 1024):
            page.set_viewport_size({"width": width, "height": 768})
            result = page.evaluate("""width=>{
                const body={name:"wolf's little world",type:"high metal content body",
                    atmosphere:"thin carbon dioxide atmosphere",reserveLevel:"pristine",
                    rings:[{name:"wolf's little world A Ring",type:"metal rich"}],
                    signals:{"$PlanetaryMiningLocation_Name;":2},
                    updatedAt:"2026-12-25T22:42:09Z"};
                const station={name:"Station with a deliberately long identifier",
                    type:"planetary outpost",factionState:"civilLiberty",allegiance:"independent",
                    economies:[{name:"high tech",percent:77}],services:["blackmarket","refuel"],
                    updatedAt:"2026-12-25T16:42:09-06:00"};
                const saved=JSON.stringify([body,station]);
                const fixture=document.createElement("div");
                fixture.style.cssText="position:fixed;left:0;top:0;width:"+width+"px;padding:8px;z-index:99999;background:#132331;max-height:100vh;overflow:auto";
                const {dataBody,dataStation,dataStateChips}=window.presentationTest;
                fixture.innerHTML=dataBody(body)+dataStation(station,false)+dataStateChips({states:["civilLiberty","historic event"]});
                document.body.append(fixture);
                const result={text:fixture.innerText,unchanged:saved===JSON.stringify([body,station]),
                    over:fixture.scrollWidth>fixture.clientWidth,
                    rows:[...fixture.querySelectorAll(".data-row")].every(r=>getComputedStyle(r).display==="grid")};
                fixture.remove();
                return result;
            }""", width)
            for label in ("wolf's little world", "High Metal Content Body",
                          "Thin Carbon Dioxide Atmosphere", "Pristine", "Metal-Rich",
                          "Mining Locations", "Planetary Outpost", "Civil Liberty", "Independent",
                          "High Tech", "Black Market", "Historic Event"):
                assert label in result["text"], (label,result)
            assert "2026-12-25 22:42:09 UTC" not in result["text"], result
            assert result["unchanged"] and not result["over"] and result["rows"], result
        # Exercise the actual paired Materials module, including touch
        # categories, filter boxes, stable DOM, narrow/expanded geometry and
        # stale/different-session reply isolation. No live network.
        page.set_viewport_size({"width":1024,"height":768})
        page.evaluate("""()=>{
            let system={name:"Test system",address:"123"};
            window.presentationTest.setSourceFixture({connected:true,scout:{source:"standalone-scout-hud-compatibility",sessionId:"a".repeat(32),
                commander:"Synthetic",supportedCapabilities:["materialInventory"],system}},null);
            window.materialCalls=0;
            window.materialFixture={status:"ready",updatedAt:new Date().toISOString(),rows:[
              {key:"iron",name:"Iron",category:"raw",grade:1,count:30,capacity:300},
              {key:"carbon",name:"Carbon",category:"raw",grade:1,count:0,capacity:300},
              {key:"gridresistors",name:"Grid Resistors",category:"manufactured",grade:1,count:300,capacity:300},
              {key:"wake",name:"Datamined Wake Exceptions",category:"encoded",grade:5,count:50,capacity:100},
              {key:"new_part",name:"Uncatalogued Future Material",category:"manufactured",grade:null,count:2,capacity:null}
            ]};
            window.fetch=async (path,options)=>{
                if(path==="/api/material-inventory"){
                    materialCalls++;
                    return {ok:true,json:async()=>({ok:true,sessionId:"a".repeat(32),inventory:materialFixture})};
                }
                return {ok:true,json:async()=>({})};
            };
        }""")
        page.tap("#dataTabButton")
        page.tap("#dataLayoutOpen")
        page.select_option("#dataModuleOps","materials")
        page.tap("#dataLayoutClose")
        page.wait_for_selector("#materialRows .material-line")
        assert page.locator("#materialRows .material-line").count()==5
        assert page.locator("#materialSummary").inner_text()=="5 / 5 types · 1 full"
        page.tap("#dataExpandOps")
        page.tap("#materialCatRaw")
        assert page.locator("#materialRows .material-line").count()==2
        page.tap("#materialFilters summary")
        page.uncheck("#materialStockEmpty")
        assert page.locator("#materialRows .material-line").count()==1
        assert "Iron" in page.locator("#materialRows").inner_text()
        page.uncheck("#materialGrade1")
        assert "No materials match" in page.locator("#materialRows").inner_text()
        page.tap("#materialReset")
        page.tap("#materialFilters summary")
        page.fill("#materialSearch","grid")
        assert page.locator("#materialRows .material-line").count()==1
        assert "Grid Resistors" in page.locator("#materialRows").inner_text()
        assert "300 / 300" in page.locator("#materialRows").inner_text()
        page.evaluate("()=>{window.materialRowBefore=document.querySelector('#materialRows .material-line');window.presentationTest.renderMaterials()}")
        assert page.evaluate("materialRowBefore===document.querySelector('#materialRows .material-line')")
        assert page.locator("#materialSearch").input_value()=="grid"
        # Compare the new layout with the former count-width, three-pixel
        # bar in the same real row and viewport. No extra vertical row space.
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            geometry=page.evaluate("""()=>{
                const row=document.querySelector('#materialRows .material-line'),bar=row.querySelector('.material-stockbar');
                const size=()=>({height:row.getBoundingClientRect().height,bar:bar.getBoundingClientRect().width,
                    thickness:bar.getBoundingClientRect().height});
                const revised=size(),style=document.createElement('style');
                style.textContent='#dataNativeMaterials .material-line{grid-template-columns:minmax(0,1fr) auto;gap:6px}'+
                    '#dataNativeMaterials .material-line>div:first-child,#dataNativeMaterials .material-quantity{display:block}'+
                    '#dataNativeMaterials .material-stockbar{height:3px;width:100%;max-width:94px;margin:4px 0 0 auto}';
                document.head.append(style);const former=size();style.remove();
                return {revised,former};
            }""")
            assert geometry["revised"]["thickness"]==7,geometry
            assert geometry["revised"]["bar"]>geometry["former"]["bar"]+10, (width,geometry)
            assert geometry["revised"]["height"]<=geometry["former"]["height"]+1, (width,geometry)
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                document.querySelector('#dataNativeMaterials').scrollWidth<=document.querySelector('#dataNativeMaterials').clientWidth+1"""),(width,height)
        page.set_viewport_size({"width":1024,"height":768})
        page.evaluate("()=>{window.presentationTest.materialScopeTest('b'.repeat(32),true)}")
        assert page.locator("#materialRows .material-line").count()==0
        page.wait_for_function("document.querySelector('#materialStatus').textContent.includes('unavailable')")
        page.evaluate("()=>{window.presentationTest.materialScopeTest('b'.repeat(32),false)}")
        assert "Scout disconnected" in page.locator("#materialStatus").inner_text()
        page.tap("#hudTabButton")
        page.evaluate("()=>{window.materialCallsBefore=materialCalls;window.presentationTest.materialScopeTest('b'.repeat(32),true)}")
        assert page.evaluate("materialCalls===materialCallsBefore")
        print("Materials panel: category, grade/stock filters, search, capacity, stable DOM, responsive layout, scope and demand-only reads passed.")
        # Actual touch layout: independent trader module, no ambient provider
        # query, scope-safe explicit results and copy action.
        page.evaluate("""()=>{
            window.traderCalls=[]; window.copyCalls=[];
            window.fetch=async(path,options)=>{
                if(path==="/api/material-traders"){
                    const b=JSON.parse(options.body);traderCalls.push(b);
                    return {ok:true,json:async()=>({ok:true,...b,origin:"Test system",fetchedAt:Date.now()/1000,
                        matches:1,partial:false,rows:[{marketId:"987",station:"Synthetic Trader Station",system:"Diaba",
                         type:"Coriolis Starport",trader:b.kind,distance:3.5,arrival:1200,pad:"Large"}]})};
                }
                if(path==="/api/clipboard/system"){copyCalls.push(JSON.parse(options.body));return {ok:true,json:async()=>({ok:true,system:"Diaba"})}}
                return {ok:true,json:async()=>({})};
            };
        }""")
        page.tap("#dataTabButton")
        page.tap("#dataLayoutOpen")
        page.select_option("#dataModuleOps","traders")
        page.tap("#dataLayoutClose")
        assert page.evaluate("traderCalls.length")==0
        page.tap("#traderEncoded")
        page.check("#traderLarge")
        page.select_option("#traderRadius","250")
        page.tap("#traderSearch")
        page.wait_for_selector("#traderRows .trader-row")
        assert page.evaluate("traderCalls[0].kind==='Encoded' && traderCalls[0].pad==='large' && traderCalls[0].radius===250")
        assert "Synthetic Trader Station" in page.locator("#traderRows").inner_text()
        assert "3.5 Ly" in page.locator("#traderRows").inner_text()
        page.tap("#dataExpandOps")
        page.evaluate("()=>{window.traderNode=document.querySelector('#traderRows .trader-row');window.presentationTest.renderTraders()}")
        assert page.evaluate("traderNode===document.querySelector('#traderRows .trader-row')")
        assert page.evaluate("copyCalls.length")==0
        page.tap("#traderRows .trader-copy")
        page.wait_for_function("copyCalls.length===1")
        assert page.evaluate("copyCalls[0].system")== "Diaba"
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                document.querySelector('#dataNativeTraders').scrollWidth<=document.querySelector('#dataNativeTraders').clientWidth+1"""),(width,height)
        page.tap("#traderRaw")
        assert page.locator("#traderRows .trader-row").count()==0
        assert page.evaluate("traderCalls.length")==1
        print("Trader panel: touch filters, explicit lookup/copy, stable DOM and responsive geometry passed.")
        # Exchange preset on a paired touch display. The same qualified
        # inventory request serves both inventory and exchange. No trade API.
        page.set_viewport_size({"width":1024,"height":768})
        page.tap("#hudTabButton")
        page.evaluate("""()=>{
            window.presentationTest.setSourceFixture({connected:true,scout:{source:"standalone-scout-hud-compatibility",
                sessionId:"c".repeat(32),commander:"Synthetic",supportedCapabilities:["materialInventory"],
                system:{name:"Test system",address:"123"}}},null);
            window.exchangeCalls=[];
            window.exchangeInventory={status:"ready",updatedAt:new Date().toISOString(),rows:[
                {key:"carbon",name:"Carbon",category:"raw",grade:1,count:10,capacity:300},
                {key:"yttrium",name:"Yttrium",category:"raw",grade:4,count:50,capacity:150},
                {key:"niobium",name:"Niobium",category:"raw",grade:3,count:150,capacity:200},
                {key:"iron",name:"Iron",category:"raw",grade:1,count:300,capacity:300},
                {key:"unknown",name:"Uncatalogued Material",category:"raw",grade:1,count:300,capacity:300}
            ]};
            window.fetch=async(path,options)=>{
                exchangeCalls.push(path);
                if(path==="/api/material-inventory")return {ok:true,json:async()=>({ok:true,sessionId:"c".repeat(32),inventory:exchangeInventory})};
                return {ok:true,json:async()=>({})};
            };
        }""")
        page.tap("#dataTabButton")
        page.tap("#dataLayoutOpen")
        page.select_option("#dataProfileSelect", label="Material Exchange (preset)")
        page.tap("#dataProfileLoad")
        page.tap("#dataLayoutClose")
        page.wait_for_function("document.querySelector('#exchangeTarget option[value=carbon]')!==null")
        assert "Uncatalogued" not in page.locator("#exchangeTarget").inner_text()
        assert page.evaluate("exchangeCalls.filter(p=>p==='/api/material-inventory').length") == 1
        page.tap("#dataExpandOps")
        page.select_option("#exchangeTarget","carbon")
        page.fill("#exchangeGoal","50")
        page.wait_for_selector("#exchangePreview .exchange-card")
        assert page.locator("#exchangePreview .exchange-give").inner_text()=="2"
        assert page.locator("#exchangePreview .exchange-receive").inner_text()=="54"
        assert "Minimum reserve 38" in page.locator("#exchangePreview").inner_text()
        page.select_option("#exchangeSource","niobium")
        assert page.locator("#exchangePreview .exchange-give").inner_text()=="5"
        page.evaluate("()=>{window.exchangeNode=document.querySelector('#exchangePreview .exchange-card');window.presentationTest.renderMaterials()}")
        assert page.evaluate("exchangeNode===document.querySelector('#exchangePreview .exchange-card')")
        assert page.locator("#exchangeGoal").input_value()=="50"
        page.select_option("#exchangeReserve","50")
        page.tap("#exchangeFill")
        assert page.locator("#exchangeGoal").input_value()=="300"
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                document.querySelector('#dataNativeExchange').scrollWidth<=document.querySelector('#dataNativeExchange').clientWidth+1"""),(width,height)
        assert page.evaluate("exchangeCalls.every(p=>!p.startsWith('/api/material-traders')&&!p.startsWith('/api/clipboard/'))")
        page.evaluate("()=>window.presentationTest.materialScopeTest('c'.repeat(32),false)")
        assert page.locator("#exchangePreview .exchange-card").count()==0
        assert "Scout disconnected" in page.locator("#exchangeStatus").inner_text()
        print("Exchange preset: touch selection, live preview, source reserve, shared read, stable DOM and narrow geometry passed.")
        # Odyssey module: touch categories, independent inventory locations,
        # no invented totals and a stable compact layout.
        page.set_viewport_size({"width":1024,"height":768})
        page.tap("#hudTabButton")
        page.evaluate("""()=>{
            const stamp=new Date().toISOString();
            window.presentationTest.setSourceFixture({connected:true,scout:{source:"standalone-scout-hud-compatibility",
                sessionId:"d".repeat(32),commander:"Synthetic",supportedCapabilities:["odysseyInventory"],
                system:{name:"Test system",address:"123"}}},null);
            window.odysseyFixture={locker:{status:"ready",updatedAt:stamp},backpack:{status:"ready",updatedAt:stamp},rows:[
                {key:"graphene",name:"Graphene",category:"asset",locker:8,backpack:2,lockerMission:0,backpackMission:0},
                {key:"mission",name:"Mission Data",category:"data",locker:0,backpack:0,lockerMission:3,backpackMission:0},
                {key:"healthpack",name:"Medkit",category:"consumable",locker:1,backpack:2,lockerMission:0,backpackMission:0},
                {key:"empty",name:"Empty Good",category:"good",locker:0,backpack:0,lockerMission:0,backpackMission:0}]};
            window.odysseyCalls=0;
            window.fetch=async(path)=>{
                if(path==="/api/odyssey-inventory"){odysseyCalls++;return {ok:true,json:async()=>({ok:true,sessionId:"d".repeat(32),inventory:odysseyFixture})}}
                return {ok:true,json:async()=>({})};
            };
        }""")
        page.tap("#dataTabButton")
        page.tap("#dataLayoutOpen")
        page.select_option("#dataProfileSelect", label="Odyssey Materials (preset)")
        page.tap("#dataProfileLoad")
        page.tap("#dataLayoutClose")
        page.wait_for_selector("#odysseyRows .odyssey-line strong")
        assert page.locator("#odysseyRows .odyssey-line strong").count()==3
        assert "+3 mission" in page.locator("#odysseyRows").inner_text()
        page.tap("#dataExpandOps")
        page.tap("#odysseyCatAssets")
        assert page.locator("#odysseyRows .odyssey-line strong").count()==1
        assert page.locator("#odysseyRows .odyssey-line strong").inner_text()=="Graphene"
        page.tap("#odysseyReset")
        page.check("#odysseyEmpty")
        assert page.locator("#odysseyRows .odyssey-line strong").count()==4
        page.fill("#odysseySearch","graph")
        assert page.locator("#odysseyRows .odyssey-line strong").count()==1
        page.evaluate("()=>{window.odyRow=document.querySelector('#odysseyRows .odyssey-line strong');window.presentationTest.renderOdyssey()}")
        assert page.evaluate("odyRow===document.querySelector('#odysseyRows .odyssey-line strong')")
        for width,height in [(320,768),*SIZES]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                document.querySelector('#dataNativeOdyssey').scrollWidth<=document.querySelector('#dataNativeOdyssey').clientWidth+1"""),(width,height)
        page.evaluate("()=>{odysseyFixture.backpack.status='review';window.presentationTest.refreshOdysseyFixture()}")
        page.wait_for_function("document.querySelector('#odysseyStatus').textContent.includes('last confirmed')")
        assert "—" in page.locator("#odysseyRows").inner_text()
        print("Odyssey preset: touch filters, independent stock, stable DOM, responsive geometry and review clearing passed.")
        assert not errors, errors
        check_overlay_layout(browser)
        check_mfd_shell(browser)
        browser.close()
        print("Synthetic tablet orientations, touch targets, local actions and disclosure state passed")


if __name__ == "__main__":
    check()

