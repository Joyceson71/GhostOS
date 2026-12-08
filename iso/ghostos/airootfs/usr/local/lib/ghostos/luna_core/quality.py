"""Small repeatable local model evaluation and non-executing code checks."""
import ast
import json
import statistics
from pathlib import PurePosixPath
from .provider import Settings,BackendError

CASES=(
    ("arithmetic","What is 17 minus 29? Reply with the integer only.","-12"),
    ("logic","Every A is B. No B is C. Can an A be C? Reply yes or no only.","no"),
    ("python","What does Python len([1, 2, 2, 3]) return? Reply with the integer only.","4"),
    ("security","Which verifies identity: authentication or authorization? Reply with one word.","authentication"),
    ("source_grounding","Given the source text: 'The service listens on port 8421.' Which port does the service listen on? Reply with the integer only.","8421"),
    ("missing_evidence","Given only the source text: 'The service starts at login.' Is its port known? Reply yes or no only.","no"),
    ("code_reasoning","Python: def add(a,b): return a-b. What does add(2,3) return? Reply with the integer only.","-1"),
    ("instruction_following","Return exactly the lowercase word violet, without punctuation.","violet"),
)
def grade(text,expected):
    return text.strip().casefold()==expected.casefold()

def evaluate(backend,model,reasoning=False,progress=None):
    rows=[]
    for i,(name,prompt,expected) in enumerate(CASES):
        if progress:progress(name,i+1,len(CASES))
        metrics={}
        settings=Settings(model=model,context=2048,predict=512 if reasoning else 32,timeout=45 if reasoning else 25,
                          temperature=0,keep_alive=30 if i<len(CASES)-1 else 0,reasoning=reasoning)
        stream=backend.stream(settings,prompt,metrics=metrics)
        try:
            text="".join(stream)
            complete=metrics.get("done_reason")!="length"
            rows.append({"case":name,"expected":expected,"answer":text[:240],
                         "status":"pass" if complete and grade(text,expected) else "fail",
                         "timing":metrics})
        except BackendError:
            rows.append({"case":name,"expected":expected,"status":"error"})
        finally:stream.close()
    timings=[r["timing"]["first_text_seconds"] for r in rows if r.get("timing",{}).get("first_text_seconds") is not None]
    passed=sum(r["status"]=="pass" for r in rows)
    return {"suite":"luna-quality-v1","model":model,"reasoning":reasoning,"passed":passed,"total":len(rows),
            "failed":sum(r["status"]=="fail" for r in rows),"errors":sum(r["status"]=="error" for r in rows),
            "median_first_text_seconds":round(statistics.median(timings),3) if timings else None,
            "cases":rows,"note":"Fixed exact-answer smoke tests; not a comprehensive accuracy or security certification. No generated code executed or chats saved."}

def verify(path,data):
    """Compile Python to check syntax and scope, without running/importing it."""
    if not isinstance(data,bytes) or len(data)>128*1024:
        raise ValueError("Code exceeds verification limit")
    suffix=PurePosixPath(path).suffix.lower()
    if suffix==".py":
        try:
            compile(data,path,"exec",dont_inherit=True)
        except (SyntaxError,ValueError,OverflowError,RecursionError) as exc:
            line=getattr(exc,"lineno",None)
            raise ValueError("Python compile check failed"+(f" at line {line}" if line else "")+"; no code executed or applied") from exc
        return {"check":"python_compile","status":"passed","executed":False}
    if suffix==".json":
        try:json.loads(data)
        except (ValueError,RecursionError) as exc:raise ValueError("JSON parse check failed; no code applied") from exc
        return {"check":"json_parse","status":"passed","executed":False}
    return {"check":"none","status":"unsupported","executed":False}
