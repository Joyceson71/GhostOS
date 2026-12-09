"""Conservative natural-language action selection, never model dispatch."""
import re
from . import workflow,projects
from .memory import safe_text

ALIASES={
    "firefox":"firefox","browser":"firefox","web browser":"firefox",
    "vs code":"code","vscode":"code","visual studio code":"code","code":"code",
    "kitty":"terminal","terminal":"terminal","kitty terminal":"terminal",
    "dolphin":"files","file manager":"files","files":"files",
    "system monitor":"monitor","btop":"monitor",
    "audio settings":"audio","pavucontrol":"audio",
    "ghostcenter":"settings","desktop settings":"settings",
}
HEALTH=re.compile(r"(?:check|inspect|show|report) (?:my |the )?(?:system|laptop|computer)(?: health| status| resources)?|(?:run |perform )?(?:a )?(?:system |laptop )?health check|how is my (?:system|laptop|computer)")
def normalize(text):
    if not isinstance(text,str) or not text.strip() or len(text)>300 or not safe_text(text):
        raise ValueError("Use a non-sensitive action request of 1–300 characters")
    if any(not c.isprintable() for c in text):
        raise ValueError("Control characters are not permitted")
    # Only narrowly matched, complete English requests. No substring matching.
    text=" ".join(text.strip().split()).casefold()
    text=re.sub(r"^(?:luna,? )?(?:(?:can|could|would) you |please )?","",text,count=1)
    text=re.sub(r"^please ","",text,count=1)
    text=re.sub(r"(?:,? please)?[.!?]$","",text,count=1)
    text=re.sub(r" please$","",text,count=1)
    return text

def select(memory,request):
    text=normalize(request)
    if re.fullmatch(r"(?:troubleshoot|diagnose) (?:my |the )?(?:system|laptop|computer)|why is my (?:system|laptop|computer) slow",text):
        return workflow.build(memory,"troubleshoot")
    if HEALTH.fullmatch(text):
        return workflow.build(memory,"health")
    match=re.fullmatch(r"(?:open|launch|start) (?:the )?(.+)",text)
    if match:
        app=ALIASES.get(match[1])
        if app:return workflow.build(memory,"desktop-start",app=app)
        raise ValueError("Application not recognized; run luna apps for allowed applications")
    match=re.fullmatch(r"(?:continue|resume|show next task for|show tasks for) (?:my |the )?(?:project )?(.+)",text)
    if match:
        target=match[1]
        names=[p["name"] for p in projects.projects(memory) if p["name"].casefold()==target]
        if len(names)==1:return workflow.build(memory,"project-resume",project=names[0])
        raise ValueError("Select an exact registered project; run luna projects")
    match=re.fullmatch(r"(?:check|inspect|review|show the status of) (?:my |the )?(?:project )?(.+)",text)
    if match:
        target=match[1]
        names=[p["name"] for p in projects.projects(memory) if p["name"].casefold()==target]
        if len(names)==1:return workflow.build(memory,"project-check",project=names[0])
        if len(names)>1:raise ValueError("Ambiguous project name; use luna workflow project-check --project NAME")
    raise ValueError("Unsupported or ambiguous request. Try 'check my system', 'inspect GhostOS', or 'open VS Code'. No action taken.")
