import os, re, time, hashlib, threading, csv, io
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import requests, feedparser
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

load_dotenv()
DATABASE_URL=os.getenv('DATABASE_URL','').strip()
if DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL=DATABASE_URL.replace('postgresql://','postgresql+psycopg://',1)
engine=create_engine(DATABASE_URL,pool_pre_ping=True,pool_recycle=300) if DATABASE_URL else None
app=FastAPI(title='Berita Indonesia Harvester')
app.mount('/static',StaticFiles(directory='static'),name='static')
lock=threading.Lock(); worker={'running':False,'stop':False}
CATEGORIES=['politik','ekonomi','teknologi','kriminal','perang OR konflik','pendidikan','kesehatan','olahraga','hiburan','lingkungan','bencana','bisnis']
# RSS publik. Feed bisa berubah; sumber yang gagal dicatat dan dilewati.
RSS_FEEDS=[
'https://www.antaranews.com/rss/terkini.xml','https://www.antaranews.com/rss/top-news.xml',
'https://www.cnnindonesia.com/nasional/rss','https://www.cnnindonesia.com/ekonomi/rss',
'https://www.cnnindonesia.com/teknologi/rss','https://www.cnnindonesia.com/internasional/rss',
'https://www.kompas.com/rss','https://www.tempo.co/rss/terkini',
'https://news.detik.com/berita/rss','https://finance.detik.com/rss','https://inet.detik.com/rss',
'https://www.liputan6.com/rss','https://www.suara.com/rss','https://www.republika.co.id/rss',
'https://www.tribunnews.com/rss'
]
GDELT='https://api.gdeltproject.org/api/v2/doc/doc'

def db():
    if not engine: raise RuntimeError('DATABASE_URL belum diatur pada file .env')
    return engine.begin()

def init_db():
    with db() as c:
        c.execute(text('''CREATE TABLE IF NOT EXISTS news_harvester_articles (
          id BIGSERIAL PRIMARY KEY, url TEXT NOT NULL UNIQUE, url_hash CHAR(64) NOT NULL UNIQUE,
          title TEXT NOT NULL, title_hash CHAR(64) NOT NULL, summary TEXT, source TEXT,
          category TEXT, published_at TIMESTAMPTZ, language TEXT DEFAULT 'id',
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())'''))
        c.execute(text('CREATE INDEX IF NOT EXISTS ix_news_harvester_title_hash ON news_harvester_articles(title_hash)'))
        c.execute(text('''CREATE TABLE IF NOT EXISTS news_harvester_state (
          state_key TEXT PRIMARY KEY, state_value TEXT, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())'''))
        c.execute(text('''CREATE TABLE IF NOT EXISTS news_harvester_runs (
          id BIGSERIAL PRIMARY KEY, started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          finished_at TIMESTAMPTZ, target INTEGER NOT NULL, fetched INTEGER DEFAULT 0,
          inserted INTEGER DEFAULT 0, duplicates INTEGER DEFAULT 0, errors INTEGER DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'running', note TEXT)'''))

def norm_url(u):
    try:
        p=urlsplit(u.strip()); q=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid','ref')]
        return urlunsplit((p.scheme.lower() or 'https',p.netloc.lower(),p.path.rstrip('/'),urlencode(q),''))
    except: return u.strip()
def clean(s): return re.sub(r'\s+',' ',BeautifulSoup(str(s or ''),'html.parser').get_text(' ',strip=True)).strip()
def hashes(url,title):
    uh=hashlib.sha256(norm_url(url).encode()).hexdigest()
    th=hashlib.sha256(re.sub(r'[^a-z0-9]+',' ',title.lower()).strip().encode()).hexdigest()
    return uh,th

def get_state(c,key,default=''):
    r=c.execute(text('SELECT state_value FROM news_harvester_state WHERE state_key=:k'),{'k':key}).fetchone()
    return r[0] if r else default
def set_state(c,key,val):
    c.execute(text('''INSERT INTO news_harvester_state(state_key,state_value,updated_at) VALUES(:k,:v,NOW())
      ON CONFLICT(state_key) DO UPDATE SET state_value=EXCLUDED.state_value,updated_at=NOW()'''),{'k':key,'v':str(val)})

def insert_article(c,item):
    title=clean(item.get('title')); url=norm_url(item.get('url',''))
    if not title or not url.startswith(('http://','https://')): return 'invalid'
    uh,th=hashes(url,title)
    # URL unique first; same normalized title + same source is treated as likely duplicate.
    exists=c.execute(text('SELECT 1 FROM news_harvester_articles WHERE url_hash=:u OR (title_hash=:t AND COALESCE(source,\'\')=:s) LIMIT 1'),{'u':uh,'t':th,'s':item.get('source','')}).first()
    if exists: return 'duplicate'
    c.execute(text('''INSERT INTO news_harvester_articles(url,url_hash,title,title_hash,summary,source,category,published_at,language)
      VALUES(:url,:uh,:title,:th,:summary,:source,:category,:published,:language)
      ON CONFLICT DO NOTHING'''),{'url':url,'uh':uh,'title':title,'th':th,'summary':clean(item.get('summary'))[:5000],
      'source':clean(item.get('source'))[:300], 'category':item.get('category','umum'), 'published':item.get('published'), 'language':'id'})
    return 'inserted'

def parse_date(entry):
    try:
        import email.utils
        d=entry.get('published') or entry.get('updated')
        if d: return email.utils.parsedate_to_datetime(d)
    except: pass
    return None

def fetch_rss(feed_url,category):
    r=requests.get(feed_url,timeout=20,headers={'User-Agent':'Mozilla/5.0 NewsResearchBot/1.0'})
    r.raise_for_status(); parsed=feedparser.parse(r.content); out=[]
    for e in parsed.entries:
        link=e.get('link',''); title=e.get('title','')
        if link and title: out.append({'url':link,'title':title,'summary':e.get('summary',''),'source':urlsplit(feed_url).netloc,'category':category,'published':parse_date(e)})
    return out

def fetch_gdelt(query, start_dt, end_dt):
    params={'query':query+' sourceCountry:ID','mode':'ArtList','format':'json','maxrecords':250,'sort':'datedesc','startdatetime':start_dt,'enddatetime':end_dt}
    r=requests.get(GDELT,params=params,timeout=35,headers={'User-Agent':'Mozilla/5.0'})
    r.raise_for_status(); data=r.json(); out=[]
    for a in data.get('articles',[]):
        out.append({'url':a.get('url',''),'title':a.get('title',''),'summary':a.get('seendate',''), 'source':a.get('domain','GDELT'), 'category':query,'published':None})
    return out

def run_job(target):
    run_id=None; fetched=inserted=duplicates=errors=0
    try:
        init_db()
        with db() as c:
            r=c.execute(text('INSERT INTO news_harvester_runs(target,status) VALUES(:t,\'running\') RETURNING id'),{'t':target}).fetchone(); run_id=r[0]
        # Start each source at its saved checkpoint. RSS checkpoints use a content signature,
        # while GDELT advances a persisted rolling date-window cursor.
        feeds=[(u,'rss') for u in RSS_FEEDS]
        for idx,(feed,kind) in enumerate(feeds):
            if worker['stop'] or inserted>=target: break
            try:
                items=fetch_rss(feed,'umum')
                with db() as c:
                    key='rss:'+feed; old=get_state(c,key,'')
                    # New feed entries first; already stored links are naturally ignored.
                    for item in items:
                        if worker['stop'] or inserted>=target: break
                        fetched+=1; result=insert_article(c,item)
                        if result=='inserted': inserted+=1
                        elif result=='duplicate': duplicates+=1
                    signature=hashlib.sha256('|'.join(norm_url(x['url']) for x in items).encode()).hexdigest()
                    set_state(c,key,signature)
            except Exception as e: errors+=1
            time.sleep(.15)
        # GDELT uses one-day windows moving backwards from the last completed window.
        # The window is only committed after its results are written successfully.
        for category in CATEGORIES:
            if worker['stop'] or inserted>=target: break
            with db() as c:
                key='gdelt:'+category
                end=get_state(c,key,(datetime.now(timezone.utc)-timedelta(days=1)).strftime('%Y%m%d%H%M%S'))
            for _ in range(30):
                if worker['stop'] or inserted>=target: break
                end_dt=datetime.strptime(end,'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
                start=(end_dt-timedelta(days=1)).strftime('%Y%m%d%H%M%S')
                try:
                    items=fetch_gdelt(category,start,end)
                    with db() as c:
                        for item in items:
                            if worker['stop'] or inserted>=target: break
                            fetched+=1; result=insert_article(c,item)
                            if result=='inserted': inserted+=1
                            elif result=='duplicate': duplicates+=1
                        # Continue further back in time next request; no restart from newest.
                        set_state(c,key,start)
                    end=start
                except Exception:
                    errors+=1; break
                time.sleep(.2)
        status='stopped' if worker['stop'] else ('completed' if inserted>=target else 'source_exhausted_or_partial')
        note='Checkpoint tersimpan per feed dan kategori. Target adalah target maksimum; jumlah aktual bergantung ketersediaan sumber.'
    except Exception as e:
        status='failed'; note=str(e)
    finally:
        if run_id:
            try:
                with db() as c:
                    c.execute(text('UPDATE news_harvester_runs SET finished_at=NOW(),fetched=:f,inserted=:i,duplicates=:d,errors=:e,status=:s,note=:n WHERE id=:id'),
                    {'f':fetched,'i':inserted,'d':duplicates,'e':errors,'s':status,'n':note,'id':run_id})
            except: pass
        worker['running']=False; worker['stop']=False

@app.get('/',response_class=HTMLResponse)
def home():
    return open('templates/index.html',encoding='utf-8').read()
@app.get('/api/status')
def status():
    try:
        init_db()
        with db() as c:
            total=c.execute(text('SELECT COUNT(*) FROM news_harvester_articles')).scalar()
            runs=c.execute(text('SELECT id,started_at,finished_at,target,fetched,inserted,duplicates,errors,status,note FROM news_harvester_runs ORDER BY id DESC LIMIT 8')).mappings().all()
            state=c.execute(text('SELECT state_key,state_value,updated_at FROM news_harvester_state ORDER BY updated_at DESC LIMIT 8')).mappings().all()
        return {'connected':True,'total':total,'running':worker['running'],'runs':[dict(x) for x in runs],'checkpoints':[dict(x) for x in state]}
    except Exception as e: return JSONResponse({'connected':False,'error':str(e),'running':worker['running']},status_code=200)
@app.post('/api/start')
def start(payload:dict):
    if not engine: raise HTTPException(400,'DATABASE_URL belum diatur di .env')
    target=max(1,min(int(payload.get('target',15000)),15000))
    if worker['running'] or not lock.acquire(blocking=False): raise HTTPException(409,'Pengambilan sedang berjalan')
    worker['running']=True; worker['stop']=False
    def wrapped():
        try: run_job(target)
        finally:
            if lock.locked(): lock.release()
    threading.Thread(target=wrapped,daemon=True).start()
    return {'ok':True,'message':f'Pengambilan dimulai. Target {target} berita baru.'}
@app.post('/api/stop')
def stop(): worker['stop']=True; return {'ok':True,'message':'Permintaan berhenti dikirim; checkpoint tetap disimpan.'}
@app.get('/api/articles')
def articles(q:str='',limit:int=100,offset:int=0):
    init_db(); limit=max(1,min(limit,500))
    with db() as c:
        rows=c.execute(text('''SELECT title,url,source,category,published_at,created_at FROM news_harvester_articles
          WHERE (:q='' OR title ILIKE :like OR summary ILIKE :like) ORDER BY created_at DESC LIMIT :lim OFFSET :off'''),{'q':q,'like':f'%{q}%','lim':limit,'off':offset}).mappings().all()
    return [dict(x) for x in rows]
@app.get('/api/export.csv')
def export_csv():
    init_db()
    with db() as c: rows=c.execute(text('SELECT title,url,summary,source,category,published_at,created_at FROM news_harvester_articles ORDER BY id')).mappings().all()
    s=io.StringIO(); w=csv.DictWriter(s,fieldnames=['title','url','summary','source','category','published_at','created_at']); w.writeheader()
    for r in rows: w.writerow(dict(r))
    return StreamingResponse(iter([s.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=berita_indonesia.csv'})
