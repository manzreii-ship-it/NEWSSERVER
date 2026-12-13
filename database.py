"""PostgreSQL storage for IndoData Collector V8. Backward-compatible migrations."""
import os, re, hashlib
from datetime import datetime, timezone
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
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'schema.sql'), encoding='utf-8') as f: conn.execute(f.read())
        # Migrate databases created by earlier versions; safe to run repeatedly.
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS doi TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS canonical_url TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS rss_guid TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS rss_feed_url TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS normalized_url TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS normalized_doi TEXT')
        conn.execute('ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS title_date_key TEXT')
        # Backfill identity columns without deleting or rewriting original metadata.
        conn.execute("UPDATE collected_data SET normalized_url=regexp_replace(regexp_replace(regexp_replace(lower(coalesce(canonical_url,url,'')), '^https?://(www\\.)?', ''), '[?#].*$', ''), '/+$', '') WHERE normalized_url IS NULL AND coalesce(canonical_url,url) IS NOT NULL")
        conn.execute("UPDATE collected_data SET normalized_doi=regexp_replace(lower(trim(doi)), '^https?://(dx\\.)?doi\\.org/|^doi:', '') WHERE normalized_doi IS NULL AND doi IS NOT NULL")
        conn.execute("UPDATE collected_data SET title_date_key=lower(regexp_replace(trim(title), '\\s+', ' ', 'g')) || '|' || to_char(published_at AT TIME ZONE 'UTC','YYYY-MM-DD') WHERE title_date_key IS NULL AND published_at IS NOT NULL")
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_normalized_url ON collected_data(normalized_url) WHERE normalized_url IS NOT NULL')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_normalized_doi ON collected_data(normalized_doi) WHERE normalized_doi IS NOT NULL')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_title_date_key ON collected_data(title_date_key) WHERE title_date_key IS NOT NULL')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_collected_rss_guid_feed ON collected_data(rss_feed_url, rss_guid) WHERE rss_guid IS NOT NULL AND rss_feed_url IS NOT NULL')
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


def reset_news_checkpoints_for_manual_run():
    """Start every manual RSS session at page one while retaining permanent metadata."""
    import json
    with connect() as c:
        rows=c.execute("SELECT source,last_cursor FROM scraping_checkpoints WHERE category='news'").fetchall()
        for row in rows:
            raw=row['last_cursor']
            if not raw or raw=='DONE':
                c.execute("UPDATE scraping_checkpoints SET last_cursor=NULL,updated_at=NOW() WHERE source=%s AND category='news' AND keyword=''",(row['source'],))
                continue
            try:
                state=json.loads(raw)
                if not isinstance(state,dict): continue
                state['page_url']=state.get('feed_url') or state.get('page_url')
                state['offset']=0
                state['visited_pages']=[]
                state['cycle_complete']=False
                state['status']='scanning'
                c.execute("UPDATE scraping_checkpoints SET last_cursor=%s,updated_at=NOW() WHERE source=%s AND category='news' AND keyword=''",
                          (json.dumps(state,separators=(',',':')),row['source']))
            except Exception:
                # Legacy opaque cursors cannot safely be interpreted; reset only the cursor,
                # never collected records or the checkpoint row itself.
                c.execute("UPDATE scraping_checkpoints SET last_cursor=NULL,updated_at=NOW() WHERE source=%s AND category='news' AND keyword=''",(row['source'],))

def create_job(target):
    with connect() as c: return c.execute("INSERT INTO scraping_jobs(target,status) VALUES(%s,'RUNNING') RETURNING id",(int(target),)).fetchone()['id']

def _url_key(v):
    raw=(v or '').strip().lower()
    if not raw: return ''
    try:
        z=urlsplit(raw)
        host=(z.hostname or '').lower()
        if host.startswith('www.'): host=host[4:]
        path=re.sub(r'/+','/',z.path or '/').rstrip('/')
        # Query strings and fragments are excluded: canonical article identity is its path.
        return (host+path).rstrip('/')
    except Exception:
        return raw.split('?',1)[0].split('#',1)[0].rstrip('/')

def _title_date_key(title,published):
    if not title or not published: return ''
    try:
        d=published.date().isoformat() if hasattr(published,'date') else str(published)[:10]
    except Exception: d=str(published)[:10]
    return _norm(title)+'|'+d

def _record_identity(x,category):
    doi=_doi(x.get('doi'))
    canonical=_url(x.get('canonical_url') or x.get('url'))
    guid=(x.get('rss_guid') or '').strip()
    feed=(x.get('rss_feed_url') or '').strip()
    title=_norm(x.get('title'))
    published=x.get('published_at')
    if doi: return 'doi:'+doi
    if canonical: return 'url:'+canonical
    if guid: return 'guid:'+_norm(feed)+'|'+guid
    if title and published:
        return 'title-date:'+title+'|'+str(published)[:10]
    return 'title:'+title


def filter_known_news_records(records):
    """Return only unseen RSS records using the SAME normalized URL key as storage.

    Important: collected_data.normalized_url stores host+path (no scheme, www,
    query string, or fragment). Comparing it to _url()'s full URL made every
    previously stored URL appear new, which caused repeated RSS clones.
    """
    fresh=[]; known=0
    with connect() as c:
        for x in records:
            doi=_doi(x.get('doi')) or None
            canonical=_url_key(x.get('canonical_url') or x.get('url')) or None
            guid=(x.get('rss_guid') or '').strip() or None
            feed=(x.get('rss_feed_url') or '').strip() or None
            td_key=_title_date_key(x.get('title') or '',x.get('published_at')) or None
            title_key=_norm(x.get('title'))
            sql="""SELECT 1 FROM collected_data
                WHERE (%s::text IS NOT NULL AND normalized_doi=%s::text)
                   OR (%s::text IS NOT NULL AND normalized_url=%s::text)
                   OR (%s::text IS NOT NULL AND rss_guid=%s::text AND rss_feed_url=%s::text)
                   OR (%s::text IS NULL AND %s::text IS NULL AND %s::text IS NULL AND %s::text IS NOT NULL AND title_date_key=%s::text)
                   OR (%s::text IS NULL AND %s::text IS NULL AND %s::text IS NULL AND %s::text IS NULL AND %s::text <> '' AND LOWER(regexp_replace(trim(title), '\\s+', ' ', 'g'))=%s::text AND category='news')
                LIMIT 1"""
            exists=c.execute(sql,(doi,doi,canonical,canonical,guid,guid,feed,doi,canonical,guid,td_key,td_key,doi,canonical,guid,td_key,title_key,title_key)).fetchone()
            if exists: known+=1
            else: fresh.append(x)
    return fresh,known

def save_batch(records,source,category,batch_number,cursor,job_id,exhausted=False,restart_when_exhausted=False,prechecked_duplicates=0):
    '''Atomically insert unique records and advance their permanent checkpoint.'''
    import json
    accepted=[]; identities=set(); duplicate_in_batch=0
    for x in records:
        title=re.sub(r'\s+',' ',(x.get('title') or '')).strip()
        doi=_doi(x.get('doi')); url=(x.get('url') or '').strip()
        if not title or (not doi and not url and not x.get('rss_guid') and not x.get('published_at')): continue
        identity=_record_identity(x,category)
        if identity in identities:
            duplicate_in_batch+=1; continue
        identities.add(identity)
        canonical=(x.get('canonical_url') or url or '').strip() or None
        content_hash=hashlib.sha256(identity.encode()).hexdigest()
        norm_url=_url_key(canonical or url) or None
        norm_doi=_doi(doi) or None
        td_key=_title_date_key(title,x.get('published_at')) or None
        accepted.append((title,url or ('https://doi.org/'+doi if doi else None),x.get('description') or None,
                         category,source,x.get('published_at'),content_hash,doi or None,canonical,
                         (x.get('rss_guid') or None),(x.get('rss_feed_url') or None),norm_url,norm_doi,td_key))

    inserted=0; duplicates=duplicate_in_batch+int(prechecked_duplicates or 0)
    with connect() as c:
        for row in accepted:
            # URL/DOI hashes catch cross-feed copies; feed+GUID catches GUID-only items.
            title,url,description,cat,src,published,content_hash,doi,canonical,guid,feed,norm_url,norm_doi,td_key=row
            # Check every available stable identifier against historical rows, not
            # just the single content_hash chosen by an earlier scraper version.
            exists=c.execute('''SELECT 1 FROM collected_data
                WHERE (%s::text IS NOT NULL AND normalized_doi=%s::text)
                   OR (%s::text IS NOT NULL AND normalized_url=%s::text)
                   OR (%s::text IS NOT NULL AND rss_guid=%s::text AND rss_feed_url=%s::text)
                   OR (%s::text IS NULL AND %s::text IS NULL AND %s::text IS NULL AND %s::text IS NOT NULL AND title_date_key=%s::text)
                LIMIT 1''',(norm_doi,norm_doi,norm_url,norm_url,guid,guid,feed,norm_doi,norm_url,guid,td_key,td_key)).fetchone()
            if exists:
                duplicates+=1
                continue
            result=c.execute('''INSERT INTO collected_data
                (title,url,description,category,source,published_at,content_hash,doi,canonical_url,rss_guid,rss_feed_url,normalized_url,normalized_doi,title_date_key)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING RETURNING id''',row).fetchone()
            if result: inserted+=1
            else: duplicates+=1

        # Checkpoint and inserted rows commit in the same PostgreSQL transaction.
        saved_cursor=str(cursor) if cursor else None
        if category=='news' and saved_cursor and saved_cursor.startswith('{'):
            try:
                state=json.loads(saved_cursor)
                state['saved_count']=int(state.get('saved_count') or 0)+inserted
                state['status']='cycle_complete' if exhausted else state.get('status','scanning')
                state['last_commit_at']=datetime.now(timezone.utc).isoformat()
                saved_cursor=json.dumps(state,separators=(',',':'))
            except Exception:
                pass
        # RSS must never become permanently DONE: completed scan state is JSON,
        # and the next manual run reopens page one to discover new entries.
        saved='DONE' if exhausted and category!='news' else saved_cursor
        c.execute('''INSERT INTO scraping_checkpoints(source,category,keyword,last_batch,last_cursor,updated_at)
          VALUES(%s,%s,'',%s,%s,NOW()) ON CONFLICT(source,category,keyword) DO UPDATE SET
          last_batch=EXCLUDED.last_batch,last_cursor=EXCLUDED.last_cursor,updated_at=NOW()''',
          (source,category,int(batch_number),saved))
        c.execute('INSERT INTO scraping_logs(job_id,batch_number,new_data,duplicates,failures) VALUES(%s,%s,%s,%s,0)',
                  (job_id,batch_number,inserted,duplicates))
        c.execute('UPDATE scraping_jobs SET new_data=new_data+%s,duplicates=duplicates+%s WHERE id=%s',
                  (inserted,duplicates,job_id))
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
