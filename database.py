import os, hashlib, re
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL belum diisi. Tambahkan DATABASE_URL di Secrets aplikasi.")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)

def initialize():
    with connect() as conn:
        with open("schema.sql", encoding="utf-8") as f:
            conn.execute(f.read())

def _norm(value):
    return re.sub(r"\\s+", " ", (value or "").strip().lower())

def _identity(item):
    doi = _norm(item.get("doi"))
    if doi: return "doi:" + doi.removeprefix("https://doi.org/")
    url = _norm(item.get("url")).rstrip("/")
    if url: return "url:" + url
    return "title:" + _norm(item.get("title"))

def make_hash(item):
    return hashlib.sha256(_identity(item).encode()).hexdigest()

def get_checkpoint(source, category, keyword=""):
    with connect() as conn:
        row = conn.execute("SELECT last_batch,last_cursor FROM scraping_checkpoints WHERE source=%s AND category=%s AND keyword=%s", (source,category,keyword)).fetchone()
    return (row["last_batch"], row["last_cursor"]) if row else (0,None)

def create_job(target):
    with connect() as conn:
        return conn.execute("INSERT INTO scraping_jobs(target,status) VALUES (%s,'RUNNING') RETURNING id",(int(target),)).fetchone()["id"]

def save_batch(records, source, category, batch_number, cursor, job_id, exhausted=False):
    clean=[]
    for item in records:
        title=(item.get("title") or "").strip()
        if not title: continue
        doi=_norm(item.get("doi")).removeprefix("https://doi.org/")
        url=(item.get("url") or "").strip()
        item_hash=make_hash({**item,"doi":doi,"url":url})
        clean.append((title,url or None,item.get("description") or None,category,source,item.get("published_at"),item_hash,doi or None))
    if not clean:
        clean=[]
    new_data=duplicates=0
    saved_cursor="DONE" if exhausted or cursor is None else str(cursor)
    with connect() as conn:
        hashes=[r[6] for r in clean]; dois=[r[7] for r in clean if r[7]]; urls=[r[1] for r in clean if r[1]]
        existing=set()
        if hashes:
            existing.update(x["content_hash"] for x in conn.execute("SELECT content_hash FROM collected_data WHERE content_hash = ANY(%s)",(hashes,)).fetchall())
        if dois:
            existing.update("doi:"+_norm(x["doi"]) for x in conn.execute("SELECT doi FROM collected_data WHERE LOWER(doi)=ANY(%s)",([d.lower() for d in dois],)).fetchall())
        if urls:
            existing.update("url:"+_norm(x["url"]).rstrip("/") for x in conn.execute("SELECT url FROM collected_data WHERE url = ANY(%s)",(urls,)).fetchall())
        insert_rows=[]
        seen=set()
        for row in clean:
            identity=_identity({"doi":row[7],"url":row[1],"title":row[0]})
            if row[6] in existing or identity in existing or identity in seen:
                duplicates+=1; continue
            seen.add(identity); insert_rows.append(row)
        if insert_rows:
            inserted=[]
            with conn.cursor() as cur:
                for row in insert_rows:
                    got=cur.execute("""INSERT INTO collected_data(title,url,description,category,source,published_at,content_hash,doi)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(content_hash) DO NOTHING RETURNING id""",row).fetchone()
                    if got: inserted.append(got["id"])
            new_data=len(inserted); duplicates += len(insert_rows)-new_data
        conn.execute("""INSERT INTO scraping_checkpoints(source,category,keyword,last_batch,last_cursor,updated_at)
            VALUES(%s,%s,'',%s,%s,NOW()) ON CONFLICT(source,category,keyword) DO UPDATE SET
            last_batch=EXCLUDED.last_batch,last_cursor=EXCLUDED.last_cursor,updated_at=NOW()""",(source,category,batch_number,saved_cursor))
        conn.execute("INSERT INTO scraping_logs(job_id,batch_number,new_data,duplicates,failures) VALUES(%s,%s,%s,%s,0)",(job_id,batch_number,new_data,duplicates))
        conn.execute("UPDATE scraping_jobs SET new_data=new_data+%s,duplicates=duplicates+%s WHERE id=%s",(new_data,duplicates,job_id))
    return new_data,duplicates

def log_source_event(job_id, source, category, status, message="", elapsed_ms=0, scanned=0, new_data=0):
    with connect() as conn:
        conn.execute("""INSERT INTO source_status_logs(job_id,source,category,status,message,elapsed_ms,scanned,new_data)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",(job_id,source,category,status,(message or "")[:1500],int(elapsed_ms),int(scanned),int(new_data)))

def finish_job(job_id,status,failures=0):
    with connect() as conn:
        conn.execute("UPDATE scraping_jobs SET status=%s,failures=failures+%s WHERE id=%s",(status,failures,job_id))

def get_stats():
    with connect() as conn:
        rows=conn.execute("SELECT category,COUNT(*) AS n FROM collected_data GROUP BY category").fetchall()
        total=conn.execute("SELECT COUNT(*) AS n FROM collected_data").fetchone()["n"]
    result={"total":total,"news":0,"articles":0,"journals":0}
    for row in rows: result[row["category"]]=row["n"]
    return result
