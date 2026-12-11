#!/usr/bin/env python3
"""Offline build-state classification regression checks."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-build-status.py")))
for active,files,error,completed,expected in (
    (True,[0,0],False,False,"building"),
    (True,[1,1],False,True,"building"),
    (False,[1,1],False,True,"awaiting_acceptance"),
    (False,[1,1],False,False,"pair_present_completion_unconfirmed"),
    (False,[1,0],False,False,"partial_packages"),
    (False,[0,1],False,True,"partial_packages"),
    (False,[0,0],False,False,"interrupted_or_not_started"),
    (False,[1,1],True,True,"build_error"),
    (False,[0,0],True,False,"build_error"),
):
    assert m["classify"](active,files,error,completed)==expected
print("Build status fixtures passed: nine active, partial, interrupted, error and completed states.")
