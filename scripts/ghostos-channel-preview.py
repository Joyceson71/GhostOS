#!/usr/bin/env python3
"""Render a proposed GhostOS repository stanza; never enroll or contact a server."""
import argparse
import re
from urllib.parse import urlsplit
import sys

def render(endpoint):
    # Deliberately accept only ordinary HTTPS DNS names and literal path segments.
    if not endpoint.isascii() or len(endpoint)>1024 or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::443)?(?:/[A-Za-z0-9._~-]+)*/?",endpoint):
        raise ValueError("Expected HTTPS repository base URL, without credentials, query or fragment")
    parts=urlsplit(endpoint)
    host=parts.hostname
    labels=host.split(".")
    if len(labels)<2 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",label) for label in labels) or not re.search(r"[a-z]",labels[-1]):
        raise ValueError("Expected a valid DNS hostname")
    if any(part in (".","..") for part in parts.path.split("/")):
        raise ValueError("Relative path segments are not allowed")
    return "[ghostos]\nSigLevel = Required TrustedOnly\nServer = "+endpoint.rstrip("/")+"/$arch\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("endpoint",help="Reviewed HTTPS repository base URL (without architecture suffix)")
    args=p.parse_args()
    try:print(render(args.endpoint),end="")
    except ValueError as exc:
        print("BLOCKED:",exc,file=sys.stderr);return 1
    return 0

if __name__=="__main__":sys.exit(main())
