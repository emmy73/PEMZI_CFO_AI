import json, math
from collections import Counter
from .core import tokens, digest, MAX_CONTEXT_CHARS

def bm25(question,rows):
    q=set(tokens(question)); bags=[Counter(tokens(r['text'])) for r in rows]; n=len(rows)
    avg=sum(sum(b.values()) for b in bags)/max(n,1) or 1
    df=Counter(t for b in bags for t in b if t in q)
    out=[]
    for r,b in zip(rows,bags):
        score=0; matches=q & b.keys(); length=sum(b.values())
        for t in matches:
            f=b[t]; score+=math.log(1+(n-df[t]+.5)/(df[t]+.5))*f*2.2/(f+1.2*(.25+.75*length/avg))
        out.append(dict(r, lexical=score, matches=len(matches), coverage=len(matches)/max(len(q),1)))
    return out

def cosine(a,b):
    if len(a)!=len(b) or not a or not all(math.isfinite(x) for x in a+b): raise ValueError('Invalid vector')
    na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(x*x for x in b))
    if not na or not nb: raise ValueError('Zero vector')
    return sum(x*y for x,y in zip(a,b))/(na*nb)

def retrieve(store,scope,question,k=3,embed=None,embedding_model='nomic-embed-text',semantic_min=.60):
    if not 1<=k<=5: raise ValueError('k must be 1–5')
    rows=store.active(scope); ranked=bm25(question,rows)
    if embed and rows:
        # Cache by exact text and model identifier; reset cache after replacing model weights.
        with store.db() as c:
            cache={r['sha']:json.loads(r['vector']) for r in c.execute('SELECT sha,vector FROM vectors WHERE model=?',(embedding_model,))}
        missing={digest(r['text']):r['text'] for r in rows if digest(r['text']) not in cache}
        items=list(missing.items())
        for i in range(0,len(items),16):
            batch=items[i:i+16]; vs=embed([v for _,v in batch]);
            if len(vs)!=len(batch): raise ValueError('Embedding count mismatch')
            for (h,_),v in zip(batch,vs): cosine(v,v); cache[h]=v
            with store.db() as c: c.executemany('INSERT OR REPLACE INTO vectors VALUES(?,?,?)',[(embedding_model,h,json.dumps(cache[h])) for h,_ in batch])
        query=embed([question]);
        if len(query)!=1: raise ValueError('Query embedding count mismatch')
        maximum=max((r['lexical'] for r in ranked),default=0) or 1
        for r in ranked:
            r['semantic']=cosine(query[0],cache[digest(r['text'])]); r['score']=.55*r['lexical']/maximum+.45*max(0,r['semantic'])
        # Conservative lexical OR strong semantic evidence; threshold is heuristic.
        ranked=[r for r in ranked if (r['matches']>=2 and r['coverage']>=.25) or r['semantic']>=semantic_min]
    else:
        for r in ranked: r['semantic']=None; r['score']=r['lexical']
        ranked=[r for r in ranked if r['matches']>=2 and r['coverage']>=.25]
    ranked.sort(key=lambda r:(-r['score'],r['id'])); chosen=[]; chars=0
    for r in ranked:
        if len(chosen)>=k: break
        if chars+len(r['text'])>MAX_CONTEXT_CHARS: continue
        chosen.append(r); chars+=len(r['text'])
    return chosen
