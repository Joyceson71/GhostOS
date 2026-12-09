"""Read-only project registration and evidence-backed continuation."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import selectors
import time
import uuid

STATES=("pending","in_progress","blocked","completed","failed","cancelled")
TRANSITIONS={
    "pending":{"in_progress","blocked","cancelled"},
    "in_progress":{"pending","blocked","completed","failed","cancelled"},
    "blocked":{"pending","in_progress","cancelled"},
    "failed":{"pending","in_progress","cancelled"},
    "completed":set(),"cancelled":set(),
}

def clean(value,limit=200):
    return "".join(c for c in str(value) if c.isprintable())[:limit]

def git(path,*args,allow_no_match=False):
    # Fixed read-only Git commands only; ignore repository hooks, external diff and pager.
    env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1",LC_ALL="C")
    argv=["git","--no-pager","-c","core.fsmonitor=false","-c","core.hooksPath=/dev/null",
          "-c","core.untrackedCache=false","-C",str(path),*args]
    # Drain both pipes under one deadline and bound total captured bytes.
    with subprocess.Popen(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        buffers={"out":bytearray(),"err":bytearray()}
        deadline=time.monotonic()+8
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout,selectors.EVENT_READ,"out")
            selector.register(proc.stderr,selectors.EVENT_READ,"err")
            try:
                while selector.get_map():
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise ValueError("Git inspection timed out")
                    for key,_ in selector.select(remaining):
                        data=os.read(key.fd,65536)
                        if not data:selector.unregister(key.fileobj);continue
                        buffers[key.data].extend(data)
                        if sum(map(len,buffers.values()))>4*1024**2:raise ValueError("Git output exceeds 4 MiB; inspect manually")
                proc.wait(timeout=max(.01,deadline-time.monotonic()))
            except (ValueError,subprocess.TimeoutExpired):
                proc.kill();proc.wait()
                raise ValueError("Git inspection timed out or exceeded output limit")
        if proc.returncode and not (allow_no_match and proc.returncode==1):raise ValueError("Git inspection failed: "+args[0])
        return bytes(buffers["out"]).decode(errors="replace")

def root_for(path):
    p=Path(path).expanduser().resolve(strict=True)
    if not p.is_dir():raise ValueError("Project path must be a directory")
    root=Path(git(p,"rev-parse","--show-toplevel").strip()).resolve(strict=True)
    if root!=p:raise ValueError("Register the repository root: "+str(root))
    if root in (Path("/"),Path.home()):raise ValueError("Refusing whole home or filesystem workspace")
    return root

def inspect(path):
    root=root_for(path)
    branch=clean(git(root,"rev-parse","--abbrev-ref","HEAD").strip())
    head=git(root,"rev-parse","HEAD").strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}",head):raise ValueError("Invalid Git commit")
    status=git(root,"status","--porcelain=v1","-z","--untracked-files=normal")
    entries=status.split("\0")
    counts={"tracked":0,"untracked":0,"conflicts":0}
    i=0
    while i<len(entries):
        entry=entries[i];i+=1
        if len(entry)<3:continue
        code=entry[:2]
        if code=="??":counts["untracked"]+=1
        else:
            counts["tracked"]+=1
            if code in ("DD","AU","UD","UA","DU","AA","UU"):counts["conflicts"]+=1
            if "R" in code or "C" in code:i+=1
    # Hash the observed status and tracked diff, not their contents. A diff
    # change with the same dirty-file count still invalidates the snapshot.
    diff=git(root,"diff","--no-ext-diff","--no-textconv","--binary","HEAD","--")
    return {"branch":branch,"head":head,**counts,
            "status_digest":hashlib.sha256(status.encode()).hexdigest(),
            "tracked_diff_digest":hashlib.sha256(diff.encode()).hexdigest()}

def project(memory,name=None):
    with memory.connect() as db:
        if name:
            row=db.execute("SELECT * FROM projects WHERE name=?",(name,)).fetchone()
        else:
            rows=db.execute("SELECT * FROM projects ORDER BY updated DESC LIMIT 2").fetchall()
            if len(rows)>1:raise ValueError("Select a project explicitly; run luna projects")
            row=rows[0] if rows else None
        if not row:raise ValueError("Project not registered; run luna register NAME PATH")
        return dict(row)

def register(memory,name,path):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,79}",name):raise ValueError("Use a short project name")
    root=root_for(path);state=inspect(root)
    with memory.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        by_name=db.execute("SELECT id,name,path FROM projects WHERE name=?",(name,)).fetchone()
        by_path=db.execute("SELECT id,name,path FROM projects WHERE path=?",(str(root),)).fetchone()
        if by_name is not None and by_name["path"]!=str(root):
            raise ValueError("Project name is already registered to another directory; choose a different name")
        if by_path is not None:
            if by_path["name"]!=name:
                raise ValueError("Directory already registered as "+by_path["name"]+"; use that project name")
            # Do not replace the previous continuation snapshot or any linked records.
            return {**state,"registration":"already_registered","project":name,"project_id":by_path["id"]}
        cursor=db.execute("INSERT INTO projects(name,path,snapshot) VALUES(?,?,?)",(name,str(root),json.dumps(state)))
        ident=cursor.lastrowid
    memory.audit("project_register","completed")
    return {**state,"registration":"registered","project":name,"project_id":ident}

def projects(memory):
    with memory.connect() as db:return [dict(r) for r in db.execute("SELECT name,path,updated FROM projects ORDER BY name")]

def tasks(memory,name,unfinished=False):
    p=project(memory,name)
    query="SELECT id,title,state,updated FROM tasks WHERE project_id=?"
    if unfinished:query+=" AND state NOT IN ('completed','cancelled')"
    with memory.connect() as db:return [dict(r) for r in db.execute(query+" ORDER BY updated DESC LIMIT 100",(p["id"],))]

def add_task(memory,name,title):
    from .memory import safe_text
    if not title.strip() or len(title)>500 or not safe_text(title):raise ValueError("Use a short non-sensitive task title")
    p=project(memory,name);ident=uuid.uuid4().hex
    with memory.connect() as db:db.execute("INSERT INTO tasks(id,project_id,title,state) VALUES(?,?,?,'pending')",(ident,p["id"],title))
    return ident

def change_task(memory,ident,state):
    if state not in STATES:raise ValueError("Invalid task state")
    with memory.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT state FROM tasks WHERE id=?",(ident,)).fetchone()
        if not row or state not in TRANSITIONS[row["state"]]:raise ValueError("Invalid task transition")
        db.execute("UPDATE tasks SET state=?,updated=CURRENT_TIMESTAMP WHERE id=?",(state,ident))

def continuation(memory,name=None):
    p=project(memory,name)
    current=inspect(p["path"])
    previous=json.loads(p["snapshot"])
    pending=tasks(memory,p["name"],True)
    with memory.connect() as db:
        session=db.execute("SELECT id,created,model FROM sessions WHERE project_id=? ORDER BY created DESC,rowid DESC LIMIT 1",(p["id"],)).fetchone()
        latest=dict(session) if session else None
        if latest:
            last=db.execute("SELECT content FROM messages WHERE session_id=? AND role='user' ORDER BY id DESC LIMIT 1",(latest["id"],)).fetchone()
            latest["last_saved_user_request"]=clean(last[0],500) if last else None
    # An in-progress task is not automatically replayed or marked successful.
    stale=current!=previous
    if current["conflicts"]:recommendation="Review Git conflicts before making any changes."
    elif current["tracked"] or current["untracked"]:recommendation="Review the working tree and preserve uncommitted changes."
    elif stale:recommendation="Review the changed repository state before resuming a saved task."
    elif pending:recommendation="Review the saved unfinished tasks and choose one explicitly."
    else:recommendation="No unfinished tasks recorded. Register a task before continuing."
    with memory.connect() as db:
        db.execute("INSERT INTO project_checks(project_id,snapshot) VALUES(?,?)",(p["id"],json.dumps(current)))
        db.execute("UPDATE projects SET snapshot=?,updated=CURRENT_TIMESTAMP WHERE id=?",(json.dumps(current),p["id"]))
    memory.audit("project_continue","completed")
    return {"project":p["name"],"path":p["path"],"previous":previous,"current":current,
            "changed_since_last_check":stale,"latest_saved_chat":latest,"unfinished_tasks":pending,"recommendation":recommendation,
            "note":"Task states and saved chat are user-recorded context, not verified outcomes. Tracked diffs and path status are compared; untracked file contents are not inspected. No project files changed."}

def briefing(memory,name):
    """Current Git and saved task evidence, without updating project snapshots."""
    from .memory import safe_text
    p=project(memory,name)
    current=inspect(p["path"])
    rows=tasks(memory,name,True)
    priority={"in_progress":0,"pending":1,"failed":2,"blocked":3}
    rows.sort(key=lambda row:priority.get(row["state"],4))
    visible=[{"id":row["id"],"state":row["state"],"title":clean(row["title"],130)}
             for row in rows if safe_text(row["title"])]
    if current["conflicts"]:next_step="Review merge conflicts before editing."
    elif current["tracked"] or current["untracked"]:next_step="Review existing changes before editing."
    elif visible:
        next_step="Review task: "+visible[0]["title"]+" ("+visible[0]["state"]+")."
    else:next_step="No visible unfinished task; choose or record a task."
    return {"project":name,"branch":current["branch"],"commit":current["head"][:12],
            "tracked_changes":current["tracked"],"untracked":current["untracked"],"conflicts":current["conflicts"],
            "unfinished_count":len(rows),"tasks":visible[:5],"next_step":next_step,
            "note":"Live Git status; task states are user-recorded, not verified completion. No files or task states changed."}

def chat_context(memory,name):
    from .memory import safe_text
    report=briefing(memory,name)
    branch=report["branch"] if safe_text(report["branch"]) else "[redacted]"
    lines=[f'Project: {report["project"]}; branch: {branch}; commit: {report["commit"]}.',
           f'Git: {report["tracked_changes"]} changed, {report["untracked"]} untracked, {report["conflicts"]} conflicts.',
           f'Unfinished tasks: {report["unfinished_count"]}.',
           "Suggested next review: "+report["next_step"]]
    lines.extend(t["state"]+": "+t["title"] for t in report["tasks"][:2])
    return "\n".join(lines)[:500]
