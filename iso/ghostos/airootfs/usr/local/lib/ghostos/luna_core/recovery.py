"""Private SQLite snapshots and non-destructive recovery copies."""
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import time
import uuid
from .memory import SCHEMA,private_dir,private_database

LIMIT=64*1024*1024
TABLES={"sessions","messages","preferences","audit","projects","tasks","project_checks","actions"}
ID=re.compile(r"snapshot-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.sqlite3\Z")

def data_root():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"ghostos/luna"

def checked_file(path):
    path=private_database(path)
    st=path.lstat()
    parent=path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=os.getuid() or parent.st_mode&0o077:
        raise ValueError("Database directory must be private")
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
        raise ValueError("Unsafe database permissions or link")
    if not 0<st.st_size<=LIMIT:raise ValueError("Database empty or exceeds 64 MiB audit limit")
    return path

def connect_read(path):
    path=checked_file(path)
    db=sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=3)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db

def verify(path):
    deadline=time.monotonic()+15
    with closing(connect_read(path)) as db:
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (3,4,SCHEMA):raise ValueError("Unsupported Luna snapshot schema")
        tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not (TABLES|({"workflow_runs"} if version>=4 else set())|({"reminders"} if version>=5 else set())).issubset(tables):raise ValueError("Required Luna tables missing")
        if db.execute("PRAGMA quick_check(1)").fetchone()!=("ok",):
            raise ValueError("SQLite quick_check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("SQLite foreign key check failed")
    return {"status":"verified","schema":version,"bytes":Path(path).stat().st_size,
            "note":"SQLite structural and referential checks; not proof of semantic correctness."}

def copy_database(source,dest):
    # Source may be active. SQLite's online backup API includes committed WAL data.
    # Destination is a new private file, never an existing database.
    source=checked_file(source)
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
    deadline=time.monotonic()+20
    def progress(status,remaining,total):
        if time.monotonic()>deadline:raise ValueError("Database backup timed out")
        if Path(dest).stat().st_size>LIMIT:raise ValueError("Database backup exceeds limit")
    try:
        with closing(connect_read(source)) as src,closing(sqlite3.connect(dest,timeout=3)) as dst:
            src.backup(dst,pages=64,progress=progress,sleep=.05)
        result=verify(dest)
        with open(dest,"rb") as stream:os.fsync(stream.fileno())
        return result
    except BaseException:
        Path(dest).unlink(missing_ok=True)
        raise

def backup(root=None):
    root=Path(root) if root is not None else data_root()
    source=root/"memory.sqlite3"
    checked_file(source)
    directory=private_dir(root/"backups")
    ident="snapshot-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:12]+".sqlite3"
    # A private staging directory prevents partial files appearing in the list.
    with tempfile.TemporaryDirectory(prefix=".backup-",dir=directory) as stage:
        target=Path(stage)/"memory.sqlite3"
        result=copy_database(source,target)
        # Use atomic rename with unique destination in a private directory.
        final=directory/ident
        if final.exists() or final.is_symlink():raise ValueError("Snapshot name collision")
        os.rename(target,final)
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return {"id":ident,"path":str(final),**result,
            "privacy":"Contains all saved Luna data; keep private. No automatic retention/deletion."}

def snapshot_path(root,ident):
    if not isinstance(ident,str) or not ID.fullmatch(ident):raise ValueError("Use a snapshot ID from luna memory-backups")
    directory=Path(root)/"backups"
    st=directory.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Unsafe snapshot directory")
    return checked_file(directory/ident)

def listing(root=None):
    root=Path(root) if root is not None else data_root()
    directory=root/"backups"
    try:st=directory.lstat()
    except FileNotFoundError:return []
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Unsafe snapshot directory")
    rows=[]
    for path in sorted(directory.iterdir(),reverse=True)[:1000]:
        if not ID.fullmatch(path.name):continue
        try:checked_file(path)
        except (ValueError,OSError):continue
        rows.append({"id":path.name,"bytes":path.stat().st_size})
        if len(rows)>=100:break
    return rows

def recover(ident,root=None):
    root=Path(root) if root is not None else data_root()
    source=snapshot_path(root,ident)
    verify(source)
    # Never overwrite live memory. A separate XDG data tree permits inspection.
    stage=Path(tempfile.mkdtemp(prefix="recovery-",dir=source.parent))
    directory=private_dir(stage/"ghostos"/"luna")
    try:result=copy_database(source,directory/"memory.sqlite3")
    except BaseException:
        directory.rmdir();directory.parent.rmdir();stage.rmdir();raise
    return {"status":"staged","data_home":str(stage),"database":str(directory/"memory.sqlite3"),
            "verification":result,"note":"Live database unchanged. Inspect with XDG_DATA_HOME set to data_home; close Luna before any manual replacement."}
