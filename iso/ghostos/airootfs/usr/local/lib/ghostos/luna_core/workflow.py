"""Fixed local workflows, immutable preview, fail-stop execution."""
from dataclasses import dataclass
import hashlib
import json
import time
import subprocess
from . import actions,desktop,projects,system_info,stt,voice,troubleshoot

NAMES=("health","project-check","project-resume","desktop-start","troubleshoot")

@dataclass(frozen=True)
class Step:
    operation:str
    target:str=""

@dataclass(frozen=True)
class Plan:
    name:str
    steps:tuple
    project_id:int|None=None
    project_path:str|None=None
    @property
    def mutating(self):
        return any(step.operation=="launch" for step in self.steps)
    def preview(self):
        return {"workflow":self.name,"steps":[{"operation":s.operation,"target":s.target} for s in self.steps],
                "project_id":self.project_id,"project_path":self.project_path,"requires_approval":self.mutating,
                "note":"Fixed operations only. Stop on errors or unconfirmed actions. No rollback or automatic retry."}
    @property
    def ident(self):
        return hashlib.sha256(json.dumps(self.preview(),sort_keys=True).encode()).hexdigest()[:16]

def build(memory,name,project=None,app=None):
    if name not in NAMES:raise ValueError("Unknown workflow")
    if name=="troubleshoot":
        if project or app:raise ValueError("Troubleshooting takes no project or app")
        return Plan(name,(Step("troubleshoot"),Step("voice-status"),Step("stt-status")))
    if name=="health":
        if project or app:raise ValueError("Health workflow takes no project or app")
        return Plan(name,(Step("system"),Step("voice-status"),Step("stt-status")))
    if name in ("project-check","project-resume"):
        if not project or app:raise ValueError("Specify --project only")
        record,root=actions.project_root(memory,project)
        if name=="project-resume":
            return Plan(name,(Step("project-brief",project),),record["id"],str(root))
        return Plan(name,(Step("git-state",project),Step("tasks",project),Step("system")),record["id"],str(root))
    if project or app not in desktop.APPS:raise ValueError("Specify one approved --app, without --project")
    return Plan(name,(Step("system"),Step("app-check",app),Step("launch",app)))

def dispatch(memory,plan,step):
    op,target=step.operation,step.target
    if op=="troubleshoot":return troubleshoot.collect()
    if op=="system":
        data=system_info.collect()
        return {"observations":data,"threshold_findings":system_info.findings(data)}
    if op=="voice-status":return voice.status()
    if op=="stt-status":return stt.status()
    if op in ("git-state","tasks","project-brief"):
        p,root=actions.project_root(memory,target)
        if p["id"]!=plan.project_id or str(root)!=plan.project_path:raise ValueError("Project registration changed")
        if op=="git-state":return projects.inspect(root)
        if op=="project-brief":return projects.briefing(memory,target)
        rows=projects.tasks(memory,target,unfinished=True)
        return {"unfinished_tasks":len(rows)}
    if op=="app-check":
        result=next((row for row in desktop.apps() if row["id"]==target),None)
        if not result or not result["installed"]:raise ValueError("Approved app not installed")
        return result
    if op=="launch":return desktop.launch(target)
    raise ValueError("Unsupported operation")

def execute(memory,plan,confirm=None,emit=lambda row:None,run=dispatch):
    # Rebuild from fixed templates, reject forged plans before any work.
    project=plan.steps[0].target if plan.name in ("project-check","project-resume") and plan.steps else None
    app=plan.steps[-1].target if plan.name=="desktop-start" and plan.steps else None
    if build(memory,plan.name,project or None,app or None)!=plan:raise ValueError("Workflow preview is stale or invalid")
    if plan.mutating and (confirm is None or not confirm(plan.ident,json.dumps(plan.preview(),indent=2))):
        return {"workflow":plan.name,"status":"declined","steps":[]}
    rows=[];status="completed"
    memory.audit("workflow:"+plan.name,"started")
    for index,step in enumerate(plan.steps,1):
        start=time.monotonic()
        memory.audit("workflow:"+step.operation,"started")
        try:
            result=run(memory,plan,step)
            outcome="unconfirmed" if step.operation=="launch" and result.get("status")!="verified" else "completed"
            row={"step":index,"operation":step.operation,"status":outcome,"result":result}
        except KeyboardInterrupt:
            memory.audit("workflow:"+step.operation,"cancelled")
            memory.audit("workflow:"+plan.name,"cancelled")
            raise
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
            row={"step":index,"operation":step.operation,"status":"failed","error":str(exc)[:240]}
        row["seconds"]=round(time.monotonic()-start,3)
        rows.append(row);memory.audit("workflow:"+step.operation,row["status"]);emit(row)
        if row["status"]!="completed":
            status=row["status"];break
    memory.audit("workflow:"+plan.name,status)
    return {"workflow":plan.name,"status":status,"steps":rows,"not_run":len(plan.steps)-len(rows),
            "note":"Audit contains operation names and outcomes only. Prior completed steps are not rolled back."}
