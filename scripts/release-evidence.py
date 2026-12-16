#!/usr/bin/env python3
"""Require explicit, candidate-bound test evidence before staging releases.

A completed report is a maintainer attestation, not an automated runtime test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

GATES=(
    "uefi_live_boot","bios_live_boot","desktop_and_terminal",
    "native_clipboard","installer_authentication","uefi_installation",
    "uefi_installed_boot","bios_installation","bios_installed_boot",
    "installed_user_authentication","installed_admin_access",
    "installed_package_trust","installed_update","recovery",
    "ghostpresence_and_waybar","native_utilities","vault_roundtrip",
    "focus_and_snapshot_recovery","zram_and_performance","boot_artwork_and_qt",
    "six_theme_profiles","native_hover_sidebar","ghostcenter_controls",
    "ghostnetwork_connectivity","ghostupdate_and_battery","themed_maintenance",
    "window_management","developer_workflow","luna_local_memory",
    "luna_action_permissions","luna_workspace_and_startup","optional_developer_integrations",
    "animated_cursor_roles","installed_storage_maintenance",
    "luna_memory_upgrade_and_learning","luna_reviewed_agent_recovery",
    "luna_browser_review","luna_voice_handoff","luna_reminders_and_health",
    "theme_ten_full_cycles","theme_persistence_after_reboot","wallpaper_original_hashes",
    "waybar_singleton_and_recovery","sidebar_fifty_cycles","suspend_resume_five_cycles",
    "native_shell_explicit_fallback",
    "luna_dashboard_idle_backend","kernel_and_service_hardening","installed_firewall_policy",
    "ghostkernel_live_bios","ghostkernel_live_uefi","ghostkernel_installed_bios","ghostkernel_installed_uefi","ghostkernel_stock_recovery",


)
def identity(iso):
    digest,name=Path(str(iso)+".sha256").read_text().strip().split()
    commit=Path(str(iso)+".commit").read_text().strip()
    if name!=iso.name or not re.fullmatch("[0-9a-f]{64}",digest) or not re.fullmatch("[0-9a-f]{40}",commit):
        raise ValueError("Invalid ISO identity")
    if iso.is_symlink() or not iso.is_file() or not iso.stat().st_size:
        raise ValueError("Expected a nonempty regular ISO")
    with iso.open("rb") as stream:
        actual=hashlib.file_digest(stream,"sha256").hexdigest()
    if actual!=digest:
        raise ValueError("ISO bytes do not match checksum")
    return {"schema":1,"iso":iso.name,"sha256":digest,"commit":commit}
def template(iso):
    return {**identity(iso),"tests":{gate:{"status":"pending","evidence":""} for gate in GATES}}
def validate_report(data,expected):
    if not isinstance(data,dict):raise ValueError("Invalid runtime report")
    for key,value in expected.items():
        if data.get(key)!=value:
            raise ValueError(f"Runtime report does not match candidate: {key}")
    tests=data.get("tests",{})
    if not isinstance(tests,dict):
        raise ValueError("Invalid runtime test inventory")
    if set(tests)!=set(GATES):
        raise ValueError("Runtime test inventory mismatch; missing: "+", ".join(sorted(set(GATES)-set(tests)))+
                         "; unexpected: "+", ".join(sorted(set(tests)-set(GATES))))
    pending=[]
    for gate in GATES:
        test=tests[gate]
        if not isinstance(test,dict) or test.get("status")!="pass" or not isinstance(test.get("evidence"),str) or not test["evidence"].strip():
            pending.append(gate)
    if pending:
        raise ValueError("Release blocked by runtime gates: "+", ".join(pending))
def validate(iso,report):
    validate_report(json.loads(report.read_text()),identity(iso))
    print("Runtime attestation complete for this exact ISO. Review evidence before publication.")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["template","verify"])
    p.add_argument("iso",type=Path)
    p.add_argument("report",type=Path)
    args=p.parse_args()
    try:
        if args.action=="template":
            args.report.parent.mkdir(parents=True,exist_ok=True)
            with args.report.open("x") as out:
                json.dump(template(args.iso),out,indent=2)
                out.write("\n")
            print(f"Created pending test report: {args.report}")
        else:
            validate(args.iso,args.report)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as err:
        p.exit(1,f"Release evidence: {err}\n")
if __name__=="__main__":
    main()
