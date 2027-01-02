"""Read-only standalone Scout journal foundation. No EDMC or network dependency."""
from __future__ import annotations

import argparse
from hashlib import sha256
from dataclasses import dataclass, asdict
import json
import os
from pathlib import Path
import re
from time import monotonic, sleep
from datetime import datetime, timezone
from inventory import ShipInventory
from shadow_intelligence import ShadowIntelligence
from navigation_observation import NavigationObservation
from route_recovery import RouteRecovery
from fuel_estimate import estimate
from activity_preview import ActivityPreview
from activity_history import recover as recover_activity_history,history_view,NAME as ACTIVITY_SESSION_NAME
from snapshot_contract import SnapshotPreview
from inventory import stamp
from hud_observation import HudObservation,on_foot_status
from mission_observation import MissionIntelligence,CargoMissions
from mining_session import MiningSession,hold_from_inventory
from pickup_progress import PickupJournal


MAX_LINE = 256 * 1024
MAX_READ = 1024 * 1024
MAX_STATUS = 64 * 1024
MAX_REPLAY_PARTS = 16
MAX_PRIOR_BYTES = 64 * 1024 * 1024
MAX_CLI_POLLS = 64
MAX_CLOCK_WAIT = 30
# These events only update display/observations; a short timestamp wait must
# not tear down every instrument. No journal or writer authority is granted.
DISPLAY_CLOCK_WAIT_MAX=2.0
DISPLAY_CLOCK_EVENTS=frozenset(("ShipTargeted","Scan","FSSSignalDiscovered","FSSDiscoveryScan","FSSAllBodiesFound","SAASignalsFound","SAAScanComplete","Music","ReceiveText"))
LIVE_APPEND_SETTLE_SECONDS = .4
LIVE_APPEND_SETTLE_DELAYS = (.05, .10, .20)
MAX_RESTART_HEADER_WAIT = 120
CLEAN_HEADER_PENDING = object()
JOURNAL_NAME = re.compile(r"Journal\.\d{4}-\d{2}-\d{2}T\d{6}\.\d+\.log\Z", re.I)


@dataclass
class Observation:
    commander: str = ""
    system: str = ""
    system_timestamp: str = ""
    system_source: str = ""
    ship: str = ""
    timestamp: str = ""
    game_version: str = ""
    last_event: str = ""
    game_mode: str = ""
    expansion: str = ""
    shutdown_observed: bool = False

    def accept(self, event: dict) -> None:
        kind = event.get("event")
        if not isinstance(kind, str) or not kind:
            return
        stamp = event.get("timestamp")
        if kind == "Fileheader":
            self.game_version = text(event.get("gameversion"))
        elif kind in {"Commander", "LoadGame"}:
            commander = text(event.get("Name" if kind == "Commander" else "Commander"))
            if commander and commander != self.commander:
                self.commander = commander
                self.system = ""
                self.system_timestamp = ""
                self.system_source = ""
                self.ship = ""
                self.game_mode = ""
                self.expansion = ""
            if kind == "LoadGame" and commander:
                self.ship = text(event.get("Ship"))
                self.game_mode = text(event.get("GameMode"))
                self.expansion = ("Odyssey" if event.get("Odyssey") is True else
                                  "Horizons" if event.get("Horizons") is True else "")
                self.shutdown_observed = False
        elif kind in {"Location", "FSDJump", "CarrierJump"} and self.commander:
            self.system = text(event.get("StarSystem"))
            self.system_timestamp = text(stamp) if self.system else ""
            self.system_source = kind if self.system else ""
        elif kind == "Shutdown":
            self.shutdown_observed = True
        self.last_event = kind[:100]
        self.timestamp = text(stamp)


def live_version(value):
    """Match EDMC's Live >= 4.0 rule conservatively; reject prerelease builds."""
    if not isinstance(value,str) or len(value)>80:
        return False
    # EDMC separately rejects alpha/beta and coerces gameversion. Accept the
    # numeric dotted release versions only; unknown formats fail closed.
    match=re.fullmatch(r"(\d{1,3})(?:\.\d{1,9}){1,4}",value.strip())
    return bool(match and int(match.group(1))>=4)


def text(value) -> str:
    return value[:256] if isinstance(value, str) else ""


def status_snapshot(directory: Path) -> dict:
    """Read a bounded, stable dashboard file without asserting commander identity."""
    try:
        with (directory / "Status.json").open("rb") as stream:
            before = os.fstat(stream.fileno())
            raw = stream.read(MAX_STATUS + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > MAX_STATUS:
            return {"status": "oversized"}
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or len(raw) != after.st_size:
            return {"status": "changing"}
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("event") != "Status":
            return {"status": "invalid"}
        timestamp = data.get("timestamp")
        if not isinstance(timestamp, str):
            return {"status": "invalid"}
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return {"status": "invalid"}
        flags = {}
        for key in ("Flags", "Flags2"):
            value = data.get(key)
            if type(value) is int and 0 <= value < 2**64:
                flags[key] = value
        if "Flags" not in flags:
            return {"status": "invalid"}
        from inventory import amount, count
        fuel = data.get("Fuel")
        levels = ({key: value for key in ("FuelMain", "FuelReservoir")
                   if (value := amount(fuel.get(key))) is not None}
                  if isinstance(fuel, dict) else {})
        # Frontier Status.json can serialize whole tonnes as a JSON float.
        # Keep the journal count parser strict; normalize only this field.
        cargo=amount(data.get("Cargo"))
        cargo=count(int(cargo)) if cargo is not None and cargo==int(cargo) else None
        result={"status":"observed","timestamp":timestamp,"commanderVerified":False,
                "historicalOnly":True,**flags,"fuel":levels,"cargo":cargo}
        foot=on_foot_status(data,flags.get("Flags"),flags.get("Flags2"))
        if foot is not None:
            result["onFootStatus"]=foot
        import math
        for key in ("BodyName","LegalState"):
            value=data.get(key)
            if isinstance(value,str) and len(value)<=256:
                result[key[0].lower()+key[1:]]=value
        for key,low,high in (("Latitude",-90,90),("Longitude",-180,180),
                ("Altitude",-1e9,1e9),("Heading",0,360),("PlanetRadius",0,1e9)):
            value=data.get(key)
            if type(value) in (int,float) and low<=value<=high and math.isfinite(value):
                result[key[0].lower()+key[1:]]=value
        for key in ("FireGroup","GuiFocus"):
            value=count(data.get(key))
            if value is not None:
                result[key[0].lower()+key[1:]]=value
        pips=data.get("Pips")
        if isinstance(pips,list) and len(pips)==3 and all(type(v) is int and 0<=v<=8 for v in pips):
            result["pips"]=[v/2 for v in pips]
        from navigation_observation import address,label
        destination=data.get("Destination")
        if isinstance(destination,dict):
            result["destination"]={"name":label(destination.get("Name_Localised") or destination.get("Name")),
                "bodyId":count(destination.get("Body")),"systemAddress":address(destination.get("System"))}
        return result
    except FileNotFoundError:
        return {"status": "missing"}
    except OSError:
        return {"status": "unavailable"}
    except (ValueError, UnicodeError, RecursionError):
        return {"status": "invalid"}


def journal_key(path: Path | str) -> tuple[str, int]:
    session, part, _ = (path if isinstance(path, str) else path.name).rsplit(".", 2)
    return session, int(part)


def journal_names(directory: Path):
    """Enumerate matching regular file names using directory entry metadata.

    Directory entries normally avoid a separate stat for each historical log.
    Follow symlinks as Path.is_file did; fall back to its existing missing-file
    and error handling if an entry cannot be classified directly. No listing
    or file identity is cached between polls.
    """
    with os.scandir(directory) as entries:
        for entry in entries:
            if not JOURNAL_NAME.fullmatch(entry.name):
                continue
            try:
                is_file = entry.is_file()
            except OSError:
                is_file = Path(entry.path).is_file()
            if is_file:
                yield entry.name


def default_directory() -> Path:
    # Windows default only. Redirected Saved Games and custom paths use --journal-dir.
    return Path.home() / "Saved Games" / "Frontier Developments" / "Elite Dangerous"


class JournalReader:
    """Bounded incremental read of the newest modern journal session, with volatile cursor.

    This is an observation, not proof of a running game or live-galaxy eligibility.
    Continuity is retained only for a verified adjacent part of the same session.
    """
    def __init__(self, directory: Path, *, shadow_surveyor=None, mining_history_root=None):
        self.directory = Path(directory)
        self.shadow_surveyor = shadow_surveyor
        self.persistent_surveyor=None
        self.activity = ActivityPreview() if shadow_surveyor is not None else None
        self.activity_recovery_attempted=False
        self.activity_archive=[]
        self.snapshot_preview=SnapshotPreview() if self.activity is not None else None
        self.path: Path | None = None
        self.identity: tuple[int, int] | None = None
        self.offset = 0
        self.discarding = False
        self.observation = Observation()
        self.inventory = ShipInventory()
        self.shadow = ShadowIntelligence()
        self.navigation = NavigationObservation()
        self.route = RouteRecovery()
        self.partial_line = False
        self.report_capture=None
        self.local_intelligence=None
        from eddn_reporting import EddnCollector
        self.eddn_collector=EddnCollector()
        self.eddn_reporter=None
        from inara_reporting import InaraCollector
        self.inara_collector=InaraCollector()
        self.pickup_journal=PickupJournal()
        self._caught_up=False
        self._append_continuity=False
        self._clock_wait=None
        self._clock_presentation_safe=False
        self._clock_blocked=False
        self._fresh_append=None
        self.hud=HudObservation()
        self.raven_shutdown=None
        self.raven_restart=None
        self._restart_header_wait=None
        self.mission_intelligence=MissionIntelligence()
        self.cargo_missions=CargoMissions()
        self.mining_history=None
        self.travel_history=None
        if mining_history_root is not None:
            from mining_history import MiningHistory
            self.mining_history=MiningHistory(mining_history_root,self.directory)
            from travel_history import TravelHistory
            self.travel_history=TravelHistory(mining_history_root,self.directory)
        self.mining=MiningSession(self.mining_history.stage if self.mining_history else None)
        self.mining_vehicle=None
        self.mining_srv_type=None
        self.mining_provisional=None
        self.mining_dock_at=None
        self.mining_display=MiningSession()
        self.mining_display_qualified=False
        self.mining_display_recovered=None
        self.mining_display_at=None

    def _discard_mining(self,reason):
        self.mining.retire(reason)
        self.mining=MiningSession(self.mining_history.stage if self.mining_history else None)
        self.mining_vehicle=None
        self.mining_srv_type=None
        self.mining_provisional=None
        self.mining_dock_at=None
        self.mining_display=MiningSession()
        self.mining_display_qualified=False
        self.mining_display_recovered=None
        self.mining_display_at=None

    def _reset(self, path=None, identity=None, *, preserve_surveyor=False):
        self.raven_shutdown=self.raven_restart=None
        self._restart_header_wait=None
        self._caught_up=False
        self._append_continuity=False
        self._clock_wait=None
        self._clock_presentation_safe=False
        self._clock_blocked=False
        if not preserve_surveyor:
            self.pickup_journal.reset()
            self.eddn_collector.reset(self.eddn_reporter)
            self.inara_collector.reset()
            self._fresh_append=None
            self.hud.reset()
            self.mission_intelligence=MissionIntelligence()
            self.cargo_missions=CargoMissions()
            self._discard_mining("Observation scope changed")
        if self.shadow_surveyor is not None and not preserve_surveyor:
            self.shadow_surveyor.reset()
        if self.activity is not None and not preserve_surveyor:
            self.activity.reset()
            self.snapshot_preview.reset()
            self.activity_recovery_attempted=False
            self.activity_archive=[]
        self.path = path
        self.identity = identity
        self.offset = 0
        self.discarding = False
        self.observation = Observation()
        self.inventory = ShipInventory()
        self.shadow = ShadowIntelligence()
        self.navigation = NavigationObservation()
        self.route = RouteRecovery()
        self.partial_line = False

    def _continuous(self, newest: Path, stream) -> bool:
        if self.path is None or self.discarding or self.observation.shutdown_observed:
            return False
        old_session, old_part, _ = self.path.name.rsplit(".", 2)
        session, part, _ = newest.name.rsplit(".", 2)
        if old_session != session or int(part) != int(old_part) + 1:
            return False
        try:
            old = self.path.stat()
            if (old.st_dev, old.st_ino) != self.identity or old.st_size != self.offset:
                return False
            line = stream.readline(MAX_LINE + 1)
            if len(line) > MAX_LINE or not line.endswith(b"\n"):
                return False
            header = json.loads(line)
            return (isinstance(header, dict) and header.get("event") == "Fileheader"
                    and type(header.get("part")) is int and header["part"] == int(part)
                    and bool(self.observation.game_version)
                    and header.get("gameversion") == self.observation.game_version)
        except (OSError, ValueError, UnicodeError, RecursionError):
            return False
        finally:
            stream.seek(0)

    def _next_clean_session(self,newest,stream,candidates):
        """Only an observed clean shutdown and an unskipped new part 1 qualify."""
        if (self.path is None or self.partial_line or self.discarding
                or not self.observation.shutdown_observed):
            return None
        old_session,_=journal_key(self.path)
        session,part=journal_key(newest)
        if part!=1 or session<=old_session or any(
                old_session<journal_key(p)[0]<session for p in candidates):
            return None
        try:
            old=self.path.stat()
            if (old.st_dev,old.st_ino)!=self.identity or old.st_size!=self.offset:
                return None
            incoming=os.fstat(stream.fileno())
            key=(newest,(incoming.st_dev,incoming.st_ino))
            if self._restart_header_wait is not None and (
                    self._restart_header_wait[0]!=key
                    or monotonic()-self._restart_header_wait[1]>=MAX_RESTART_HEADER_WAIT):
                return None
            raw=stream.readline(MAX_LINE+1)
            if len(raw)>MAX_LINE:
                return None
            if not raw.endswith(b"\n"):
                return self._wait_clean_header(key,MAX_RESTART_HEADER_WAIT)
            header=json.loads(raw)
            when=stamp(header.get("timestamp"))
            previous=stamp(self.observation.timestamp)
            if (header.get("event")=="Fileheader" and type(header.get("part")) is int
                    and header["part"]==1 and live_version(header.get("gameversion"))
                    and when is not None and previous is not None and previous<=when):
                ahead=(when-datetime.now(timezone.utc)).total_seconds()
                if ahead>0:
                    return (self._wait_clean_header(key,MAX_CLOCK_WAIT)
                            if ahead<=MAX_CLOCK_WAIT else None)
                return header
        except (OSError,ValueError,UnicodeError,RecursionError,AttributeError):
            return None
        finally:
            stream.seek(0)
        return None

    def _wait_clean_header(self,key,limit):
        # Elite creates the next file before the complete header is visible.
        # Keep the drained shutdown boundary, not a new capture authorization.
        if self._restart_header_wait is None:
            self._restart_header_wait=(key,monotonic())
        return (CLEAN_HEADER_PENDING if monotonic()-self._restart_header_wait[1]<limit
                else None)

    def _replay_parts(self, newest: Path) -> list[Path]:
        """Select a bounded contiguous suffix of the newest filename session."""
        session, last = journal_key(newest)
        parts: dict[int, Path | None] = {}
        for name in journal_names(self.directory):
            key, number = journal_key(name)
            if key != session or not last - MAX_REPLAY_PARTS < number <= last:
                continue
            parts[number] = self.directory / name if number not in parts else None
        if parts.get(last) != newest:
            return [newest]
        result = [newest]
        prior_bytes = 0
        for number in range(last - 1, max(0, last - MAX_REPLAY_PARTS), -1):
            path = parts.get(number)
            if path is None:
                break
            prior_bytes += path.stat().st_size
            if prior_bytes > MAX_PRIOR_BYTES:
                break
            result.append(path)
        return list(reversed(result))

    def _select_part(self, newest: Path) -> Path:
        # No replay suffix can change the selection when we already follow
        # the newest file. The subsequent open/fstat still checks replacement,
        # truncation and live append against the current cursor.
        if self.path == newest:
            return newest
        parts = self._replay_parts(newest)
        if self.path is None:
            return parts[0]
        if journal_key(self.path)[0] != journal_key(newest)[0]:
            # A new session may appear before we poll the old Shutdown line.
            # Finish reading that exact file before verifying the rollover.
            if (self._fresh_append or (self.report_capture is not None and self.report_capture.active)
                    or (self.persistent_surveyor is not None and self.persistent_surveyor.status=="active")) and not self.partial_line:
                try:
                    stat=self.path.stat()
                    if (stat.st_dev,stat.st_ino)==self.identity and stat.st_size>self.offset:
                        return self.path
                except OSError:
                    pass
            return parts[0]
        if self.path not in parts:
            return newest
        stat = self.path.stat()
        if (stat.st_dev, stat.st_ino) != self.identity or stat.st_size < self.offset:
            return newest
        if stat.st_size > self.offset and not self.partial_line:
            return self.path
        return parts[parts.index(self.path) + 1]

    def poll(self, mining_page=0, *, settle_live_append=False) -> dict:
        result=self._poll()
        if settle_live_append:
            # A live writer may still be finishing the exact same journal
            # tail (or its timestamp may be fractionally ahead). Give the
            # normal reader a short, bounded chance to finish before the GUI
            # publishes an unqualified snapshot. Never skip bytes, accept
            # future timestamps, renew stale state or relax reporting gates.
            # Only the existing, qualified live-append path can retry. Real
            # replacement, replay, shutdown, clock block or gaps still stop.
            deadline=monotonic()+LIVE_APPEND_SETTLE_SECONDS
            for delay in LIVE_APPEND_SETTLE_DELAYS:
                if result.get("liveAppendCatchup") is not True:
                    break
                remaining=deadline-monotonic()
                if remaining<=0:
                    break
                sleep(min(delay,remaining))
                result=self._poll()
        if self.mining_history is not None:
            self.mining.retire()
            current=self.mining.session or {}
            obs=self.observation
            when=stamp(obs.timestamp)
            owner=obs.commander if (result.get("status")=="observed" and result.get("unread") is False
                and when is not None and when<=datetime.now(timezone.utc)
                and not (self.activity and self.activity.gap)) else ""
            result["miningHistory"]=self.mining_history.view(owner,
                current.get("id") if self.mining.commander==owner.strip().casefold() else None,mining_page)
        if self.persistent_surveyor is not None:
            result["persistentSurveyor"]=self.persistent_surveyor.finish(self,result)
        return result

    def _poll(self) -> dict:
        try:
            candidates = list(journal_names(self.directory))
            # Numeric part ordering avoids part 100 sorting before part 99.
            newest_name = max(candidates, key=journal_key, default=None)
            if newest_name is None:
                if self.report_capture is not None:
                    self.report_capture.halt("journal_unavailable")
                self._reset()
                return self.snapshot("no_journal")
            latest = self.directory / newest_name
            newest = self._select_part(latest)
            with newest.open("rb") as stream:
                prior_complete=self._caught_up
                stat = os.fstat(stream.fileno())
                identity = (stat.st_dev, stat.st_ino)
                # A split record or bounded batch is still an append at the
                # same verified cursor. Do not misclassify its remainder as replay.
                appending=(prior_complete or self._append_continuity) and newest==self.path and identity==self.identity and stat.st_size>=self.offset
                if newest != self.path:
                    # Reuse the journal reader's verified clean, unskipped part-1 rollover.
                    # An arbitrary new file, replacement or crash is not permission to re-arm.
                    header=self._next_clean_session(newest,stream,candidates)
                    if header is CLEAN_HEADER_PENDING:
                        # The old session is still fully drained and ended.
                        # Do not reset its scope or consume the partial header.
                        self._caught_up=False
                        return self.snapshot("observed",unread=True,replaying=True,
                            drained_prior_shutdown=True)
                    raven_restart=(dict(self.raven_shutdown) if self.raven_shutdown is not None
                                   and header is not None else None)
                    surveyor_resumed=False
                    if self.persistent_surveyor is not None and self.persistent_surveyor.status=="session_ended":
                        surveyor_resumed=self.persistent_surveyor.resume_clean_session(self,header)
                    retained = (self.observation, self.inventory, self.shadow, self.navigation, self.route) if self._continuous(newest, stream) else None
                    appending=prior_complete and retained is not None and newest==latest
                    if self.report_capture is not None:
                        capture=self.report_capture
                        resume=getattr(capture,"rotate_clean_session",None)
                        if resume is not None and capture.reason=="session_ended":
                            resumed=resume(self.path.name if self.path else None,self.offset,newest.name,identity,header)
                            appending=bool(resumed)
                        else:
                            capture.rotate(self.path.name if self.path else None,self.offset,newest.name,identity,retained is not None)
                    appending=appending or surveyor_resumed
                    self._reset(newest, identity, preserve_surveyor=retained is not None)
                    self.raven_restart=raven_restart
                    if retained is not None:
                        self.observation, self.inventory, self.shadow, self.navigation, self.route = retained
                elif identity != self.identity or stat.st_size < self.offset:
                    if self.report_capture is not None:
                        self.report_capture.halt("journal_replaced_or_truncated")
                    self._reset(newest, identity)
                stream.seek(self.offset)
                draining_session=journal_key(newest)[0]!=journal_key(latest)[0]
                raven_drain_safe=True
                self._caught_up=False
                self.partial_line = False
                remaining = MAX_READ
                while remaining >= MAX_LINE + 1:
                    start = stream.tell()
                    line = stream.readline(MAX_LINE + 1)
                    remaining -= len(line)
                    if not line:
                        break
                    complete = line.endswith(b"\n")
                    if self.discarding or len(line) > MAX_LINE:
                        self.eddn_collector.reset(self.eddn_reporter)
                        self.inara_collector.reset()
                        self._fresh_append=None
                        self.hud.reset()
                        self.raven_shutdown=self.raven_restart=None
                        self.mission_intelligence=MissionIntelligence()
                        self.cargo_missions=CargoMissions()
                        self.pickup_journal.reset()
                        self._discard_mining("Journal gap")
                        self.inventory.material_tracker.invalidate_continuity()
                        self.inventory.engineer_tracker.invalidate_continuity()
                        self.inventory.ship_engineering.invalidate_continuity()
                        self.inventory.personal_equipment.invalidate_continuity()
                        self.route.briefing.reset("unavailable")
                        self.route.clear_travel()
                        appending=False
                        self.discarding = not complete
                        self.offset = stream.tell()
                        if self.activity is not None:
                            self.activity.invalidate()
                            self.snapshot_preview.invalidate()
                        if self.report_capture is not None:
                            self.report_capture.halt("journal_gap")
                        continue
                    if not complete:
                        # A game write may be in progress. Retry from its beginning.
                        self.offset = start
                        self.partial_line = True
                        break
                    self.offset = stream.tell()
                    try:
                        event = json.loads(line)
                    except (ValueError, UnicodeError, RecursionError):
                        self.eddn_collector.reset(self.eddn_reporter)
                        self.inara_collector.reset()
                        self._fresh_append=None
                        self.hud.reset()
                        self.raven_shutdown=self.raven_restart=None
                        self.mission_intelligence=MissionIntelligence()
                        self.cargo_missions=CargoMissions()
                        self.pickup_journal.reset()
                        self._discard_mining("Journal gap")
                        self.inventory.material_tracker.invalidate_continuity()
                        self.inventory.engineer_tracker.invalidate_continuity()
                        self.inventory.ship_engineering.invalidate_continuity()
                        self.inventory.personal_equipment.invalidate_continuity()
                        self.route.briefing.reset("unavailable")
                        self.route.clear_travel()
                        appending=False
                        if self.activity is not None:
                            self.activity.invalidate()
                            self.snapshot_preview.invalidate()
                        if self.report_capture is not None:
                            self.report_capture.halt("journal_gap")
                        continue
                    if not isinstance(event,dict):
                        self.eddn_collector.reset(self.eddn_reporter)
                        self.inara_collector.reset()
                        self._fresh_append=None
                        self.hud.reset()
                        self.raven_shutdown=self.raven_restart=None
                        self.mission_intelligence=MissionIntelligence()
                        self.cargo_missions=CargoMissions()
                        self.pickup_journal.reset()
                        self._discard_mining("Journal gap")
                        self.inventory.material_tracker.invalidate_continuity()
                        self.inventory.engineer_tracker.invalidate_continuity()
                        self.inventory.ship_engineering.invalidate_continuity()
                        self.inventory.personal_equipment.invalidate_continuity()
                        self.route.briefing.reset("unavailable")
                        self.route.clear_travel()
                        appending=False
                        if self.activity is not None:
                            self.activity.invalidate()
                            self.snapshot_preview.invalidate()
                        if self.report_capture is not None:
                            self.report_capture.halt("journal_gap")
                    if isinstance(event, dict):
                        # Elite can stamp a complete record slightly ahead of the
                        # local PC. Wait at the exact append cursor before *any*
                        # observation or capture; never accept future reports.
                        when=stamp(event.get("timestamp"))
                        ahead=(when-datetime.now(timezone.utc)).total_seconds() if when else 0
                        if appending and (newest==latest or draining_session) and ahead>0:
                            key=(identity,start,sha256(line).hexdigest())
                            if self._clock_wait is None or self._clock_wait[0]!=key:
                                self._clock_wait=(key,monotonic())
                            self._clock_blocked=(ahead>MAX_CLOCK_WAIT
                                or monotonic()-self._clock_wait[1]>=MAX_CLOCK_WAIT)
                            self._clock_presentation_safe=(not self._clock_blocked and ahead<=DISPLAY_CLOCK_WAIT_MAX
                                and monotonic()-self._clock_wait[1]<=DISPLAY_CLOCK_WAIT_MAX
                                and event.get("event") in DISPLAY_CLOCK_EVENTS and bool(self._fresh_append))
                            if self._clock_blocked:
                                if self.report_capture is not None:
                                    self.report_capture.halt("journal_clock_ahead")
                                if self.persistent_surveyor is not None and self.persistent_surveyor.status=="active":
                                    self.persistent_surveyor.pause("journal_clock_ahead")
                            self.offset=start
                            break
                        self._clock_wait=None
                        self._clock_presentation_safe=False
                        self._clock_blocked=False
                        previous_commander = self.observation.commander
                        # Capture the outgoing Raven cursor BEFORE HudObservation
                        # resets on Shutdown. Only a fully observed live append
                        # can establish this boundary; an old replay cannot.
                        shutdown_proof=None
                        # The old session cannot dispatch a new delivery during
                        # rollover. If any potential delivery arrived in this
                        # drain, require review instead of assuming it settled.
                        if draining_session and event.get("event") in (
                                "ColonisationConstructionDepot","ColonisationContribution","CargoTransfer","MarketBuy","MarketSell"):
                            raven_drain_safe=False
                        if (event.get("event")=="Shutdown" and appending and (newest==latest or draining_session)
                                and raven_drain_safe
                                and previous_commander and self._fresh_append
                                and not self.observation.shutdown_observed
                                and not (self.activity and self.activity.gap)
                                and when is not None and 0<=(datetime.now(timezone.utc)-when).total_seconds()<=120):
                            shutdown_proof={"commander":previous_commander,"epoch":self.hud.epoch,
                                            "latest":self.hud.raven_seq}
                        self.observation.accept(event)
                        if previous_commander != self.observation.commander:
                            self._fresh_append=None
                            self.hud.reset()
                            self.raven_shutdown=None
                            if (self.raven_restart is not None and not previous_commander
                                    and self.observation.commander==self.raven_restart["commander"]):
                                self.raven_restart["toEpoch"]=self.hud.epoch
                            else:
                                self.raven_restart=None
                            self.mission_intelligence=MissionIntelligence()
                            self.cargo_missions=CargoMissions()
                            self._discard_mining("Commander changed")
                            self.inventory = ShipInventory()
                            self.navigation.reset()
                            self.route.reset()
                            self.shadow.reset(self.observation.commander)
                            if self.activity is not None:
                                self.activity.reset()
                                self.snapshot_preview.reset()
                                self.activity_archive=[]
                                self.activity_recovery_attempted=False
                            if self.shadow_surveyor is not None:
                                self.shadow_surveyor.reset(self.observation.commander)
                        if self.observation.shutdown_observed:
                            self._fresh_append=None
                        elif appending and newest==latest:
                            when=stamp(event.get("timestamp"))
                            now=datetime.now(timezone.utc)
                            obs=self.observation
                            if (when is not None and 0<=(now-when).total_seconds()<=120
                                    and obs.commander and obs.game_mode in ("Open","Solo","Group")
                                    and live_version(obs.game_version)):
                                self._fresh_append=(journal_key(newest)[0],obs.commander,obs.game_version,when)
                        try:
                            self.eddn_collector.observe(event,self.eddn_reporter,
                                bool(appending and newest==latest and self._fresh_append
                                     and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)),
                                datetime.now(timezone.utc), directory=self.directory)
                        except Exception:
                            # An optional public feed must not interrupt the HUD or journal.
                            self.eddn_collector.reset(self.eddn_reporter)
                        if self.inara_collector.feed is not None:
                            try:
                                self.inara_collector.observe(event,
                                    bool(appending and newest==latest and self._fresh_append
                                         and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)),
                                    datetime.now(timezone.utc))
                            except Exception:
                                self.inara_collector.reset()
                        if not self.observation.shutdown_observed or event.get("event") == "Shutdown":
                            self.inventory.observe(event, self.observation.commander)
                            self.navigation.observe(event, self.observation.commander)
                            self.hud.observe(event,self.observation,self.navigation,
                                live_append=bool(appending and newest==latest and self._fresh_append
                                and not self.observation.shutdown_observed))
                            # Local volatile purchase stream: only contiguous append records,
                            # with matching market and ship evidence, can credit an accepted plan.
                            self.pickup_journal.observe(event,self.observation.commander,self.inventory.ship_id,
                                not self.inventory.in_srv and self.hud.ship_link_context is None,
                                bool(appending and newest==latest and not self._clock_blocked
                                     and not (self.activity and self.activity.gap)),datetime.now(timezone.utc))
                            if event.get("event")=="Shutdown":
                                self.raven_restart=None
                                self.raven_shutdown=({**shutdown_proof,"shutdownEpoch":self.hud.epoch}
                                                     if shutdown_proof is not None else None)
                            self.route.observe(event, self.observation.commander, self.navigation.system)
                            station=(self.hud.station or {}).get("name","")
                            self.mission_intelligence.observe(self.observation.commander,event,
                                self.observation.system,station)
                            self.cargo_missions.observe(event)
                            kind=event.get("event")
                            # Current-game journal replay is display-only.
                            # The separate live tracker remains the sole writer
                            # of durable mining checkpoints and never backfills.
                            if kind=="LoadGame":
                                self.mining_display=MiningSession()
                                self.mining_display_qualified=(journal_key(newest)[1]==1
                                    and live_version(self.observation.game_version)
                                    and self.observation.game_mode in ("Open","Solo","Group")
                                    and bool(self.observation.commander) and when is not None
                                    and when<=datetime.now(timezone.utc))
                                self.mining_display_at=when
                                self.mining_display_recovered=None
                                # Elite can load directly into a Rhino: ShipID
                                # belongs to the SRV, not its mothership.
                                rhino=str(event.get("Ship","")).casefold()=="mev_rhino"
                                self.mining_vehicle=True if rhino else False if self.inventory.ship_id is not None else None
                                self.mining_srv_type="mev_rhino" if rhino else None
                                self.mining_provisional=self.inventory.ship_id if rhino else None
                                self.mining_dock_at=None
                            elif kind=="DockSRV":
                                if (self.mining_provisional is not None and type(event.get("ID")) is int
                                        and event["ID"]==self.mining_provisional
                                        and str(event.get("SRVType","")).casefold()=="mev_rhino"):
                                    self.mining_dock_at=when
                                self.mining_vehicle=False
                                self.mining_srv_type=None
                            elif kind=="Loadout":
                                if self.inventory.ship_id is not None:
                                    if (self.mining_provisional is not None and self.mining_dock_at is not None
                                            and when is not None and 0<=(when-self.mining_dock_at).total_seconds()<=5
                                            and self.inventory.ship_id!=self.mining_provisional
                                            and str(event.get("Ship","")).casefold()!="mev_rhino"):
                                        # Explicit matching SRV dock and immediate
                                        # mothership loadout identify one operation,
                                        # not a change of mining ship.
                                        for tracker in (self.mining,self.mining_display):
                                            tracker.adopt_mothership(self.mining_provisional,self.inventory.ship_id)
                                    self.mining_provisional=None
                                    self.mining_dock_at=None
                                    self.mining_vehicle=False
                                    self.mining_srv_type=None
                                else:self.mining_vehicle=None
                            elif kind=="LaunchSRV" and event.get("PlayerControlled") is not False:
                                self.mining_vehicle=True
                                self.mining_srv_type="mev_rhino" if str(event.get("SRVType","")).casefold()=="mev_rhino" and event.get("PlayerControlled") is True else None
                            elif kind in ("Disembark","Died","Shutdown","ShipyardSwap","ShipyardBuy","ShipyardNew"):
                                self.mining_vehicle=None
                                self.mining_srv_type=None
                                if kind!="Disembark":
                                    self.mining_provisional=None
                                    self.mining_dock_at=None
                            elif kind=="Embark":
                                self.mining_vehicle=True if event.get("SRV") is True else False if event.get("SRV") is False else None
                                if self.mining_vehicle is not True:self.mining_srv_type=None
                            # MiningRefined and SRV cargo collection require a
                            # qualified vehicle; cargo totals never imply output.
                            nav=self.navigation.system or {}
                            production=kind in ("MiningRefined","CollectCargo")
                            valid_vehicle=not production or self.mining_vehicle is not None
                            if production:
                                source_id=sha256((newest.name+":"+str(start)+":").encode("utf-8")+line).hexdigest()
                            else:source_id=None
                            args=(self.observation.commander,event,nav.get("name",""),nav.get("address",""),
                                  self.inventory.ship_id,self.mining_vehicle is True,station,self.mining_srv_type,source_id)
                            if appending and newest==latest and (self._fresh_append or kind=="Shutdown") and not (self.activity and self.activity.gap) and valid_vehicle:
                                self.mining.observe(*args)
                            if self.mining_display_qualified:
                                if (when is None or when>datetime.now(timezone.utc)
                                        or self.mining_display_at is not None and when<self.mining_display_at
                                        or self.observation.shutdown_observed):
                                    self.mining_display_qualified=False
                                else:
                                    self.mining_display_at=when
                                    if valid_vehicle:
                                        self.mining_display.observe(*args)
                                        if production and not appending and self.mining_display.session:
                                            self.mining_display_recovered=self.mining_display.session["id"]
                            self.shadow.observe(self.observation.commander, event)
                            if self.local_intelligence is not None and appending and newest==latest:
                                # Only newly appended records are live collector inputs.
                                # Historical scanning belongs to the separate collector.
                                try:
                                    self.local_intelligence.observe(self.directory,self.observation.commander,
                                        event,self.observation.game_version)
                                except Exception:
                                    pass  # Local evidence must never block the journal or writer.
                            if self.activity is not None:
                                source_identity={"file":newest.name,"offset":start,"sha256":sha256(line).hexdigest()}
                                self.activity.observe(self.observation.commander,event,source_identity)
                                self.snapshot_preview.observe(self.observation.commander,event,source_identity)
                                # Market.json is matched by exact event timestamp, dock
                                # and MarketID. Resolve this append before a later
                                # Undocked or Docked record can discard its reference.
                                # The later caught-up resolution remains for a sidecar
                                # that is still being written.
                                if event.get("event")=="Market" and self.report_capture is not None and self.report_capture.active:
                                    self.snapshot_preview.resolve(self.directory)
                                if self.report_capture is not None and self.report_capture.active:
                                    shapes=[]
                                    if getattr(self.report_capture,"supports_mission_sync",False):
                                        operation=self.cargo_missions.operation(event,self.observation.commander)
                                        if operation is not None:
                                            shapes.append(("mission_sync",source_identity,operation))
                                    if self.activity.rows:
                                        row=self.activity.rows[-1]
                                        if row.get("sourceIdentity")==source_identity and row.get("offlineContractRow") is not None:
                                            shapes.append(("activity",source_identity,row["offlineContractRow"]))
                                    for kind,payload in self.snapshot_preview.latest.items():
                                        if self.snapshot_preview.sources.get(kind)==source_identity:
                                            if (kind=="facility_visit" and event.get("event")=="Docked"
                                                    and appending and newest==latest and self._fresh_append
                                                    and when is not None and 0<=(datetime.now(timezone.utc)-when).total_seconds()<=90
                                                    and not self.activity.gap and self.eddn_reporter is not None
                                                    and self.eddn_reporter.scope() is not None
                                                    and self.eddn_collector.live and self.eddn_collector.dock
                                                    and self.eddn_collector.dock[0]==payload.get("stationName")
                                                    and str(self.eddn_collector.dock[1])==payload.get("marketId")
                                                    and self.eddn_collector.docked_at==when):
                                                # This detached marker is a prerequisite, not
                                                # permission for the website to publish. Members
                                                # must also opt into the Frontier public lookup.
                                                payload={**payload,"eddnDock":{"version":1,**self.eddn_collector.flags}}
                                            shapes.append((kind,source_identity,payload))
                                    if self.activity.gap:
                                        self.report_capture.halt("journal_gap")
                                    else:
                                        self.report_capture.accept(self.observation.commander,identity,source_identity,self.offset,event,shapes)
                                if event.get("event")=="LoadGame" and not self.activity_recovery_attempted:
                                    self.activity_recovery_attempted=True
                                    if not self.activity.gap:
                                        seed,state=recover_activity_history(self.directory,newest,self.observation.commander,
                                            self.observation.game_version,stamp(event.get("timestamp")),archive=self.activity_archive)
                                        self.activity.history_status=state
                                        if seed is not None:
                                            self.activity.restore_context(seed)
                            if self.shadow_surveyor is not None:
                                self.shadow_surveyor.observe(self.observation.commander, event)
                            if self.persistent_surveyor is not None:
                                self.persistent_surveyor.observe(self,event,
                                    live_append=bool(appending and self._fresh_append
                                        and not self.observation.shutdown_observed))
                # Resolve only after all available journal entries have been read.
                # A still-unread mutation might otherwise invalidate the reference.
                size = os.fstat(stream.fileno()).st_size
                replaying = newest != latest
                if not replaying and stream.tell() == self.offset and size == self.offset:
                    try:
                        self.eddn_collector.resolve(self.directory,self.eddn_reporter,datetime.now(timezone.utc))
                    except Exception:
                        self.eddn_collector.reset(self.eddn_reporter)
                    self.inventory.resolve(self.directory)
                    self.route.resolve(self.directory)
                    if self.snapshot_preview is not None:
                        self.snapshot_preview.resolve(self.directory)
                        if self.report_capture is not None and self.report_capture.active and "market" in self.snapshot_preview.latest:
                            self.report_capture.delayed_market(self.snapshot_preview.sources.get("market"),self.snapshot_preview.latest["market"])
                self._caught_up=not replaying and size==self.offset and not self.partial_line and not self.discarding and self._clock_wait is None
                self._append_continuity=bool(appending and not replaying and not self.discarding
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap))
                drained_shutdown=(draining_session and size==self.offset
                    and not self.partial_line and not self.discarding and self._clock_wait is None
                    and self.observation.shutdown_observed)
                return self.snapshot("observed", unread=replaying or size > self.offset, replaying=replaying,
                    drained_prior_shutdown=drained_shutdown)
        except OSError:
            self.eddn_collector.reset(self.eddn_reporter)
            self.inara_collector.reset()
            self._caught_up=False
            self._append_continuity=False
            self._clock_wait=None
            self._clock_presentation_safe=False
            self._clock_blocked=False
            self._fresh_append=None
            self.hud.reset()
            self.raven_shutdown=self.raven_restart=None
            self.mission_intelligence=MissionIntelligence()
            self.cargo_missions=CargoMissions()
            self.pickup_journal.reset()
            self._discard_mining("Observation scope changed")
            if self.report_capture is not None:
                self.report_capture.halt("journal_unavailable")
            # Do not serve previously observed identity as a fresh successful read.
            return self.snapshot("unavailable")

    def reporting_evidence(self, snapshot, *, require_recent=True, now=None):
        """Separate production eligibility evidence; never promote preview rows.

        Version/mode are observed from the journal, not inferred from the
        executable name. A current append after catch-up is required before
        activation. This is not proof of a running OS process.
        """
        obs=self.observation
        proof=self._fresh_append
        now=now or datetime.now(timezone.utc)
        observed=stamp(obs.timestamp)
        if (snapshot.get("status")!="observed" or snapshot.get("unread") is not False
                or not self._caught_up or self.path is None or not obs.commander or not obs.system
                or obs.shutdown_observed or not live_version(obs.game_version)
                or obs.game_mode not in ("Open","Solo","Group") or self.activity is None
                or self.activity.gap or observed is None or observed>now
                or proof is None or proof[:3]!=(journal_key(self.path)[0],obs.commander,obs.game_version)
                or proof[3]>now):
            return False
        return not require_recent or (now-proof[3]).total_seconds()<=120

    def snapshot(self, status: str, unread: bool = False, replaying: bool = False,
                 drained_prior_shutdown: bool = False) -> dict:
        dashboard=status_snapshot(self.directory)
        if status=="observed" and not unread and not self.observation.shutdown_observed:
            self.hud.observe_ship_link_status(dashboard)
            self.inventory.observe_dashboard(dashboard,self.hud.view())
        navigation_map=self.route.map_view() if (
            status=="observed" and not unread and self.observation.commander and not self.observation.shutdown_observed
            and not (self.activity and self.activity.gap) and self._clock_wait is None) else None
        if (navigation_map is not None and self.travel_history is not None and self._caught_up
                and live_version(self.observation.game_version) and self.observation.game_mode in ("Open","Solo","Group")):
            navigation_map["history"]=self.travel_history.update(self.observation.commander,self.path,
                self.navigation.system,navigation_map["visits"],self.observation.timestamp,live_version)
        from community_links import observed_location
        community_location=observed_location(self.observation,self.navigation.snapshot(),self.eddn_collector) if (
            navigation_map is not None and self._caught_up and not replaying and not self._clock_blocked) else None
        result = {"status": status, "historicalOnly": True, "liveGalaxyVerified": False,
                "communityLocation":community_location,
                "unread": unread, "replayingPriorPart": replaying,
                "liveAppendCatchup": bool(status=="observed" and unread and not replaying
                    and self._append_continuity and self._fresh_append and not self._clock_blocked),
                "journalClock": ("ahead" if self._clock_blocked else "waiting" if self._clock_wait else None),
                "journalClockPresentationSafe":bool(self._clock_wait and not self._clock_blocked and self._clock_presentation_safe),
                "observation": asdict(self.observation)
                if status == "observed" else None,
                "dashboard": dashboard,
                "hudObservation":self.hud.view() if status=="observed" else None,
                "missionIntelligence":self.mission_intelligence.snapshot(datetime.now(timezone.utc).timestamp()) if status=="observed" else None,
                "footMissions":self.mission_intelligence.foot_view(datetime.now(timezone.utc).timestamp(),self.observation.system,
                    backpack=self.inventory.odyssey_tracker.backpack,load_at=self.hud.load_at.timestamp() if self.hud.load_at else None) if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "cargoMissions":self.cargo_missions.view() if status=="observed" else None,
                "navigationObservation": self.navigation.snapshot() if status == "observed" else None,
                "routeRecovery": self.route.snapshot(recovering=unread) if status == "observed" else None,
                "navigationMap": navigation_map,
                "flightBriefing": self.route.briefing.view(recovering=unread) if (
                    status=="observed" and self.observation.commander and not self.observation.shutdown_observed
                    and not (self.activity and self.activity.gap) and self._clock_wait is None) else None,
                "inventory": self.inventory.snapshot() if status == "observed" else None,
                "materialInventory": self.inventory.material_tracker.snapshot() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "odysseyInventory": self.inventory.odyssey_tracker.snapshot() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "engineerProgress": self.inventory.engineer_tracker.snapshot() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "shipEngineering": self.inventory.ship_engineering.snapshot() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "personalEquipment": self.inventory.personal_equipment.snapshot() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "activeFootLoadout": self.inventory.personal_equipment.active_loadout() if (
                    status=="observed" and not unread and self.observation.commander
                    and not self.observation.shutdown_observed and not (self.activity and self.activity.gap)
                    and self._clock_wait is None and live_version(self.observation.game_version)
                    and self.observation.game_mode in ("Open","Solo","Group")) else None,
                "shadowIntelligence": self.shadow.snapshot() if status == "observed" else None,
                "shadowSurveyor": self.shadow_surveyor.snapshot()
                if status == "observed" and self.shadow_surveyor is not None else None}
        result["pickupJournal"]=self.pickup_journal.view(bool(
            status=="observed" and not unread and not replaying and self._caught_up
            and not self.observation.shutdown_observed and self.observation.commander
            and live_version(self.observation.game_version) and self.observation.game_mode in ("Open","Solo","Group")
            and not (self.activity and self.activity.gap) and not self._clock_wait and not self._clock_blocked))
        # Private local lifecycle evidence, not part of the HUD HTTP projection.
        if status=="observed" and ((not unread and not replaying and self._caught_up) or drained_prior_shutdown):
            if (self.raven_shutdown is not None and self.observation.shutdown_observed
                    and self.hud.epoch==self.raven_shutdown["shutdownEpoch"]):
                result["ravenShutdown"]=dict(self.raven_shutdown)
        if (status=="observed" and self.raven_restart is not None and not self.observation.shutdown_observed
                and self.observation.commander in ("",self.raven_restart["commander"])
                and self.raven_restart.get("toEpoch",self.hud.epoch)==self.hud.epoch):
            result["ravenCleanRestart"]=dict(self.raven_restart)
        result["activityPreview"] = self.activity.snapshot(unread) if self.activity is not None and status=="observed" else None
        if self.activity is not None:
            match=ACTIVITY_SESSION_NAME.fullmatch(self.path.name) if self.path is not None else None
            result["commanderActivity"]=history_view(result,match[1] if match else None,self.activity_archive)
        result["websiteSnapshotPreview"] = self.snapshot_preview.snapshot(unread) if self.snapshot_preview is not None and status=="observed" else None
        result["fuelEstimate"] = estimate(result)
        if status=="observed" and not unread:
            # The local mining session is separate from cargo ownership and
            # website reporting. HUD projects matching hold evidence below.
            now=datetime.now(timezone.utc).timestamp()
            if self.snapshot_preview is not None and not self.activity.gap:
                self.mining.market_snapshot(self.snapshot_preview.latest.get("market"),now)
            hold=hold_from_inventory(self.inventory.snapshot())
            if self.mining_display_qualified and self._caught_up and not (self.activity and self.activity.gap):
                if self.snapshot_preview is not None and not self.activity.gap:
                    self.mining_display.market_snapshot(self.snapshot_preview.latest.get("market"),now)
                result["miningSession"]=self.mining_display.snapshot(hold,now)
                if (self.mining_display.session and self.mining_display.session["id"]==self.mining_display_recovered):
                    result["miningSession"]["recoveredFromJournal"]=True
            else:
                result["miningSession"]=self.mining.snapshot(hold,now)
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal-dir", type=Path, default=default_directory())
    parser.add_argument("--shadow-surveyor", action="store_true",
                        help="Opt in to disposable historical exploration calculations.")
    args = parser.parse_args()
    surveyor = None
    if args.shadow_surveyor:
        from shadow_surveyor import ShadowSurveyor
        surveyor = ShadowSurveyor()
    try:
        reader = JournalReader(args.journal_dir, shadow_surveyor=surveyor)
        result = reader.poll()
        for _ in range(MAX_CLI_POLLS - 1):
            if not result["unread"] or (reader.partial_line and not result["replayingPriorPart"]):
                break
            result = reader.poll()
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0 if result["status"] == "observed" else 1
    finally:
        if surveyor is not None:
            surveyor.close()


if __name__ == "__main__":
    raise SystemExit(main())
