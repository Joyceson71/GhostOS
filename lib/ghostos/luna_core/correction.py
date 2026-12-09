"""Evidence-based recovery for recorded workflows; read-only probes, never replay."""
from . import taskplan,workflow,desktop
import subprocess

READ_ONLY=frozenset(("system","troubleshoot","git-state","project-brief","tasks","app-check","voice-status","stt-status"))

def analyze(record):
    status=record["status"]
    steps=record["steps"]
    pending=[s["step"] for s in steps if s["status"]=="pending"]
    report={"run_id":record["id"],"original_status":status,"pending_steps":pending,
            "completed_steps":[s["step"] for s in steps if s["status"]=="completed"],
            "automatic_replay":False,"root_cause":"not established","can_check":False}
    if status=="completed":
        return dict(report,classification="no_failure",recommendation="All requested observations were confirmed; no recovery needed.")
    if status=="running":
        return dict(report,classification="active_or_interrupted",recommendation="Check whether the original Luna process is still active. Do not replay a running record.")
    blocked=next((s for s in steps if s["status"] in ("failed","unconfirmed","interrupted")),None)
    if blocked is None:return dict(report,classification="unknown",recommendation="Review the original journal manually.")
    op=blocked["operation"]
    reason=blocked.get("reason_code","unknown")
    report.update(step=blocked["step"],operation=op,target=blocked["target"],reason_code=reason,
                  evidence=blocked.get("verification","No historical evidence"))
    if op=="launch":
        return dict(report,classification="side_effect_uncertain",can_check=True,
                    recommendation="Inspect current app availability and matching windows. Never relaunch automatically; current window presence cannot prove the previous launch succeeded.")
    if op in READ_ONLY:
        return dict(report,classification="read_only_failure" if status=="failed" else "observation_uncertain",
                    can_check=True,recommendation="Recheck only the affected read-only observation. If it succeeds, review the remaining steps and prepare a fresh plan.")
    return dict(report,classification="unsupported",recommendation="No safe automatic diagnostic is defined for this operation.")

def reconstruct(memory,record):
    # Rebuild all stages with current registration and exact allowlisted arguments.
    plans=[]
    for stage in record["plan"]["stages"]:
        name=stage["workflow"];steps=stage["steps"]
        project=steps[0]["target"] if name in ("project-check","project-resume") else None
        app=steps[-1]["target"] if name=="desktop-start" else None
        plans.append(workflow.build(memory,name,project,app))
    seq=taskplan.validate(memory,taskplan.Sequence(tuple(plans)))
    if seq.preview()!=record["plan"]:raise ValueError("Original plan no longer matches the current registration or workflow")
    expected=seq.preview()["steps"]
    if len(expected)!=len(record["steps"]):raise ValueError("Journal step count mismatch")
    for i,(want,got) in enumerate(zip(expected,record["steps"]),1):
        if got["step"]!=i or any(got.get(k)!=want[k] for k in ("stage","operation","target")):
            raise ValueError("Journal step does not match validated plan")
    return seq

def evidence_summary(step,result):
    """Expose only small, task-specific observations, not raw diagnostics."""
    op=step.operation
    if op=="system":
        return {"available_mib":result["observations"]["memory"]["available_mib"]}
    if op=="troubleshoot":
        return {"assessment_status":result["assessment"].get("status")}
    if op=="git-state":
        return {k:result[k] for k in ("head","tracked","untracked","conflicts")}
    if op=="project-brief":
        return {"project":result["project"],"unfinished_count":result["unfinished_count"]}
    if op=="tasks":return {"unfinished_tasks":result["unfinished_tasks"]}
    if op=="app-check":return {"installed":result["installed"]}
    if op=="voice-status":return {k:result[k] for k in ("neural_files_present","espeak_present")}
    if op=="stt-status":return {k:result[k] for k in ("engine_present","model_present")}
    return {}

def check(memory,ident,run=workflow.dispatch,apps=desktop.apps,windows=desktop.windows):
    record=taskplan.inspect(memory,ident)
    report=analyze(record)
    if not report["can_check"]:return report
    try:
        seq=reconstruct(memory,record)
    except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError):
        report.update(check_status="blocked",current_evidence="Original plan could not be revalidated. Review project registration and prepare a new plan.")
        return report
    index=report["step"]-1
    pairs=[(plan,step) for plan in seq.plans for step in plan.steps]
    plan,step=pairs[index]
    if step.operation=="launch":
        try:
            installed=next((a["installed"] for a in apps() if a["id"]==step.target),None)
            classes=taskplan.CLASSES.get(step.target)
            matches=sum(w["application"].casefold() in classes and not w["minimized"] for w in windows()) if classes else None
            report.update(check_status="observed",current_evidence={"app_installed":installed,"matching_windows_now":matches},
                          recommendation="Review the current desktop. A matching window may predate the original request; no launch was attempted.")
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
            report.update(check_status="unavailable",current_evidence="App or compositor observation unavailable.")
    else:
        try:
            result=run(memory,plan,step)
            outcome,note=taskplan.observed(step,result)
            report.update(check_status="recheck_passed" if outcome=="completed" else "still_unconfirmed",
                          current_evidence=note)
            if outcome=="completed":
                report["observation"]=evidence_summary(step,result)
                report["recommendation"]="The read-only observation now passed. The original run remains unchanged; review remaining steps before preparing a new plan."
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
            report.update(check_status="still_failed",current_evidence="The fresh read-only diagnostic failed. Root cause not established.")
    memory.audit("workflow_recheck",report["check_status"])
    return report

def review(memory,ident):
    return analyze(taskplan.inspect(memory,ident))
