import os, hashlib, re
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

def connect():
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL belum diisi. Tambahkan di Secrets aplikasi.')
    return psycopg.connect(database_url, row_factory=dict_row, connect_timeout=15)

def initialize():
    with connect() as conn:
        with open('schema.sql', encoding='utf-8') as f:
            conn.execute(f.read())

def _norm(value):
    return re.sub(r'\s+', ' ', (value or '').strip().lower())

def _doi(value):
    value = _norm(value)
    for prefix in ('https://doi.org/', 'http://doi.org/', 'doi:'):
        if value.startswith(prefix):
            value = value[len(prefix):]
    return value.strip().rstrip('.')

def _url(value):
    return _norm(value).rstrip('/')

def _identity(item):
    doi = _doi(item.get('doi'))
    if doi: return 'doi:' + doi
    url = _url(item.get('url'))
    if url: return 'url:' + url
    return 'title:' + _norm(item.get('title'))

def make_hash(item):
    return hashlib.sha256(_identity(item).encode('utf-8')).hexdigest()

def get_checkpoint(source, category, keyword=''):
    with connect() as conn:
        row = conn.execute('SELECT last_batch,last_cursor FROM scraping_checkpoints WHERE source=%s AND category=%s AND keyword=%s', (source,category,keyword)).fetchone()
    return (row['last_batch'], row['last_cursor']) if row else (0,None)

def create_job(target):
    with connect() as conn:
        return conn.execute("INSERT INTO scraping_jobs(target,status) VALUES (%s,'RUNNING') RETURNING id", (int(target),)).fetchone()['id']

def save_batch(records, source, category, batch_number, cursor, job_id, exhausted=False, restart_when_exhausted=False):
    rows=[]; seen=set(); duplicates=0
    for item in records:
        title=(item.get('title') or '').strip()
        doi=_doi(item.get('doi'))
        url=(item.get('url') or '').strip()
        if not title or (not doi and not url):
            continue
        identity=_identity({'doi':doi,'url':url,'title':title})
        if identity in seen:
            duplicates += 1; continue
        seen.add(identity)
        rows.append((title,url or None,item.get('description') or None,category,source,item.get('published_at'),hashlib.sha256(identity.encode()).hexdigest(),doi or None))

    inserted_count=0
    with connect() as conn:
        # Batch lookups avoid one query per record. Lower-case comparisons catch URL/DOI case variations.
        hashes=[r[6] for r in rows]
        dois=[r[7].lower() for r in rows if r[7]]
        urls=[r[1].lower() for r in rows if r[1]]
        existing_hashes=set(); existing_dois=set(); existing_urls=set()
        if hashes:
            existing_hashes={x['content_hash'] for x in conn.execute('SELECT content_hash FROM collected_data WHERE content_hash = ANY(%s)',(hashes,)).fetchall()}
        if dois:
            existing_dois={_doi(x['doi']) for x in conn.execute('SELECT doi FROM collected_data WHERE LOWER(doi)=ANY(%s)',(dois,)).fetchall()}
        if urls:
            existing_urls={_url(x['url']) for x in conn.execute('SELECT url FROM collected_data WHERE LOWER(url)=ANY(%s)',(urls,)).fetchall()}

        insert_rows=[]
        for row in rows:
            identity=_identity({'doi':row[7],'url':row[1],'title':row[0]})
            if row[6] in existing_hashes or (row[7] and _doi(row[7]) in existing_dois) or (row[1] and _url(row[1]) in existing_urls):
                duplicates += 1; continue
            insert_rows.append(row)
        if insert_rows:
            # psycopg3 executemany uses pipeline mode internally; avoids a separate network round trip per row.
            with conn.cursor() as cur:
                cur.executemany('''INSERT INTO collected_data(title,url,description,category,source,published_at,content_hash,doi)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(content_hash) DO NOTHING''', insert_rows)
                inserted_count=max(0,cur.rowcount)
            duplicates += len(insert_rows)-inserted_count

        if exhausted and restart_when_exhausted:
            saved_cursor='0'
        else:
            saved_cursor='DONE' if exhausted or cursor is None else str(cursor)
        conn.execute('''INSERT INTO scraping_checkpoints(source,category,keyword,last_batch,last_cursor,updated_at)
            VALUES(%s,%s,'',%s,%s,NOW()) ON CONFLICT(source,category,keyword) DO UPDATE SET
            last_batch=EXCLUDED.last_batch,last_cursor=EXCLUDED.last_cursor,updated_at=NOW()''',
            (source,category,batch_number,saved_cursor))
        conn.execute('INSERT INTO scraping_logs(job_id,batch_number,new_data,duplicates,failures) VALUES(%s,%s,%s,%s,0)',
                     (job_id,batch_number,inserted_count,duplicates))
        conn.execute('UPDATE scraping_jobs SET new_data=new_data+%s,duplicates=duplicates+%s WHERE id=%s',
                     (inserted_count,duplicates,job_id))
    return inserted_count,duplicates

def log_source_event(job_id, source, category, status, message='', elapsed_ms=0, scanned=0, new_data=0):
    with connect() as conn:
        conn.execute('''INSERT INTO source_status_logs(job_id,source,category,status,message,elapsed_ms,scanned,new_data)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',
            (job_id,source,category,status,(message or '')[:1500],int(elapsed_ms),int(scanned),int(new_data)))

def finish_job(job_id,status,failures=0):
    with connect() as conn:
        conn.execute('UPDATE scraping_jobs SET status=%s,failures=failures+%s WHERE id=%s',(status,failures,job_id))

def get_stats():
    with connect() as conn:
        rows=conn.execute('SELECT category,COUNT(*) AS n FROM collected_data GROUP BY category').fetchall()
        total=conn.execute('SELECT COUNT(*) AS n FROM collected_data').fetchone()['n']
    result={'total':total,'news':0,'articles':0,'journals':0}
    for row in rows: result[row['category']]=row['n']
    return result
