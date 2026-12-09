"""Explicit, deterministic local tool selection. No model-driven dispatch."""
from dataclasses import dataclass
import re
from . import actions,calculator,projects,recall,repo_search,taskplan,system_info,troubleshoot
from .memory import safe_text

@dataclass(frozen=True)
class Route:
    kind:str
    reason:str
    query:str=""
    project:str|None=None

def select(memory,prompt,project=None):
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>4000:
        raise ValueError("Enter 1–4000 characters")
    text=prompt.strip()
    if project is not None:projects.project(memory,project)
    if not safe_text(text):
        return Route("chat","Sensitive-looking request: no automatic tool access")
    # Explicit complete arithmetic requests only. The calculator itself validates AST.
    match=re.fullmatch(r"(?:calculate|compute|what is)\s+([0-9\s()+*/%.-]+)\??",text,re.I)
    if match or re.fullmatch(r"[0-9\s()+*/%.-]+",text):
        expression=(match[1] if match else text).strip()
        if re.search(r"\d",expression):
            return Route("calculate","Explicit arithmetic expression",expression)
    match=re.fullmatch(r"(?:recall|search (?:my )?memory for|what did (?:i|we) (?:say|discuss) about)\s+(.+?)\??",text,re.I)
    if match:
        return Route("recall","Explicit saved-memory request",match[1],project)
    match=re.fullmatch(r"(?:find code (?:for|about)|search (?:the )?(?:repo|repository|source) for)\s+(.+?)\??",text,re.I)
    if not match:match=re.fullmatch(r"where is (.+?) implemented\??",text,re.I)
    if match:
        if not project:return Route("blocked","Select a registered project for source search")
        return Route("source","Explicit source lookup",match[1].strip(),project)
    if re.fullmatch(r"(?:show (?:my |the )?(?:ram|memory|cpu|disk) usage|how much (?:ram|memory) (?:is (?:available|free)|do i have)|show (?:my |the )?system resources)\??",text,re.I):
        return Route("system","Explicit read-only resource query")
    if re.fullmatch(r"why is my (?:system|laptop|computer) slow\??",text,re.I):
        return Route("diagnose","Explicit local diagnostic query")
    # Full request must compile, including every stage. Never execute from chat.
    try:
        plan=taskplan.compile_request(memory,text)
    except ValueError:
        plan=None
    if plan is not None:
        return Route("workflow","Supported exact workflow; preview and explicit run required",text)
    if re.match(r"^(?:open|launch|start|continue|resume|inspect|check|troubleshoot|diagnose)\b",text,re.I) and (
        re.search(r"\b(?:then|my system|my computer|my laptop|project)\b",text,re.I)
        or re.match(r"^(?:open|launch|start|continue|resume)\b",text,re.I)):
        return Route("blocked","Unsupported or ambiguous action; no tool dispatched")
    return Route("chat","No explicit supported tool request; use local inference")

def preview(memory,route):
    if route.kind!="workflow":raise ValueError("Not a workflow route")
    return taskplan.compile_request(memory,route.query)

def read(memory,route,exclude_session=None):
    """Read-only routes only. Never start a workflow or an inference request."""
    if route.kind=="calculate":return {"value":calculator.calculate(route.query)}
    if route.kind=="recall":
        pid=projects.project(memory,route.project)["id"] if route.project else None
        return {"scope":route.project or "unscoped","matches":recall.search(memory,route.query,pid,exclude_session)}
    if route.kind=="source":
        if not route.project:raise ValueError("Select a registered project")
        return repo_search.search(memory,route.project,route.query)
    if route.kind=="system":
        data=system_info.collect()
        return {"cpu_busy_percent":data["cpu_busy_percent"],"memory":data["memory"],"root_storage":data["root_storage"],"note":"Current local snapshot; null means unavailable."}
    if route.kind=="diagnose":
        data=troubleshoot.collect()
        return data["assessment"]
    if route.kind=="blocked":return {"note":route.reason}
    raise ValueError("Route requires chat or a reviewed workflow")

def format_result(route,result):
    import json
    if route.kind=="calculate":return result["value"]
    if route.kind=="recall":
        if not result["matches"]:return "No matching saved user messages in the selected scope."
        return "Saved memory ("+result["scope"]+"):\n"+"\n".join("- "+actions.visible(row["excerpt"]) for row in result["matches"])
    if route.kind=="source":
        if not result["matches"]:return "No matching tracked source excerpts in the bounded search."
        return "\n\n".join(f'{row["path"]}:{row["line_start"]}-{row["line_end"]}\n{actions.visible(row["excerpt"])}' for row in result["matches"])+"\n\nBounded source search; excerpts are not proof of behavior."
    return json.dumps(result,indent=2,ensure_ascii=False)
