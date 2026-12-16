#!/usr/bin/env python3
"""Pure parser and command-boundary fixtures for native desktop services."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True;sys.path.insert(0,str(ROOT/"config/ghostos"))
import native_services as s
def node(i,kind,state="running"):
    return {"id":i,"type":"PipeWire:Interface:Node","info":{"state":state,"props":{"media.class":kind}}}
def port(i,monitor=False):
    return {"id":i,"type":"PipeWire:Interface:Port","info":{"props":{"port.monitor":monitor}}}
def link(i,src,dst,p,state="active"):
    return {"id":i,"type":"PipeWire:Interface:Link","info":{"state":state,"output-node-id":src,"input-node-id":dst,"output-port-id":p}}
graph=[node(1,"Audio/Source"),node(2,"Stream/Input/Audio"),node(3,"Video/Source"),node(4,"Stream/Input/Video"),port(5),port(6),link(7,1,2,5),link(8,3,4,6)]
assert s.privacy(json.dumps(graph))=={"audio":True,"video":True}
graph[4]=port(5,True);graph[-1]=link(8,3,4,6,"paused")
assert s.privacy(json.dumps(graph))=={"audio":False,"video":False}
assert s.privacy("") is None and s.privacy("[]") is None
payload={"data":[[{"id":{"data":1},"summary":{"data":"<plain>"},"appname":{"data":"Fixture"}},{"id":{"data":1}},{"id":{"data":-1}}]]}
assert s.notices(json.dumps(payload))==[(1,"Fixture","<plain>")]
assert s.notices("") is None
responses={("playerctl","-l"):"paused\nplaying\n--invalid\n",("playerctl","-p","paused","status"):"Paused",("playerctl","-p","playing","status"):"Playing",("playerctl","-p","playing","metadata","--format","{{title}}"):"Fixture"}
def query(*args):return responses.get(args,"")
assert s.media(query)=={"player":"playing","status":"Playing","title":"Fixture","artist":""}
assert s.action_command("play-pause",player="playing")==["playerctl","-p","playing","play-pause"]
assert s.action_command("power","balanced")==["powerprofilesctl","set","balanced"]
assert s.action_command("dnd",True)==["dunstctl","set-paused","true"]
assert s.action_command("notification",1)==["dunstctl","history-pop","1"]
for kind,value,player in (("next",None,"--all"),("power","unknown",None),("dnd",1,None),("notification",True,None)):
    try:s.action_command(kind,value,player)
    except ValueError:pass
    else:raise AssertionError((kind,value,player))
assert s.move_window("0x123",10)[0:2]==["hyprctl","eval"]
for address,index in (("0x12;bad",1),("0x12",0),("0x12",True)):
    try:s.move_window(address,index)
    except ValueError:pass
    else:raise AssertionError((address,index))
print("Native media selection, privacy graph classification, notification history, bounded actions and workspace movement passed.")

assert s.privacy(json.dumps([node(1,"Audio/Source"),link(7,1,2,5)])) is None
mixed=[node(1,"Audio/Source"),node(2,"Stream/Input/Audio"),port(5),link(7,1,2,5),link(8,9,10,11)]
assert s.privacy(json.dumps(mixed))=={"audio":True,"video":False,"incomplete":True}
assert s.disk_usage("/",lambda _: (100*2**30,60*2**30,40*2**30))=="60% used · 40.0 GiB free"
assert s.action_command("mic-mute")==["wpctl","set-mute","@DEFAULT_AUDIO_SOURCE@","toggle"]
print("Partial capture graph, root disk usage and bounded microphone action passed.")
