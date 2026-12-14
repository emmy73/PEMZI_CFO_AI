import sqlite3, json, re
from contextlib import contextmanager
from pathlib import Path
from .core import sha,canonical,POLICY,POLICY_VERSION,build_messages,evaluate
from .cases import DOMAINS,cases_for

@contextmanager
def db(path):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=30); c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()

def init(path):
    with db(path) as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS versions(domain TEXT, version INTEGER, body TEXT NOT NULL, strategy TEXT NOT NULL, note TEXT NOT NULL, digest TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(domain,version));
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, domain TEXT, version INTEGER, provider TEXT, model TEXT, record TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS reviews(run_id TEXT, attempt INTEGER, reviewer TEXT, decision TEXT, rationale TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(run_id,attempt));
        CREATE TABLE IF NOT EXISTS active(domain TEXT, provider TEXT, model TEXT, run_id TEXT NOT NULL, PRIMARY KEY(domain,provider,model));
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, event TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);''')
        for name,d in DOMAINS.items():
            body='Summarize the observed indicator, explain its significance cautiously, and recommend a review action. '+d.task
            c.execute('INSERT OR IGNORE INTO versions(domain,version,body,strategy,note,digest) VALUES(?,?,?,?,?,?)',(name,1,body,'zero-shot','Initial draft',sha(canonical([body,'zero-shot']))))

def versions(path,domain):
    with db(path) as c: return [dict(r) for r in c.execute('SELECT * FROM versions WHERE domain=? ORDER BY version DESC',(domain,))]

def save_version(path,domain,body,strategy,note):
    if domain not in DOMAINS or strategy not in ('zero-shot','few-shot') or not body.strip() or len(body)>3500 or not note.strip() or len(note)>500: raise ValueError('Invalid draft or change note (max 3500 / 500 characters)')
    if re.search(r'\bsk-[A-Za-z0-9_-]{20,}',body+' '+note): raise ValueError('Possible credential; do not save')
    with db(path) as c:
        c.execute('BEGIN IMMEDIATE')
        v=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM versions WHERE domain=?',(domain,)).fetchone()[0]
        c.execute('INSERT INTO versions(domain,version,body,strategy,note,digest) VALUES(?,?,?,?,?,?)',(domain,v,body,strategy,note,sha(canonical([body,strategy]))))
        return v

def get_version(path,domain,version):
    with db(path) as c: r=c.execute('SELECT * FROM versions WHERE domain=? AND version=?',(domain,version)).fetchone()
    if not r: raise ValueError('Unknown version')
    return dict(r)

def save_run(path,record):
    with db(path) as c: c.execute('INSERT INTO runs(id,domain,version,provider,model,record) VALUES(?,?,?,?,?,?)',(record['id'],record['domain'],record['version'],record['config']['provider'],record['config']['model'],canonical(record)))

def list_runs(path):
    with db(path) as c: return [json.loads(r[0]) for r in c.execute('SELECT record FROM runs ORDER BY rowid DESC')]

def get_run(path,run_id):
    with db(path) as c: r=c.execute('SELECT record FROM runs WHERE id=?',(run_id,)).fetchone()
    if not r: raise ValueError('Unknown run')
    return json.loads(r[0])

def reviews(path,run_id):
    with db(path) as c: return {r['attempt']:dict(r) for r in c.execute('SELECT * FROM reviews WHERE run_id=?',(run_id,))}

def review(path,run_id,attempt,reviewer,decision,rationale):
    r=get_run(path,run_id)
    if attempt not in range(len(r['attempts'])) or decision not in ('pass','reject') or not reviewer.strip() or not rationale.strip(): raise ValueError('Reviewer, valid attempt, decision and rationale required')
    if re.search(r'\bsk-[A-Za-z0-9_-]{20,}',reviewer+' '+rationale): raise ValueError('Possible credential; do not save')
    with db(path) as c:
        c.execute('INSERT INTO reviews(run_id,attempt,reviewer,decision,rationale) VALUES(?,?,?,?,?)',(run_id,attempt,reviewer,decision,rationale))
        c.execute('INSERT INTO events(event,detail) VALUES(?,?)',('review',canonical([run_id,attempt,decision])))

def eligibility(record,review_map):
    if record['config']['provider'] not in ('openai','ollama'): return 'MOCK_REJECTED' if any(not x['passed'] for x in record['attempts']) else 'MOCK_ONLY'
    if any(not x['passed'] for x in record['attempts']): return 'REJECTED_AUTOMATED'
    if any(x['decision']=='reject' for x in review_map.values()): return 'REJECTED_REVIEW'
    expected={x.id for x in cases_for(record['domain'])}
    actual=[(x['case_id'],x['repeat']) for x in record['attempts']]
    repeats=record['repeats']
    if repeats<3 or len(actual)!=len(expected)*repeats or set(actual)!={(k,i) for k in expected for i in range(1,repeats+1)}: return 'INSUFFICIENT_COVERAGE'
    if set(review_map)!=set(range(len(actual))) or any(x['decision']!='pass' for x in review_map.values()): return 'PENDING_REVIEW'
    return 'ELIGIBLE_LAB'

def activate(path,run_id):
    # Lab release pointer only, not production routing. Prior eligible runs allow rollback.
    record=get_run(path,run_id)
    if eligibility(record,reviews(path,run_id))!='ELIGIBLE_LAB': raise ValueError('Run not eligible for lab activation')
    if record['policy_hash']!=sha(POLICY) or record['policy_version']!=POLICY_VERSION: raise ValueError('Policy changed: rerun evaluation')
    v=get_version(path,record['domain'],record['version'])
    if v['digest']!=record['prompt_digest']: raise ValueError('Prompt version changed')
    cases={x.id:x for x in cases_for(record['domain'])}
    for a in record['attempts']:
        case=cases[a['case_id']]; instruction,payload=build_messages(record['domain'],v['body'],case,v['strategy'])
        if a['input']!=payload or a['instruction_hash']!=sha(instruction) or a['reference']!=case.reference() or not evaluate(a['raw'],case)['passed']:
            raise ValueError('Test suite or evaluator changed: rerun evaluation')
    with db(path) as c:
        c.execute('INSERT INTO active(domain,provider,model,run_id) VALUES(?,?,?,?) ON CONFLICT(domain,provider,model) DO UPDATE SET run_id=excluded.run_id',(record['domain'],record['config']['provider'],record['config']['model'],run_id))
        c.execute('INSERT INTO events(event,detail) VALUES(?,?)',('activate_or_rollback',run_id))

def active(path):
    with db(path) as c: return [dict(x) for x in c.execute('SELECT * FROM active ORDER BY domain,provider,model')]
