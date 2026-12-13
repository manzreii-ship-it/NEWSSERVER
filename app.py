import time
import streamlit as st
from database import initialize,get_checkpoint,save_batch,create_job,finish_job,get_stats,log_source_event
from scraper import source_plan,fetch_page

st.set_page_config(page_title="IndoData Collector V3",page_icon="📥",layout="wide")
st.title("📥 IndoData Collector V3")
st.caption("Pengambilan manual • rotasi sumber • pemantauan kegagalan • checkpoint • anti-duplikat")
st.info("Collector hanya berjalan setelah tombol MULAI ditekan. Tidak ada scheduler atau pengambilan latar belakang.")
with st.sidebar:
    st.subheader("Database")
    if st.button("🔌 Periksa / siapkan database",use_container_width=True):
        try: initialize(); st.success("Database siap. Data lama dipertahankan.")
        except Exception as exc: st.error(str(exc))
    st.caption("Atur DATABASE_URL pada Secrets aplikasi.")

target_choice=st.selectbox("Target DATA BARU",[100,500,1000,5000,10000,15000,25000,50000,"Custom"],index=5)
target=int(st.number_input("Target custom",min_value=1,max_value=1000000,value=15000,step=100)) if target_choice=="Custom" else int(target_choice)
batch_size=st.selectbox("Ukuran batch",[25,50,100,200,500],index=2)
st.caption("Hanya data unik yang berhasil disimpan yang dihitung. Duplikat dilewati.")
start=st.button("🚀 MULAI PENGAMBILAN",type="primary",use_container_width=True)

if start:
    progress=st.progress(0.0); headline=st.empty(); metrics=st.empty(); table=st.empty(); logbox=st.empty()
    plan=source_plan(); exhausted=set(); statuses={s:{"Kategori":c,"Sumber":s,"Status":"Menunggu","Diperiksa":0,"Baru":0,"Waktu (detik)":0.0,"Keterangan":""} for c,s,_,_ in plan}
    new_total=dupe_total=fail_total=scanned_total=0; job_id=None; started=time.monotonic(); batch_counts={}
    try:
        initialize(); job_id=create_job(target)
        while new_total<target and len(exhausted)<len(plan):
            made_request=False
            for category,source,adapter,url in plan:
                key=(category,source)
                if key in exhausted or new_total>=target: continue
                made_request=True; status=statuses[source]; status["Status"]="Sedang mengambil"; status["Keterangan"]="Permintaan sedang berjalan"
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
                last_batch,cursor=get_checkpoint(source,category)
                if cursor=="DONE":
                    exhausted.add(key); status["Status"]="Habis"; status["Keterangan"]="Checkpoint sumber sudah selesai"; continue
                t0=time.monotonic()
                try:
                    records,next_cursor,is_exhausted=fetch_page(adapter,url,cursor,batch_size)
                    elapsed=time.monotonic()-t0; batch_no=int(last_batch or 0)+1
                    added,dupes=save_batch(records,source,category,batch_no,next_cursor,job_id,exhausted=is_exhausted)
                    new_total+=added; dupe_total+=dupes; scanned_total+=len(records); batch_counts[source]=batch_no
                    status.update({"Status":"Habis" if is_exhausted else "Berhasil","Diperiksa":status["Diperiksa"]+len(records),"Baru":status["Baru"]+added,"Waktu (detik)":round(status["Waktu (detik)"]+elapsed,2),"Keterangan":f"Batch {batch_no}; {dupes} duplikat dilewati"})
                    log_source_event(job_id,source,category,"EXHAUSTED" if is_exhausted else "SUCCESS",status["Keterangan"],int(elapsed*1000),len(records),added)
                    if is_exhausted: exhausted.add(key)
                except Exception as exc:
                    elapsed=time.monotonic()-t0; fail_total+=1; exhausted.add(key)
                    status.update({"Status":"Gagal / dilewati","Waktu (detik)":round(status["Waktu (detik)"]+elapsed,2),"Keterangan":f"{type(exc).__name__}: {str(exc)[:350]}"})
                    try: log_source_event(job_id,source,category,"FAILED",status["Keterangan"],int(elapsed*1000),0,0)
                    except Exception: pass
                progress.progress(min(new_total/target,1.0))
                headline.info(f"Data baru: {new_total:,}/{target:,} · Duplikat: {dupe_total:,} · Gagal: {fail_total}")
                with metrics.container():
                    a,b,c,d=st.columns(4); a.metric("Data baru",f"{new_total:,}"); b.metric("Duplikat",f"{dupe_total:,}"); c.metric("Diperiksa",f"{scanned_total:,}"); d.metric("Kecepatan",f"{new_total/max(time.monotonic()-started,1)*60:.1f} data/menit")
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
            if not made_request: break
        final="COMPLETED" if new_total>=target else "PARTIAL"
        finish_job(job_id,final,fail_total)
        if final=="COMPLETED": st.success("Target data baru tercapai!")
        else: st.warning(f"Sumber dalam daftar ini habis atau gagal. Tersimpan {new_total:,}/{target:,}; kekurangan {target-new_total:,} data baru.")
        st.subheader("Laporan akhir per sumber")
        st.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
        st.caption(f"Total waktu: {time.monotonic()-started:.1f} detik. Proses berhenti; tidak ada pengambilan lanjutan otomatis.")
    except Exception as exc:
        if job_id:
            try: finish_job(job_id,"FAILED",fail_total)
            except Exception: pass
        st.error(f"Pengambilan gagal: {type(exc).__name__}: {exc}")

st.divider(); st.subheader("Statistik database")
if st.button("🔄 Muat statistik database"):
    try:
        initialize(); stats=get_stats(); cols=st.columns(4)
        cols[0].metric("Total data",f"{stats['total']:,}"); cols[1].metric("Jurnal",f"{stats.get('journals',0):,}"); cols[2].metric("Artikel",f"{stats.get('articles',0):,}"); cols[3].metric("Berita",f"{stats.get('news',0):,}")
    except Exception as exc: st.error(str(exc))
