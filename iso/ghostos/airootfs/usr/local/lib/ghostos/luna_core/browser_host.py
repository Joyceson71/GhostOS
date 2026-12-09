"""One-request Firefox native messaging host, read-only local inference."""
import json
import struct
import sys
from . import actions,browser,service
from .memory import safe_text
from .provider import Ollama,Settings,BackendError

MAX_FRAME=32768

def unique(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:raise ValueError("Duplicate message key")
        obj[key]=value
    return obj

def read_message(stream):
    header=stream.read(4)
    if len(header)!=4:raise ValueError("Missing native message header")
    size=struct.unpack("=I",header)[0]
    if not 1<=size<=MAX_FRAME:raise ValueError("Native message size out of range")
    data=stream.read(size)
    if len(data)!=size:raise ValueError("Incomplete native message")
    return json.loads(data.decode("utf-8"),object_pairs_hook=unique)

def write_message(stream,message):
    data=json.dumps(message,ensure_ascii=True).encode()
    if len(data)>MAX_FRAME:raise ValueError("Response too large")
    stream.write(struct.pack("=I",len(data))+data);stream.flush()

def validate(message):
    if not isinstance(message,dict) or set(message)!={"version","text","question"} or type(message["version"]) is not int or message["version"]!=1:
        raise ValueError("Unsupported native message")
    text=message["text"];question=message["question"]
    for value,limit in ((text,2500),(question,600)):
        if not isinstance(value,str) or not value.strip() or len(value)>limit or not safe_text(value) or any(not c.isprintable() and c not in "\n\t\r" for c in value):
            raise ValueError("Empty, oversized or potentially sensitive page input")
    return text,question

def answer(message,backend=None,ensure=service.ensure_backend):
    text,question=validate(message)
    prompt,length=browser.prompt_for({"text":text},question)
    backend=backend or Ollama()
    models=ensure(backend)
    if not models:raise BackendError("No eligible installed local model")
    model=next(iter(dict(models)))
    settings=Settings(model=model,context=4096,predict=256,timeout=60,temperature=.2,keep_alive=0)
    metrics={};chunks=[];size=0
    stream=backend.stream(settings,prompt,metrics=metrics)
    try:
        for chunk in stream:
            clean=actions.visible(chunk);size+=len(clean)
            if size>12000:raise BackendError("Response exceeds page answer limit")
            chunks.append(clean)
    finally:stream.close()
    result="".join(chunks).strip()
    if not result:raise BackendError("Empty local model reply")
    # Avoid returning potentially sensitive text to the extension.
    if not safe_text(result):raise ValueError("Potentially sensitive model reply")
    return {"status":"ok","answer":result,"truncated":metrics.get("done_reason")=="length","excerpt_characters":length}

def main(stdin=None,stdout=None,handle=answer):
    stdin=stdin if stdin is not None else sys.stdin.buffer
    stdout=stdout if stdout is not None else sys.stdout.buffer
    try:
        result=handle(read_message(stdin))
    except (ValueError,UnicodeError,BackendError,OSError,RecursionError):
        result={"status":"error","error":"Request refused or local model unavailable. Check the excerpt and Luna service."}
    try:write_message(stdout,result)
    except (ValueError,RecursionError):
        write_message(stdout,{"status":"error","error":"Native response exceeds safe encoding limits."})
    return 0
