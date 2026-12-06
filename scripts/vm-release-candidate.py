#!/usr/bin/env python3
"""Verify a release ISO and select a candidate-specific disposable VM directory."""
import argparse
import hashlib
import importlib.util
from pathlib import Path

def candidate(iso,testing):
    # No symlinked ISO, sidecars or candidate directories.
    if iso.resolve()!=iso.absolute() or not iso.is_file() or not iso.stat().st_size:
        raise ValueError("Expected a regular, nonempty release ISO")
    for suffix in (".sha256",".commit",".build.json"):
        sidecar=Path(str(iso)+suffix)
        if not sidecar.is_file() or sidecar.is_symlink():
            raise ValueError("Missing regular ISO sidecar: "+suffix)
    spec=importlib.util.spec_from_file_location("provenance",Path(__file__).with_name("build-provenance.py"))
    provenance=importlib.util.module_from_spec(spec);spec.loader.exec_module(provenance)
    digest,commit=provenance.identity(iso)
    provenance.verify(iso)
    with iso.open("rb") as stream:
        actual=hashlib.file_digest(stream,"sha256").hexdigest()
    if actual!=digest:
        raise ValueError("ISO contents do not match checksum")
    target=testing/"candidates"/(commit+"-"+digest)
    if target.resolve()!=target.absolute():
        raise ValueError("Symlink in candidate VM directory")
    return target

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("iso",type=Path)
    p.add_argument("testing",type=Path)
    args=p.parse_args()
    try:
        # Provenance diagnostics must not be mixed into the path consumed by shell.
        import contextlib,sys
        with contextlib.redirect_stdout(sys.stderr):
            target=candidate(args.iso,args.testing)
        print(target)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        p.exit(1,"Release VM candidate: "+str(exc)+"\n")
if __name__=="__main__":main()
