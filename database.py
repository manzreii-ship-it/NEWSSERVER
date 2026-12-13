"""PostgreSQL storage for IndoData Collector V8. Backward-compatible migrations."""
import os, re, hashlib
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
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
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_category_title_lower ON collected_data(category, LOWER(title))')

def _norm(v): return re.sub(r'\s+',' ',(v or '').strip().lower())
def _doi(v):
    v=_norm(v)
    for p in ('https://doi.org/','http://doi.org/','doi:'):
        if v.startswith(p): v=v[len(p):]
    return v.strip().rstrip('.')
def _url(v):
    raw=(v or '').strip()
    if not raw: return ''
    try:
        z=urlsplit(raw)
        if not z.scheme or not z.netloc: return _norm(raw).rstrip('/')
        scheme=z.scheme.lower(); host=(z.hostname or '').lower()
        if host.startswith('www.'): host=host[4:]
        port=z.port; netloc=host
        if port and not ((scheme=='https' and port==443) or (scheme=='http' and port==80)): netloc+=f':{port}'
        ignored={'fbclid','gclid','mc_cid','mc_eid','ref','ref_src','source'}
        query=[(k,v) for k,v in parse_qsl(z.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ignored]
        path=re.sub(r'/+','/',z.path or '/').rstrip('/') or '/'
        return urlunsplit((scheme,netloc,path,urlencode(sorted(query)),'' )).lower()
    except Exception:
        return _norm(raw).split('#',1)[0].rstrip('/')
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
    # Save unique records without deleting existing data or resetting unrelated checkpoints.
    unique={}
    seen_news_titles=set()
    for x in records:
        title=re.sub(r'\s+',' ',(x.get('title') or '')).strip()
        doi=_doi(x.get('doi')); url=(x.get('url') or '').strip()
        if not title or (not doi and not url): continue
        normalized_title=_norm(title)
        if category == 'news' and normalized_title in seen_news_titles:
            continue
        if category == 'news': seen_news_titles.add(normalized_title)
        canonical_url=_url(url)
        identity='doi:'+doi if doi else ('url:'+canonical_url if canonical_url else 'title:'+_norm(title))
        content_hash=hashlib.sha256(identity.encode()).hexdigest()
        item=(title,url or ('https://doi.org/'+doi if doi else None),x.get('description') or None,category,source,x.get('published_at'),content_hash,doi or None)
        unique[identity]=item
    rows=list(unique.values()); inserted=0
    duplicates=max(0,len(records)-len(rows))
    with connect() as c:
        hashes=[r[6] for r in rows]; dois=[_doi(r[7]) for r in rows if r[7]]
        urls=[_url(r[1]) for r in rows if r[1]]
        existing_h=set(); existing_d=set(); existing_u=set(); existing_titles=set()
        if category == 'news' and rows:
            title_values=list({_norm(r[0]) for r in rows})
            existing_titles={_norm(r['title']) for r in c.execute(
                'SELECT title FROM collected_data WHERE category=%s AND LOWER(title)=ANY(%s)',
                (category,title_values)).fetchall()}
        if hashes: existing_h={r['content_hash'] for r in c.execute('SELECT content_hash FROM collected_data WHERE content_hash=ANY(%s)',(hashes,)).fetchall()}
        if dois: existing_d={_doi(r['doi']) for r in c.execute('SELECT doi FROM collected_data WHERE LOWER(doi)=ANY(%s)',([d.lower() for d in dois],)).fetchall()}
        if urls:
            raw_urls=[r[1].strip().lower() for r in rows if r[1]]
            url_paths=[]
            for raw in raw_urls:
                try:
                    z=urlsplit(raw); url_paths.append((z.hostname or '').lower().removeprefix('www.')+(z.path or '/').rstrip('/'))
                except Exception: pass
            candidates=c.execute('''SELECT url FROM collected_data
                WHERE LOWER(url)=ANY(%s)
                   OR LOWER(regexp_replace(regexp_replace(url, '^https?://(www\.)?', ''), '[?#].*$', ''))=ANY(%s)''',
                (raw_urls,url_paths)).fetchall()
            existing_u={_url(r['url']) for r in candidates}
        ready=[]
        for r in rows:
            title_key=_norm(r[0])
            if r[6] in existing_h or (r[7] and _doi(r[7]) in existing_d) or (r[1] and _url(r[1]) in existing_u) or (category == 'news' and title_key in existing_titles):
                duplicates+=1
            else:
                ready.append(r); existing_h.add(r[6])
                if r[7]: existing_d.add(_doi(r[7]))
                if r[1]: existing_u.add(_url(r[1]))
                if category == 'news': existing_titles.add(title_key)
        if ready:
            with c.cursor() as cur:
                cur.executemany('INSERT INTO collected_data(title,url,description,category,source,published_at,content_hash,doi) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',ready)
                inserted=max(0,cur.rowcount)
            duplicates+=len(ready)-inserted
        # RSS feeds have no universal archive pagination: preserve their item cursor
        # even when the currently visible window is exhausted. API adapters may
        # use DONE only when the provider explicitly reports end-of-pagination.
        # Rolling RSS feeds are not permanent archives. Once their current window
        # is exhausted, clear the cursor so the next MANUAL run rechecks the newest
        # window instead of leaving this source permanently marked DONE.
        if restart_when_exhausted and exhausted:
            saved=None
        elif restart_when_exhausted:
            saved=str(cursor) if cursor else None
        else:
            saved='DONE' if exhausted else (str(cursor) if cursor else None)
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
