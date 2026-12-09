"""Private SQLite storage, explicit conversation retention and versioned schema."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

SCHEMA=5
# Conservative detection, not a guarantee that every possible secret is recognized.
SENSITIVE=re.compile(r"-----BEGIN [^-\n]*PRIVATE KEY-----|\b(?:password|passwd|api[_ -]?key|access[_ -]?token|authorization|secret|bearer)\s*[:= ]\s*\S+|\b(?:gh[pousr]_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]{10,})",re.I)
def safe_text(text):
    return isinstance(text,str) and not SENSITIVE.search(text)

def private_dir(path):
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Luna data directory must be owned by you and mode 0700: "+str(path))
    return path

def private_database(path):
    """Check the database and any SQLite sidecars before each connection.

    This guards accidental unsafe permissions and link substitution, not
    a malicious process running as the same user racing path operations.
    """
    path=Path(path)
    parent=path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=os.getuid() or parent.st_mode&0o077:
        raise ValueError("Luna database directory must be private")
    for suffix in ("","-journal","-wal","-shm"):
        candidate=Path(str(path)+suffix)
        try:st=candidate.lstat()
        except FileNotFoundError:
            if suffix:continue
            raise
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
            raise ValueError("Refusing unsafe Luna database or SQLite sidecar: "+candidate.name)
    return path

class Memory:
    def __init__(self,path=None):
        root=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"ghostos/luna"
        self.path=Path(path) if path else root/"memory.sqlite3"
        private_dir(self.path.parent)
        # O_EXCL prevents a pre-existing symlink from being opened as a new database.
        try:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        except FileExistsError:pass
        st=self.path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
            raise ValueError("Refusing unsafe Luna database permissions or link")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version>SCHEMA:raise ValueError("Database is newer than this Luna version")
            if version==0:
                for sql in (
                    "CREATE TABLE sessions(id TEXT PRIMARY KEY, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, model TEXT NOT NULL)",
                    "CREATE TABLE messages(id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
                    "CREATE INDEX messages_session ON messages(session_id,id)",
                    "CREATE TABLE preferences(key TEXT PRIMARY KEY,value TEXT NOT NULL)",
                    "CREATE TABLE audit(id INTEGER PRIMARY KEY, operation TEXT NOT NULL, outcome TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
                ):db.execute(sql)
                db.execute("PRAGMA user_version=1")
                version=1
            if version==1:
                for sql in (
                    "CREATE TABLE projects(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL,path TEXT UNIQUE NOT NULL,snapshot TEXT NOT NULL,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
                    "CREATE TABLE tasks(id TEXT PRIMARY KEY,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,title TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','in_progress','blocked','completed','failed','cancelled')),updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
                    "CREATE TABLE project_checks(id INTEGER PRIMARY KEY,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,snapshot TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
                    "ALTER TABLE sessions ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL",
                ):db.execute(sql)
                db.execute("PRAGMA user_version=2")
                version=2
            if version==2:
                db.execute("CREATE TABLE actions(id TEXT PRIMARY KEY,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,kind TEXT NOT NULL,details TEXT NOT NULL,state TEXT NOT NULL,result TEXT,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
                db.execute("CREATE INDEX actions_project ON actions(project_id,created)")
                db.execute("PRAGMA user_version=3")
                version=3
            if version==3:
                db.execute("CREATE TABLE workflow_runs(id TEXT PRIMARY KEY, plan TEXT NOT NULL, status TEXT NOT NULL, steps TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
                db.execute("PRAGMA user_version=4")
                version=4
            if version==4:
                db.execute("CREATE TABLE reminders(id TEXT PRIMARY KEY,title TEXT NOT NULL,due INTEGER NOT NULL,task_id TEXT REFERENCES tasks(id) ON DELETE CASCADE,state TEXT NOT NULL CHECK(state IN ('pending','notifying','notified','failed','cancelled','skipped','unconfirmed')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
                db.execute("CREATE INDEX reminders_due ON reminders(state,due)")
                db.execute("PRAGMA user_version=5")

    @contextmanager
    def connect(self):
        private_database(self.path)
        db=sqlite3.connect(self.path,timeout=5)
        db.row_factory=sqlite3.Row
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:yield db
        finally:db.close()

    def audit(self,operation,outcome):
        with self.connect() as db:db.execute("INSERT INTO audit(operation,outcome) VALUES(?,?)",(operation,outcome))

    def new_session(self,model,project_id=None):
        ident=uuid.uuid4().hex
        with self.connect() as db:db.execute("INSERT INTO sessions(id,model,project_id) VALUES(?,?,?)",(ident,model,project_id))
        return ident

    def session(self,ident):
        with self.connect() as db:
            row=db.execute("SELECT * FROM sessions WHERE id=?",(ident,)).fetchone()
            if not row:raise ValueError("Unknown session; run luna history")
            return dict(row)

    def history(self,ident,limit=4):
        self.session(ident)
        with self.connect() as db:
            return [dict(r) for r in reversed(db.execute("SELECT role,content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",(ident,limit)).fetchall())]

    def save_turn(self,ident,prompt,answer):
        if not safe_text(prompt) or not safe_text(answer):return False
        with self.connect() as db:
            db.executemany("INSERT INTO messages(session_id,role,content) VALUES(?,?,?)",[(ident,"user",prompt),(ident,"assistant",answer)])
        return True

    def sessions(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT s.*,count(m.id) AS messages FROM sessions s LEFT JOIN messages m ON m.session_id=s.id GROUP BY s.id ORDER BY s.created DESC LIMIT 100")]

    def delete(self,ident):
        with self.connect() as db:
            if db.execute("DELETE FROM sessions WHERE id=?",(ident,)).rowcount!=1:raise ValueError("Unknown session")

    def get(self,key,default=None):
        with self.connect() as db:
            row=db.execute("SELECT value FROM preferences WHERE key=?",(key,)).fetchone()
            return row[0] if row else default

    def set(self,key,value):
        with self.connect() as db:db.execute("INSERT INTO preferences VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,str(value)))
