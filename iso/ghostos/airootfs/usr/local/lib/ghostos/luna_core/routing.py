"""Deterministic, explainable inference routing; never dispatches tools."""
import re
from dataclasses import dataclass

MODES=("auto","fast","reason")
# Only the installed model family/tag that has passed a live thinking trial.
AUTO_MODELS=frozenset(("qwen3:1.7b",))
GREETING=re.compile(r"(?:hi|hey|hello|good (?:morning|evening|night)|thanks|thank you|bye)(?:[ ,]+luna)?[!.? ]*",re.I)
COMPLEX=(
    ("analysis or debugging",r"\b(?:debug|diagnos\w*|troubleshoot\w*|refactor\w*|root cause|why\b|logic error|race condition|deadlock)\b"),
    ("technical reasoning",r"\b(?:compar\w*|difference between|trade.?offs?|architecture|algorithm|proof|reasoning|step.by.step|security|authenticat\w*|authoriz\w*|vulnerabilit\w*|subnet\w*)\b"),
    ("code tracing",r"\b(?:what does|what will|output of|return value|trace)\b.*\b(?:python|javascript|function|return|code|print|len)\b|\b(?:def |return |assert |import )"),
    ("arithmetic or deduction",r"\b(?:calculate|solve|minus|multiplied|divided|every\b.*\bno|given only|can an)\b|\d\s*[+*/%−-]\s*\d"),
    ("planning",r"\b(?:implement\w*|plan\w*|design\w*|optimi[sz]\w*|evaluat\w*|verify|investigat\w*)\b"),
)
@dataclass(frozen=True)
class Decision:
    mode:str
    reason:str

def choose(prompt,model,mode="auto",profile="balanced"):
    if mode not in MODES:raise ValueError("Mode must be auto, fast or reason")
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>4000:
        raise ValueError("Enter 1–4000 characters")
    if mode!="auto":return Decision(mode,"explicit user selection")
    if profile=="quick":return Decision("fast","quick profile")
    if model.casefold() not in AUTO_MODELS:return Decision("fast","model not validated for automatic reasoning")
    text=prompt.strip()
    if GREETING.fullmatch(text):return Decision("fast","simple conversation")
    if profile=="detailed":return Decision("reason","detailed profile")
    for label,pattern in COMPLEX:
        if re.search(pattern,text,re.I|re.S):return Decision("reason",label)
    if len(text)>350 or text.count("?")>=2:return Decision("reason","long or multipart request")
    return Decision("fast","no complexity signal")
