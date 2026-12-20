"""Opt-in WebView2 companion; bounded inherited pipes, no listener."""
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Thread, Event
import subprocess
import sys
import os
from command_deck_model import encode
from command_deck_actions import decode_action,MAX_ACTION,ActionGate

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
        self.stop=Event()
        self.ready=Event()
        self.close_requested=Event()
        self.channel_closed=Event()
        self.worker=Thread(target=self._write,name="CommandDeckPreview",daemon=True)
        self.worker.start()
        self.actions=Queue(maxsize=1)
        self.action_gate=ActionGate()
        self.action_reader=Thread(target=self._read_actions,name="DeckActions",daemon=True)
        self.action_reader.start()

    def _read_actions(self):
        try:
            while not self.stop.is_set():
                raw=self.process.stdout.readline(MAX_ACTION+1)
                if not raw:
                    break
                if raw==b"renderer_close\n":
                    self.close_requested.set()
                    continue
                if raw==b"renderer_ready\n":
                    self.ready.set()
                    continue
                try:
                    action=decode_action(raw)
                    if self.action_gate.accept(action):
                        self.actions.put_nowait(action)
                except (ValueError,UnicodeError,Full):
                    # Reject invalid or excess requests; do not dispatch partial lines.
                    if len(raw)>MAX_ACTION and not raw.endswith(b"\n"):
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

    def publish(self,model):
        if self.stop.is_set() or self.process.poll() is not None:
            return
        raw=encode(model)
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
                pass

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
