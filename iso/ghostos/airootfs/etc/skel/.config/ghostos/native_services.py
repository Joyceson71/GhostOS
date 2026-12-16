"""Bounded native-shell desktop services. No changes during polling."""
import json
import re
import subprocess
import shutil
from native_state import command

PROFILES=("power-saver","balanced","performance")
PLAYER=re.compile(r"[A-Za-z0-9_.-]{1,160}")
def clean(value,limit=100):
    return " ".join(value.split())[:limit] if isinstance(value,str) else ""

def media(query=command):
    players=[v for v in query("playerctl","-l").splitlines() if PLAYER.fullmatch(v) and not v.startswith("-")][:12]
    candidates=[]
    for name in players:
        status=query("playerctl","-p",name,"status")
        if status in ("Playing","Paused","Stopped"):
            candidates.append((status,name))
    if not candidates:return {"player":"","status":"Unavailable","title":"","artist":""}
    status,name=min(candidates,key=lambda item:({"Playing":0,"Paused":1,"Stopped":2}[item[0]],item[1]))
    return {"player":name,"status":status,"title":clean(query("playerctl","-p",name,"metadata","--format","{{title}}")),
            "artist":clean(query("playerctl","-p",name,"metadata","--format","{{artist}}"))}

def privacy(text):
    """Report observed active PipeWire source links, not universal device surveillance."""
    try:rows=json.loads(text)
    except (ValueError,TypeError):return None
    if not isinstance(rows,list) or len(rows)>8192:return None
    nodes={};ports={};links=[]
    for obj in rows:
        if not isinstance(obj,dict) or type(obj.get("id")) is not int:continue
        info=obj.get("info")
        if not isinstance(info,dict):continue
        props=info.get("props") or {}
        if not isinstance(props,dict):continue
        kind=obj.get("type")
        if kind=="PipeWire:Interface:Node":nodes[obj["id"]]=(info.get("state"),props.get("media.class"))
        elif kind=="PipeWire:Interface:Port":ports[obj["id"]]=props
        elif kind=="PipeWire:Interface:Link" and info.get("state")=="active":links.append(info)
    if not nodes:return None
    audio=video=False;incomplete=False
    for link in links:
        src=link.get("output-node-id");dst=link.get("input-node-id");port=link.get("output-port-id")
        if any(type(v) is not int for v in (src,dst,port)):
            incomplete=True;continue
        source=nodes.get(src);target=nodes.get(dst)
        if source is None or target is None or port not in ports:
            incomplete=True;continue
        if ports[port].get("port.monitor") in (True,"true"):continue
        if source==("running","Audio/Source") and target==("running","Stream/Input/Audio"):audio=True
        if source==("running","Video/Source") and target==("running","Stream/Input/Video"):video=True
    return {"audio":audio,"video":video,"incomplete":True} if incomplete and (audio or video) else None if incomplete else {"audio":audio,"video":video}

def notices(text):
    try:payload=json.loads(text)
    except (ValueError,TypeError):return None
    groups=payload.get("data") if isinstance(payload,dict) else None
    if not isinstance(groups,list):return None
    result=[];seen=set()
    for group in groups[:100]:
        if not isinstance(group,list):continue
        for item in group[:100]:
            if not isinstance(item,dict):continue
            def field(name):
                entry=item.get(name)
                return entry.get("data") if isinstance(entry,dict) else None
            ident=field("id")
            if type(ident) is not int or not 0<ident<=2147483647 or ident in seen:continue
            seen.add(ident)
            result.append((ident,clean(field("appname"),40) or "Application",clean(field("summary"),120) or "Notification"))
            if len(result)>=12:return result
    return result

def disk_usage(path="/",usage=shutil.disk_usage):
    try:
        total,used,free=usage(path)
        if not 0<=used<=total or total<=0 or free<0:return "Unavailable"
        return f"{round(100*used/total)}% used · {free/2**30:.1f} GiB free"
    except (OSError,ValueError,TypeError):return "Unavailable"

def snapshot(query=command,include_privacy=True):
    profile=query("powerprofilesctl","get")
    supported=re.findall(r"^\s*\*?\s*(power-saver|balanced|performance):",query("powerprofilesctl","list"),re.M)
    paused=query("dunstctl","is-paused")
    history=notices(query("dunstctl","history"))
    return {"media":media(query),"privacy":privacy(query("pw-dump")) if include_privacy else None,"power":profile if profile in PROFILES else "",
            "profiles":[p for p in PROFILES if p in supported],"paused":paused=="true" if paused in ("true","false") else None,
            "notices":history,"disk":disk_usage()}

def action_command(kind,value=None,player=None):
    if kind in ("play-pause","next","previous") and isinstance(player,str) and PLAYER.fullmatch(player) and not player.startswith("-"):
        return ["playerctl","-p",player,kind]
    if kind=="mic-mute" and value is None:return ["wpctl","set-mute","@DEFAULT_AUDIO_SOURCE@","toggle"]
    if kind=="power" and value in PROFILES:return ["powerprofilesctl","set",value]
    if kind=="dnd" and type(value) is bool:return ["dunstctl","set-paused","true" if value else "false"]
    if kind=="notification" and type(value) is int and 0<value<=2147483647:return ["dunstctl","history-pop",str(value)]
    raise ValueError("Invalid desktop action")

def perform(argv,runner=subprocess.run):
    try:runner(argv,timeout=3,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return True
    except (OSError,subprocess.SubprocessError):return False

def move_window(address,workspace):
    if not isinstance(address,str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,16}",address) or type(workspace) is not int or not 1<=workspace<=10:
        raise ValueError("Invalid window or workspace")
    return ["hyprctl","eval",f'local w=hl.get_window("address:{address}"); if w then hl.dispatch(hl.dsp.window.move({{window=w,workspace="{workspace}",follow=false}})) end']
