"""Manual-only source adapters. No scheduler/background collection."""
import os, email.utils
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests, feedparser
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

TIMEOUT=(5,20)
HEADERS={'User-Agent':os.getenv('COLLECTOR_USER_AGENT','IndoDataCollector/6.0 (metadata collector; contact configured by operator)')}
_retry=Retry(total=1,connect=1,read=0,backoff_factor=.2,status_forcelist=(500,502,503,504),allowed_methods=frozenset(['GET']))
SESSION=requests.Session(); SESSION.mount('https://',HTTPAdapter(max_retries=_retry,pool_connections=10,pool_maxsize=10)); SESSION.mount('http://',HTTPAdapter(max_retries=_retry,pool_connections=10,pool_maxsize=10))

def _get(url,params=None):
    try: r=SESSION.get(url,params=params,headers=HEADERS,timeout=TIMEOUT)
    except requests.RequestException as e: raise RuntimeError(f'Koneksi {urlparse(url).netloc}: {type(e).__name__}: {str(e)[:220]}') from e
    if r.status_code==401 and 'openalex.org' in url: raise RuntimeError('OpenAlex HTTP 401: API key tidak valid/tidak terbaca. Cabut key yang pernah tampil di screenshot, buat key baru, simpan OPENALEX_API_KEY di Streamlit Secrets, lalu mulai ulang.')
    if r.status_code==403 and 'openalex.org' in url: raise RuntimeError('OpenAlex HTTP 403: akses ditolak; periksa key dan kuota akun.')
    if r.status_code==429: raise RuntimeError(f'HTTP 429 dari {urlparse(url).netloc}: rate limit. Sumber dijeda untuk sesi ini.')
    if r.status_code>=400: raise RuntimeError(f'HTTP {r.status_code} dari {urlparse(url).netloc}: {r.text[:300]}')
    return r

def _clean(s): return BeautifulSoup(s or '','html.parser').get_text(' ',strip=True)
def _date(v):
    if not v:return None
    try:
        d=email.utils.parsedate_to_datetime(v); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        try:
            d=datetime.fromisoformat(str(v).replace('Z','+00:00')); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception:return None
def _rec(title,url,desc='',published=None,doi=None):
    title=(title or '').strip(); url=(url or '').strip(); doi=(doi or '').replace('https://doi.org/','').strip() or None
    if not title or (not url and not doi):return None
    return {'title':title,'url':url or 'https://doi.org/'+doi,'description':(desc or '').strip(),'published_at':published,'doi':doi}

NEWS_FEEDS=[('ANTARA News','https://www.antaranews.com/rss/terkini.xml'),('ANTARA Ekonomi','https://www.antaranews.com/rss/ekonomi.xml'),('ANTARA Tekno','https://www.antaranews.com/rss/tekno.xml')]

def fetch_news(url,cursor,limit):
    feed=feedparser.parse(_get(url).content)
    if getattr(feed,'bozo',False) and not feed.entries: raise RuntimeError('RSS gagal diparse: '+str(feed.bozo_exception)[:220])
    offset=int(cursor or 0); entries=feed.entries[offset:offset+limit]; out=[]
    for e in entries:
        x=_rec(e.get('title'),e.get('link'),_clean(e.get('summary') or e.get('description')), _date(e.get('published') or e.get('updated')))
        if x:out.append(x)
    nxt=offset+len(entries); exhausted=(not entries) or nxt>=len(feed.entries)
    return out,(str(nxt) if not exhausted else None),exhausted

def fetch_openalex(adapter,cursor,limit):
    key=os.getenv('OPENALEX_API_KEY','').strip().strip('"').strip("'")
    if not key: raise RuntimeError('OPENALEX_API_KEY belum tersedia di Streamlit Secrets.')
    params={'api_key':key,'per-page':min(max(int(limit),1),100),'cursor':cursor or '*'}
    if adapter=='openalex_works':
        params.update({'filter':'type:article|review','select':'id,doi,title,publication_date,primary_location,authorships'})
        endpoint='https://api.openalex.org/works'
    else:
        params.update({'filter':'type:journal','select':'id,display_name,homepage_url,host_organization_name,works_count,issn_l'})
        endpoint='https://api.openalex.org/sources'
    payload=_get(endpoint,params).json(); out=[]
    for it in payload.get('results',[]):
        if adapter=='openalex_works':
            doi=it.get('doi'); loc=it.get('primary_location') or {}; landing=loc.get('landing_page_url') or it.get('id')
            authors=[a.get('author',{}).get('display_name','') for a in (it.get('authorships') or [])[:5]]
            journal=(loc.get('source') or {}).get('display_name') or ''
            desc=('Jurnal: '+journal+'. ' if journal else '')+('Penulis: '+', '.join(a for a in authors if a) if authors else '')
            x=_rec(it.get('title'),landing,desc,it.get('publication_date'),doi)
        else:
            desc='Penerbit: '+(it.get('host_organization_name') or 'Tidak diketahui')
            if it.get('issn_l'):desc+='; ISSN: '+it['issn_l']
            x=_rec(it.get('display_name'),it.get('homepage_url') or it.get('id'),desc)
        if x:out.append(x)
    meta=payload.get('meta') or {}; nxt=meta.get('next_cursor')
    return out,nxt,(not payload.get('results') or not nxt)

def fetch_crossref(cursor,limit):
    rows=min(max(int(limit),100),1000)
    params={'filter':'type:journal-article','rows':rows,'cursor':cursor or '*','select':'DOI,title,URL,abstract,published,author,container-title'}
    mail=os.getenv('CROSSREF_MAILTO','').strip()
    if mail:params['mailto']=mail
    message=_get('https://api.crossref.org/works',params).json().get('message',{}); out=[]
    for it in message.get('items',[]):
        parts=(it.get('published') or {}).get('date-parts',[[None]])[0]; pub=None
        if parts and parts[0]:
            try:pub=datetime(int(parts[0]),int(parts[1] if len(parts)>1 else 1),int(parts[2] if len(parts)>2 else 1),tzinfo=timezone.utc)
            except Exception:pass
        authors=[' '.join(z for z in (a.get('given'),a.get('family')) if z) for a in it.get('author',[])[:5]]
        journal=(it.get('container-title') or [''])[0]; abstract=_clean(it.get('abstract',''))
        desc=' '.join(z for z in (('Jurnal: '+journal+'.') if journal else '',('Penulis: '+', '.join(authors)) if authors else '',abstract) if z)
        x=_rec((it.get('title') or [''])[0],it.get('URL'),desc,pub,it.get('DOI'))
        if x:out.append(x)
    nxt=message.get('next-cursor'); items=message.get('items',[])
    return out,nxt,(not items or len(items)<rows or not nxt)

def source_plan():
    return [('journals','OpenAlex Sources','openalex_sources',None),('articles','OpenAlex Works','openalex_works',None),('articles','Crossref','crossref',None)]+[('news',n,'rss',u) for n,u in NEWS_FEEDS]
def fetch_page(adapter,url,cursor,limit):
    if adapter=='rss':return fetch_news(url,cursor,limit)
    if adapter in ('openalex_sources','openalex_works'):return fetch_openalex(adapter,cursor,limit)
    if adapter=='crossref':return fetch_crossref(cursor,limit)
    raise ValueError('Adapter tidak dikenal: '+str(adapter))
