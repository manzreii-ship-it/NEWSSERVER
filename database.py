import os
import hashlib
import re
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")


def connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL belum diisi. Tambahkan DATABASE_URL di Secrets aplikasi.")
    return psycopg.connect(DATABASE_URL)


def initialize():
    with connect() as conn:
        with open("schema.sql", encoding="utf-8") as f:
            conn.execute(f.read())


def _identity(item):
    doi = (item.get("doi") or "").strip().lower()
    if doi:
        return "doi:" + doi
    url = (item.get("url") or "").strip().lower().rstrip("/")
    if url:
        return "url:" + url
    title = re.sub(r"\s+", " ", (item.get("title") or "").strip().lower())
    return "title:" + title


def make_hash(item):
    return hashlib.sha256(_identity(item).encode("utf-8")).hexdigest()


def get_checkpoint(source, category, keyword=""):
    with connect() as conn:
        row = conn.execute("""SELECT last_batch, last_cursor FROM scraping_checkpoints
            WHERE source=%s AND category=%s AND keyword=%s""", (source, category, keyword)).fetchone()
    return row or (0, None)


def create_job(target):
    with connect() as conn:
        return conn.execute("""INSERT INTO scraping_jobs(target,status) VALUES (%s,'RUNNING') RETURNING id""",
                            (int(target),)).fetchone()[0]


def save_batch(records, source, category, batch_number, cursor, job_id, exhausted=False):
    new_data = duplicates = 0
    saved_cursor = "DONE" if exhausted else (str(cursor) if cursor is not None else "DONE")
    with connect() as conn:
        for item in records:
            title = (item.get("title") or "").strip()
            if not title:
                continue
            identity_hash = make_hash(item)
            doi = (item.get("doi") or "").strip()
            url = (item.get("url") or "").strip()
            exists = conn.execute("""SELECT 1 FROM collected_data
                WHERE content_hash=%s
                   OR (%s <> '' AND LOWER(COALESCE(doi,''))=LOWER(%s))
                   OR (%s <> '' AND LOWER(COALESCE(url,''))=LOWER(%s))
                LIMIT 1""", (identity_hash, doi, doi, url, url)).fetchone()
            if exists:
                duplicates += 1
                continue
            result = conn.execute("""INSERT INTO collected_data
                (title,url,description,category,source,published_at,content_hash,doi)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (content_hash) DO NOTHING RETURNING id""",
                (title, url or None, item.get("description") or None,
                 category, source, item.get("published_at"), identity_hash, doi or None)).fetchone()
            if result:
                new_data += 1
            else:
                duplicates += 1
        conn.execute("""INSERT INTO scraping_checkpoints
            (source,category,keyword,last_batch,last_cursor,updated_at)
            VALUES (%s,%s,'',%s,%s,NOW())
            ON CONFLICT (source,category,keyword) DO UPDATE SET
              last_batch=EXCLUDED.last_batch,last_cursor=EXCLUDED.last_cursor,updated_at=NOW()""",
            (source, category, batch_number, saved_cursor))
        conn.execute("""INSERT INTO scraping_logs(job_id,batch_number,new_data,duplicates,failures)
            VALUES (%s,%s,%s,%s,0)""", (job_id, batch_number, new_data, duplicates))
        conn.execute("""UPDATE scraping_jobs SET new_data=new_data+%s,duplicates=duplicates+%s WHERE id=%s""",
                     (new_data, duplicates, job_id))
    return new_data, duplicates


def finish_job(job_id, status, failures=0):
    with connect() as conn:
        conn.execute("UPDATE scraping_jobs SET status=%s,failures=failures+%s WHERE id=%s",
                     (status, failures, job_id))


def get_stats():
    with connect() as conn:
        rows = conn.execute("SELECT category,COUNT(*) FROM collected_data GROUP BY category").fetchall()
        total = conn.execute("SELECT COUNT(*) FROM collected_data").fetchone()[0]
    result = {"total": total, "news": 0, "articles": 0, "journals": 0}
    for category, count in rows:
        result[category] = count
    return result
