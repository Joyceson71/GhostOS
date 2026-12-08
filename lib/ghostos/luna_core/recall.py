"""Bounded, explicitly requested lexical retrieval of saved user messages."""
import re
import sqlite3
from . import retrieval
from .memory import safe_text

STOP=set("a an and are as at be by can could did do does for from had has have how i in is it me my of on or our please should so that the their them then there these they this to was we were what when where which who will with would you your".split())
def words(text):
    return {word for word in re.findall(r"[\w-]{3,48}",text.casefold()) if word not in STOP}

def search(memory,query,project_id=None,exclude_session=None):
    if not isinstance(query,str) or not query.strip() or len(query)>4000:
        raise ValueError("Recall query must be 1–4000 characters")
    terms=words(query)
    if not terms or not safe_text(query):return []
    # Same project only, or unscoped chats only; never mix projects.
    with memory.connect() as db:
        rows=db.execute("""SELECT m.id,m.session_id,substr(m.content,1,4000) AS content
            FROM messages m JOIN sessions s ON s.id=m.session_id
            WHERE m.role='user' AND s.project_id IS ?
            AND (? IS NULL OR m.session_id!=?)
            ORDER BY m.id DESC LIMIT 500""",(project_id,exclude_session,exclude_session)).fetchall()
    # Keep the existing scope and 500-message cap. Index only screened user
    # messages in RAM so deleted conversations leave no separate index.
    ranked=[]
    try:
        with sqlite3.connect(":memory:") as index:
            retrieval.index(index)
            by_id={}
            for row in rows:
                if safe_text(row["content"]):
                    index.execute("INSERT INTO snippets(rowid,path,content) VALUES(?,?,?)",(row["id"],"",row["content"]))
                    by_id[row["id"]]=row
            match=retrieval.expression(query)
            if match:
                for ident,rank in index.execute("SELECT rowid,bm25(snippets) FROM snippets WHERE snippets MATCH ? ORDER BY rank,rowid DESC LIMIT 30",(match,)):
                    row=by_id[ident];text=row["content"]
                    exact=len(terms & words(text))
                    ranked.append((exact, -rank, ident, {"session":row["session_id"],"excerpt":text[:300],"matched_terms":exact}))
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
        if not safe_text(text):continue
        matches=terms & words(text)
        if not matches:continue
        ranked.append((len(matches),row["id"],{"session":row["session_id"],"excerpt":text[:300],"matched_terms":len(matches)}))
    ranked.sort(key=lambda item:(item[0],item[1]),reverse=True)
    result=[];seen=set()
    for _,_,row in ranked:
        if row["excerpt"] in seen:continue
        seen.add(row["excerpt"]);result.append(row)
        if len(result)==3:break
    return result

def context(rows):
    return "\n".join("Saved user message: "+row["excerpt"] for row in rows)[:1000]
