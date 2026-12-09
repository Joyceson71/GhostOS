"""Explicit reviewed, half-duplex voice session. No autonomous dispatch."""
import time
from . import stt,wake,wake_worker

IDLE_SECONDS=120
MAX_TURNS=10
MAX_SESSION_SECONDS=600

class Loop:
    def __init__(self):
        self.generation=0;self.state="off";self.deadline=0.;self.started=0.;self.turns=0
    @property
    def active(self):return self.state!="off"
    def begin(self,now=None):
        if self.active:raise ValueError("Voice session already active")
        now=time.monotonic() if now is None else now
        self.generation+=1;self.started=now;self.turns=0;self.state="recording";self.deadline=0.
        return self.generation
    def valid(self,token,state=None):
        return self.active and self.generation==token and (state is None or self.state==state)
    def transition(self,token,state,now=None):
        allowed={"recording":"review","review":"thinking","thinking":"speaking","speaking":"cooldown","cooldown":"recording"}
        if not self.valid(token) or allowed.get(self.state)!=state:return False
        self.state=state
        now=time.monotonic() if now is None else now
        self.deadline=now+IDLE_SECONDS if state=="review" else 0.
        if state=="cooldown":self.turns+=1
        return True
    def expired(self,now=None):
        now=time.monotonic() if now is None else now
        return self.active and (now-self.started>=MAX_SESSION_SECONDS or (self.deadline and now>=self.deadline) or self.turns>=MAX_TURNS)
    def stop(self):
        self.generation+=1;self.state="off";self.deadline=0.

def capture(listener,seconds=5):
    """Await wake stream handoff before opening a physical input."""
    end=time.monotonic()+8
    while True:
        listener.check()
        state=wake.status()
        if state["service"] in ("inactive","failed") or (state["service"]=="active" and state["microphone"].startswith("paused:")):break
        if time.monotonic()>=end:raise ValueError("Wake microphone handoff not confirmed")
        time.sleep(.25)
    source,reason=wake_worker.eligible_source(foreground=True)
    if not source:raise ValueError(reason)
    def guard():
        listener.check()
        selected,reason=wake_worker.eligible_source(foreground=True)
        if selected!=source:raise ValueError("Microphone or session changed: "+reason)
    listener.source=source;listener.guard=guard
    return listener.listen(seconds)
