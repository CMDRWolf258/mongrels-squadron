"""Opt-in source-only WebView2 preview; one-way inherited stdin, no listener."""
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Thread, Event
import subprocess
import sys
from command_deck_model import encode

class DeckPublisher:
    def __init__(self):
        if getattr(sys,"frozen",False):
            raise RuntimeError("Preview host is not packaged yet")
        self.process=subprocess.Popen([sys.executable,"-u",str(Path(__file__).with_name("command_deck_host.py"))],
                                      stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.queue=Queue(maxsize=1)
        self.stop=Event()
        self.worker=Thread(target=self._write,name="CommandDeckPreview",daemon=True)
        self.worker.start()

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
        if self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                pass
        self.worker.join(timeout=1)
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.kill()
