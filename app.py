import time, os
import streamlit as st
from database import initialize,get_checkpoint,save_batch,create_job,finish_job,get_stats,log_source_event
from scraper import source_plan,fetch_page

st.set_page_config(page_title='IndoData Collector V4',page_icon='📥',layout='wide')
st.title('📥 IndoData Collector V4')
st.caption('Pengambilan manual • rotasi sumber • anti-duplikat DOI/URL • checkpoint • monitoring')
st.info('Pengambilan hanya berjalan setelah tombol MULAI ditekan. Tidak ada scheduler atau proses otomatis di belakang layar.')
with st.sidebar:
    st.subheader('Koneksi')
    st.caption('DATABASE_URL wajib tersedia di Secrets.')
    st.caption('OPENALEX_API_KEY diperlukan untuk melanjutkan cursor OpenAlex. Kunci API OpenAlex tersedia gratis.')
    st.caption('CROSSREF_MAILTO opsional untuk jalur polite Crossref.')
    st.caption('Jika gagal, buka Detail kegagalan di laporan akhir untuk melihat HTTP/error aslinya.')
    if st.button('🔌 Periksa / siapkan database',use_container_width=True):
        try: initialize(); st.success('Database siap. Data lama dan checkpoint dipertahankan.')
        except Exception as e: st.error(f'{type(e).__name__}: {e}')

target_choice=st.selectbox('Target DATA BARU',[100,500,1000,5000,10000,15000,25000,50000,'Custom'],index=5)
target=int(st.number_input('Target custom',min_value=1,max_value=1000000,value=15000,step=100)) if target_choice=='Custom' else int(target_choice)
batch_size=st.selectbox('Ukuran batch',[100,250,500,1000],index=3)
st.caption('Target dihitung hanya dari baris unik yang benar-benar berhasil disimpan. Duplikat tidak dihitung.')
start=st.button('🚀 MULAI PENGAMBILAN',type='primary',use_container_width=True)

if start:
    progress=st.progress(0.0); headline=st.empty(); metrics=st.empty(); table=st.empty()
    plan=source_plan(); exhausted=set(); statuses={s:{'Kategori':c,'Sumber':s,'Status':'Menunggu','Diperiksa':0,'Baru':0,'Duplikat':0,'Waktu (detik)':0.0,'Keterangan':''} for c,s,_,_ in plan}
    new_total=dupe_total=fail_total=scanned_total=0; job_id=None; started=time.monotonic()
    try:
        initialize(); job_id=create_job(target)
        while new_total<target and len(exhausted)<len(plan):
            made_request=False
            for category,source,adapter,url in plan:
                key=(category,source)
                if key in exhausted or new_total>=target: continue
                made_request=True; status=statuses[source]
                last_batch,cursor=get_checkpoint(source,category)
                # Old RSS checkpoints marked DONE are rolling-feed markers, not permanent exhaustion.
                if adapter=='rss' and cursor=='DONE': cursor=None
                if adapter!='rss' and cursor=='DONE':
                    exhausted.add(key); status.update({'Status':'Habis','Keterangan':'Checkpoint menandai sumber selesai'}); continue
                status.update({'Status':'Sedang mengambil','Keterangan':'Mengambil batch berikutnya'})
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
                t0=time.monotonic()
                try:
                    records,next_cursor,is_exhausted=fetch_page(adapter,url,cursor,batch_size)
                    elapsed=time.monotonic()-t0; batch_no=int(last_batch or 0)+1
                    added,dupes=save_batch(records,source,category,batch_no,next_cursor,job_id,exhausted=is_exhausted,restart_when_exhausted=(adapter=='rss'))
                    new_total+=added; dupe_total+=dupes; scanned_total+=len(records)
                    status.update({'Status':'Habis' if is_exhausted else 'Berhasil','Diperiksa':status['Diperiksa']+len(records),'Baru':status['Baru']+added,'Duplikat':status['Duplikat']+dupes,'Waktu (detik)':round(status['Waktu (detik)']+elapsed,2),'Keterangan':f'Batch {batch_no}; {added} baru; {dupes} duplikat dilewati'})
                    try:
                        log_source_event(job_id,source,category,'EXHAUSTED' if is_exhausted else 'SUCCESS',status['Keterangan'],int(elapsed*1000),len(records),added)
                    except Exception as log_exc:
                        status['Keterangan'] += f' | Peringatan log: {type(log_exc).__name__}: {str(log_exc)[:180]}'
                    if is_exhausted: exhausted.add(key)
                except Exception as exc:
                    elapsed=time.monotonic()-t0; fail_total+=1; exhausted.add(key)
                    detail=f'{type(exc).__name__}: {str(exc)[:500]}'
                    status.update({'Status':'Gagal / dilewati','Waktu (detik)':round(status['Waktu (detik)']+elapsed,2),'Keterangan':detail})
                    try: log_source_event(job_id,source,category,'FAILED',detail,int(elapsed*1000),0,0)
                    except Exception as log_exc:
                        status['Keterangan'] += f' | Gagal mencatat log: {str(log_exc)[:120]}'
                progress.progress(min(new_total/target,1.0))
                headline.info(f'Data baru: {new_total:,}/{target:,} · Duplikat: {dupe_total:,} · Sumber gagal: {fail_total}')
                with metrics.container():
                    a,b,c,d=st.columns(4); a.metric('Data baru',f'{new_total:,}'); b.metric('Duplikat',f'{dupe_total:,}'); c.metric('Diperiksa',f'{scanned_total:,}'); d.metric('Kecepatan',f'{new_total/max(time.monotonic()-started,1)*60:.1f} data/menit')
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
            if not made_request: break
        final='COMPLETED' if new_total>=target else 'PARTIAL'
        finish_job(job_id,final,fail_total)
        if final=='COMPLETED': st.success(f'Target tercapai: {new_total:,} data baru unik tersimpan.')
        else: st.warning(f'Proses selesai. Tersimpan {new_total:,}/{target:,}; kekurangan {target-new_total:,}. Sumber yang gagal/habis terlihat pada tabel.')
        st.subheader('Laporan akhir per sumber')
        st.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
        for source_name, info in statuses.items():
            if info.get('Keterangan') and info.get('Status') == 'Gagal / dilewati':
                with st.expander(f"Detail kegagalan — {source_name}"):
                    st.error(info['Keterangan'])
        st.caption(f'Total waktu: {time.monotonic()-started:.1f} detik. Proses berhenti; tidak ada pengambilan lanjutan otomatis.')
    except Exception as exc:
        if job_id:
            try: finish_job(job_id,'FAILED',fail_total)
            except Exception: pass
        st.error(f'Pengambilan gagal: {type(exc).__name__}: {exc}')

st.divider(); st.subheader('Statistik database')
if st.button('🔄 Muat statistik database'):
    try:
        initialize(); stats=get_stats(); cols=st.columns(4)
        cols[0].metric('Total data',f"{stats['total']:,}"); cols[1].metric('Jurnal',f"{stats.get('journals',0):,}"); cols[2].metric('Artikel',f"{stats.get('articles',0):,}"); cols[3].metric('Berita',f"{stats.get('news',0):,}")
    except Exception as e: st.error(f'{type(e).__name__}: {e}')
