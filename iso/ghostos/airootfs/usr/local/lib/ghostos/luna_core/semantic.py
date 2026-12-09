"""Small, ephemeral local neural embedding retrieval. No persistent vector index."""
import json
import math
import http.client
from .provider import Ollama,BackendError
from .memory import safe_text

MODEL="all-minilm:22m"
DIM=384
MAX_CHUNKS=48
MIN_SIMILARITY=.43

def embed(texts,backend=None):
    if not 1<=len(texts)<=MAX_CHUNKS+1 or any(not isinstance(t,str) or not t.strip() or len(t)>600 or not safe_text(t) for t in texts):
        raise ValueError("Invalid embedding batch")
    client=backend or Ollama()
    try:
        conn,response=client._request("POST","/api/embed",{"model":MODEL,"input":texts,"truncate":True,"keep_alive":0},timeout=8)
        try:
            raw=response.read(1048577)
            if len(raw)>1048576:raise BackendError("Embedding response exceeds limit")
            data=json.loads(raw)
        finally:conn.close()
        vectors=data.get("embeddings") if isinstance(data,dict) else None
        if not isinstance(vectors,list) or len(vectors)!=len(texts):raise BackendError("Invalid embedding response")
        result=[]
        for v in vectors:
            if not isinstance(v,list) or len(v)!=DIM or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):
                raise BackendError("Invalid embedding vector")
            norm=math.sqrt(sum(x*x for x in v))
            if not math.isfinite(norm) or norm<=0:raise BackendError("Invalid vector norm")
            result.append([x/norm for x in v])
        return result
    except (OSError,http.client.HTTPException,ValueError,OverflowError) as exc:
        raise BackendError("Local embedding unavailable") from exc

def chunks(text):
    # Each excerpt is small enough for the model and existing chat context.
    # Bound coverage; long messages retain full lexical search.
    if len(text)<=300:return [text]
    starts=list(range(0,max(1,len(text)-49),250))
    if len(starts)>3:starts=[starts[0],starts[len(starts)//2],max(0,len(text)-300)]
    return [text[i:i+300] for i in dict.fromkeys(starts) if text[i:i+300].strip()]

def search(memory,query,project_id=None,exclude_session=None,encoder=embed):
    if not safe_text(query) or not query.strip():return []
    with memory.connect() as db:
        rows=db.execute("""SELECT m.id,m.session_id,m.content FROM messages m JOIN sessions s ON s.id=m.session_id
            WHERE m.role='user' AND s.model!='learning-note' AND length(m.content)<=16000 AND s.project_id IS ?
            AND (? IS NULL OR m.session_id!=?) ORDER BY m.id DESC LIMIT 32""",
            (project_id,exclude_session,exclude_session)).fetchall()
    candidates=[]
    for row in rows:
        if not safe_text(row["content"]):continue
        for part in chunks(row["content"]):
            if part.strip() and safe_text(part):candidates.append((row["id"],row["session_id"],part))
            if len(candidates)>=MAX_CHUNKS:break
        if len(candidates)>=MAX_CHUNKS:break
    if not candidates:return []
    vectors=encoder([query[:600]]+[x[2] for x in candidates])
    q=vectors[0]
    ranked=[]
    for (ident,session,text),v in zip(candidates,vectors[1:]):
        score=sum(a*b for a,b in zip(q,v))
        if score>=MIN_SIMILARITY:
            ranked.append((score,ident,{"message_id":ident,"session":session,"excerpt":text,"matched_terms":0,
                                       "similarity":round(score,4),"method":"semantic"}))
    result=[];seen=set()
    for _,ident,row in sorted(ranked,key=lambda x:(x[0],x[1]),reverse=True):
        if ident in seen:continue
        seen.add(ident);result.append(row)
        if len(result)==3:break
    return result
