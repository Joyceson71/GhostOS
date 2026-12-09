"""Bounded repository-aware coding agent, with reviewed edits and tests."""
import json
import re
import os
from pathlib import Path
from contextlib import contextmanager
from . import actions,coding,projects,quality,repo_search
from .memory import safe_text
from .provider import Settings,BackendError

SUPPORTED={".py",".json"}

def tracked(memory,project):
    _,root=actions.project_root(memory,project)
    return set(projects.git(root,"ls-files","-z").split("\0"))-{""}

def eligible(memory,project,path,paths):
    if path not in paths or Path(path).suffix.lower() not in SUPPORTED:
        raise ValueError("Agent edits require tracked Python or JSON files")
    if path.startswith(("iso/","docs/archive/")):
        raise ValueError("Select canonical source, not an ISO mirror or archive")
    return coding.source(memory,project,path)

def discover(memory,project,task):
    if not isinstance(task,str) or not task.strip() or len(task)>600 or not safe_text(task):
        raise ValueError("Use a non-sensitive coding task of 1–600 characters")
    result=repo_search.search(memory,project,task)
    paths=tracked(memory,project)
    files=[]
    for hit in result["matches"]:
        path=hit["path"]
        try:text,sha=eligible(memory,project,path,paths)
        except (ValueError,OSError):continue
        if sha!=hit["sha256"]:continue
        files.append({"path":path,"line_start":hit["line_start"],"line_end":hit["line_end"],"characters":len(text),"sha256":sha})
    return {"project":project,"candidates":files,"search_complete":result["scan_complete"],
            "note":"Ranked lexical matches, not proof of relevance. Only small canonical tracked Python/JSON files are eligible."}

def prepare(memory,project,task,files=()):
    if not isinstance(task,str) or not task.strip() or len(task)>600 or not safe_text(task):
        raise ValueError("Use a non-sensitive coding task of 1–600 characters")
    if len(files)>3 or len(set(files))!=len(files):raise ValueError("Select up to three distinct files")
    selection=None
    if not files:
        selection=discover(memory,project,task)
        if not selection["candidates"]:raise ValueError("No eligible small matching source file. Use --file to select a tracked Python or JSON file")
        files=[selection["candidates"][0]["path"]]
    paths=tracked(memory,project)
    snapshots={}
    for path in files:
        text,sha=eligible(memory,project,path,paths)
        snapshots[path]={"text":text,"sha256":sha}
    if len(files)==1:
        path=files[0]
        prompt=coding.prompt_for(path,snapshots[path]["text"],task,True)
    else:
        prompt,actual=coding.bundle(memory,project,list(files),task,True)
        if actual!=snapshots:raise ValueError("Source changed during preparation")
    return {"project":project,"files":list(files),"snapshots":snapshots,"prompt":prompt,"automatic_selection":selection is not None}

def propose(memory,prepared,backend,model):
    files=prepared["files"];project=prepared["project"];snapshots=prepared["snapshots"]
    settings=Settings(model=model,context=4096,predict=1024,timeout=120,temperature=0,keep_alive=30)
    metrics={}
    options={"json_output":True} if len(files)==1 else {"json_schema":coding.proposal_schema(snapshots)}
    stream=backend.stream(settings,prepared["prompt"],metrics=metrics,**options)
    try:answer="".join(stream)
    finally:stream.close()
    if metrics.get("done_reason")!="stop":raise BackendError("Model did not confirm a complete proposal; no edits made")
    paths=tracked(memory,project)
    for path,item in snapshots.items():
        if eligible(memory,project,path,paths)[1]!=item["sha256"]:raise ValueError("Source changed; regenerate proposal")
    if len(files)>1:
        return {"previews":coding.multi_preview(memory,project,snapshots,answer,include_replacements=True),"context":{p:s["sha256"] for p,s in snapshots.items()},"metrics":metrics,"multi_file":True}
    path=files[0];new=coding.replacement(answer)
    check=quality.verify(path,new)
    if check["status"]!="passed":raise ValueError("Static verification unavailable")
    preview=actions.edit(memory,project,path,new,expected_sha256=snapshots[path]["sha256"])
    return {"path":path,"replacement":new,"before":snapshots[path]["sha256"],"preview":preview["preview"],
            "static_check":check,"metrics":metrics,"multi_file":False}

def apply(memory,project,proposal,confirm,test_script=None,timeout=30):
    if proposal.get("multi_file"):
        from . import multi_agent
        return multi_agent.apply(memory,project,proposal,confirm,test_script,timeout)
    if confirm is None:raise ValueError("Interactive approval required")
    path=proposal["path"];new=proposal["replacement"];expected=proposal["before"]
    if eligible(memory,project,path,tracked(memory,project))[1]!=expected:raise ValueError("Source changed; regenerate proposal")
    quality.verify(path,new)
    if test_script:
        if test_script==path:raise ValueError("Select a separate tracked Python test script")
        if test_script not in tracked(memory,project) or not test_script.endswith(".py"):raise ValueError("Test must be a tracked Python script")
        actions.test(memory,project,test_script,timeout)
    result=actions.edit(memory,project,path,new,confirm,expected_sha256=expected)
    if not result.get("applied"):return {"status":"declined","edit":result}
    report={"status":"patch_verified","edit":result,"note":"Applied bytes verified; functional correctness not established"}
    if test_script:
        try:
            test=actions.test(memory,project,test_script,timeout,confirm)
            report["test"]={k:v for k,v in test.items() if k not in ("stdout","stderr")}
            report["status"]="test_passed" if test.get("state")=="completed" and test.get("exit_code")==0 else "test_not_passed"
            if report["status"]!="test_passed":report["note"]="Patch remains applied. Review test outcome; use code-rollback to preview restoration."
        except (ValueError,OSError,RuntimeError) as exc:
            report.update(status="test_unconfirmed",note="Patch remains applied; test could not be confirmed. Review before rollback.")
    return report

def rollback(memory,project,ident,confirm=None):
    if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{32}",ident):raise ValueError("Use an edit ID from luna activity")
    p,root=actions.project_root(memory,project)
    with memory.connect() as db:
        row=db.execute("SELECT kind,state,details,result FROM actions WHERE id=? AND project_id=?",(ident,p["id"])).fetchone()
    if row is None or row["kind"]!="edit" or row["state"]!="completed":raise ValueError("No completed edit in this project")
    details=json.loads(row["details"]);result=json.loads(row["result"])
    path=details["path"]
    if not details.get("before") or not result.get("backup"):raise ValueError("No previous file backup; automatic deletion refused")
    if path not in tracked(memory,project):raise ValueError("File is no longer tracked")
    backup=memory.path.parent/"backups"/ident
    if result["backup"]!=str(backup):raise ValueError("Backup path mismatch")
    fd=os.open(backup.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:original,_=actions.read_at(fd,backup.name)
    finally:os.close(fd)
    if actions.digest(original)!=details["before"]:raise ValueError("Backup digest mismatch")
    if result.get("sha256")!=details["after"]:raise ValueError("Edit record inconsistent")
    return actions.edit(memory,project,path,original,confirm,expected_sha256=details["after"])
