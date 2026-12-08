#!/usr/bin/env python3
"""Register a user-local Firefox native host; never install or enable an add-on."""
import json
import os
from pathlib import Path
import stat
import tempfile

NAME="ghostos_luna_page"
def main():
    if os.geteuid()==0:raise ValueError("Run as your ordinary desktop user")
    home=Path.home()
    options=[home/".local/bin/luna-browser-host",Path("/usr/bin/luna-browser-host"),Path("/usr/local/bin/luna-browser-host")]
    host=next((p for p in options if p.is_file() and os.access(p,os.X_OK) and not p.is_symlink()),None)
    if host is None:raise ValueError("Install the Luna native host first")
    root=home/".mozilla"
    directory=root/"native-messaging-hosts"
    for path in (root,directory):
        path.mkdir(mode=0o700,exist_ok=True)
        st=path.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError("Unsafe native host directory")
    dest=directory/(NAME+".json")
    manifest={"name":NAME,"description":"GhostOS Luna selected page","path":str(host),"type":"stdio","allowed_extensions":["luna-browser@ghostos.local"]}
    if dest.exists() or dest.is_symlink():
        st=dest.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1 or dest.stat().st_size>16384 or json.loads(dest.read_text())!=manifest:raise ValueError("Existing host manifest differs; refusing overwrite")
    else:
        fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as stream:json.dump(manifest,stream,indent=2);stream.write("\n")
    print("Registered:",dest)
    print("Firefox add-on still requires explicit installation/loading.")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError) as exc:raise SystemExit(str(exc))
