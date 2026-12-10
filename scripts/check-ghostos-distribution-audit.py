#!/usr/bin/env python3
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("ghostos-distribution-audit.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
installed=m.pairs("ghostctl 1\nlinux 2\nfoo 1\nbar 1\nbaz 1\n")
repos={"core":m.cached("core linux 2 [installed]\n","core"),"extra":{"foo":"2"},"custom":{"bar":"1"}}
r=m.classify(installed,repos,["missing"])
assert r["counts"]=={"ghostos_owned_names":1,"arch_cached_exact_version":1,"arch_cached_other_version":1,"other_cached_name":1,"not_in_available_cache":1}
assert r["unavailable_cached_repositories"]==["missing"]
for text in ("", "a 1\na 2\n", "a 1 extra"):
    try:m.pairs(text)
    except ValueError:pass
    else:raise AssertionError("Invalid inventory accepted")
try:m.cached("wrong a 1\n","core")
except ValueError:pass
else:raise AssertionError("Wrong repository accepted")
print("Distribution audit classification and malformed inventory fixtures passed.")
