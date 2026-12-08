"""Explicit user-approved actions. Never dispatch model output."""
from contextlib import contextmanager
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import signal
import stat
import subprocess
import time
import uuid

from . import projects
from .memory import private_dir, safe_text

MAX_FILE=128*1024
MAX_OUTPUT=64*1024
EXTENSIONS={".py",".md",".txt",".json",".jsonc",".toml",".yaml",".yml",".js",".ts",".tsx",".jsx",".css",".html",".lua",".sh",".rs",".go",".c",".h",".cpp",".conf"}
BLOCKED=re.compile(r"(^|[_.-])(secret|secrets|credential|credentials|password|token|private|id_rsa|id_ed25519)([_.-]|$)",re.I)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def visible(text):
    return "".join(c for c in text if c in "\n\t" or c.isprintable())

def validated_path(value,allow_tool=False):
    if not isinstance(value,str) or not value or len(value)>512 or "\\" in value or not all(c.isprintable() for c in value):
        raise ValueError("Invalid relative path")
    parts=value.split("/")
    if any(not p or p.startswith(".") or p==".." or BLOCKED.search(p) for p in parts):
        raise ValueError("Hidden, sensitive, absolute or traversal paths are refused")
    path=PurePosixPath(value)
    tool=allow_tool and len(parts)==2 and parts[0]=="tools" and bool(re.fullmatch(r"(?:ghost(?:os)?(?:-[a-z0-9-]+)?|ghostctl|luna)",parts[1]))
    if not tool and path.suffix.lower() not in EXTENSIONS and path.name not in ("README","LICENSE","Makefile"):
        raise ValueError("Only supported text/code files may be accessed")
    return parts

@contextmanager
def parent_fd(root,relative,allow_tool=False):
    parts=validated_path(relative,allow_tool=allow_tool)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child
        yield fd,parts[-1]
    finally:os.close(fd)

def read_at(fd,name,missing=False):
    try:handle=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    except FileNotFoundError:
        if missing:return None,None
        raise
    with os.fdopen(handle,"rb") as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid() or st.st_mode&0o7000:
            raise ValueError("Only regular, user-owned, single-link files are supported")
        if st.st_size>MAX_FILE:raise ValueError("File exceeds 128 KiB")
        data=stream.read(MAX_FILE+1)
        if len(data)>MAX_FILE:raise ValueError("File exceeds 128 KiB")
        text=data.decode("utf-8")
        if "\x00" in text or not safe_text(text):raise ValueError("Binary or potentially sensitive text refused")
        return data,stat.S_IMODE(st.st_mode)

def project_root(memory,name):
    p=projects.project(memory,name)
    root=projects.root_for(p["path"])
    if str(root)!=p["path"]:raise ValueError("Registered project path changed")
    return p,root

def begin(memory,p,kind,details):
    ident=uuid.uuid4().hex
    with memory.connect() as db:
        db.execute("INSERT INTO actions(id,project_id,kind,details,state) VALUES(?,?,?,?,'pending')",
                   (ident,p["id"],kind,json.dumps(details)))
    return ident

def finish(memory,ident,state,result):
    with memory.connect() as db:
        db.execute("UPDATE actions SET state=?,result=?,updated=CURRENT_TIMESTAMP WHERE id=?",
                   (state,json.dumps(result),ident))

def activity(memory,name):
    p=projects.project(memory,name)
    with memory.connect() as db:
        rows=[dict(r) for r in db.execute("SELECT id,kind,details,state,result,created,updated FROM actions WHERE project_id=? ORDER BY rowid DESC LIMIT 100",(p["id"],))]
    for row in rows:
        row["details"]=json.loads(row["details"])
        row["result"]=json.loads(row["result"]) if row["result"] else None
        if row["state"]=="running":row["note"]="Unconfirmed outcome; inspect manually. Never replay automatically."
    return rows

def read(memory,name,relative):
    p,root=project_root(memory,name)
    with parent_fd(root,relative) as (fd,leaf):
        data,_=read_at(fd,leaf)
    ident=begin(memory,p,"read",{"path":relative})
    finish(memory,ident,"completed",{"bytes":len(data),"sha256":digest(data)})
    return visible(data.decode())

def list_files(memory,name):
    p,root=project_root(memory,name)
    # Git's tracked paths only; no recursive traversal of secret or ignored files.
    paths=[]
    for relative in projects.git(root,"ls-files","-z").split("\0"):
        try:validated_path(relative)
        except ValueError:continue
        paths.append(relative)
        if len(paths)>=500:break
    ident=begin(memory,p,"list",{})
    finish(memory,ident,"completed",{"count":len(paths),"limit":500})
    return paths

def search(memory,name,needle):
    if not isinstance(needle,str) or not 1<=len(needle)<=120 or not safe_text(needle) or not needle.isprintable():
        raise ValueError("Use a short non-sensitive literal search")
    p,root=project_root(memory,name)
    paths=list_files(memory,name)
    matches=[];skipped=0;deadline=time.monotonic()+5;examined=0
    for relative in paths:
        if time.monotonic()>=deadline or len(matches)>=100:break
        examined+=1
        try:
            with parent_fd(root,relative) as (fd,leaf):data,_=read_at(fd,leaf)
        except (OSError,ValueError):skipped+=1;continue
        for line_number,line in enumerate(data.decode().splitlines(),1):
            if needle.casefold() in line.casefold():
                matches.append({"path":relative,"line":line_number,"text":visible(line)[:300]})
                if len(matches)>=100:break
    ident=begin(memory,p,"search",{"query_sha256":digest(needle.encode())})
    finish(memory,ident,"completed",{"matches":len(matches),"examined":examined,"skipped":skipped})
    return {"matches":matches,"examined":examined,"skipped":skipped,"bounded":True}

def review(memory,name):
    p,root=project_root(memory,name)
    current=projects.inspect(root)
    # No arbitrary Git arguments, no remote operation and no commit messages
    # persisted: those may contain credentials or other sensitive information.
    recent=projects.git(root,"log","-5","--format=%H %aI").splitlines()
    ident=begin(memory,p,"git_review",{})
    finish(memory,ident,"completed",{"current":current,"recent_commits":recent})
    return {"current":current,"recent_commits":recent}

def diff_text(old,new,path):
    lines=difflib.unified_diff((old or b"").decode().splitlines(keepends=True),
                     new.decode().splitlines(keepends=True),fromfile="before/"+path,tofile="after/"+path)
    # Make final-newline-only edits visible rather than joining diff lines.
    return "".join(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n" for line in lines)

def approve(memory,ident,confirm,preview):
    try:accepted=confirm(ident,preview)
    except (KeyboardInterrupt,EOFError):
        finish(memory,ident,"cancelled",{});raise
    except BaseException:
        finish(memory,ident,"failed",{"reason":"approval error"});raise
    if accepted is not True:
        finish(memory,ident,"cancelled",{"reason":"approval declined"});return False
    finish(memory,ident,"running",{})
    return True

def edit(memory,name,relative,new,confirm=None,expected_sha256=None):
    if not isinstance(new,bytes) or len(new)>MAX_FILE:raise ValueError("Replacement exceeds 128 KiB")
    text=new.decode("utf-8")
    if "\x00" in text or not safe_text(text):raise ValueError("Binary or potentially sensitive replacement refused")
    p,root=project_root(memory,name)
    with parent_fd(root,relative) as (fd,leaf):
        old,mode=read_at(fd,leaf,missing=True)
        if expected_sha256 is not None and (old is None or digest(old)!=expected_sha256):
            raise ValueError("File changed since the model read it; regenerate proposal")
        if old==new:raise ValueError("No content change")
        preview=diff_text(old,new,relative)
        if old is None:preview="Create new file: "+relative+"\n"+preview
        # Preview includes exact replacement bytes via hash, including newline changes.
        preview="Project: "+p["name"]+" ("+visible(str(root))+")\n"+visible(preview)+"\nNew SHA-256: "+digest(new)
        if confirm is None:return {"preview":preview,"applied":False}
        ident=begin(memory,p,"edit",{"path":relative,"before":digest(old) if old is not None else None,
                                       "after":digest(new),"bytes":len(new)})
        if not approve(memory,ident,confirm,preview):return {"id":ident,"applied":False}
        backup=None;tmp=None
        try:
            # Re-open directory after confirmation, rejecting changed paths.
            with parent_fd(root,relative) as (fresh,leaf2):
                a,b=os.fstat(fd),os.fstat(fresh)
                if (a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino) or read_at(fresh,leaf2,missing=True)!=(old,mode):
                    raise ValueError("File or parent changed since preview")
                if old is not None:
                    backup=private_dir(memory.path.parent/"backups")/ident
                    with os.fdopen(os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as stream:
                        stream.write(old);stream.flush();os.fsync(stream.fileno())
                tmp=".luna-"+ident
                with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd),"wb") as stream:
                    stream.write(new);os.fchmod(stream.fileno(),mode if mode is not None else 0o644)
                    stream.flush();os.fsync(stream.fileno())
                if read_at(fd,leaf,missing=True)!=(old,mode):raise ValueError("File changed during edit")
                if old is None:
                    os.link(tmp,leaf,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                    os.unlink(tmp,dir_fd=fd)
                else:os.replace(tmp,leaf,src_dir_fd=fd,dst_dir_fd=fd)
                tmp=None
                os.fsync(fd)
                actual,_=read_at(fd,leaf)
                if actual!=new:raise ValueError("Post-write verification failed")
            finish(memory,ident,"completed",{"sha256":digest(new),"backup":str(backup) if backup else None})
            return {"id":ident,"applied":True,"backup":str(backup) if backup else None}
        except BaseException:
            if tmp:
                try:os.unlink(tmp,dir_fd=fd)
                except FileNotFoundError:pass
            finish(memory,ident,"failed",{"reason":"Edit not confirmed; inspect file and backup","backup":str(backup) if backup else None})
            raise

def sandbox_argv(root,relative):
    validated_path(relative)
    if not relative.endswith(".py"):raise ValueError("Only Python test scripts are supported")
    if not Path("/usr/bin/bwrap").is_file():raise ValueError("Bubblewrap unavailable; refusing unsandboxed tests")
    return ["/usr/bin/bwrap","--unshare-all","--die-with-parent","--cap-drop","ALL",
            "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib",
            "--symlink","usr/lib","/lib64","--proc","/proc","--dev","/dev","--tmpfs","/tmp",
            "--clearenv","--setenv","PATH","/usr/bin","--setenv","HOME","/tmp","--setenv","LANG","C.UTF-8",
            "--ro-bind",str(root),"/workspace","--chdir","/workspace",
            "/usr/bin/python","-I","-B","/workspace/"+relative]

def capture(argv,timeout):
    if not 1<=timeout<=120:raise ValueError("Timeout must be 1–120 seconds")
    start=time.monotonic()
    proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          start_new_session=True,env={"PATH":"/usr/bin","LANG":"C.UTF-8"})
    buffers={"stdout":bytearray(),"stderr":bytearray()};state="completed"
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout,selectors.EVENT_READ,"stdout")
            selector.register(proc.stderr,selectors.EVENT_READ,"stderr")
            while selector.get_map():
                remain=timeout-(time.monotonic()-start)
                if remain<=0:state="timed_out";break
                for key,_ in selector.select(remain):
                    data=os.read(key.fd,8192)
                    if not data:selector.unregister(key.fileobj);continue
                    allowed=MAX_OUTPUT-sum(map(len,buffers.values()))
                    buffers[key.data].extend(data[:allowed])
                    if len(data)>allowed:state="output_limit";break
                if state!="completed":break
        if state=="completed":
            try:proc.wait(timeout=max(.01,timeout-(time.monotonic()-start)))
            except subprocess.TimeoutExpired:state="timed_out"
    except KeyboardInterrupt:state="cancelled"
    except BaseException:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait();raise
    finally:
        if state!="completed" or proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        proc.wait()
        proc.stdout.close();proc.stderr.close()
    if state=="completed" and proc.returncode!=0:state="failed"
    return {"state":state,"exit_code":proc.returncode,"seconds":round(time.monotonic()-start,3),
            **{k:visible(v.decode("utf-8",errors="replace")) for k,v in buffers.items()}}

def test(memory,name,relative,timeout=30,confirm=None,record_output=False):
    if not 1<=timeout<=120:raise ValueError("Timeout must be 1–120 seconds")
    p,root=project_root(memory,name)
    argv=sandbox_argv(root,relative)
    with parent_fd(root,relative) as (fd,leaf):data,_=read_at(fd,leaf)
    snapshot=projects.inspect(root)
    details={"project":p["name"],"root":str(root),"script":relative,"sha256":digest(data),"timeout":timeout,"snapshot":snapshot,
             "sandbox":"read-only project, /usr, temporary /tmp; isolated network and PID namespace",
             "record_output":record_output}
    if confirm is None:return {"preview":details,"executed":False}
    ident=begin(memory,p,"test",details)
    if not approve(memory,ident,confirm,json.dumps(details,indent=2)):return {"id":ident,"state":"cancelled"}
    try:
        with parent_fd(root,relative) as (fd,leaf):current,_=read_at(fd,leaf)
        if data!=current or snapshot!=projects.inspect(root):raise ValueError("Script or Git state changed since approval preview")
        result=capture(argv,timeout)
        # Raw output is retained only by explicit request, with conservative secret screening.
        saved={k:v for k,v in result.items() if k not in ("stdout","stderr")}
        for key in ("stdout","stderr"):
            text=result[key]
            saved[key+"_sha256"]=digest(text.encode())
            saved[key+"_chars"]=len(text)
            if record_output and safe_text(text):saved[key]=text
            elif record_output:saved[key]="[withheld: possible sensitive content]"
            if not safe_text(text):result[key]="[withheld: possible sensitive content]"
        finish(memory,ident,result["state"],saved)
        return {"id":ident,**result}
    except BaseException:
        finish(memory,ident,"failed",{"reason":"Test did not produce a confirmed outcome"})
        raise
