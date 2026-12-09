"""Offline staged-index review; no dependency execution, installs or model calls."""
import json
import base64
import binascii
import re
import hashlib
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from . import projects
from .memory import safe_text

# Deliberately narrow, high-confidence markers; not a comprehensive detector.
MARKERS=r"-----BEGIN ([A-Z0-9 ]+ )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16}|sk_live_[A-Za-z0-9]{20,}"
MAX_PATHS=10000
MAX_LOCKS=8
MAX_LOCK_BYTES=2*1024*1024

def label(path):
    if not safe_text(path) or re.search(MARKERS,path) or not path.isprintable():return "[redacted path]"
    return path[:240]

def risky_path(path):
    name=PurePosixPath(path).name.lower()
    return ((name==".env" or name.startswith(".env.")) and not name.endswith((".example",".sample",".template"))) or name in ("id_rsa","id_ed25519","credentials.json","service-account.json") or name.endswith((".p12",".pfx",".key"))

def lock_review(raw):
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("lockfileVersion") not in (2,3) or not isinstance(data.get("packages"),dict):
        raise ValueError("Unsupported npm lock format")
    counts={"entries":0,"nonstandard_source":0,"missing_integrity":0,"weak_integrity":0,"install_script":0,"local_link":0}
    for name,entry in data["packages"].items():
        if not name:continue
        if not isinstance(entry,dict):raise ValueError("Invalid lock entry")
        counts["entries"]+=1
        if entry.get("hasInstallScript"):counts["install_script"]+=1
        if entry.get("link"):counts["local_link"]+=1;continue
        resolved=entry.get("resolved")
        try:
            url=urlsplit(resolved) if isinstance(resolved,str) else None
            standard=bool(url and url.scheme=="https" and url.netloc=="registry.npmjs.org" and not url.query and not url.fragment)
        except ValueError:standard=False
        if not standard:counts["nonstandard_source"]+=1
        integrity=entry.get("integrity")
        valid=False
        if isinstance(integrity,str) and re.fullmatch(r"(sha512|sha384|sha256|sha1)-[A-Za-z0-9+/]+={0,2}",integrity):
            algorithm,encoded=integrity.split("-",1)
            try:valid=len(base64.b64decode(encoded,validate=True))=={"sha512":64,"sha384":48,"sha256":32,"sha1":20}[algorithm]
            except (ValueError,binascii.Error):pass
        if not valid:counts["missing_integrity"]+=1
        elif integrity.startswith("sha1-"):counts["weak_integrity"]+=1
    return counts

def audit(path):
    root=projects.root_for(path)
    index=projects.git(root,"ls-files","--stage","-z")
    rows=[row for row in index.split("\0") if row]
    if len(rows)>MAX_PATHS:raise ValueError("Index exceeds audit limit; inspect smaller repository manually")
    regular={};skipped=0;conflicts=0
    for row in rows:
        meta,sep,name=row.partition("\t")
        parts=meta.split()
        if not sep or len(parts)!=3:raise ValueError("Invalid index entry")
        mode,oid,stage=parts
        if stage!="0":conflicts+=1;continue
        if mode not in ("100644","100755"):skipped+=1;continue
        if not re.fullmatch(r"[0-9a-f]{40,64}",oid):raise ValueError("Invalid blob ID")
        regular[name]=oid
    risky=[label(name) for name in regular if risky_path(name)]
    matches=projects.git(root,"grep","--cached","--no-textconv","--no-recurse-submodules","--threads=1","-I","-l","-z","-E","-e",MARKERS,"--",allow_no_match=True)
    found=[label(name) for name in matches.split("\0") if name]
    locks=[name for name in sorted(regular) if PurePosixPath(name).name=="package-lock.json"]
    reports=[]
    for name in locks[:MAX_LOCKS]:
        try:
            oid=regular[name]
            size=int(projects.git(root,"cat-file","-s",oid))
            if not 0<size<=MAX_LOCK_BYTES:raise ValueError("Lockfile size outside limit")
            counts=lock_review(projects.git(root,"cat-file","blob",oid))
            reports.append({"path":label(name),"status":"review" if any(v for k,v in counts.items() if k!="entries") else "no_selected_findings",**counts})
        except (ValueError,OSError,TypeError,KeyError,RecursionError):
            reports.append({"path":label(name),"status":"unavailable"})
    keys=projects.git(root,"config","--local","--no-includes","--name-only","--get-regexp",r"^(core\.(hookspath|fsmonitor|sshcommand)|filter\..*\.(clean|smudge|process)|diff\..*\.(command|textconv))$",allow_no_match=True).splitlines()
    if projects.git(root,"ls-files","--stage","-z")!=index:raise ValueError("Index changed during audit; rerun")
    incomplete=bool(conflicts or skipped or len(locks)>MAX_LOCKS or any(r["status"]=="unavailable" for r in reports))
    review=bool(risky or found or keys or incomplete or any(r["status"]=="review" for r in reports))
    return {"status":"review" if review else "no_selected_findings",
            "scope":"Current Git index only","index_sha256":hashlib.sha256(index.encode()).hexdigest(),
            "tracked_regular_entries":len(regular),"skipped_nonregular":skipped,"unmerged_entries":conflicts,
            "risky_path_count":len(risky),"risky_paths":risky[:50],
            "secret_marker_file_count":len(found),"secret_marker_paths":found[:50],
            "local_executable_git_config_count":len(keys),"npm_locks":reports,"npm_locks_skipped":max(0,len(locks)-MAX_LOCKS),
            "incomplete":incomplete,"vulnerability_scan":"not_performed",
            "note":"No file contents, credentials, Git config values, or dependency URLs reported. No history, untracked files, submodule contents, binary secret scan, vulnerability database, installs or execution. Review findings locally; false positives and missed secrets are possible."}
