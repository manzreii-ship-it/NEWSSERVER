import streamlit as st

from database import (
    initialize,
    connect,
    get_checkpoint,
    save_batch
)

from scraper import scrape_rss


st.set_page_config(
    page_title="IndoData Collector",
    page_icon="📥",
    layout="wide"
)

st.title("📥 IndoData Collector")

st.caption(
    "Incremental Scraping • Persistent Checkpoint"
)

# DATABASE

if st.button("Hubungkan Database"):

    try:
        initialize()

        st.success(
            "Database berhasil disiapkan!"
        )

    except Exception as e:

        st.error(str(e))


st.divider()

# TARGET

st.subheader("Pengaturan Pengambilan")

target = st.selectbox(
    "Target data baru",
    [
        15000,
        25000,
        50000,
        75000,
        100000,
        "Custom"
    ]
)

if target == "Custom":

    target = st.number_input(
        "Masukkan target",
        min_value=1,
        value=150000
    )

# SOURCE

source = st.text_input(
    "Nama sumber",
    "RSS Source"
)

url = st.text_input(
    "URL RSS"
)

category = st.selectbox(
    "Kategori",
    [
        "news",
        "articles",
        "journals"
    ]
)

keyword = st.text_input(
    "Keyword (opsional)"
)

batch_size = st.selectbox(
    "Ukuran batch",
    [25, 50, 100, 200]
)

# START

if st.button("🚀 MULAI PENGAMBILAN"):

    if not url.startswith(("http://", "https://")):

        st.error("URL sumber tidak valid.")

    elif category != "news":

        st.warning(
            "Adapter RSS versi awal ini baru diaktifkan untuk kategori berita."
        )

    else:

        try:

            initialize()

            checkpoint = get_checkpoint(
                url,
                category,
                keyword
            )

            last_batch = checkpoint[0]

            with connect() as conn:

                job = conn.execute("""
                    INSERT INTO scraping_jobs (
                        target,
                        status
                    )
                    VALUES (%s,'RUNNING')
                    RETURNING id
                """, (int(target),)).fetchone()

                job_id = job[0]

            records = scrape_rss(
                url,
                keyword
            )

            new_total = 0
            duplicate_total = 0

            progress = st.progress(0)

            for i in range(
                0,
                len(records),
                batch_size
            ):

                if new_total >= target:
                    break

                batch = records[
                    i:i + batch_size
                ]

                batch_number = (
                    last_batch +
                    (i // batch_size) + 1
                )

                added, duplicates = save_batch(
                    batch,
                    url,
                    category,
                    keyword,
                    batch_number,
                    str(i + len(batch)),
                    job_id
                )

                new_total += added

                duplicate_total += duplicates

                progress.progress(
                    min(new_total / target, 1.0)
                )

                st.write(
                    f"Batch {batch_number} | "
                    f"Baru: {new_total:,} | "
                    f"Duplikat: {duplicate_total:,}"
                )

            st.success("Pengambilan selesai diproses.")

            st.metric(
                "Data baru",
                f"{new_total:,}"
            )

            st.metric(
                "Duplikat",
                f"{duplicate_total:,}"
            )

        except Exception as e:

            st.error(str(e))
