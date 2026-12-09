"""Bounded task decomposition, durable step journal, independent observations.

No model-generated shell commands. No automatic replay or rollback.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time
import subprocess
import uuid
from . import workflow, intent, desktop

MAX_STAGES=4
MAX_STEPS=12
ID=re.compile(r"[0-9a-f]{32}\Z")
CLASSES={
    "firefox":{"firefox","org.mozilla.firefox"},
    "code":{"code","code-oss","com.visualstudio.code"},
    "files":{"dolphin","org.kde.dolphin"},
    "terminal":{"kitty"},
    "audio":{"pavucontrol","org.pulseaudio.pavucontrol"},
}

@dataclass(frozen=True)
class Sequence:
    plans:tuple
    @property
    def name(self):return self.plans[0].name if len(self.plans)==1 else "sequence"
    @property
    def mutating(self):return any(plan.mutating for plan in self.plans)
    def preview(self):
        steps=[]
        for stage,plan in enumerate(self.plans,1):
            for step in plan.steps:
                steps.append({"stage":stage,"operation":step.operation,"target":step.target,
                              "verification": "new matching mapped window" if step.operation=="launch" else "validate observed result"})
        return {"workflow":self.name,"stages":[p.preview() for p in self.plans],"steps":steps,
                "requires_approval":self.mutating,
                "note":"Fixed plans only. Fail-stop. No automatic replay, repair or rollback."}
    @property
    def ident(self):return hashlib.sha256(json.dumps(self.preview(),sort_keys=True).encode()).hexdigest()[:16]

def compile_request(memory,request):
    text=intent.normalize(request)
    # Explicit sequence delimiters only; arbitrary conjunctions remain unsupported.
    parts=re.split(r"\s*,?\s+then\s+",text)
    if not 1<=len(parts)<=MAX_STAGES or any(not p.strip() for p in parts):
        raise ValueError("Use one to four supported actions separated by 'then'")
    plans=tuple(intent.select(memory,p) for p in parts)
    seq=Sequence(plans);validate(memory,seq)
    return seq

def validate(memory,seq):
    if not isinstance(seq,Sequence) or not 1<=len(seq.plans)<=MAX_STAGES:
        raise ValueError("Invalid task sequence")
    if sum(len(p.steps) for p in seq.plans)>MAX_STEPS:raise ValueError("Too many steps")
    for p in seq.plans:
        project=p.steps[0].target if p.name in ("project-check","project-resume") and p.steps else None
        app=p.steps[-1].target if p.name=="desktop-start" and p.steps else None
        if workflow.build(memory,p.name,project,app)!=p:raise ValueError("Stale or invalid task plan")
    return seq

def observed(step,result):
    """Check the actual evidence contract, not a model's success claim."""
    if not isinstance(result,dict):return "unconfirmed","No structured observation"
    op=step.operation
    if op=="system":
        data=result.get("observations",{})
        valid=isinstance(data,dict) and isinstance(data.get("memory"),dict) and data["memory"].get("available_mib") is not None
    elif op=="troubleshoot":
        valid=isinstance(result.get("assessment"),dict) and isinstance(result.get("observations"),dict)
    elif op=="git-state":
        valid=isinstance(result.get("head"),str) and bool(re.fullmatch(r"[0-9a-f]{40,64}",result["head"])) and all(type(result.get(k)) is int and result[k]>=0 for k in ("tracked","untracked","conflicts"))
    elif op=="project-brief":
        valid=result.get("project")==step.target and isinstance(result.get("tasks"),list) and type(result.get("unfinished_count")) is int
    elif op=="tasks":
        valid=type(result.get("unfinished_tasks")) is int and result["unfinished_tasks"]>=0
    elif op=="app-check":
        valid=result.get("id")==step.target and result.get("installed") is True
    elif op=="voice-status":
        valid=type(result.get("neural_files_present")) is bool and type(result.get("espeak_present")) is bool
    elif op=="stt-status":
        valid=type(result.get("engine_present")) is bool and type(result.get("model_present")) is bool
    else:valid=False
    return ("completed","Observation validated; not a guarantee that the system is healthy") if valid else ("unconfirmed","Expected observation missing or incomplete")

def launch_verified(key,launch=desktop.launch,windows=desktop.windows,pause=time.sleep):
    # Without a baseline, do not launch. Never confuse an old window with a new one.
    if key not in desktop.APPS:raise ValueError("Unknown application")
    if key not in CLASSES:return {"status":"unconfirmed","app":key,"reason_code":"unsupported_window_identity","note":"No reliable window identity for this app; launch not attempted"}
    before={row["address"] for row in windows()}
    response=launch(key)
    if response.get("status")!="launch_requested":
        return {"status":"unconfirmed","app":key,"reason_code":"launch_request_unknown","note":"Launch request not confirmed"}
    deadline=time.monotonic()+6
    for _ in range(15):
        try:rows=windows()
        except (ValueError,OSError,subprocess.SubprocessError):break
        if any(row["address"] not in before and row["application"].casefold() in CLASSES[key] and not row["minimized"] for row in rows):
            return {"status":"verified","app":key,"note":"New matching mapped window observed; application internals not tested"}
        if time.monotonic()>=deadline:break
        pause(.4)
    return {"status":"unconfirmed","app":key,"reason_code":"window_not_observed","note":"Launch requested, but no new matching window observed. Existing-window reuse is possible."}

def persist(memory,ident,status,rows):
    # Store only step outcomes and fixed evidence notes, never raw logs or window titles.
    with memory.connect() as db:
        db.execute("UPDATE workflow_runs SET status=?,steps=?,updated=CURRENT_TIMESTAMP WHERE id=?",
                   (status,json.dumps(rows,ensure_ascii=False),ident))

def listing(memory):
    with memory.connect() as db:
        return [dict(row) for row in db.execute("SELECT id,status,created,updated FROM workflow_runs ORDER BY rowid DESC LIMIT 50")]

def inspect(memory,ident):
    if not isinstance(ident,str) or not ID.fullmatch(ident):raise ValueError("Use a run ID from luna task-runs")
    with memory.connect() as db:
        row=db.execute("SELECT * FROM workflow_runs WHERE id=?",(ident,)).fetchone()
    if row is None:raise ValueError("Unknown task run")
    result=dict(row);result["plan"]=json.loads(result["plan"]);result["steps"]=json.loads(result["steps"])
    result["note"]="A running record may be active or interrupted. Review pending and uncertain steps; never replay automatically."
    return result

def execute(memory,seq,confirm=None,emit=lambda row:None,run=workflow.dispatch,launch=launch_verified):
    validate(memory,seq)
    preview=seq.preview()
    if seq.mutating and (confirm is None or not confirm(seq.ident,json.dumps(preview,indent=2))):
        return {"workflow":seq.name,"status":"declined","steps":[],"not_run":len(preview["steps"])}
    # Revalidate after approval, before journaling or dispatching.
    validate(memory,seq)
    ident=uuid.uuid4().hex
    journal=[dict(step,status="pending",step=i) for i,step in enumerate(preview["steps"],1)]
    with memory.connect() as db:
        db.execute("INSERT INTO workflow_runs(id,plan,status,steps) VALUES(?,?,?,?)",
                   (ident,json.dumps(preview,ensure_ascii=False),"running",json.dumps(journal,ensure_ascii=False)))
    results=[];status="completed";index=0
    for plan in seq.plans:
        for step in plan.steps:
            entry=journal[index];entry["status"]="running"
            persist(memory,ident,"running",journal)
            start=time.monotonic()
            reason_code=None
            try:
                # Recheck registration before every stage's operations.
                validate(memory,seq)
                if step.operation=="launch":
                    result=launch(step.target)
                    outcome="completed" if result.get("status")=="verified" else "unconfirmed"
                    evidence=result.get("note","Window observation unavailable")
                    if outcome!="completed":reason_code=result.get("reason_code","launch_unconfirmed")
                else:
                    result=run(memory,plan,step)
                    outcome,evidence=observed(step,result)
                    if outcome!="completed":reason_code="observation_incomplete"
                row={"step":index+1,"operation":step.operation,"status":outcome,"result":result,"verification":evidence}
            except KeyboardInterrupt:
                entry.update(status="interrupted",reason_code="interrupted",verification="Interrupted; outcome not assumed")
                persist(memory,ident,"interrupted",journal)
                raise
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                outcome="unconfirmed" if step.operation=="launch" else "failed"
                evidence="Operation failed or outcome could not be established"
                reason_code="operation_timeout" if isinstance(exc,subprocess.TimeoutExpired) else "operation_error"
                row={"step":index+1,"operation":step.operation,"status":outcome,"error":str(exc)[:240],"verification":evidence}
            elapsed=round(time.monotonic()-start,3)
            row["seconds"]=elapsed
            entry.update(status=outcome,verification=evidence,seconds=elapsed)
            if reason_code:entry["reason_code"]=reason_code;row["reason_code"]=reason_code
            results.append(row);index+=1
            status=outcome
            persist(memory,ident,"running" if outcome=="completed" and index<len(journal) else outcome,journal)
            emit(row)
            if outcome!="completed":break
        if status!="completed":break
    return {"workflow":seq.name,"run_id":ident,"status":status,"steps":results,"not_run":len(journal)-index,
            "note":"Journal records step evidence only. Review uncertain outcomes before making a new plan."}
