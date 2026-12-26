"""Opt-in WebView2 companion; bounded inherited pipes, no listener."""
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Thread, Event
import subprocess
import sys
import os
import time
from command_deck_model import encode
from command_deck_actions import decode_action,MAX_ACTION,ActionGate
from map_browser import decode_request,MAX_WIRE,MapGate
from engineering_planner import decode_request as decode_engineering,MAX_WIRE as ENGINEERING_MAX_WIRE,EngineeringGate
MAX_INPUT=max(MAX_WIRE,ENGINEERING_MAX_WIRE,MAX_ACTION)

# Unchanged full snapshots are still delivered as heartbeats. The Deck's
# six-second stale guard remains independent of the publication cadence.
UNCHANGED_HEARTBEAT_SECONDS=2.0

class DeckPublisher:
    def __init__(self):
        if getattr(sys,"frozen",False):
            command=[sys.executable,"--command-deck-renderer"]
        else:
            command=[sys.executable,"-u",str(Path(__file__).with_name("command_deck_host.py"))]
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL,close_fds=True,
                                      env={**os.environ,"MONGREL_DECK_ENGINE_PID":str(os.getpid())})
        self.queue=Queue(maxsize=1)
        self._last_queued_raw=None
        self._last_queued_at=None
        self.stop=Event()
        self.ready=Event()
        self.close_requested=Event()
        self.channel_closed=Event()
        self.worker=Thread(target=self._write,name="CommandDeckPreview",daemon=True)
        self.worker.start()
        self.actions=Queue(maxsize=1)
        self.action_gate=ActionGate()
        self.map_requests=Queue(maxsize=1)
        self.map_gate=MapGate()
        self.engineering_requests=Queue(maxsize=1)
        self.engineering_gate=EngineeringGate()
        self.action_reader=Thread(target=self._read_actions,name="DeckActions",daemon=True)
        self.action_reader.start()

    def _read_actions(self):
        try:
            while not self.stop.is_set():
                raw=self.process.stdout.readline(MAX_INPUT+1)
                if not raw:
                    break
                if raw==b"renderer_close\n":
                    self.close_requested.set()
                    continue
                if raw==b"renderer_ready\n":
                    self.ready.set()
                    continue
                try:
                    if raw.startswith(b"map:"):
                        request=decode_request(raw)
                        if self.map_gate.accept(request):
                            self.map_requests.put_nowait(request)
                        continue
                    if raw.startswith(b"eng:"):
                        request=decode_engineering(raw)
                        if self.engineering_gate.accept(request):
                            self.engineering_requests.put_nowait(request)
                        continue
                    action=decode_action(raw)
                    if self.action_gate.accept(action):
                        self.actions.put_nowait(action)
                except (ValueError,UnicodeError,TypeError,RecursionError,Full):
                    # Reject invalid or excess requests; do not dispatch partial lines.
                    if len(raw)>MAX_INPUT and not raw.endswith(b"\n"):
                        break
        except (OSError,ValueError):
            pass
        finally:
            self.channel_closed.set()
            self.process.stdout.close()

    def take_action(self):
        if self.stop.is_set() or self.process.poll() is not None:
            return None
        try:
            return self.actions.get_nowait()
        except Empty:
            return None

    def take_map_request(self):
        if self.stop.is_set() or self.process.poll() is not None:return None
        try:return self.map_requests.get_nowait()
        except Empty:return None

    def take_engineering_request(self):
        if self.stop.is_set() or self.process.poll() is not None:return None
        try:return self.engineering_requests.get_nowait()
        except Empty:return None

    def publish(self,model):
        if self.stop.is_set() or self.process.poll() is not None:
            return False
        raw=encode(model)
        now=time.monotonic()
        # Owner-thread publication. Only suppress an identical successfully
        # queued frame, never a change (including a return to an older value).
        if (raw==self._last_queued_raw and self._last_queued_at is not None
                and now-self._last_queued_at<UNCHANGED_HEARTBEAT_SECONDS):
            return False
        try:
            self.queue.put_nowait(raw)
        except Full:
            try:
                self.queue.get_nowait()
            except Empty:
                pass
            try:
                self.queue.put_nowait(raw)
            except Full:
                return False
        self._last_queued_raw,self._last_queued_at=raw,now
        return True

    def _write(self):
        try:
            while not self.stop.is_set():
                try:
                    raw=self.queue.get(timeout=.25)
                except Empty:
                    if self.process.poll() is not None:
                        break
                    continue
                self.process.stdin.write(raw)
                self.process.stdin.flush()
        except (OSError,ValueError):
            pass
        finally:
            self.stop.set()
            try:
                self.process.stdin.close()
            except (OSError,ValueError):
                pass

    def close(self):
        self.stop.set()
        # EOF normally closes the renderer and lets its native WebView2
        # runtime dispose cleanly. Terminate only if it cannot exit.
        self.worker.join(timeout=1)
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)
            self.worker.join(timeout=1)
        self.action_reader.join(timeout=1)
