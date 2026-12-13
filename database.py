"""PostgreSQL storage for IndoData Collector V8. Backward-compatible migrations."""
import os, re, hashlib
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv
load_dotenv()

def connect():
    url=os.getenv('DATABASE_URL','').strip()
    if not url: raise RuntimeError('DATABASE_URL belum diisi di Streamlit Secrets.')
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)

def initialize():
    with connect() as conn:
        with open('schema.sql',encoding='utf-8') as f: conn.execute(f.read())
        # Migrate databases created by earlier versions; safe to run repeatedly.
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS doi TEXT')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_doi_lower ON collected_data(LOWER(doi)) WHERE doi IS NOT NULL')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_url_lower ON collected_data(LOWER(url)) WHERE url IS NOT NULL')

def _norm(v): return re.sub(r'\s+',' ',(v or '').strip().lower())
def _doi(v):
    v=_norm(v)
    for p in ('https://doi.org/','http://doi.org/','doi:'):
        if v.startswith(p): v=v[len(p):]
    return v.strip().rstrip('.')
def _url(v): return _norm(v).rstrip('/')
def _identity(x):
    d=_doi(x.get('doi')); u=_url(x.get('url'))
    return 'doi:'+d if d else ('url:'+u if u else 'title:'+_norm(x.get('title')))
def _hash(x): return hashlib.sha256(_identity(x).encode()).hexdigest()

def get_checkpoint(source,category,keyword=''):
    with connect() as c:
        r=c.execute('SELECT last_batch,last_cursor FROM scraping_checkpoints WHERE source=%s AND category=%s AND keyword=%s',(source,category,keyword)).fetchone()
    return (r['last_batch'],r['last_cursor']) if r else (0,None)

def create_job(target):
    with connect() as c: return c.execute("INSERT INTO scraping_jobs(target,status) VALUES(%s,'RUNNING') RETURNING id",(int(target),)).fetchone()['id']

def save_batch(records,source,category,batch_number,cursor,job_id,exhausted=False,restart_when_exhausted=False):
    """Accept both V5 and V6 call signatures; count only successfully inserted unique rows."""
    unique={}; invalid=0
    for x in records:
        title=(x.get('title') or '').strip(); doi=_doi(x.get('doi')); url=(x.get('url') or '').strip()
        if not title or (not doi and not url): invalid+=1; continue
        item=(title,url or ('https://doi.org/'+doi if doi else None),x.get('description') or None,category,source,x.get('published_at'),None,doi or None)
        item=item[:6]+(_hash({'doi':doi,'url':url,'title':title}),)+item[7:]
        unique[_identity({'doi':doi,'url':url,'title':title})]=item
    rows=list(unique.values()); inserted=0; duplicates=max(0,len(records)-len(rows))
    with connect() as c:
        hashes=[r[6] for r in rows]; dois=[r[7] for r in rows if r[7]]; urls=[r[1] for r in rows if r[1]]
        existing_h=set(); existing_d=set(); existing_u=set()
        if hashes: existing_h={r['content_hash'] for r in c.execute('SELECT content_hash FROM collected_data WHERE content_hash=ANY(%s)',(hashes,)).fetchall()}
        if dois: existing_d={_doi(r['doi']) for r in c.execute('SELECT doi FROM collected_data WHERE LOWER(doi)=ANY(%s)',([d.lower() for d in dois],)).fetchall()}
        if urls: existing_u={_url(r['url']) for r in c.execute('SELECT url FROM collected_data WHERE LOWER(url)=ANY(%s)',([u.lower() for u in urls],)).fetchall()}
        ready=[]
        for r in rows:
            if r[6] in existing_h or (r[7] and _doi(r[7]) in existing_d) or (r[1] and _url(r[1]) in existing_u): duplicates+=1
            else: ready.append(r)
        if ready:
            with c.cursor() as cur:
                cur.executemany('''INSERT INTO collected_data(title,url,description,category,source,published_at,content_hash,doi)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',ready)
                inserted=max(0,cur.rowcount)
            duplicates+=len(ready)-inserted
        saved='0' if exhausted and (restart_when_exhausted or category=='news') else ('DONE' if exhausted else (str(cursor) if cursor else None))
        c.execute('''INSERT INTO scraping_checkpoints(source,category,keyword,last_batch,last_cursor,updated_at)
          VALUES(%s,%s,'',%s,%s,NOW()) ON CONFLICT(source,category,keyword) DO UPDATE SET
          last_batch=EXCLUDED.last_batch,last_cursor=EXCLUDED.last_cursor,updated_at=NOW()''',(source,category,int(batch_number),saved))
        c.execute('INSERT INTO scraping_logs(job_id,batch_number,new_data,duplicates,failures) VALUES(%s,%s,%s,%s,0)',(job_id,batch_number,inserted,duplicates))
        c.execute('UPDATE scraping_jobs SET new_data=new_data+%s,duplicates=duplicates+%s WHERE id=%s',(inserted,duplicates,job_id))
    return inserted,duplicates

def log_source_event(job_id,source,category,status,message='',elapsed_ms=0,scanned=0,new_data=0):
    with connect() as c: c.execute('''INSERT INTO source_status_logs(job_id,source,category,status,message,elapsed_ms,scanned,new_data)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',(job_id,source,category,status,(message or '')[:1500],int(elapsed_ms),int(scanned),int(new_data)))
def finish_job(job_id,status,failures=0):
    with connect() as c: c.execute('UPDATE scraping_jobs SET status=%s,failures=failures+%s WHERE id=%s',(status,failures,job_id))
def get_stats():
    with connect() as c:
        rows=c.execute('SELECT category,COUNT(*) n FROM collected_data GROUP BY category').fetchall(); total=c.execute('SELECT COUNT(*) n FROM collected_data').fetchone()['n']
    out={'total':total,'news':0,'articles':0,'journals':0}
    for r in rows: out[r['category']]=r['n']
    return out
