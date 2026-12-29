"""Chromium interaction smoke for the local Scout personal bookmark map."""
import argparse
from copy import deepcopy
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
HTML=ROOT/"standalone/scout/command_deck.html"

def fixture():
    origin={"name":"Verified origin","coordinates":[0,0,0],"starClass":"G","arrival":"Location"}
    nearby={"name":"Nearby system","coordinates":[5,2,3],"starClass":"K","arrival":"Location","historical":True}
    remote={"name":"Remote system","coordinates":[15000,10,20],"starClass":"","count":1,"favorite":True}
    personal={"status":"ready","query":"","page":0,"total":12,"matched":12,"mapped":11,"moreNearby":False,
              "rows":[{"name":"Canyon <literal>","system":remote["name"],"body":"Remote system A 1","category":"Scenic","favorite":True,"coordinates":remote["coordinates"]},
                      {"name":"Manual bookmark","system":"Unvisited system","body":"","category":"Mining","favorite":False,"coordinates":None}],
              "points":[{"name":nearby["name"],"coordinates":nearby["coordinates"],"count":2,"favorite":True}]}
    browser={"scope":"a"*32,"sequence":0,"query":"","rows":[nearby],"more":False,"bookmarks":{"home":origin},"result":None,"personal":personal}
    return {"schema":1,"mode":"read-only-preview","commander":"Pilot","ship":"Scout ship",
            "system":origin["name"],"health":"SESSION OBSERVED","tone":"good",
            "navigationMap":{"status":"local","current":origin,"trail":[origin],"nearby":[nearby],
                             "route":[],"historyStatus":"ready","browser":browser}}

def run(browser,screenshot=None):
    page=browser.new_page(viewport={"width":1250,"height":800},reduced_motion="reduce")
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(HTML.as_uri())
    page.evaluate("""() => {window.requests=[];window.pywebview={api:{
        ready:async()=>true,request:async x=>{requests.push(x);return true},
        map_request:async x=>{requests.push(x);return true}
    }};window.dispatchEvent(new Event("pywebviewready"));}""")
    model=fixture()
    def render():
        page.evaluate("m=>window.renderScout(m)",model)
    render()
    page.locator("#navmap-browser summary").click()
    expect(page.locator("#navmap-personal-results button")).to_have_count(2)
    expect(page.locator("#navmap-personal-results button").nth(0)).to_contain_text("Canyon <literal>")
    expect(page.locator("#navmap-personal-results button").nth(1)).to_be_disabled()
    expect(page.locator("#navmap-chart [data-personal-bookmark]")).to_have_count(1)
    expect(page.locator("#navmap-chart [data-bookmark=home]")).to_have_count(1)
    if screenshot:page.screenshot(path=screenshot,full_page=True,animations="disabled")
    # Remote body centers on its system, not on an invented body coordinate.
    page.locator("#navmap-personal-results button").nth(0).click()
    expect(page.locator("#navmap-caption")).to_contain_text("Centered on Remote system")
    expect(page.locator("#navmap-selected")).to_have_text("Remote system")
    expect(page.locator("#navmap-personal-save")).to_be_disabled()
    page.locator("#navmap-ship").click()
    expect(page.locator("#navmap-selected")).to_have_text("Verified origin")
    # Explicit save is a confirmed typed map request, never a route activation.
    page.locator("#navmap-personal-save").click()
    request=page.evaluate("requests.at(-1)")
    assert request["kind"]=="personal_save" and request["name"]=="Verified origin"
    assert request["coordinates"]==[0,0,0] and request["scope"]=="a"*32
    model["navigationMap"]["browser"].update(sequence=request["sequence"],result="saved_personal")
    render()
    expect(page.locator("#navmap-personal-status")).to_contain_text("System saved")
    page.locator("#navmap-personal-query").fill("Canyon")
    page.locator("#navmap-personal-search").click()
    request=page.evaluate("requests.at(-1)")
    assert request["kind"]=="personal_search" and request["query"]=="Canyon"
    model["navigationMap"]["browser"].update(sequence=request["sequence"],result="ok")
    model["navigationMap"]["browser"]["personal"].update(query="Canyon",matched=1,
        rows=model["navigationMap"]["browser"]["personal"]["rows"][:1])
    render()
    expect(page.locator("#navmap-personal-results button")).to_have_count(1)
    expect(page.locator("#navmap-personal-next")).to_be_disabled()
    # Bounded paging is owned by Scout; the browser requests only the page index.
    model["navigationMap"]["browser"]["personal"].update(matched=12,query="")
    render()
    page.locator("#navmap-personal-next").click()
    request=page.evaluate("requests.at(-1)")
    assert request["kind"]=="personal_page" and request["page"]==1
    model["navigationMap"]["browser"].update(sequence=request["sequence"],result="ok")
    model["navigationMap"]["browser"]["personal"].update(page=1)
    render()
    expect(page.locator("#navmap-personal-prev")).to_be_enabled()
    page.locator("#navmap-personal-manage").click()
    assert page.evaluate("requests.at(-1)")=="personal_bookmarks"
    # The squad layer is separate, opt-in, and does not authorize local writes.
    page.locator("#navmap-squad-query").fill("Canyon")
    page.locator("#navmap-squad-search").click()
    request=page.evaluate("requests.at(-1)")
    assert request["kind"]=="squad_search" and request["query"]=="Canyon"
    assert set(request)=={"kind","scope","sequence","query"}
    squad={"status":"ready","query":"Canyon","page":0,"more":True,"rows":[
        {"name":"Shared near","system":"Squad nearby","body":"","category":"Scenic","coordinates":[4,1,2]},
        {"name":"Shared distant","system":"Squad far","body":"Squad far A 1","category":"Mining","coordinates":[20000,3,4]},
        {"name":"Shared manual","system":"Unknown","body":"","category":"Scenic","coordinates":None}]}
    model["navigationMap"]["browser"].update(sequence=request["sequence"],result="ok",squad=squad)
    render()
    expect(page.locator("#navmap-chart [data-squad-bookmark]")).to_have_count(1)
    expect(page.locator("#navmap-squad-results button")).to_have_count(3)
    expect(page.locator("#navmap-squad-results button").nth(2)).to_be_disabled()
    page.locator("#navmap-squad-results button").nth(1).click()
    expect(page.locator("#navmap-selected")).to_have_text("Squad far")
    expect(page.locator("#navmap-selected-meta")).to_contain_text("Squad bookmark · reported")
    expect(page.locator("#navmap-set-home")).to_be_disabled()
    expect(page.locator("#navmap-personal-save")).to_be_disabled()
    page.locator("#navmap-squad-next").click()
    request=page.evaluate("requests.at(-1)")
    assert request["kind"]=="squad_next" and set(request)=={"kind","scope","sequence"}
    model["navigationMap"]["browser"].update(sequence=request["sequence"],result="ok",squad={"status":"expired"})
    render()
    expect(page.locator("#navmap-squad-results button")).to_have_count(0)
    expect(page.locator("#navmap-chart [data-squad-bookmark]")).to_have_count(0)
    expect(page.locator("#navmap-squad-status")).to_contain_text("expired")
    # A new owner/scope cannot retain an old personal selection, query or rows.
    model["commander"]="Different pilot"
    model["navigationMap"]["browser"].update(scope="b"*32,sequence=0,result=None)
    model["navigationMap"]["browser"]["personal"].update(query="",page=0,total=0,matched=0,mapped=0,rows=[],points=[])
    render()
    expect(page.locator("#navmap-personal-query")).to_have_value("")
    expect(page.locator("#navmap-personal-results button")).to_have_count(0)
    expect(page.locator("#navmap-chart [data-personal-bookmark]")).to_have_count(0)
    model["navigationMap"]={"status":"unavailable","current":None}
    render()
    expect(page.locator("#navmap-personal-save")).to_be_disabled()
    expect(page.locator("#navmap-personal-results button")).to_have_count(0)
    assert not errors,errors
    page.close()
    print("Native map web UI: exact markers, remote centering, save/search/page requests and private owner transitions passed")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    args=parser.parse_args()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,**({"executable_path":args.chromium} if args.chromium else {}))
        try:run(browser,args.screenshot)
        finally:browser.close()
