"""Small local lexical index; no persistent copy of source or model downloads."""
import re
import sqlite3

STOP=set("a an and are as at be by can could did do does for from had has have how i in is it me my of on or our please should so that the their them then there these they this to was we were what when where which who will with would you your find show explain tell".split())
# Deliberately small development vocabulary, not semantic embeddings.
GROUPS=(
    ("database","db","sqlite","postgresql","sql"),
    ("authentication","authn","login","signin"),
    ("authorization","authz","permission","access"),
    ("configuration","config","settings","preferences"),
    ("latency","delay","response_time"),
    ("crash","failure","exception"),
    ("backup","snapshot","restore","recovery"),
)
def tokens(text,limit=24):
    text=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",text)
    return list(dict.fromkeys(w for w in re.findall(r"[a-z0-9]{2,48}",text.casefold()) if w not in STOP))[:limit]

def expression(text,expand=True):
    terms=tokens(text)
    if not terms:return ""
    extra=[]
    if expand:
        for group in GROUPS:
            if set(terms)&set(group):
                extra.extend(w for w in group if w not in terms)
    return " OR ".join('"'+w+'"' for w in dict.fromkeys(terms+extra))

def index(db):
    db.execute("CREATE VIRTUAL TABLE snippets USING fts5(path, content, tokenize='porter unicode61')")
