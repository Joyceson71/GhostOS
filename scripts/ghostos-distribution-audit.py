#!/usr/bin/env python3
"""Offline distribution dependency inventory; does not prove package provenance."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OWNED={"ghostctl","ghostos-memory","ghostos-desktop","linux-ghostos"}
ARCH_REPOS={"core","extra","multilib","core-testing","extra-testing","multilib-testing"}

def command(*args):
    return subprocess.run(args,check=True,capture_output=True,text=True,timeout=45,
                          env=dict(os.environ,LC_ALL="C")).stdout

def pairs(text):
    result={}
    for line in text.splitlines():
        fields=line.split()
        if len(fields)!=2 or fields[0] in result:
            raise ValueError("Malformed or duplicate installed package record")
        result[fields[0]]=fields[1]
    if not result:raise ValueError("Empty installed inventory")
    return result

def cached(text,repo):
    result={}
    for line in text.splitlines():
        fields=line.split()
        if len(fields)<3 or fields[0]!=repo or fields[1] in result:
            raise ValueError("Malformed or duplicate cached repository record")
        result[fields[1]]=fields[2]
    if not result:raise ValueError("Empty cached repository: "+repo)
    return result

def classify(installed,repos,unknown_repos):
    result={"ghostos_owned_names":[],"arch_cached_exact_version":[],"arch_cached_other_version":[],
            "other_cached_name":[],"not_in_available_cache":[]}
    for name,version in sorted(installed.items()):
        matches={repo:packages[name] for repo,packages in repos.items() if name in packages}
        if name in OWNED:group="ghostos_owned_names"
        elif any(repo in ARCH_REPOS and v==version for repo,v in matches.items()):group="arch_cached_exact_version"
        elif any(repo in ARCH_REPOS for repo in matches):group="arch_cached_other_version"
        elif matches:group="other_cached_name"
        else:group="not_in_available_cache"
        result[group].append({"name":name,"version":version,"cached_versions":matches})
    return {"counts":{key:len(value) for key,value in result.items()},
            "unavailable_cached_repositories":unknown_repos,"packages":result}

def collect():
    initial=command("/usr/bin/pacman","-Q")
    names=command("/usr/bin/pacman-conf","--repo-list").splitlines()
    if len(names)!=len(set(names)) or any(not name or name.startswith("-") for name in names):
        raise ValueError("Invalid configured repository list")
    repos={}; unavailable=[]
    for name in names:
        try:repos[name]=cached(command("/usr/bin/pacman","-Sl",name),name)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired,ValueError):
            unavailable.append(name)
    if initial!=command("/usr/bin/pacman","-Q") or names!=command("/usr/bin/pacman-conf","--repo-list").splitlines():
        raise ValueError("Package inventory or repository configuration changed during audit")
    result=classify(pairs(initial),repos,unavailable)
    result.update({"schema":1,"running_kernel":os.uname().release,"configured_repositories":names,
                   "installed_count":len(pairs(initial)),
                   "scope":"Local installed package metadata and cached repository names/versions only; no origin or signature attestation."})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--details",action="store_true",help="Include individual installed package names")
    args=p.parse_args()
    try:result=collect()
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print("BLOCKED:",exc,file=sys.stderr);return 1
    if not args.details:result.pop("packages")
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0
if __name__=="__main__":sys.exit(main())
