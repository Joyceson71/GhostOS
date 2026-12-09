"""Scoped derived memory notes. No model inference or separate index."""
import re
import uuid
from .memory import safe_text

KINDS=("fact","preference","decision")
SCAN_LIMIT=2000
KEY=re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./-]{0,63}")
PATTERN=re.compile(r"(fact|preference|decision):[ \t]*([^=\n]+?)[ \t]*=[ \t]*(.+)",re.I)

def parse(text):
    if not isinstance(text,str) or len(text)>600 or not safe_text(text):return None
    match=PATTERN.fullmatch(text.strip())
    if not match:return None
    kind,key,value=match.groups();key=key.strip();value=value.strip()
    if not KEY.fullmatch(key) or not 1<=len(value)<=300 or not all(c.isprintable() for c in value):return None
    return kind.lower(),key,value

def add(memory,kind,key,value,project_id=None):
    if kind not in KINDS or not isinstance(key,str) or not isinstance(value,str):raise ValueError("Invalid note")
    if not KEY.fullmatch(key.strip()):raise ValueError("Invalid memory key")
    text=f"{kind}: {key.strip()} = {value.strip()}"
    note=parse(text)
    if not note:raise ValueError("Use a short key and single-line value; possible credentials are refused")
    ident=uuid.uuid4().hex
    with memory.connect() as db:
        db.execute("INSERT INTO sessions(id,model,project_id) VALUES(?,?,?)",(ident,"memory-note",project_id))
        cur=db.execute("INSERT INTO messages(session_id,role,content) VALUES(?,?,?)",(ident,"user",text))
        message_id=cur.lastrowid
    return {"session":ident,"message_id":message_id,"kind":note[0],"key":note[1],"value":note[2]}

def report(memory,project_id=None,exclude_session=None):
    with memory.connect() as db:
        rows=db.execute("""SELECT m.id,m.session_id,m.content,m.created FROM messages m
            JOIN sessions s ON s.id=m.session_id WHERE m.role='user' AND s.model!='learning-note' AND s.project_id IS ?
            AND (? IS NULL OR s.id!=?) AND length(m.content)<=600
            ORDER BY m.id DESC LIMIT ?""",(project_id,exclude_session,exclude_session,SCAN_LIMIT+1)).fetchall()
    groups={};matched=0
    for row in rows[:SCAN_LIMIT]:
        note=parse(row["content"])
        if not note:continue
        matched+=1;kind,key,value=note
        group=groups.setdefault((kind," ".join(key.casefold().split())),{"kind":kind,"key":key,"variants":{}})
        item=group["variants"].setdefault(value,{"value":value,"count":0,"latest_message_id":row["id"],
            "latest_session":row["session_id"],"created":row["created"],"source_ids":[]})
        item["count"]+=1;item["source_ids"].append(row["id"])
    result=[]
    for group in groups.values():
        variants=list(group.pop("variants").values())
        result.append({**group,"state":"conflicting" if len(variants)>1 else "consistent","variants":variants})
    return {"groups":result,"scanned":min(len(rows),SCAN_LIMIT),"truncated":len(rows)>SCAN_LIMIT,
            "explicit_notes":matched,"duplicates":matched-sum(len(g["variants"]) for g in result),
            "conflicts":sum(g["state"]=="conflicting" for g in result),
            "note":"Saved user assertions, not independently verified facts. Conflicting values remain unresolved. No source messages modified."}

def search(memory,query,project_id=None,exclude_session=None):
    if not safe_text(query) or not query.strip():return [],set()
    normalized=" ".join(re.findall(r"[\w./-]+",query.casefold()))
    ranked=[]
    for group in report(memory,project_id,exclude_session)["groups"]:
        key=" ".join(re.findall(r"[\w./-]+",group["key"].casefold()))
        if not key or (" "+key+" ") not in (" "+normalized+" "):continue
        variants=group["variants"];first=variants[0]
        prefix=f'{group["kind"].capitalize()}: {group["key"]} = '
        if group["state"]=="conflicting":
            content=prefix+"CONFLICT: "+" | ".join(v["value"][:65] for v in variants[:3])
            if len(variants)>3:content+=" | more values"
            content+=" (unresolved)"
        else:content=prefix+first["value"]
        if len(content)>300:
            content=content[:285]+"… (unresolved)" if group["state"]=="conflicting" else content[:299]+"…"
        ids={ident for v in variants for ident in v["source_ids"]}
        ranked.append((len(key),first["latest_message_id"],{"message_id":first["latest_message_id"],
            "session":first["latest_session"],"excerpt":content,"matched_terms":len(key.split()),
            "method":"consolidated","state":group["state"]},ids))
    ranked.sort(key=lambda row:(row[0],row[1]),reverse=True)
    rows=ranked[:3]
    return [r[2] for r in rows],{ident for r in rows for ident in r[3]}
