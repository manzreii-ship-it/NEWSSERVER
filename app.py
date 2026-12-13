import time
import streamlit as st

from database import initialize, get_checkpoint, save_batch, create_job, finish_job, get_stats
from scraper import source_plan, fetch_page

st.set_page_config(page_title="IndoData Collector", page_icon="📥", layout="wide")
st.title("📥 IndoData Collector")
st.caption("Pengambilan manual • rotasi sumber • checkpoint permanen • anti-duplikat")
st.info("Pengambilan hanya berjalan setelah kamu menekan tombol MULAI. Tidak ada scheduler atau pengambilan otomatis di belakang layar.")

with st.sidebar:
    st.subheader("Database")
    if st.button("🔌 Periksa / siapkan database", use_container_width=True):
        try:
            initialize()
            st.success("Database siap. Tabel lama dipertahankan; kolom/index yang diperlukan ditambahkan.")
        except Exception as exc:
            st.error(str(exc))
    st.caption("Pastikan DATABASE_URL sudah diatur di Secrets aplikasi Streamlit.")

st.subheader("Target pengambilan")
target_choice = st.selectbox("Target data baru", [100, 500, 1000, 5000, 10000, 15000, 25000, 50000, "Custom"], index=5)
if target_choice == "Custom":
    target = int(st.number_input("Masukkan target data baru", min_value=1, max_value=1000000, value=15000, step=100))
else:
    target = int(target_choice)
batch_size = st.selectbox("Ukuran batch", [25, 50, 100], index=1)

st.caption("Target hanya menghitung baris unik yang benar-benar berhasil disimpan. Duplikat dilewati dan tidak mengurangi target.")
start = st.button("🚀 MULAI PENGAMBILAN", type="primary", use_container_width=True)

if start:
    progress = st.progress(0.0)
    status_box = st.empty()
    detail_box = st.empty()
    metrics_box = st.empty()
    new_total = duplicate_total = failure_total = 0
    pages_without_progress = 0
    job_id = None
    plan = source_plan()
    exhausted = set()
    batch_numbers = {}
    try:
        initialize()
        job_id = create_job(target)
        status_box.info("Menyiapkan sumber dan membaca checkpoint...")
        # Keep rotating fairly. Each turn requests one page from one source.
        while new_total < target and len(exhausted) < len(plan):
            made_request = False
            for category, source, adapter, url in plan:
                key = (category, source)
                if key in exhausted or new_total >= target:
                    continue
                made_request = True
                last_batch, cursor = get_checkpoint(source, category)
                if cursor == "DONE":
                    exhausted.add(key)
                    continue
                try:
                    records, next_cursor, is_exhausted = fetch_page(adapter, url, cursor, batch_size)
                    batch_no = int(last_batch or 0) + 1
                    added, duplicates = save_batch(
                        records, source, category, batch_no, next_cursor,
                        job_id, exhausted=is_exhausted
                    )
                    new_total += added
                    duplicate_total += duplicates
                    batch_numbers[key] = batch_no
                    if is_exhausted:
                        exhausted.add(key)
                    progress.progress(min(new_total / target, 1.0))
                    status_box.info(f"Sedang mengambil: {source} · kategori {category}")
                    detail_box.write(
                        f"Batch {batch_no} | Diperiksa: {len(records):,} | "
                        f"Data baru: {new_total:,}/{target:,} | Duplikat dilewati: {duplicate_total:,}"
                    )
                    metrics_box.metric("Pencapaian data baru", f"{new_total:,} / {target:,}")
                    pages_without_progress = pages_without_progress + 1 if added == 0 else 0
                    time.sleep(0.15)
                except Exception as exc:
                    failure_total += 1
                    # Mark this source exhausted for this run after an error so other sources continue.
                    exhausted.add(key)
                    detail_box.warning(f"Sumber {source} dilewati karena gagal: {exc}")
            if not made_request:
                break
        if new_total >= target:
            finish_job(job_id, "COMPLETED", failure_total)
            status_box.success("Target data baru berhasil tercapai!")
        else:
            finish_job(job_id, "PARTIAL", failure_total)
            status_box.warning("Sumber yang tersedia pada daftar ini sudah habis atau gagal diakses sebelum target tercapai.")
        st.subheader("Ringkasan pengambilan")
        c1, c2, c3 = st.columns(3)
        c1.metric("Data baru tersimpan", f"{new_total:,}")
        c2.metric("Duplikat dilewati", f"{duplicate_total:,}")
        c3.metric("Sumber habis / gagal", f"{len(exhausted):,} / {len(plan):,}")
        if new_total < target:
            st.write(f"Kekurangan dari target: **{target - new_total:,} data baru**. Jalankan lagi setelah sumber/adapter ditambah atau sumber pulih.")
    except Exception as exc:
        if job_id is not None:
            try:
                finish_job(job_id, "FAILED", failure_total)
            except Exception:
                pass
        st.error(f"Pengambilan gagal: {exc}")

st.divider()
st.subheader("Statistik database")
if st.button("🔄 Muat statistik database"):
    try:
        initialize()
        stats = get_stats()
        cols = st.columns(4)
        cols[0].metric("Total data", f"{stats['total']:,}")
        cols[1].metric("Jurnal", f"{stats.get('journals', 0):,}")
        cols[2].metric("Artikel", f"{stats.get('articles', 0):,}")
        cols[3].metric("Berita", f"{stats.get('news', 0):,}")
    except Exception as exc:
        st.error(str(exc))
