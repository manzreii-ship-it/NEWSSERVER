import os
import hashlib
import psycopg

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL belum diisi")

    return psycopg.connect(DATABASE_URL)


def initialize():
    with connect() as conn:
        with open("schema.sql", encoding="utf-8") as f:
            conn.execute(f.read())


def make_hash(url, title):
    value = (url or title).strip().lower()

    return hashlib.sha256(
        value.encode()
    ).hexdigest()


def get_checkpoint(source, category, keyword):

    with connect() as conn:

        row = conn.execute("""
            SELECT last_batch, last_cursor
            FROM scraping_checkpoints
            WHERE source=%s
            AND category=%s
            AND keyword=%s
        """, (source, category, keyword)).fetchone()

    return row or (0, None)


def save_batch(
    records,
    source,
    category,
    keyword,
    batch_number,
    cursor,
    job_id
):

    new_data = 0
    duplicates = 0

    # Satu transaksi untuk data + checkpoint.
    with connect() as conn:

        for item in records:

            content_hash = make_hash(
                item["url"],
                item["title"]
            )

            result = conn.execute("""
                INSERT INTO collected_data (
                    title,
                    url,
                    description,
                    category,
                    source,
                    published_at,
                    content_hash
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s)

                ON CONFLICT (content_hash)
                DO NOTHING

                RETURNING id
            """, (
                item["title"],
                item["url"],
                item["description"],
                category,
                source,
                item["published_at"],
                content_hash
            )).fetchone()

            if result:
                new_data += 1
            else:
                duplicates += 1

        # Checkpoint hanya maju dalam transaksi batch yang sama.
        conn.execute("""
            INSERT INTO scraping_checkpoints (
                source,
                category,
                keyword,
                last_batch,
                last_cursor,
                updated_at
            )
            VALUES (%s,%s,%s,%s,%s,NOW())

            ON CONFLICT (source,category,keyword)
            DO UPDATE SET
                last_batch=EXCLUDED.last_batch,
                last_cursor=EXCLUDED.last_cursor,
                updated_at=NOW()
        """, (
            source,
            category,
            keyword,
            batch_number,
            cursor
        ))

        conn.execute("""
            INSERT INTO scraping_logs (
                job_id,
                batch_number,
                new_data,
                duplicates,
                failures
            )
            VALUES (%s,%s,%s,%s,0)
        """, (
            job_id,
            batch_number,
            new_data,
            duplicates
        ))

        conn.execute("""
            UPDATE scraping_jobs
            SET new_data = new_data + %s,
                duplicates = duplicates + %s
            WHERE id = %s
        """, (new_data, duplicates, job_id))

    return new_data, duplicates
