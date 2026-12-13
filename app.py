import time,streamlit as st
from database import initialize,get_checkpoint,save_batch,create_job,finish_job,get_stats,log_source_event
from scraper import source_plan,fetch_page
st.set_page_config(page_title='IndoData Collector V6',page_icon='📥',layout='wide')
st.title('📥 IndoData Collector V6')
st.caption('Pengambilan manual • rotasi jurnal/artikel/berita • 35 feed berita Indonesia • target data unik • monitoring sumber')
st.info('Pengambilan hanya berjalan setelah tombol MULAI ditekan. Semua feed berita Indonesia dalam daftar akan dicoba satu per satu; sumber gagal dicatat dan dilewati. Tidak ada scheduler atau pengambilan di belakang layar.')
with st.sidebar:
    st.subheader('Koneksi')
    st.caption('Wajib: DATABASE_URL. OpenAlex: OPENALEX_API_KEY baru dan valid. CROSSREF_MAILTO opsional.')
    if st.button('🔌 Periksa / siapkan database',use_container_width=True):
        try:initialize();st.success('Database siap. Data lama dan checkpoint dipertahankan.')
        except Exception as e:st.error(f'{type(e).__name__}: {e}')
target_opt=st.selectbox('Target DATA BARU',[100,500,1000,5000,10000,15000,25000,50000,'Custom'],index=5)
target=int(st.number_input('Target custom',1,1000000,15000,100)) if target_opt=='Custom' else int(target_opt)
batch=st.selectbox('Ukuran batch',[100,250,500,1000],index=3)
st.caption('Hanya baris unik yang berhasil disimpan dihitung. Duplikat tidak menambah progres. RSS hanya menyediakan jendela berita terbaru, bukan arsip lengkap seluruh berita.')
if st.button('🚀 MULAI PENGAMBILAN',type='primary',use_container_width=True):
    plan=source_plan(); keys=[(c,s) for c,s,_,_ in plan]
    statuses={s:{'Kategori':c,'Sumber':s,'Status':'Menunggu','Diperiksa':0,'Baru':0,'Duplikat':0,'Detik':0.0,'Keterangan':''} for c,s,_,_ in plan}
    exhausted=set(); total=dupes=failures=scanned=0; start=time.monotonic(); job=None
    prog=st.progress(0); live=st.empty(); table=st.empty(); detail=st.container()
    try:
        initialize();job=create_job(target)
        # One request per source per rotation. Failed sources are skipped for this run only;
        # a later manual click retries them. Checkpoint is advanced only after a successful save.
        while total<target and len(exhausted)<len(keys):
            did=False
            for category,source,adapter,url in plan:
                key=(category,source)
                if key in exhausted or total>=target:continue
                did=True; row=statuses[source]; batch_t=time.monotonic(); row['Status']='Sedang mengambil'; row['Keterangan']='Meminta batch dari sumber'
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
                try:
                    last,cursor=get_checkpoint(source,category)
                    if cursor=='DONE':exhausted.add(key);row.update(Status='Habis',Keterangan='Checkpoint sumber selesai');continue
                    records,nxt,done=fetch_page(adapter,url,cursor,batch)
                    elapsed=time.monotonic()-batch_t; added,dup=save_batch(records,source,category,int(last or 0)+1,nxt,job,exhausted=done,restart_when_exhausted=(adapter=='rss'))
                    total+=added;dupes+=dup;scanned+=len(records);row['Diperiksa']+=len(records);row['Baru']+=added;row['Duplikat']+=dup;row['Detik']+=elapsed
                    row['Status']='Habis' if done else 'Berhasil';row['Keterangan']=f'Batch {int(last or 0)+1}: {len(records)} diperiksa, {added} baru, {dup} duplikat'
                    log_source_event(job,source,category,'EXHAUSTED' if done else 'SUCCESS',row['Keterangan'],int(elapsed*1000),len(records),added)
                    if done:exhausted.add(key)
                except Exception as e:
                    elapsed=time.monotonic()-batch_t;failures+=1;exhausted.add(key);row['Detik']+=elapsed;row['Status']='Gagal / dilewati';row['Keterangan']=f'{type(e).__name__}: {str(e)[:600]}'
                    try:log_source_event(job,source,category,'FAILED',row['Keterangan'],int(elapsed*1000),0,0)
                    except Exception:pass
                prog.progress(min(total/target,1.0));live.info(f'Data baru **{total:,}/{target:,}** · Duplikat {dupes:,} · Diperiksa {scanned:,} · Gagal {failures} · {total/max(time.monotonic()-start,1)*60:.1f} data/menit')
                table.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
            if not did:break
        state='COMPLETED' if total>=target else 'PARTIAL';finish_job(job,state,failures)
        if state=='COMPLETED':st.success(f'TARGET TERCAPAI: {total:,} data baru unik tersimpan.')
        else:st.warning(f'Proses manual selesai: {total:,}/{target:,}. Kekurangan {target-total:,}. Sumber gagal/habis tercatat di bawah. Tekan MULAI lagi untuk sesi baru; sumber gagal akan dicoba ulang.')
        st.subheader('Laporan akhir per sumber');st.dataframe(list(statuses.values()),use_container_width=True,hide_index=True)
        for name,r in statuses.items():
            if r['Keterangan'] and r['Status']=='Gagal / dilewati':
                with st.expander('Detail kegagalan — '+name):st.error(r['Keterangan'])
        st.caption(f'Total waktu {time.monotonic()-start:.1f} detik. Tidak ada pengambilan lanjutan otomatis.')
    except Exception as e:
        if job:
            try:finish_job(job,'FAILED',failures)
            except Exception:pass
        st.error(f'{type(e).__name__}: {e}')
st.divider();st.subheader('Statistik database')
if st.button('🔄 Muat statistik database'):
    try:
        initialize();x=get_stats();c=st.columns(4);c[0].metric('Total data',f"{x['total']:,}");c[1].metric('Jurnal',f"{x['journals']:,}");c[2].metric('Artikel',f"{x['articles']:,}");c[3].metric('Berita',f"{x['news']:,}")
    except Exception as e:st.error(f'{type(e).__name__}: {e}')
