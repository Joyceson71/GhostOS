#!/usr/bin/env python3
"""Fixture-only migration and rollback tests. Never modify the real desktop."""
import os
import tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
source=(root/"tools/ghost-desktop-migrate").read_text().split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0]
m={"__name__":"fixture"}
exec(compile(source,"ghost-desktop-migrate","exec"),m)
uid=os.geteuid()
def reject(func,*args):
    try:
        func(*args)
    except (ValueError,OSError):
        return
    raise AssertionError("Expected refusal")

# Use a private directory below the user's home, not a world-writable /tmp.
with tempfile.TemporaryDirectory(prefix="ghostos-migration-test-",dir=Path.home()) as temp:
    base=Path(temp)
    fake=base/"system"
    legacy=fake/"usr/local/bin"
    legacy.mkdir(parents=True)
    old=legacy/"ghost-theme"
    old.write_text("old theme\n")
    old.chmod(0o755)
    unrelated=legacy/"unrelated"
    unrelated.write_text("leave alone\n")
    state=base/"state"
    plan=m["plan_system"](fake,uid,lambda p:"")
    assert set(plan)=={old} and old.exists() and not state.exists()
    reject(m["plan_system"],fake,uid,lambda p:"other-package")
    directory=m["apply"](plan,state,uid)
    assert not old.exists() and unrelated.read_text()=="leave alone\n"
    old.write_text("later edit")
    reject(m["rollback"],directory,{old},uid)
    assert old.read_text()=="later edit"
    old.unlink()
    m["rollback"](directory,{old},uid)
    assert old.read_text()=="old theme\n" and old.stat().st_mode&0o777==0o755
    reject(m["rollback"],directory,{old},uid)
    other=legacy/"ghost-shell"
    other.symlink_to(unrelated)
    reject(m["plan_system"],fake,uid,lambda p:"")
    other.unlink()

    home=base/"home"; config=home/".config"
    hypr=config/"hypr/hyprland.lua"
    hypr.parent.mkdir(parents=True)
    initial='hl.exec_cmd(\'bash "$HOME/GhostOS/tools/ghost-theme" wallpaper\')\n-- keep my custom binding\n'
    hypr.write_text(initial)
    local=home/".local/bin/ghost-fetch"
    local.parent.mkdir(parents=True)
    local.write_text("old fetch")
    wall=config/"wallpaper"
    wall.write_text("personal")
    changes=m["plan_user"](home,config,uid)
    assert set(changes)=={hypr,local}
    assert b'/usr/bin/ghost-theme wallpaper' in changes[hypr][1][0]
    assert b'keep my custom binding' in changes[hypr][1][0]
    # Force failure on the second target; earlier target must roll back.
    original_write=m["write_file"]
    def injected(path,value,user):
        if path==local and value is None:
            raise OSError("fixture write failure")
        original_write(path,value,user)
    m["write_file"]=injected
    reject(m["apply"],changes,state,uid)
    m["write_file"]=original_write
    assert hypr.read_text()==initial and local.read_text()=="old fetch"
    directory=m["apply"](changes,state,uid)
    assert not local.exists() and wall.read_text()=="personal"
    reject(m["rollback"],directory,{hypr},uid)
    m["rollback"](directory,{hypr,local},uid)
    assert hypr.read_text()==initial and local.read_text()=="old fetch"
    assert wall.read_text()=="personal"
    # Legacy profile migration must preserve the existing data store byte-for-byte.
    legacy_profile=home/".local/bin/ghost-ritual"
    legacy_profile.write_text("old launcher")
    store=config/"ghostos/rituals.json";store.parent.mkdir();store.write_text('{"Study":["terminal"]}')
    hypr.write_text('bindcmd("CTRL + ALT + G", "ghost-ritual")\n')
    changes=m["plan_user"](home,config,uid)
    assert set(changes)=={hypr,legacy_profile,local}
    assert b'ghost-profiles' in changes[hypr][1][0] and store not in changes
    old_system=legacy/"ghost-ritual";old_system.write_text("legacy")
    assert old_system in m["plan_system"](fake,uid,lambda p:"")
    fd=m["lock_state"](state,uid)
    reject(m["lock_state"],state,uid)
    os.close(fd)
print("Desktop migration fixtures passed: read-only plan, package ownership, symlinks, locks, rollback, concurrent edits and injected failure.")
