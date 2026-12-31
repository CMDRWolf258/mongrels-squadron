"""Public location shortcuts: journal lifecycle, safe URLs and click-only launch."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from community_links import ACTIONS, destination, project
from command_deck_actions import dispatch, encode_action
from command_deck_model import frame
from desktop import Desktop
from journal_reader import JournalReader


def event(kind, **kwargs):
    return (json.dumps({"event": kind, "timestamp": datetime.now(timezone.utc).isoformat(), **kwargs})+"\n").encode()


system="Test & # / ? Ω"
station="Test station [A] & / #"
context={"StarSystem":system,"SystemAddress":123456789,"StarPos":[1,2,3]}
dock={"StationName":station,"MarketID":12345,"StationType":"Coriolis"}
with TemporaryDirectory() as folder:
    root=Path(folder)
    path=root/("Journal."+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")+".01.log")
    path.write_bytes(event("Fileheader",gameversion="4.0.0",part=1)+event("Commander",Name="Test")+
                     event("LoadGame",Commander="Test",Ship="SideWinder",GameMode="Solo")+
                     event("Location",**context,Docked=True,**dock))
    reader=JournalReader(root)
    def append(kind,**kwargs):
        with path.open("ab") as stream:
            stream.write(event(kind,**kwargs))
        return reader.poll()
    snapshot=reader.poll()
    links={"system":system,"station":station}
    assert project(snapshot,1)==links, snapshot.get("communityLocation")
    assert frame(snapshot,None,age=1)["communityLinks"]==links
    for action,host,expected_path,query,value in (
        (ACTIONS[0],"inara.cz","/elite/starsystem/","search",system),
        (ACTIONS[1],"inara.cz","/elite/station/","search",f"{station} [{system}]"),
        (ACTIONS[2],"www.edsm.net","/en/system","systemName",system)):
        url=destination(action,snapshot,1)
        parsed=urlsplit(url)
        assert parsed.scheme=="https" and parsed.netloc==host and parsed.path==expected_path and not parsed.fragment
        assert parse_qs(parsed.query)=={query:[value]} and "%20" in url
        assert encode_action(action)==action.encode()+b"\n"
    assert destination("https://example.com",snapshot,1) is None
    assert destination(ACTIONS[0],snapshot,6) is None
    for override in ({"unread":True},{"replayingPriorPart":True},{"journalClock":"waiting"},
                     {"observation":{**snapshot["observation"],"shutdown_observed":True}},
                     {"status":"unavailable"}):
        assert not any(project({**snapshot,**override},1).values())
    app=Mock(closed=False,last_poll_at=datetime.now(timezone.utc),last_snapshot=snapshot)
    with patch("webbrowser.open_new_tab",return_value=True) as browser:
        assert Desktop.open_community_link(app,ACTIONS[0])
        browser.assert_called_once_with(destination(ACTIONS[0],snapshot,1))
        app.last_snapshot=append("Undocked",**context,**dock)
        assert project(app.last_snapshot,1)=={"system":system,"station":""}
        assert not Desktop.open_community_link(app,ACTIONS[1])
        assert browser.call_count==1
    with patch("release_policy.REPORTING_CAPABLE",False):
        assert dispatch(app,ACTIONS[2])
        app.open_community_link.assert_called_once_with(ACTIONS[2])
    assert not project(append("Docked",**{**context,"StarSystem":"Other"},**dock),1)["station"]
    assert project(append("Docked",**context,**dock),1)==links
    assert not project(append("StartJump",JumpType="Hyperspace"),1)["station"]
    assert project(append("FSDJump",StarSystem="Next",SystemAddress=987,StarPos=[4,5,6]),1)=={"system":"Next","station":""}
    assert project(append("CarrierJump",StarSystem="Third",SystemAddress=432,StarPos=[7,8,9],Docked=True,**dock),1)=={"system":"Third","station":station}
    assert not project(append("SupercruiseEntry"),1)["station"]
    assert not any(project(append("Shutdown"),1).values())
    for version,extra in (("3.8.0",{}),("4.0.0",{"beta":True})):
        reader=JournalReader(root)
        path.write_bytes(event("Fileheader",gameversion=version,part=1,**extra)+
                         event("Commander",Name="Test")+event("LoadGame",Commander="Test",GameMode="Solo")+
                         event("Location",**context,Docked=True,**dock))
        assert not any(project(reader.poll(),1).values())
print("Community links: exact journal context, URL encoding, lifecycle, fixed actions and click-only browser launch passed")
