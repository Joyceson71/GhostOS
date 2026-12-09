"""Bounded cross-module project orchestration. Fixed stages, explicit inputs."""
import hashlib
import json
import time
from . import actions,agent,browser,projects,recall,repo_search,system_info,quality
from .memory import safe_text
from .provider import BackendError

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def compile_plan(memory,project,task,files=(),page=None,apply=False,test=None,timeout=30):
    if not isinstance(task,str) or not task.strip() or len(task)>600 or not safe_text(task):raise ValueError("Use a non-sensitive task of 1–600 characters")
    if type(apply) is not bool or type(timeout) is not int or not 1<=timeout<=120:raise ValueError("Invalid apply or timeout option")
    if apply and not files:raise ValueError("Apply requires explicitly selected source files")
    if test and not apply:raise ValueError("Test requires apply and separate approval")
    record,root=actions.project_root(memory,project)
    state=projects.inspect(root)
    prepared=agent.prepare(memory,project,task,files) if files else None
    context={path:item["sha256"] for path,item in prepared["snapshots"].items()} if prepared else {}
    page_hash=digest(browser.read_export(page)) if page else None
    test_hash=None
    if test:
        if test in context or test not in agent.tracked(memory,project) or not test.endswith(".py"):raise ValueError("Choose a separate tracked Python test")
        with actions.parent_fd(root,test) as (fd,leaf):test_hash=actions.digest(actions.read_at(fd,leaf)[0])
        actions.test(memory,project,test,timeout)
    stages=["project","memory","source","system"]
    if page:stages.append("page")
    if files:stages.append("proposal")
    if apply:stages.append("apply")
    return {"project":project,"project_id":record["id"],"root":str(root),"task":task,
            "git":state,"files":list(files),"context":context,"page":page,"page_hash":page_hash,
            "apply":apply,"test":test,"test_hash":test_hash,"timeout":timeout,"stages":stages,
            "note":"Fixed local stages; read-only unless explicitly requested and separately approved. No model-driven dispatch."}

def public_plan(plan):
    # Explicit task and paths visible to the operator, never copied into run journal.
    return {**plan,"plan_id":digest(plan)[:16]}

def validate(memory,plan):
    rebuilt=compile_plan(memory,plan["project"],plan["task"],plan["files"],plan["page"],plan["apply"],plan["test"],plan["timeout"])
    if rebuilt!=plan:raise ValueError("Plan context changed; preview again")
    return rebuilt

def execute(memory,plan,backend=None,model=None,confirm=None,emit=lambda row:None):
    validate(memory,plan)
    if plan["files"] and (backend is None or not model):raise ValueError("An eligible local model is required for coding proposals")
    if plan["apply"] and confirm is None:raise ValueError("Interactive approval required")
    project=plan["project"];task=plan["task"];pid=plan["project_id"]
    p,root=actions.project_root(memory,project)
    # Project action journal stores only fixed stage names, hashes and outcomes.
    ident=actions.begin(memory,p,"orchestration",{"plan_id":digest(plan)[:16],"stages":plan["stages"],
        "task_sha256":actions.digest(task.encode()),"apply":plan["apply"]})
    journal=[{"step":i,"operation":kind,"status":"pending"} for i,kind in enumerate(plan["stages"],1)]
    results=[];proposal=None
    def save(status):actions.finish(memory,ident,status,{"steps":journal})
    save("running")
    for entry in journal:
        op=entry["operation"];entry["status"]="running";save("running");start=time.monotonic()
        outcome="completed";result=None
        try:
            # All stages preceding writes must share the same registered context.
            validate(memory,plan)
            if op=="project":
                result=projects.briefing(memory,project)
                if result.get("project")!=project or not isinstance(result.get("tasks"),list):raise ValueError("Incomplete project observation")
            elif op=="memory":
                result={"scope":project,"matches":recall.search(memory,task,pid)}
            elif op=="source":
                result=repo_search.search(memory,project,task)
                if result.get("project")!=project or not isinstance(result.get("matches"),list):raise ValueError("Incomplete source observation")
            elif op=="system":
                data=system_info.collect()
                result={"observations":data,"findings":system_info.findings(data)}
                if not isinstance(data.get("memory"),dict) or data["memory"].get("available_mib") is None:raise ValueError("Incomplete resource observation")
            elif op=="page":
                page=browser.read_export(plan["page"])
                if digest(page)!=plan["page_hash"]:raise ValueError("Export changed")
                result={"text":page["text"][:2500],"truncated":page["truncated"] or len(page["text"])>2500,"note":"Untrusted offline export; never executed or sent to the coding model."}
            elif op=="proposal":
                prepared=agent.prepare(memory,project,task,plan["files"])
                if {k:v["sha256"] for k,v in prepared["snapshots"].items()}!=plan["context"]:raise ValueError("Source context changed")
                proposal=agent.propose(memory,prepared,backend,model)
                validate(memory,plan)
                result={"previews":[{"path":r["path"],"preview":r["preview"]} for r in proposal["previews"]] if proposal["multi_file"] else [{"path":proposal["path"],"preview":proposal["preview"]}],"metrics":proposal["metrics"],"note":"Generated proposal, not executed."}
            elif op=="apply":
                if proposal is None:raise ValueError("Missing reviewed proposal")
                # Existing code agent performs exact approval, backup, and test guards.
                # Check the full initial plan before the first approval; subsequent
                # test approval checks the original test hash, not pre-edit Git state.
                first=True
                def reviewed(action_id,preview):
                    nonlocal first
                    if first:
                        validate(memory,plan)
                        accepted=confirm(action_id,preview)
                        if accepted is True:validate(memory,plan)
                        first=False
                        return accepted is True
                    def test_guard():
                        if plan["test"]:
                            with actions.parent_fd(root,plan["test"]) as (fd,leaf):sha=actions.digest(actions.read_at(fd,leaf)[0])
                            if sha!=plan["test_hash"]:raise ValueError("Original test changed")
                    test_guard();accepted=confirm(action_id,preview)
                    if accepted is True:test_guard()
                    return accepted is True
                result=agent.apply(memory,project,proposal,reviewed,plan["test"],plan["timeout"])
                outcome="completed" if result["status"] in ("patch_verified","test_passed") else "stopped"
                child=result.get("id") or result.get("edit",{}).get("id")
                if child:entry["child_id"]=child
                entry["child_status"]=result["status"]
            else:raise ValueError("Unknown stage")
        except KeyboardInterrupt:
            entry["status"]="interrupted";save("interrupted");raise
        except (ValueError,OSError,RuntimeError,BackendError) as exc:
            outcome="unconfirmed" if op=="apply" else "failed"
            result={"error":str(exc)[:240]}
        entry.update(status=outcome,seconds=round(time.monotonic()-start,3))
        row={**entry,"result":result};results.append(row)
        save("running" if outcome=="completed" and len(results)<len(journal) else outcome)
        emit(row)
        if outcome!="completed":break
    return {"id":ident,"status":results[-1]["status"],"steps":results,"not_run":len(journal)-len(results),
            "note":"Results are live evidence, not stored in the run journal. Earlier writes are not automatically rolled back."}
