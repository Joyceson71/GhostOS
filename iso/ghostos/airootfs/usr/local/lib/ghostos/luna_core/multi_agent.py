"""Reviewed multi-file bundles, durable originals, explicit group restoration."""
import json
import os
import re
from pathlib import Path
from . import actions,agent,projects,quality
from .memory import private_dir

def read(root,path):
    with actions.parent_fd(root,path) as (fd,leaf):return actions.read_at(fd,leaf)

def allowed(memory,project,paths):
    tracked=agent.tracked(memory,project)
    for path in paths:
        if path not in tracked or Path(path).suffix.lower() not in agent.SUPPORTED or path.startswith(("iso/","docs/archive/")):
            raise ValueError("Bundle requires canonical tracked Python/JSON files")

def snapshot(root,paths):
    return {path:actions.digest(read(root,path)[0]) for path in paths}

def backup_dir(memory,ident):
    return memory.path.parent/"bundle-backups"/ident

def store_originals(memory,ident,originals):
    base=private_dir(memory.path.parent/"bundle-backups")
    folder=base/ident;folder.mkdir(mode=0o700)
    for i,data in enumerate(originals):
        with os.fdopen(os.open(folder/str(i),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
    for directory in (folder,base):
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)

def original(memory,ident,i,sha):
    folder=backup_dir(memory,ident)
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:data,_=actions.read_at(fd,str(i))
    finally:os.close(fd)
    if actions.digest(data)!=sha:raise ValueError("Bundle backup digest mismatch")
    return data

def apply(memory,project,proposal,confirm,test_script=None,timeout=30):
    if confirm is None:raise ValueError("Interactive bundle approval required")
    context=proposal.get("context");changes=proposal.get("previews")
    if not isinstance(context,dict) or not 2<=len(context)<=3 or not isinstance(changes,list) or not 1<=len(changes)<=len(context):
        raise ValueError("Invalid bundle proposal")
    p,root=actions.project_root(memory,project);allowed(memory,project,context)
    expected=dict(context);before_modes={path:read(root,path)[1] for path in context}
    if snapshot(root,context)!=expected:raise ValueError("Bundle context changed")
    git_state=projects.inspect(root)
    if git_state["conflicts"]:raise ValueError("Resolve Git conflicts before applying a bundle")
    files=[];originals=[];replacements={};diffs=[];total=0
    for row in changes:
        path=row["path"];new=row["replacement"]
        if path not in context or path in replacements or row.get("before")!=expected[path] or not isinstance(new,bytes):
            raise ValueError("Invalid or repeated bundle path")
        total+=len(new)
        if len(new)>24000 or total>12000:raise ValueError("Bundle replacement exceeds limit")
        if quality.verify(path,new)["status"]!="passed":raise ValueError("Static verification unavailable")
        old,mode=read(root,path)
        preview=actions.edit(memory,project,path,new,expected_sha256=expected[path])
        diffs.append(preview["preview"]);originals.append(old);replacements[path]=new
        files.append({"path":path,"before":expected[path],"after":actions.digest(new),"mode":mode})
    test_sha=None
    if test_script:
        if test_script in context or test_script not in agent.tracked(memory,project) or not test_script.endswith(".py"):
            raise ValueError("Choose a separate tracked Python test")
        test_sha=actions.digest(read(root,test_script)[0])
        actions.test(memory,project,test_script,timeout)
    def guard():
        allowed(memory,project,context)
        if snapshot(root,context)!=expected or any(read(root,path)[1]!=before_modes[path] for path in context):
            raise ValueError("Bundle context or permissions changed")
        if projects.inspect(root)!=git_state:raise ValueError("Repository changed since preview")
        if test_script and (test_script not in agent.tracked(memory,project) or actions.digest(read(root,test_script)[0])!=test_sha):
            raise ValueError("Test changed since preview")
    guard()
    ident=actions.begin(memory,p,"multi_edit",{"files":files,"context":context,"test":test_script,"test_sha256":test_sha})
    steps=[]
    def save(state):actions.finish(memory,ident,state,{"steps":steps})
    preview="Apply one reviewed bundle ("+str(len(files))+" changed files):"+chr(10)+chr(10).join(diffs)
    if not actions.approve(memory,ident,confirm,preview):return {"id":ident,"status":"declined","steps":[]}
    try:
        guard();store_originals(memory,ident,originals)
        save("running")
        for item in files:
            path=item["path"];guard()
            step={"path":path,"state":"running"};steps.append(step);save("running")
            def child_approval(child_id,_preview):
                guard();step["edit_id"]=child_id;save("running");return True
            result=actions.edit(memory,project,path,replacements[path],child_approval,expected_sha256=expected[path])
            if not result.get("applied"):raise ValueError("Bundle child edit not applied")
            expected[path]=item["after"]
            if snapshot(root,context)!=expected:raise ValueError("Post-write context verification failed")
            git_state=projects.inspect(root)
            step["state"]="verified";save("running")
        guard();save("completed")
    except (ValueError,OSError,RuntimeError,KeyboardInterrupt) as exc:
        save("failed")
        return {"id":ident,"status":"partial_or_unconfirmed","steps":steps,"note":"Stopped; inspect and use code-bundle-rollback to review recovery. No automatic replay.","reason":str(exc)[:200]}
    report={"id":ident,"status":"patch_verified","steps":steps,"note":"All changed bytes verified; functional correctness not established."}
    if test_script:
        def test_confirm(test_id,preview):
            guard();accepted=confirm(test_id,preview)
            if accepted is True:guard()
            return accepted is True
        try:
            test=actions.test(memory,project,test_script,timeout,test_confirm)
            guard()
            report["test"]={k:v for k,v in test.items() if k not in ("stdout","stderr")}
            report["status"]="test_passed" if test.get("state")=="completed" and test.get("exit_code")==0 else "test_not_passed"
        except (ValueError,OSError,RuntimeError,KeyboardInterrupt):
            report["status"]="test_unconfirmed"
        report["note"]="Patch remains applied; review test outcome. Bundle rollback is available."
        actions.finish(memory,ident,"completed",{"steps":steps,"test_status":report["status"],"test":report.get("test")})
    return report

def rollback(memory,project,ident,confirm=None):
    if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{32}",ident):raise ValueError("Invalid bundle ID")
    p,root=actions.project_root(memory,project)
    with memory.connect() as db:
        row=db.execute("SELECT kind,state,details FROM actions WHERE id=? AND project_id=?",(ident,p["id"])).fetchone()
    if row is None or row["kind"]!="multi_edit" or row["state"] not in ("completed","failed","running"):
        raise ValueError("No recoverable bundle in this project")
    files=json.loads(row["details"])["files"]
    if not 1<=len(files)<=3 or len({f["path"] for f in files})!=len(files):raise ValueError("Invalid bundle journal")
    allowed(memory,project,[f["path"] for f in files])
    todo=[];expected={};diffs=[]
    for i,item in enumerate(files):
        path=item["path"];current,mode=read(root,path);sha=actions.digest(current);expected[path]=sha
        if mode!=item["mode"] or sha not in (item["before"],item["after"]):
            raise ValueError("Bundle file has unrelated changes; refusing overwrite: "+path)
        if sha==item["before"]:continue
        data=original(memory,ident,i,item["before"])
        diffs.append(actions.edit(memory,project,path,data,expected_sha256=sha)["preview"])
        todo.append((item,data))
    if not todo:return {"status":"already_restored","applied":False}
    git_state=projects.inspect(root)
    def guard():
        allowed(memory,project,expected)
        if snapshot(root,expected)!=expected or projects.inspect(root)!=git_state or any(read(root,f["path"])[1]!=f["mode"] for f in files):
            raise ValueError("Rollback preview changed")
    preview="Restore bundle "+ident+chr(10)+chr(10).join(diffs)
    if confirm is None:return {"preview":preview,"applied":False}
    rid=actions.begin(memory,p,"multi_rollback",{"bundle":ident,"paths":[f["path"] for f,_ in todo]})
    if not actions.approve(memory,rid,confirm,preview):return {"id":rid,"status":"declined","applied":False}
    steps=[]
    try:
        guard()
        for item,data in todo:
            path=item["path"];guard()
            step={"path":path,"state":"running"};steps.append(step);actions.finish(memory,rid,"running",{"steps":steps})
            def child_approval(child_id,_preview):
                guard();step["edit_id"]=child_id;actions.finish(memory,rid,"running",{"steps":steps});return True
            result=actions.edit(memory,project,path,data,child_approval,expected_sha256=expected[path])
            if not result.get("applied"):raise ValueError("Restoration not verified")
            expected[path]=item["before"]
            if snapshot(root,expected)!=expected:raise ValueError("Restored bytes changed")
            git_state=projects.inspect(root);step["state"]="verified";actions.finish(memory,rid,"running",{"steps":steps})
        guard();actions.finish(memory,rid,"completed",{"steps":steps})
        return {"id":rid,"status":"restored","applied":True,"steps":steps}
    except (ValueError,OSError,RuntimeError,KeyboardInterrupt) as exc:
        actions.finish(memory,rid,"failed",{"steps":steps})
        return {"id":rid,"status":"partial_or_unconfirmed","applied":False,"steps":steps,"note":"Inspect and preview original bundle recovery again.","reason":str(exc)[:200]}
