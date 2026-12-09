"""Explicit local feedback, scoped and versioned. No automatic weight training."""
import json
import re
import uuid
from .memory import safe_text

MODEL="learning-note"
STYLES=("concise","detailed","step-by-step")
LIMIT=128
TOPIC=re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./+-]{0,63}")

def key(value):
    return " ".join(value.casefold().split())

def validate(kind,topic,value):
    if kind not in ("style","correction") or not isinstance(topic,str) or not isinstance(value,str):raise ValueError("Invalid lesson")
    topic=topic.strip();value=value.strip()
    if not TOPIC.fullmatch(topic) or not 1<=len(value)<=300 or not value.isprintable() or not safe_text(topic+" = "+value):
        raise ValueError("Use a short topic and non-sensitive single-line value")
    if kind=="style" and (topic!="response" or value not in STYLES):raise ValueError("Unsupported response style")
    return {"kind":kind,"topic":topic,"value":value}

def rows(db,project_id):
    result=[]
    for row in db.execute("""SELECT s.id,m.content,m.created,
        (SELECT count(*) FROM messages WHERE session_id=s.id) AS revisions
        FROM sessions s JOIN messages m ON m.id=(SELECT max(id) FROM messages WHERE session_id=s.id)
        WHERE s.model=? AND s.project_id IS ? AND m.role='user'
        ORDER BY m.id DESC LIMIT ?""",(MODEL,project_id,LIMIT+1)):
        if len(result)>=LIMIT:raise ValueError("Learning scope exceeds lesson limit")
        try:
            data=json.loads(row["content"])
            if not isinstance(data,dict) or set(data)!={"kind","topic","value"}:raise ValueError("Invalid lesson")
            note=validate(data["kind"],data["topic"],data["value"])
        except (ValueError,TypeError):continue
        result.append({**note,"id":row["id"],"updated":row["created"],"revisions":row["revisions"]})
    return result

def teach(memory,kind,topic,value,project_id=None):
    note=validate(kind,topic,value)
    with memory.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current=rows(db,project_id)
        match=next((r for r in current if r["kind"]==kind and key(r["topic"])==key(note["topic"])),None)
        if match and match["value"]==note["value"]:return {**match,"changed":False}
        if match:ident=match["id"]
        else:
            if len(current)>=LIMIT:raise ValueError("Remove a lesson before adding another")
            ident=uuid.uuid4().hex
            db.execute("INSERT INTO sessions(id,model,project_id) VALUES(?,?,?)",(ident,MODEL,project_id))
        db.execute("INSERT INTO messages(session_id,role,content) VALUES(?,?,?)",(ident,"user",json.dumps(note,ensure_ascii=False)))
    return {**note,"id":ident,"changed":True,"revisions":(match["revisions"]+1 if match else 1)}

def listing(memory,project_id=None):
    with memory.connect() as db:return rows(db,project_id)

def remove(memory,ident,project_id=None):
    with memory.connect() as db:
        cur=db.execute("DELETE FROM sessions WHERE id=? AND model=? AND project_id IS ?",(ident,MODEL,project_id))
        if cur.rowcount!=1:raise ValueError("No lesson in this scope")
    return {"removed":ident,"note":"All revisions of this lesson removed from live memory; existing backups are unchanged."}

def enabled(memory):return memory.get("learning_mode","off")=="on"

def context(memory,prompt,project_id=None,use=None):
    if not (enabled(memory) if use is None else use) or not safe_text(prompt):return ""
    # Exact scope, exact complete topic; no semantic guesses or cross-project leakage.
    normalized=key(prompt)
    notes=listing(memory,project_id)
    selected=[]
    for row in notes:
        if row["kind"]=="style":selected.insert(0,"Response style: "+row["value"])
        elif re.search(r"(?<!\w)"+re.escape(key(row["topic"]))+r"(?!\w)",normalized):
            selected.append("User correction about "+row["topic"]+": "+row["value"])
    result=[]
    for line in selected:
        if len("\n".join(result+[line]))<=600:result.append(line)
    return "\n".join(result)
