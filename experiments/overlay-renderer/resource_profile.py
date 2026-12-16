"""Sample the isolated lab process tree; not a production dependency.

RSS sums may double-count shared pages. CPU deltas count only intervals
where a process identity was observed at both ends; short-lived processes
can be missed. No GPU or system-wide workload attribution.
"""
import math
import time
from threading import Lock, Event, Thread
import psutil

class ResourceProfile:
    def __init__(self,pid,interval=.25):
        self.root=psutil.Process(pid)
        self.interval=interval
        self.stop_event=Event()
        self.lock=Lock()
        self.phase="startup"
        self.samples=[]
        self.previous={}
        self.previous_time=None
        self.errors=0
        self.worker=Thread(target=self.run,daemon=True)
    def set_phase(self,phase):
        with self.lock:
            self.phase=phase
    def start(self):
        self.worker.start()
    def stop(self):
        self.stop_event.set()
        self.worker.join(timeout=3)
    def run(self):
        while not self.stop_event.is_set():
            try:
                self.sample()
            except (psutil.Error,OSError):
                self.errors+=1
                self.previous={}
                self.previous_time=None
            self.stop_event.wait(self.interval)
    def sample(self):
        now=time.monotonic()
        with self.lock: phase=self.phase
        current={}
        rss=0
        child_count=0
        for proc in [self.root]+self.root.children(recursive=True):
            try:
                with proc.oneshot():
                    ident=(proc.pid,proc.create_time())
                    cpu=proc.cpu_times()
                    mem=proc.memory_info().rss
                if ident in current: continue
                current[ident]=cpu.user+cpu.system
                rss+=mem
                child_count+=int(proc.pid!=self.root.pid)
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                self.errors+=1
        if not current:
            self.previous={}
            self.previous_time=None
            return
        dt=now-self.previous_time if self.previous_time is not None else 0
        overlapping=set(current)&set(self.previous)
        delta=sum(max(0,current[k]-self.previous[k]) for k in overlapping)
        cores=delta/dt if dt>0 and overlapping else None
        self.samples.append({"phase":phase,"rssMiB":rss/1048576,"children":child_count,
                             "cpuCoreEquivalents":cores})
        self.previous=current
        self.previous_time=now
    def summary(self):
        if self.worker.is_alive():
            raise RuntimeError("resource_sampler_not_stopped")
        phases={}
        for phase in sorted({s["phase"] for s in self.samples}):
            rows=[s for s in self.samples if s["phase"]==phase]
            cpu=[s["cpuCoreEquivalents"] for s in rows if s["cpuCoreEquivalents"] is not None]
            phases[phase]={"samples":len(rows),"maxSummedRssMiB":round(max(s["rssMiB"] for s in rows),1),
                           "maxChildProcesses":max(s["children"] for s in rows),
                           "meanSampledCpuCores":round(sum(cpu)/len(cpu),3) if cpu else None}
        return {"sampleIntervalSeconds":self.interval,"logicalCpuCount":psutil.cpu_count(),
                "samples":len(self.samples),"samplingErrors":self.errors,"phases":phases,
                "limitations":["Sampled process tree only; brief processes may be missed.",
                    "Summed RSS can double-count shared memory.",
                    "CPU cores are interval estimates; no GPU attribution or gameplay benchmark."]}
