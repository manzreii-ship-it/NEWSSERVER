import time, os, hashlib, importlib.util, sys
from pathlib import Path
import streamlit as st

# Streamlit Cloud secrets are not automatically exported to os.environ.
# Bridge supported top-level secrets before importing database.py/scraper.py.
for _secret_name in ("DATABASE_URL", "OPENALEX_API_KEY", "CROSSREF_MAILTO", "COLLECTOR_USER_AGENT"):
    if _secret_name not in os.environ:
        try:
            _secret_value = st.secrets.get(_secret_name)
            if _secret_value is not None and str(_secret_value).strip():
                os.environ[_secret_name] = str(_secret_value).strip()
        except Exception:
            pass

# Load database.py from the same directory as app.py. This prevents Python
# from importing a stale/unrelated module named "database" from another path.
_APP_DIR = Path(__file__).resolve().parent
_DATABASE_FILE = _APP_DIR / "database.py"
if not _DATABASE_FILE.is_file():
    raise ImportError(f"File database.py tidak ditemukan: {_DATABASE_FILE}")
_DB_SPEC = importlib.util.spec_from_file_location("indodata_local_database", _DATABASE_FILE)
if _DB_SPEC is None or _DB_SPEC.loader is None:
    raise ImportError(f"Tidak dapat memuat database lokal: {_DATABASE_FILE}")
database = importlib.util.module_from_spec(_DB_SPEC)
sys.modules[_DB_SPEC.name] = database
_DB_SPEC.loader.exec_module(database)
_DB_REQUIRED = ("initialize", "get_checkpoint", "save_batch", "create_job", "finish_job", "get_stats", "log_source_event", "filter_known_news_records", "get_news_rss_selection", "save_news_rss_selection")
_DB_MISSING = [name for name in _DB_REQUIRED if not hasattr(database, name)]
if _DB_MISSING:
    raise ImportError(f"database.py di {_DATABASE_FILE} tidak lengkap. Fungsi hilang: {', '.join(_DB_MISSING)}")
initialize = database.initialize
get_checkpoint = database.get_checkpoint
save_batch = database.save_batch
create_job = database.create_job
finish_job = database.finish_job
get_stats = database.get_stats
log_source_event = database.log_source_event
get_news_rss_selection = database.get_news_rss_selection
save_news_rss_selection = database.save_news_rss_selection
filter_known_news_records = database.filter_known_news_records

# Load scraper.py explicitly from the same directory as this app. This avoids
# accidentally importing an unrelated installed package also named "scraper".
_APP_DIR = Path(__file__).resolve().parent
_SCRAPER_FILE = _APP_DIR / "scraper.py"
if not _SCRAPER_FILE.is_file():
    raise ImportError(f"File scraper.py tidak ditemukan di folder aplikasi: {_SCRAPER_FILE}. Pastikan app.py dan scraper.py berada dalam folder yang sama.")
_spec = importlib.util.spec_from_file_location("indodata_local_scraper", _SCRAPER_FILE)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Tidak dapat memuat modul scraper lokal: {_SCRAPER_FILE}")
scraper = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = scraper
_spec.loader.exec_module(scraper)
for _required in ("source_plan", "fetch_page", "NEWS_SOURCES", "benchmark_news_sources"):
    if not hasattr(scraper, _required):
        raise ImportError(f"scraper.py yang dimuat dari {_SCRAPER_FILE} tidak memiliki fungsi/variabel {_required}. Pastikan file app.py dan scraper.py berasal dari rilis yang sama.")
source_plan = scraper.source_plan
fetch_page = scraper.fetch_page
NEWS_SOURCES = scraper.NEWS_SOURCES
benchmark_news_sources = scraper.benchmark_news_sources

st.set_page_config(page_title='IndoData Collector V8.9.7 RSS Rolling Feed + Clone Guard', page_icon='📥', layout='wide')
st.title('📥 IndoData Collector V8.9.5 — RSS New-Only Identity Fix')
_build = 'V8.9.7-RSS-ROLLING-FEED-CLONE-GUARD-20261213'
_scraper_path = os.path.realpath(_SCRAPER_FILE)
try:
    with open(_scraper_path, 'rb') as _f:
        _scraper_sha = hashlib.sha256(_f.read()).hexdigest()[:16]
except Exception:
    _scraper_sha = 'unavailable'
st.caption(f'BUILD: {_build}')
st.caption(f'Runtime scraper: {_scraper_path} | SHA256: {_scraper_sha}')
st.caption('NEWS 100% RSS/Atom • rolling-feed recheck • permanent checkpoint • manual-only')
st.info('Pengambilan hanya berjalan setelah tombol MULAI ditekan. Tidak ada scheduler atau pengambilan di belakang layar.')

plan = source_plan()
news_plan = [(cat, name, adapter, url) for cat, name, adapter, url in plan if cat == 'news']
# Fail visibly rather than silently showing a stale/truncated source registry.
if len(NEWS_SOURCES) != 18 or len(news_plan) != 18:
    st.error(f'KONFIGURASI SUMBER TIDAK LENGKAP: modul yang benar-benar dimuat dari {_scraper_path} memuat {len(NEWS_SOURCES)} domain berita, source_plan memuat {len(news_plan)} sumber berita. Seharusnya 18. Periksa Main file path, branch, folder kerja, dan file scraper.py pada lokasi runtime di atas.')
else:
    st.success(f'Konfigurasi runtime valid: {len(NEWS_SOURCES)} domain berita dimuat.')

with st.sidebar:
    st.subheader('Koneksi')
    st.caption('Wajib: DATABASE_URL. OpenAlex: OPENALEX_API_KEY baru dan valid. CROSSREF_MAILTO opsional.')
    if st.button('🔌 Periksa / siapkan database', use_container_width=True):
        try:
            initialize()
            st.success('Database siap. Data lama dan checkpoint dipertahankan.')
        except Exception as e:
            st.error(f'{type(e).__name__}: {e}')

st.subheader(f'📰 Daftar sumber berita Indonesia ({len(news_plan)} domain)')
st.caption(f'Build aktif: {_build}. Jumlah feed di bawah berasal dari modul runtime yang benar-benar diimpor.')
st.caption('NEWS hanya memakai RSS/Atom milik penerbit. Feed dicari melalui endpoint yang dikenal dan RSS auto-discovery dari homepage. Tidak ada GDELT, Google News, Bing News, atau API pencarian berita.')
st.caption('Saat pengambilan manual pertama, 18 RSS diuji dan satu RSS valid tercepat disimpan di Neon. Sesi berikutnya memakai RSS terpilih itu saja. Cursor permanen menyimpan watermark dan posisi pagination nyata. Karena RSS adalah rolling window, setiap klik manual berikutnya memeriksa ulang halaman terbaru untuk menemukan berita baru; database mencegah berita lama masuk ulang. Jika penerbit tidak menyediakan arsip/pagination, sistem melaporkan batas feed.')
source_rows = [{'No.': i + 1, 'Penerbit / Domain': name, 'Feed': 'RSS/Atom publisher feed + auto-discovery', 'Kategori': 'news'} for i, (_, name, _, url) in enumerate(news_plan)]
st.dataframe(source_rows, use_container_width=True, hide_index=True)

st.subheader('Pengaturan pengambilan')
target_opt = st.selectbox('Target DATA BARU', [100, 500, 1000, 5000, 10000, 15000, 25000, 50000, 'Custom'], index=5)
target = int(st.number_input('Target custom', 1, 1000000, 15000, 100)) if target_opt == 'Custom' else int(target_opt)
batch = st.selectbox('Ukuran batch', [100, 200, 500, 1000], index=1)
st.caption('NEWS NEW-ONLY: metadata RSS dibaca untuk mendeteksi item baru. Identitas yang sudah ada disaring sebelum proses simpan; isi halaman artikel lama tidak diunduh. Hanya artikel baru diteruskan ke penyimpanan. Target menghitung insert baru.')

if st.button('🚀 MULAI PENGAMBILAN', type='primary', use_container_width=True):
    keys = [(c, s) for c, s, _, _ in plan]
    statuses = {(c, s): {'Kategori': c, 'Sumber': s, 'Feed URL': '', 'Posisi Feed': '', 'Terakhir diperiksa': '', 'Status': 'Menunggu', 'Diperiksa': 0, 'Baru': 0, 'Duplikat': 0, 'Detik': 0.0, 'Keterangan': ''} for c, s, _, _ in plan}
    exhausted = set()       # only exhausted for this manual run
    deferred = set()        # sources that reached retry limit in this manual run
    retry_counts = {}
    total = dupes = failures = scanned = 0
    start = time.monotonic()
    job = None
    prog = st.progress(0)
    live = st.empty()
    table = st.empty()
    try:
        initialize()
        # Benchmark once, then persist the fastest valid publisher RSS in Neon.
        selected = get_news_rss_selection()
        if not selected:
            with st.spinner('Menguji kecepatan 18 RSS penerbit; memilih satu feed valid tercepat...'):
                ranked = benchmark_news_sources()
            winners = [x for x in ranked if x['valid']]
            if not winners:
                raise RuntimeError('Tidak ada RSS penerbit yang valid. Tidak ada sumber berita yang dijalankan.')
            winner = winners[0]
            save_news_rss_selection(winner['name'],winner['domain'],winner['feed_url'],winner['latency_ms'])
            selected = get_news_rss_selection()
            st.success(f"RSS terpilih: {winner['name']} — {winner['latency_ms']} ms, {winner['items']} item terlihat. Pilihan disimpan permanen di Neon.")
            st.dataframe(ranked,use_container_width=True,hide_index=True)
        # Keep journal/article adapters intact; replace the 18-news-source rotation
        # with exactly one persisted publisher feed.
        plan = [x for x in plan if x[0] != 'news'] + [('news','News RSS — '+selected['source_name'],'rss',selected['feed_url'])]
        keys = [(c, s) for c, s, _, _ in plan]
        statuses = {(c, s): {'Kategori': c, 'Sumber': s, 'Feed URL': '', 'Posisi Feed': '', 'Terakhir diperiksa': '', 'Status': 'Menunggu', 'Diperiksa': 0, 'Baru': 0, 'Duplikat': 0, 'Detik': 0.0, 'Keterangan': ''} for c, s, _, _ in plan}
        job = create_job(target)
        while total < target and len(exhausted | deferred) < len(keys):
            did = False
            for category, source, adapter, url in plan:
                key = (category, source)
                if key in exhausted or key in deferred or total >= target:
                    continue
                did = True
                row = statuses[key]
                batch_t = time.monotonic()
                row['Status'] = 'Sedang mengambil'
                row['Keterangan'] = 'Meminta batch dari sumber'
                table.dataframe(list(statuses.values()), use_container_width=True, hide_index=True)
                try:
                    source_new = 0
                    source_done = False
                    source_calls = 0
                    while source_new < batch and total < target and source_calls < 1000:
                        last, cursor = get_checkpoint(source, category)
                        if cursor == 'DONE':
                            source_done = True
                            break
                        records, nxt, done = fetch_page(adapter, url, cursor, min(batch, batch-source_new))
                        # NEWS NEW-ONLY: inspect RSS metadata, then filter known items
                        # before the insert pipeline. Old article pages/bodies are not fetched.
                        prechecked_duplicates = 0
                        if category == 'news' and records:
                            records, prechecked_duplicates = filter_known_news_records(records)
                        elapsed = time.monotonic() - batch_t
                        added, dup = save_batch(records, source, category, int(last or 0) + 1, nxt, job,
                                                exhausted=done, restart_when_exhausted=False,
                                                prechecked_duplicates=prechecked_duplicates)
                        if adapter == 'rss' and nxt and str(nxt).startswith('{'):
                            try:
                                import json
                                rss_state = json.loads(nxt)
                                row['Feed URL'] = rss_state.get('feed_url', '')
                                row['Posisi Feed'] = ('Selesai scan' if done else f"offset {rss_state.get('offset', 0)}")
                                row['Terakhir diperiksa'] = rss_state.get('last_fetch_at', '')
                            except Exception:
                                pass
                        source_calls += 1
                        source_new += added
                        total += added
                        dupes += dup
                        scanned_now = len(records)
                        if adapter == 'rss' and nxt and str(nxt).startswith('{'):
                            try:
                                import json
                                scanned_now = int(json.loads(nxt).get('last_page_scanned', len(records)))
                            except Exception:
                                pass
                        scanned += scanned_now
                        row['Diperiksa'] += scanned_now
                        row['Baru'] += added
                        row['Duplikat'] += dup
                        row['Detik'] = time.monotonic() - batch_t
                        if done:
                            source_done = True
                            break
                        if not records and (not nxt or str(nxt) == str(cursor)):
                            break
                    if source_done:
                        exhausted.add(key)
                    elif source_new < batch:
                        # Do not spin forever on empty/duplicate-only pages.
                        # Defer this source until the next user-started run.
                        deferred.add(key)
                    row['Status'] = ('Target batch tercapai' if source_new >= batch else ('Selesai memeriksa feed' if source_done else 'Berhasil / batch parsial'))
                    row['Keterangan'] = f"{row['Diperiksa']} item diperiksa; {source_new} baru; {row['Duplikat']} duplikat; {source_calls} halaman/permintaan. " + (f"Target batch {batch} tercapai." if source_new>=batch else 'Checkpoint disimpan; batas feed yang tersedia atau batas batch sesi tercapai.')
                    log_source_event(job, source, category, 'SUCCESS' if source_new>=batch else 'PARTIAL', row['Keterangan'], int(row['Detik']*1000), row['Diperiksa'], source_new)
                except Exception as e:
                    elapsed = time.monotonic() - batch_t
                    failures += 1
                    retry_counts[key] = retry_counts.get(key, 0) + 1
                    if retry_counts[key] >= 2:
                        deferred.add(key)
                    row['Detik'] += elapsed
                    row['Status'] = ('Gagal — retry sesi berikutnya' if key in deferred else 'Gagal sementara — akan dicoba ulang')
                    row['Keterangan'] = f'{type(e).__name__}: {str(e)[:600]} (percobaan gagal {retry_counts.get(key, 1)}/2)'
                    try:
                        log_source_event(job, source, category, 'FAILED', row['Keterangan'], int(elapsed * 1000), row['Diperiksa'], row['Baru'])
                    except Exception:
                        pass
                prog.progress(min(total / target, 1.0))
                live.info(f'Data baru **{total:,}/{target:,}** · Duplikat {dupes:,} · Diperiksa {scanned:,} · Gagal {failures} · {total / max(time.monotonic() - start, 1) * 60:.1f} data/menit')
                table.dataframe(list(statuses.values()), use_container_width=True, hide_index=True)
            if not did:
                break
        state = 'COMPLETED' if total >= target else 'PARTIAL'
        finish_job(job, state, failures)
        if state == 'COMPLETED':
            st.success(f'TARGET TERCAPAI: {total:,} data baru unik tersimpan.')
        else:
            st.warning(f'Proses manual selesai: {total:,}/{target:,}. Kekurangan {target-total:,}. Sumber gagal/habis terlihat pada tabel.')
        st.subheader('Laporan akhir per sumber')
        st.dataframe(list(statuses.values()), use_container_width=True, hide_index=True)
        for (category, name), row in statuses.items():
            if row['Keterangan'] and row['Status'].startswith('Gagal'):
                with st.expander(f'Detail kegagalan — {name}'):
                    st.error(row['Keterangan'])
        rss_rows=[v for (cat,_),v in statuses.items() if cat=='news']
        rss_ok=sum(1 for v in rss_rows if not v['Status'].startswith('Gagal') and v['Status']!='Menunggu')
        rss_fail=sum(1 for v in rss_rows if v['Status'].startswith('Gagal'))
        st.subheader('Monitoring RSS')
        m=st.columns(6)
        m[0].metric('Total RSS feed',len(rss_rows))
        m[1].metric('Feed berhasil/diperiksa',rss_ok)
        m[2].metric('Feed gagal',rss_fail)
        m[3].metric('Item diperiksa',sum(v['Diperiksa'] for v in rss_rows))
        m[4].metric('Artikel baru',sum(v['Baru'] for v in rss_rows))
        m[5].metric('Duplikat dilewati',sum(v['Duplikat'] for v in rss_rows))
        retry_names=[v['Sumber'] for v in rss_rows if v['Status'].startswith('Gagal')]
        if retry_names:
            st.warning('Daftar retry pada sesi manual berikutnya: '+', '.join(retry_names))
        st.caption(f'Total waktu {time.monotonic() - start:.1f} detik. Feed gagal dicoba lagi pada sesi manual berikutnya; tidak ada pengambilan otomatis.')
    except Exception as e:
        if job:
            try:
                finish_job(job, 'FAILED', failures)
            except Exception:
                pass
        st.error(f'{type(e).__name__}: {e}')

st.divider()
st.subheader('Statistik database')
if st.button('🔄 Muat statistik database'):
    try:
        initialize()
        x = get_stats()
        c = st.columns(4)
        c[0].metric('Total data', f"{x['total']:,}")
        c[1].metric('Jurnal', f"{x['journals']:,}")
        c[2].metric('Artikel', f"{x['articles']:,}")
        c[3].metric('Berita', f"{x['news']:,}")
    except Exception as e:
        st.error(f'{type(e).__name__}: {e}')
