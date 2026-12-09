"""Explicit one-shot reminders, no model inference or arbitrary actions."""
import time
import uuid
import subprocess
from datetime import datetime,timezone
from .memory import safe_text
from . import wake_worker

MAX_ROWS=1000
MAX_MINUTES=525600
POLL_SECONDS=30

def schedule(memory,title,minutes,task_id=None,now=None):
    if not isinstance(title,str) or not 1<=len(title.strip())<=200 or not title.strip().isprintable() or not safe_text(title):
        raise ValueError("Use a short non-sensitive reminder title")
    if type(minutes) is not int or not 1<=minutes<=MAX_MINUTES:raise ValueError("Delay must be 1–525600 minutes")
    due=int(time.time() if now is None else now)+minutes*60
    ident=uuid.uuid4().hex
    with memory.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM reminders").fetchone()[0]>=MAX_ROWS:raise ValueError("Reminder limit reached; remove finished reminders")
        if task_id is not None:
            task=db.execute("SELECT state FROM tasks WHERE id=?",(task_id,)).fetchone()
            if not task or task["state"] in ("completed","cancelled"):raise ValueError("Choose an existing unfinished task")
        db.execute("INSERT INTO reminders(id,title,due,task_id,state) VALUES(?,?,?,?,'pending')",(ident,title.strip(),due,task_id))
    return {"id":ident,"due_utc":datetime.fromtimestamp(due,timezone.utc).isoformat(),"state":"pending","task_id":task_id}

def listing(memory):
    with memory.connect() as db:
        rows=[dict(r) for r in db.execute("""SELECT r.*,p.name AS project,t.state AS task_state FROM reminders r
            LEFT JOIN tasks t ON t.id=r.task_id LEFT JOIN projects p ON p.id=t.project_id
            ORDER BY CASE r.state WHEN 'pending' THEN 0 WHEN 'notifying' THEN 1 ELSE 2 END,r.due,id LIMIT ?""",(MAX_ROWS,))]
    for row in rows:row["due_utc"]=datetime.fromtimestamp(row["due"],timezone.utc).isoformat()
    return rows

def cancel(memory,ident):
    with memory.connect() as db:
        if db.execute("UPDATE reminders SET state='cancelled',updated=CURRENT_TIMESTAMP WHERE id=? AND state='pending'",(ident,)).rowcount!=1:
            raise ValueError("No pending reminder with that ID")
    return {"id":ident,"state":"cancelled"}

def remove(memory,ident):
    with memory.connect() as db:
        if db.execute("DELETE FROM reminders WHERE id=? AND state NOT IN ('pending','notifying')",(ident,)).rowcount!=1:
            raise ValueError("Cancel a pending reminder first; in-flight delivery cannot be removed")
    return {"id":ident,"state":"removed"}

def recover_interrupted(memory):
    # Called only by the singleton service after acquiring its socket.
    # A notification might already have been displayed before the crash.
    with memory.connect() as db:
        return db.execute("UPDATE reminders SET state='unconfirmed',updated=CURRENT_TIMESTAMP WHERE state='notifying'").rowcount

def due_count(memory,now=None):
    now=int(time.time() if now is None else now)
    with memory.connect() as db:return db.execute("SELECT count(*) FROM reminders WHERE state='pending' AND due<=?",(now,)).fetchone()[0]

def notify(count):
    # No task titles, paths, commands or account information on the desktop.
    result=subprocess.run(["notify-send","--app-name=Luna","--urgency=normal","--icon=dialog-information","Luna reminder",
        str(count)+" scheduled reminder"+("s are" if count!=1 else " is")+" due. Open Luna Home to review."],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4)
    return result.returncode==0

def poll(memory,now=None,eligible=None,send=None):
    now=int(time.time() if now is None else now)
    eligible=eligible or wake_worker.local_session
    send=send or notify
    if not due_count(memory,now):return 0
    if not eligible()[0]:return 0
    with memory.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""UPDATE reminders SET state='skipped',updated=CURRENT_TIMESTAMP
            WHERE state='pending' AND due<=? AND task_id IN (SELECT id FROM tasks WHERE state IN ('completed','cancelled'))""",(now,))
        ids=[r[0] for r in db.execute("SELECT id FROM reminders WHERE state='pending' AND due<=? ORDER BY due,id LIMIT 20",(now,))]
        db.executemany("UPDATE reminders SET state='notifying',updated=CURRENT_TIMESTAMP WHERE id=?",[(ident,) for ident in ids])
    if not ids:return 0
    # Recheck session after claim. No text is exposed in the notification.
    if not eligible()[0]:
        with memory.connect() as db:
            db.executemany("UPDATE reminders SET state='pending',updated=CURRENT_TIMESTAMP WHERE id=? AND state='notifying'",[(ident,) for ident in ids])
        return 0
    try:success=send(len(ids)) is True
    except (OSError,subprocess.SubprocessError):success=False
    # A crash between claim and final result leaves an unconfirmed notification;
    # never replay it automatically. Success means notify-send returned zero,
    # not that the user saw the message.
    with memory.connect() as db:
        db.executemany("UPDATE reminders SET state=?,updated=CURRENT_TIMESTAMP WHERE id=? AND state='notifying'",
                       [("notified" if success else "failed",ident) for ident in ids])
    return len(ids)
