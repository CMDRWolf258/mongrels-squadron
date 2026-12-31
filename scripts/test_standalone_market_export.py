"""Local market qualification. Synthetic files only, no upload or live game."""
import csv
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from command_deck_actions import dispatch
from journal_reader import JournalReader
from market_export import export_csv, read_market, save_csv
from market_export_ui import current_visit, show, suggested_tons


def rejects(action):
    try:
        action()
    except (OSError, ValueError):
        return
    raise AssertionError("Expected a rejected observation")


def check_window(app, directory, changed):
    import tkinter as tk
    from tkinter import ttk
    root = app.root = tk.Tk()
    root.withdraw()
    try:
        market = directory / "Market.json"
        data = market.read_bytes()
        market.write_bytes(b"{")
        window = show(app)
        root.update_idletasks()
        assert show(app) is window
        def walk(parent):
            for child in parent.winfo_children():
                yield child
                yield from walk(child)
        children = list(walk(window))
        tree = next(w for w in children if isinstance(w,ttk.Treeview))
        query, amount = [w for w in children if isinstance(w,ttk.Entry)]
        save = next(w for w in children if isinstance(w,ttk.Button) and w.cget("text").startswith("Save"))
        assert not tree.get_children() and save.instate(["disabled"])
        market.write_bytes(data)
        root.after(1400, root.quit)
        root.mainloop()
        assert not save.instate(["disabled"])
        assert amount.get()=="1234" and len(tree.get_children())==2
        query.insert(0,"gold")
        assert len(tree.get_children())==1
        assert tree.item(tree.get_children()[0],"values")[-1]=="Below 4×"
        amount.delete(0,"end")
        amount.insert(0,"250")
        assert tree.item(tree.get_children()[0],"values")[-1]=="Meets 4×"
        out = directory / "save.csv"
        with patch("market_export_ui.filedialog.asksaveasfilename", return_value=str(out)):
            save.invoke()
        assert len(list(csv.reader(io.StringIO(out.read_text(encoding="utf-8")))))==3
        different = directory / "wrong-station.csv"
        def change(**kwargs):
            changed()
            return str(different)
        with patch("market_export_ui.filedialog.asksaveasfilename", side_effect=change):
            save.invoke()
        assert not different.exists() and not tree.get_children() and save.instate(["disabled"])
    finally:
        root.destroy()


def main():
    base = datetime.now(timezone.utc)-timedelta(seconds=45)
    def event(kind, n=0, **fields):
        return {"event":kind, "timestamp":(base+timedelta(seconds=n)).isoformat().replace("+00:00","Z"), **fields}
    with TemporaryDirectory() as folder:
        root = Path(folder)
        journal = root / ("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
        def append(*events):
            with journal.open("a", encoding="utf-8") as stream:
                for record in events:
                    stream.write(json.dumps(record)+"\n")
        system = dict(StarSystem="Fixture",StarPos=[1,2,3],SystemAddress=481)
        dock = dict(StationName="Alpha, Station",MarketID=257,StationType="Coriolis")
        append(event("Fileheader",gameversion="4.1.0.3",part=1,build="r1"),
               event("LoadGame",1,Commander="Private Pilot",GameMode="Solo",ShipID=29,Ship="SideWinder"),
               event("Loadout",2,ShipID=29,Ship="SideWinder",CargoCapacity=1234,Modules=[]),
               event("Location",3,**system,Docked=True,**dock))
        reader = JournalReader(root)
        app = SimpleNamespace(directory=root,reader=reader,closed=False,last_snapshot=reader.poll(),
                              deck_journal_scope=lambda:(1,"Private Pilot"))
        assert current_visit(app) is None and reader.eddn_reporter is None
        assert suggested_tons(app)=="1234"
        market = event("Market",4,MarketID=257)
        append(market)
        app.last_snapshot=reader.poll()
        visit = current_visit(app)
        assert visit is not None
        ref = visit[1]
        assert ref==(market["timestamp"],"Fixture",481,"Alpha, Station",257)
        rejects(lambda:read_market(root,ref))
        item = dict(Name="$gold_name;",Name_Localised="Gold",id=1,Stock=8,BuyPrice=8800,
                    SellPrice=15500,Demand=4935,DemandBracket=2,StockBracket=1,MeanPrice=10000)
        other = {**item,"Name":"platinum","Name_Localised":"Platinum","id":2,
                 "Demand":4936,"Stock":0,"StockBracket":"","BuyPrice":0}
        raw = {**market,**system,**dock,"Items":[other,item],"Private":"Private Pilot"}
        file = root / "Market.json"
        def write(**changes):
            file.write_text(json.dumps({**raw,**changes}), encoding="utf-8")
        for change in [dict(MarketID=258),dict(StationName="Beta"),dict(StarSystem="Other"),
                       dict(SystemAddress=482),dict(timestamp=event("Market",1)["timestamp"]),
                       dict(Items=[item,item]),dict(Items=[]),dict(Items=[{**item,"BuyPrice":False}]),
                       dict(Items=[{**item,"Stock":-1}]),dict(Items=[{**item,"StockBracket":5}])]:
            write(**change)
            rejects(lambda:read_market(root,ref))
        write()
        rows = read_market(root,ref)
        assert [r.demand_note(1234) for r in rows]==["Below 4×","Meets 4×"]
        assert rows[0].demand_note(0)=="—"
        assert rows[1].supply==0 and rows[1].buy==0
        text = export_csv(ref,rows)
        assert "Private Pilot" not in text
        output = list(csv.reader(io.StringIO(text)))
        assert output[1]==["Fixture","Alpha, Station","gold","15500","8800","4935","Med","8","Low",
                           "10000","1",market["timestamp"]]
        classic = list(csv.reader(io.StringIO(export_csv(ref,rows,True))))
        assert len(classic[0])==10 and classic[1]==output[1][:9]+[market["timestamp"]]
        dest = root / "market.csv"
        save_csv(dest,text)
        assert dest.read_bytes()==text.encode("utf-8")
        rejects(lambda:save_csv(root/"Market.json",text))
        formula = export_csv((ref[0]," =42",481,"@port",257),rows)
        assert list(csv.reader(io.StringIO(formula)))[1][:2]==["'=42","'@port"]
        app.deck_journal_scope=lambda:(1,"Another")
        assert current_visit(app) is None
        app.deck_journal_scope=lambda:(1,"Private Pilot")
        assert current_visit(app)==visit
        assert dispatch(SimpleNamespace(closed=False,open_deck_dialog=lambda action:action=="station_market"),
                        "station_market")
        def depart():
            append(event("Undocked",6,MarketID=257),
                   event("Docked",7,**system,StationName="Beta",MarketID=258,StationType="Coriolis"))
            app.last_snapshot=reader.poll()
        if sys.platform=="win32":
            check_window(app,root,depart)
        else:
            depart()
        assert current_visit(app) is None
        append(event("Market",8,MarketID=257))
        app.last_snapshot=reader.poll()
        assert current_visit(app) is None
        append(event("Market",9,MarketID=258))
        app.last_snapshot=reader.poll()
        assert current_visit(app)[1][3:] == ("Beta",258)
        rejects(lambda:read_market(root,current_visit(app)[1]))
        append(event("Shutdown",10))
        app.last_snapshot=reader.poll()
        assert current_visit(app) is None
    print("Local station market, price direction, 4x demand boundary, CSV layouts and scope changes passed")


if __name__=="__main__":
    main()
