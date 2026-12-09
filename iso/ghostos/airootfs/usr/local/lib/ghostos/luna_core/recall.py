"""Bounded, explicitly requested lexical retrieval of saved user messages."""
import re
import sqlite3
from contextlib import closing
from bisect import bisect_left
from . import retrieval
from .memory import safe_text

STOP=set("a an and are as at be by can could did do does for from had has have how i in is it me my of on or our please should so that the their them then there these they this to was we were what when where which who will with would you your".split())
def words(text):
    return {word for word in re.findall(r"[\w-]{3,48}",text.casefold()) if word not in STOP}

def excerpt(text,query,limit=300):
    """Return the relevant portion, not always the beginning of a saved turn."""
    if len(text)<=limit:return text
    direct=set(retrieval.tokens(query))
    related=set(direct)
    for group in retrieval.GROUPS:
        if direct.intersection(group):related.update(group)
    hits=[(m.start(),2 if m.group().casefold() in direct else 1)
          for m in re.finditer(r"[a-zA-Z0-9]{2,48}",text) if m.group().casefold() in related]
    if not hits:return text[:limit]
    # Pick the densest relevant window, preferring exact matches.
    offsets=[offset for offset,_ in hits]
    prefix=[0]
    for _,weight in hits:prefix.append(prefix[-1]+weight)
    def score(hit):
        left=bisect_left(offsets,hit[0]-40)
        right=bisect_left(offsets,hit[0]+limit-45)
        return prefix[right]-prefix[left],hit[1],-hit[0]
    best=max(hits,key=score)
    start=max(0,min(len(text)-limit+1,best[0]-40))
    left="…" if start else ""
    end=min(len(text),start+limit-len(left))
    if end<len(text):end-=1
    return left+text[start:end]+("…" if end<len(text) else "")

def lexical_search(memory,query,project_id=None,exclude_session=None):
    if not isinstance(query,str) or not query.strip() or len(query)>4000:
        raise ValueError("Recall query must be 1–4000 characters")
    terms=words(query)
    if not terms or not safe_text(query):return []
    # Same project only, or unscoped chats only; never mix projects.
    with memory.connect() as db:
        rows=db.execute("""SELECT m.id,m.session_id,m.content AS content
            FROM messages m JOIN sessions s ON s.id=m.session_id
            WHERE m.role='user' AND s.model!='learning-note' AND length(m.content)<=16000 AND s.project_id IS ?
            AND (? IS NULL OR m.session_id!=?)
            ORDER BY m.id DESC LIMIT 500""",(project_id,exclude_session,exclude_session)).fetchall()
    # Keep the existing scope and 500-message cap. Index only screened user
    # messages in RAM so deleted conversations leave no separate index.
    ranked=[]
    try:
        with closing(sqlite3.connect(":memory:")) as index:
            retrieval.index(index)
            by_id={}
            for row in rows:
                if len(row["content"])<=16000 and safe_text(row["content"]):
                    index.execute("INSERT INTO snippets(rowid,path,content) VALUES(?,?,?)",(row["id"],"",row["content"]))
                    by_id[row["id"]]=row
            match=retrieval.expression(query)
            if match:
                for ident,rank in index.execute("SELECT rowid,bm25(snippets) FROM snippets WHERE snippets MATCH ? ORDER BY rank,rowid DESC LIMIT 30",(match,)):
                    row=by_id[ident];text=row["content"]
                    exact=len(terms & words(text))
                    ranked.append((exact, -rank, ident, {"message_id":ident,"session":row["session_id"],"excerpt":excerpt(text,query),"matched_terms":exact,"method":"lexical"}))
        ranked.sort(key=lambda item:(item[0],item[1],item[2]),reverse=True)
        result=[];seen=set()
        for _,_,_,row in ranked:
            if row["excerpt"] in seen:continue
            seen.add(row["excerpt"]);result.append(row)
            if len(result)==3:break
        return result
    except sqlite3.OperationalError:
        # Older SQLite builds retain the original exact-word retrieval.
        ranked=[]

    for row in rows:
        text=row["content"]
        if len(text)>16000 or not safe_text(text):continue
        matches=terms & words(text)
        if not matches:continue
        ranked.append((len(matches),row["id"],{"message_id":row["id"],"session":row["session_id"],"excerpt":excerpt(text,query),"matched_terms":len(matches),"method":"lexical"}))
    ranked.sort(key=lambda item:(item[0],item[1]),reverse=True)
    result=[];seen=set()
    for _,_,row in ranked:
        if row["excerpt"] in seen:continue
        seen.add(row["excerpt"]);result.append(row)
        if len(result)==3:break
    return result

def search(memory,query,project_id=None,exclude_session=None,mode=None):
    from . import semantic
    from .provider import BackendError
    mode=mode or memory.get("recall_mode","lexical")
    if mode not in ("lexical","hybrid"):raise ValueError("Unknown recall mode")
    lexical=lexical_search(memory,query,project_id,exclude_session)
    if not safe_text(query):return lexical
    from . import consolidation
    notes,covered=consolidation.search(memory,query,project_id,exclude_session)
    neural=[]
    # Hybrid ranking always places multi-term lexical hits before embeddings.
    # When those already fill the result, inference would not change the output.
    preferred={r["message_id"] for r in lexical if r["matched_terms"]>=2 and r["message_id"] not in covered}
    if mode=="hybrid" and words(query) and len(notes)+len(preferred)<3:
        try:neural=semantic.search(memory,query,project_id,exclude_session)
        except (BackendError,OSError,ValueError):pass
    result=list(notes);seen=set(covered)
    for row in (lexical if mode=="lexical" else [r for r in lexical if r["matched_terms"]>=2]+neural+lexical):
        if len(result)>=3:break
        if row["message_id"] in seen:continue
        seen.add(row["message_id"]);result.append(row)
    return result

def context(rows):
    return "\n".join("Saved user message: "+row["excerpt"] for row in rows)[:1000]
