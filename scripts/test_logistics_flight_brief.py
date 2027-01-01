"""Offline wire, owner, observation and optional Chromium clipboard/UI qualification."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import argparse
import json
import os
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from logistics_brief import LogisticsWorkspace,parse_brief,MAX_TOTAL,MAX_BYTES,MAX_AGE
from logistics_brief import observed_cargo
from command_deck_actions import dispatch,encode_action,decode_action
from command_deck_model import frame,encode
from desktop import Desktop

NOW=datetime.now(timezone.utc)
def iso(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00","Z")

def example():
    return {"kind":"mongrel-logistics-flight-brief","version":1,"source":"confirmed-local-plan",
            "copiedAt":iso(NOW),"mode":"direct","stage":"acquisition","title":"Example supply plan",
            "origin":"Diaba / market","destination":"Synthetic destination","carrier":"",
            "plannedHold":150,"stageTotal":350,"loads":3,
            "rows":[{"commodity":"Platinum","tons":250},{"commodity":"Gold","tons":100}],
            "firstLoad":[{"commodity":"Platinum","tons":150}]}

def pickup_example():
    rows=[{"commodity":"Platinum","tons":90},{"commodity":"Gold","tons":60}]
    return {**example(),"version":2,"source":"selected-pickup-plan","title":"Pickup loads 2–4 of 5 (one per trip)",
            "origin":"Alpha / A","destination":"Hub","stageTotal":150,"loads":1,"rows":rows,"firstLoad":rows,
            "pickup":{"first":2,"last":4,"operationLoads":5,"ordered":True,"stops":[
                {"station":"Alpha","system":"A","rows":[{"commodity":"Platinum","tons":40},{"commodity":"Gold","tons":60}]},
                {"station":"Beta","system":"B","rows":[{"commodity":"Platinum","tons":50}]}]}}

def snapshot(now=NOW):
    return {"status":"observed","unread":False,"hudCompatibilityReady":True,
            "observation":{"commander":"Synthetic Commander","system":"Synthetic System","timestamp":iso(now),
                           "shutdown_observed":False,"game_version":"4.0","game_mode":"Open"},
            "dashboard":{"status":"observed","timestamp":iso(now),"Flags":1<<24,"Flags2":0,"cargo":230},
            "hudObservation":{"loadAt":iso(now-timedelta(minutes=10)),"dashboardInvalidatedAt":iso(now-timedelta(minutes=10)),
                              "shipLinkContext":None},
            "inventory":{"ship":{"shipId":1,"source":"Loadout","timestamp":iso(now-timedelta(minutes=9)),"CargoCapacity":300},
                         "cargo":{"source":"journal","timestamp":iso(now-timedelta(minutes=2)),"count":230,"items":[
                             {"name":"$Platinum_Name;","count":80,"stolen":0},
                             {"name":"platinum","count":20,"missionId":123,"stolen":0},
                             {"name":"platinum","count":20,"stolen":10},
                             {"name":"gold","count":100,"stolen":40},
                             {"name":"drones","count":10,"stolen":0}]},
                         "cargoAwaitingSidecar":False,"inSrv":False}}

class FlightBriefTests(unittest.TestCase):
    def test_wire(self):
        good=example(); self.assertEqual(parse_brief(json.dumps(good),NOW),good)
        many={**good,"plannedHold":1,"stageTotal":MAX_TOTAL,"loads":MAX_TOTAL,
              "rows":[{"commodity":"Gold","tons":MAX_TOTAL}],"firstLoad":[{"commodity":"Gold","tons":1}]}
        self.assertEqual(parse_brief(json.dumps(many),NOW),many)
        for change in [
            {"version":True},{"version":2},{"stage":"loading"},{"mode":[]},{"copiedAt":"2026-02-30T00:00:00.000Z"},
            {"source":"journal"},{"plannedHold":1.5},{"plannedHold":True},{"plannedHold":0},{"stageTotal":351},
            {"loads":2},{"carrier":"Unexpected"},{"title":"a\x00b"},{"origin":"https://example.com"},
            {"destination":"C:\\Private"},{"title":"a\u202eb"},{"title":"<b>unsafe</b>"},{"token":"PRIVATE"},
            {"copiedAt":iso(NOW+timedelta(minutes=6))},{"copiedAt":iso(NOW-timedelta(seconds=MAX_AGE+1))},
            {"firstLoad":[{"commodity":"Platinum","tons":149}]},
            {"firstLoad":[{"commodity":"Other","tons":150}]},
            {"firstLoad":[{"commodity":"Platinum","tons":101},{"commodity":"Platinum","tons":49}]},
            {"rows":[{"commodity":"Limpets","tons":250},{"commodity":"Drones","tons":100}]},
            {"rows":[{"commodity":"Platinum","tons":250,"missionId":123},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":"Platínüm","tons":250},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":"Platinum","tons":True},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":str(i),"tons":1} for i in range(21)]}
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_brief(json.dumps({**good,**change}),NOW)
        for raw in ['{"version":1,"version":1}',json.dumps(good).replace('"commodity": "Platinum"','"commodity":"Platinum","commodity":"Platinum"',1),
                    " "*MAX_BYTES+"{}", "["*1200+"]"*1200, "NaN", "\ud800", "not JSON"]:
            with self.assertRaises(ValueError):parse_brief(raw,NOW)

    def test_pickup_load(self):
        good=pickup_example()
        self.assertEqual(parse_brief(json.dumps(good),NOW),good)
        for mutate in [
            lambda d:d.update(version=1), lambda d:d.update(source="confirmed-local-plan"),
            lambda d:d.update(origin="Another supplier"),lambda d:d.update(destination=""),
            lambda d:d["pickup"].update(last=6),lambda d:d["pickup"].update(ordered=1),
            lambda d:d["pickup"]["stops"][1].update(station="Alpha",system="A"),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(tons=49),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(commodity="platinum"),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(tons=True),
            lambda d:d["pickup"]["stops"][1].update(station="https://example.com"),
            lambda d:d["pickup"]["stops"][0]["rows"][0].update(price=5),
            lambda d:d["pickup"].update(stops=[]),
        ]:
            trial=deepcopy(good);mutate(trial)
            with self.assertRaises(ValueError):parse_brief(json.dumps(trial),NOW)
        ws=LogisticsWorkspace(lambda:NOW);s=snapshot()
        self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps(good)))
        self.assertIsNone(ws.hud_view(s,1,1))
        self.assertTrue(ws.request("logistics_apply",s,1,1,lambda:None))
        projected=ws.hud_view(s,1,1)
        self.assertEqual(projected["version"],1)
        self.assertEqual(projected["origin"],"First pickup: Alpha / A")
        self.assertEqual(projected["firstLoadTotal"],150)
        self.assertEqual(projected["stageTotal"],150)
        self.assertNotIn("pickup",projected)
        self.assertEqual(ws.view(s,1,1)["brief"]["pickup"],good["pickup"])
        self.assertIsNone(ws.hud_view(None,1,None))

    def test_cargo_observation(self):
        s=snapshot(); brief=example()
        actual=observed_cargo(s,brief,NOW)
        self.assertEqual((actual["used"],actual["capacity"],actual["free"]),(230,300,70))
        self.assertEqual(actual["rows"][0],{"commodity":"Platinum","physical":120,"missionTaggedLegal":20,"stolen":10,"legalUntagged":90})
        self.assertEqual(actual["rows"][1]["legalUntagged"],60)
        self.assertNotIn("missionId",json.dumps(actual))
        for mutate in [
            lambda a:a["inventory"].update(cargoAwaitingSidecar=True),
            lambda a:a["inventory"].update(inSrv=True),
            lambda a:a["hudObservation"].update(shipLinkContext="on_foot"),
            lambda a:a["dashboard"].update(Flags=(1<<26)),
            lambda a:a["dashboard"].update(Flags2=2),
            lambda a:a["dashboard"].update(Flags2=None),
            lambda a:a["dashboard"].update(status="changing"),
            lambda a:a["dashboard"].update(timestamp=iso(NOW-timedelta(seconds=31))),
            lambda a:a["dashboard"].update(cargo=229),
            lambda a:a["inventory"]["cargo"].update(count=229),
            lambda a:a["inventory"]["ship"].update(shipId=None),
            lambda a:a["inventory"]["cargo"].update(timestamp=iso(NOW-timedelta(minutes=11))),
            lambda a:a["inventory"]["cargo"]["items"][0].update(stolen=81),
            lambda a:a["inventory"]["cargo"]["items"][0].update(missionId=True),
            lambda a:a["observation"].update(shutdown_observed=True),
            lambda a:a.update(unread=True),lambda a:a.update(hudCompatibilityReady=False),
            lambda a:a["inventory"].update(cargo=None)
        ]:
            trial=deepcopy(s);mutate(trial)
            result=observed_cargo(trial,brief,NOW)
            self.assertNotEqual(result["status"],"observed");self.assertNotIn("rows",result)
        empty=deepcopy(s);empty["inventory"]["cargo"].update(count=0,items=[]);empty["dashboard"]["cargo"]=0
        result=observed_cargo(empty,brief,NOW)
        self.assertEqual(result["status"],"observed");self.assertEqual(result["rows"][0]["physical"],0)
        self.assertEqual(result["free"],300)

    def test_workspace(self):
        clock=[NOW]; ws=LogisticsWorkspace(lambda:clock[0]); s=snapshot()
        calls=[]
        def clipboard():
            calls.append(1);return json.dumps(example())
        self.assertTrue(ws.view(s,1,1)["canImport"]);self.assertEqual(calls,[])
        self.assertFalse(ws.request("logistics_apply",s,1,1,clipboard));self.assertEqual(calls,[])
        self.assertFalse(ws.request("logistics_preview",None,1,None,clipboard));self.assertEqual(calls,[])
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard));self.assertEqual(calls,[1])
        v=ws.view(s,1,1);self.assertTrue(v["preview"]);self.assertFalse(v["hasActive"]);self.assertEqual(v["observation"]["status"],"preview")
        self.assertTrue(ws.request("logistics_apply",s,1,1,clipboard));self.assertEqual(calls,[1])
        v=ws.view(s,1,1);self.assertTrue(v["hasActive"]);self.assertEqual(v["observation"]["status"],"observed")
        # Rejected or cancelled replacements do not alter the active plan.
        self.assertFalse(ws.request("logistics_preview",s,1,1,lambda:"not JSON"));self.assertEqual(ws.active,example())
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard))
        self.assertTrue(ws.request("logistics_cancel",s,1,1,clipboard));self.assertEqual(ws.active,example())
        self.assertNotIn("brief",ws.view(None,1,None));self.assertTrue(ws.view(s,1,1)["hasActive"])
        self.assertNotIn("brief",ws.view(s,1,7));self.assertEqual(ws.view(s,1,1)["brief"],example())
        clock[0]=NOW+timedelta(seconds=MAX_AGE+1)
        self.assertTrue(ws.view(s,1,1)["stale"]);self.assertNotIn("rows",ws.view(s,1,1)["observation"])
        clock[0]=NOW
        other=deepcopy(s);other["observation"]["commander"]="Different";other["unread"]=True
        self.assertFalse(ws.view(other,1,1)["hasActive"]);self.assertNotIn("brief",ws.view(s,1,1))
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard));self.assertTrue(ws.request("logistics_apply",s,1,1,clipboard))
        self.assertFalse(ws.view(None,2,None)["hasActive"])
        self.assertTrue(ws.request("logistics_preview",s,2,1,clipboard))
        self.assertTrue(ws.request("logistics_clear",None,2,None,clipboard));self.assertFalse(ws.view(s,2,1)["hasPreview"])
        self.assertEqual(len(calls),4) # only explicit qualified previews

    def test_native_action_and_frame(self):
        s=snapshot();clip=[]
        fake=SimpleNamespace(closed=False,command_deck_preview=object(),generation=1,last_snapshot=s,last_poll_at=NOW,
              root=SimpleNamespace(clipboard_get=lambda:(clip.append("read"),json.dumps(example()))[1]))
        fake.logistics_state=lambda:Desktop.logistics_state(fake)
        fake.request_logistics_brief=lambda action:Desktop.request_logistics_brief(fake,action)
        for action in ("logistics_preview","logistics_apply","logistics_cancel","logistics_clear"):
            self.assertEqual(decode_action(encode_action(action)),action)
        self.assertTrue(dispatch(fake,"logistics_preview"));self.assertTrue(dispatch(fake,"logistics_apply"))
        self.assertEqual(clip,["read"])
        v=Desktop.logistics_view(fake);self.assertTrue(v["hasActive"])
        result=frame(s,None,age=1,logistics=v)
        encoded=encode(result)
        self.assertIn(b'Example supply plan',encoded);self.assertNotIn(b'"missionId"',encoded)
        old=frame(s,None,age=7,logistics=v)
        self.assertNotIn("brief",old["logistics"])
        limited=frame(s,None,age=1,logistics={**v,"test":"x"*70000})
        self.assertEqual(limited["logistics"]["status"],"frame_limit");self.assertNotIn("test",limited["logistics"])
        self.assertTrue(dispatch(fake,"logistics_clear"));self.assertEqual(clip,["read"])

def browser_test():
    from playwright.sync_api import sync_playwright,expect
    with sync_playwright() as pw:
        executable=os.environ.get("MONGREL_CHROMIUM")
        opts={"executable_path":executable} if executable else {}
        browser=pw.chromium.launch(**opts)
        web=browser.new_page(viewport={"width":1100,"height":900})
        errors=[]
        web.on("pageerror",lambda e:errors.append(str(e)))
        markup=(ROOT/"member/index.html").read_text(encoding="utf-8")
        start=markup.index('<details class="wmm-workspace" id="multi-commodity-operation"')
        end=markup.index("</details>",start)+len("</details>")
        actual_form=markup[start:end].replace("<details ","<details open ",1)
        web.set_content('<div id="logistics-command-center"><input data-hauling-capacity value="150"></div>'+actual_form)
        web.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}})")
        web.add_script_tag(path=str(ROOT/"js/multi-commodity-operation.js"))
        web.evaluate("MongrelMultiCommodityOperation.connect(document.getElementById('multi-commodity-operation'))")
        row=web.locator("[data-operation-row-form]")
        for commodity,target,origin,prio in [("Platinum",300,50,"high"),("Gold",100,0,"normal")]:
            for field,value in [("commodity",commodity),("target",str(target)),("origin",str(origin)),("aboard","0"),("staged","0"),("delivered","0")]:
                row.locator('[name="'+field+'"]').fill(value)
            row.locator('[name=priority]').select_option(prio)
            row.locator('[data-operation-save]').click()
        web.locator("#operation-context-form [name=title]").fill("Example supply plan")
        web.locator("#operation-context-form [name=origin]").fill("Diaba / market")
        web.locator("#operation-context-form [name=destination]").fill("Synthetic destination")
        expect(web.locator("[data-operation-copy-brief]")).to_be_hidden()
        web.locator('[name=confirmed]').check()
        expect(web.locator("[data-operation-copy-brief]")).to_be_visible()
        web.locator("[data-operation-copy]").click()
        expect(web.locator("[data-operation-copy-status]")).to_have_text("Stage manifest copied.")
        assert web.evaluate("window.copied").startswith("Multi-commodity operation")
        web.locator("[data-operation-copy-brief]").click()
        expect(web.locator("[data-operation-copy-status]")).to_contain_text("Scout flight brief copied")
        copied=web.evaluate("window.copied");brief=parse_brief(copied)
        assert brief["stageTotal"]==350 and brief["firstLoad"]==[{"commodity":"Platinum","tons":150}]
        web.locator('[name=confirmed]').uncheck()
        expect(web.locator("[data-operation-copy-brief]")).to_be_hidden()
        assert not errors,errors
        web.add_script_tag(path=str(ROOT/"js/mixed-pickup-itinerary.js"))
        pickup=web.evaluate("""() => {
          const items=(commodity,tons)=>[{rowId:commodity,commodity,tons,supply:tons,price:1,priority:'normal'}];
          const p={assigned:150,cost:150n,suppliers:[
            {id:'a',station:'Alpha',system:'A',tons:100,items:items('Platinum',100)},
            {id:'b',station:'Beta',system:'B',tons:50,items:items('Gold',50)}]};
          const r=MongrelMixedPickupItinerary.plan(p,150,{name:'Hub'},'loads');
          return JSON.stringify(MongrelMixedPickupItinerary.pickupBrief(r,r.chosen.batches[0]));
        }""")
        assert parse_brief(pickup)["stageTotal"]==150
        web.close()
        # Actual Command Deck HTML, owner-generated frames and fixed request
        # actions; no cloud or external process. Only preview reads clipboard.
        for width in (1300,780,550):
            deck=browser.new_page(viewport={"width":width,"height":800},reduced_motion="reduce")
            deck.on("pageerror",lambda e:errors.append(str(e)))
            deck.goto((ROOT/"standalone/scout/command_deck.html").resolve().as_uri())
            s=snapshot(datetime.now(timezone.utc));workspace=LogisticsWorkspace()
            deck.evaluate("window.actions=[];window.pywebview={api:{request:async a=>{window.actions.push(a);return true},ready:async()=>true}}")
            def send(snap=s,age=1):
                data=frame(snap,None,age=age,logistics=workspace.view(snap,1,age))
                deck.evaluate("(data)=>window.renderScout(data)",data)
            def action(button,name):
                deck.locator("#logistics-"+button).click()
                assert deck.evaluate("window.actions.at(-1)")==name
                workspace.request(name,s,1,1,lambda:copied)
                send()
            send();deck.get_by_role("button",name="Logistics",exact=True).click()
            expect(deck.locator("#deck-protected-note")).to_be_hidden()
            expect(deck.locator("#logistics-state")).to_have_text("Ready to preview")
            action("preview","logistics_preview")
            expect(deck.locator("#logistics-plan-status")).to_have_text("Preview only")
            expect(deck.locator("#logistics-hold-status")).to_have_text("Apply to compare")
            action("apply","logistics_apply")
            expect(deck.locator("#logistics-plan-status")).to_have_text("Active advisory plan")
            expect(deck.locator("#logistics-hold-status")).to_have_text("Matching ship observation")
            expect(deck.locator("#logistics-rows tr").first).to_contain_text("120")
            expect(deck.locator("#logistics-hold-note")).to_contain_text("80 t")
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            out=os.environ.get("MONGREL_LOGISTICS_SCREENSHOTS")
            if out:Path(out).mkdir(parents=True,exist_ok=True);deck.screenshot(path=str(Path(out)/f"logistics-{width}.png"),full_page=True)
            trial=deepcopy(s);trial["inventory"]["cargoAwaitingSidecar"]=True
            send(trial);expect(deck.locator("#logistics-hold-status")).to_have_text("Waiting for cargo sidecar")
            expect(deck.locator("#logistics-rows tr").first.locator("td").nth(3)).to_have_text("—")
            send(None,None);expect(deck.locator("#logistics-plan")).to_be_hidden()
            send();expect(deck.locator("#logistics-plan")).to_be_visible()
            # Previewing a second plan does not replace the active HUD projection.
            assert workspace.request("logistics_preview",s,1,1,lambda:pickup)
            send();expect(deck.locator("#logistics-pickup-stops")).to_contain_text("Alpha")
            expect(deck.locator("#logistics-pickup-stops")).to_contain_text("Gold · 50 t")
            expect(deck.locator("#logistics-pickup-heading")).to_have_text("Pickup grouping — order not optimized")
            action("apply","logistics_apply")
            expect(deck.locator("#logistics-plan-metrics")).to_contain_text("Quantity per trip")
            expect(deck.locator("#logistics-path")).to_contain_text("Return / unload system")
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            action("clear","logistics_clear");expect(deck.locator("#logistics-plan")).to_be_hidden()
            expect(deck.locator("#logistics-pickups")).to_be_hidden()
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            deck.close()
        browser.close()
        assert not errors,errors
    print("PASS: actual website export + Scout clipboard preview, acceptance, observation, stale and responsive UI.")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--browser",action="store_true");args=parser.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(FlightBriefTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():sys.exit(1)
    if args.browser:browser_test()
