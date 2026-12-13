"""IndoData Collector V8: manual-only source adapters. No scheduler/background collection."""
import os, email.utils
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests, feedparser
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

TIMEOUT=(5,20)
HEADERS={'User-Agent':os.getenv('COLLECTOR_USER_AGENT','IndoDataCollector/8.0 (metadata collector; contact configured by operator)')}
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

# Indonesian publishers and their public RSS endpoints. Each feed is fetched once
# per manual run; RSS is a rolling recent-items window, not a complete archive.
NEWS_FEEDS=[
    # ANTARA official feeds
    ('ANTARA Top News','https://www.antaranews.com/rss/top-news.xml'),
    ('ANTARA Politik','https://www.antaranews.com/rss/politik.xml'),
    ('ANTARA Hukum','https://www.antaranews.com/rss/hukum.xml'),
    ('ANTARA Finansial','https://www.antaranews.com/rss/ekonomi-finansial.xml'),
    ('ANTARA Metro','https://www.antaranews.com/rss/metro.xml'),
    ('ANTARA Dunia','https://www.antaranews.com/rss/dunia.xml'),
    ('ANTARA Olahraga','https://www.antaranews.com/rss/olahraga.xml'),
    # National Indonesian news publishers
    ('CNN Indonesia Umum','https://www.cnnindonesia.com/rss'),
    ('CNN Indonesia Nasional','https://www.cnnindonesia.com/nasional/rss'),
    ('CNN Indonesia Ekonomi','https://www.cnnindonesia.com/ekonomi/rss'),
    ('CNN Indonesia Teknologi','https://www.cnnindonesia.com/teknologi/rss'),
    ('CNBC Indonesia News','https://www.cnbcindonesia.com/news/rss'),
    ('CNBC Indonesia Market','https://www.cnbcindonesia.com/market/rss/'),
    ('Tempo Nasional','https://rss.tempo.co/nasional'),
    ('Tempo Bisnis','https://rss.tempo.co/bisnis'),
    ('Liputan6 News','https://feed.liputan6.com/rss/news'),
    ('Kontan Nasional','https://rss.kontan.co.id/news/nasional'),
    ('Kontan Keuangan','https://rss.kontan.co.id/news/keuangan'),
    ('Suara News','https://www.suara.com/rss/news'),
    ('Suara Bisnis','https://www.suara.com/rss/bisnis'),
    ('Republika Nasional','https://www.republika.co.id/rss/nasional/'),
    ('Republika Ekonomi','https://www.republika.co.id/rss/ekonomi/'),
    ('Media Indonesia','https://mediaindonesia.com/feed'),
    ('Tribunnews','https://www.tribunnews.com/rss'),
    ('SINDOnews Nasional','https://nasional.sindonews.com/rss'),
    ('Okezone','https://www.okezone.com/rss'),
    ('Kumparan','https://lapi.kumparan.com/v2.0/rss/'),
    ('Mongabay Indonesia','https://www.mongabay.co.id/feed'),
    ('RRI','https://www.rri.co.id/rss'),
    ('VIVA','https://www.viva.co.id/rss'),
    ('VOI','https://www.voi.id/rss'),
    ('CNA Indonesia','https://www.cna.id/api/v1/rss-outbound-feed?_format=xml'),
]

def fetch_news(url,cursor,limit):
    """Continue through the currently exposed RSS window using a per-feed cursor.

    RSS has no universal archive pagination. We therefore remember the last
    successfully processed item link/date and continue after it while it remains
    in the publisher's feed window. If it has rolled out, fall back to dates
    older than the saved watermark. We never reset the cursor to the feed start.
    """
    import json
    response=_get(url)
    feed=feedparser.parse(response.content)
    entries=list(getattr(feed,'entries',[]) or [])
    if getattr(feed,'bozo',False) and not entries:
        raise RuntimeError('RSS tidak valid/tidak bisa diparse: '+str(feed.bozo_exception)[:220])
    if not entries:
        body=(response.text or '').lower()
        if '<html' in body or '<!doctype html' in body:
            raise RuntimeError('Endpoint mengembalikan HTML, bukan RSS/XML.')
        if not any(tag in body for tag in ('<rss','<feed','<rdf:rdf')):
            raise RuntimeError('Respons kosong atau bukan dokumen RSS/Atom yang dikenali.')
        return [],cursor,True

    state={}
    if cursor and str(cursor) not in ('0','DONE'):
        try: state=json.loads(cursor) if str(cursor).startswith('{') else {'last_link':str(cursor)}
        except Exception: state={'last_link':str(cursor)}
    last_link=state.get('last_link'); last_date=state.get('last_date')
    start_at=0
    if last_link:
        found=next((i for i,e in enumerate(entries) if (e.get('link') or e.get('id') or '').strip()==last_link),None)
        if found is not None:
            start_at=found+1
        elif last_date:
            # Feed window shifted; continue only with entries older than watermark.
            older=[]
            for e in entries:
                dt=_date(e.get('published') or e.get('updated') or e.get('created'))
                if dt and dt.isoformat() < last_date: older.append(e)
            entries=older
            start_at=0
        else:
            # Without dates or a stable cursor link, safe pagination is impossible.
            return [],cursor,True

    selected=entries[start_at:start_at+max(1,int(limit))]
    out=[]; final_link=last_link; final_date=last_date
    for e in selected:
        link=(e.get('link') or e.get('id') or '').strip()
        dt=_date(e.get('published') or e.get('updated') or e.get('created'))
        x=_rec(e.get('title'),link,_clean(e.get('summary') or e.get('description') or e.get('content',[{}])[0].get('value','')),dt)
        if x:
            out.append(x)
            if link: final_link=link
            if dt: final_date=dt.isoformat()
    next_cursor=json.dumps({'last_link':final_link,'last_date':final_date},separators=(',',':')) if (final_link or final_date) else cursor
    # True means this publisher's currently visible window has no more items.
    done=(start_at+len(selected) >= len(entries))
    return out,next_cursor,done

def fetch_openalex(adapter,cursor,limit):
    key=os.getenv('OPENALEX_API_KEY','').strip().strip('"').strip("'")
    if not key: raise RuntimeError('OPENALEX_API_KEY belum tersedia di Streamlit Secrets.')
    endpoint='https://api.openalex.org/works' if adapter=='openalex_works' else 'https://api.openalex.org/sources'
    page_size=100  # OpenAlex maximum per-page
    wanted=max(1,int(limit))
    next_cursor=cursor or '*'
    out=[]
    exhausted=False
    # A UI batch of 200 therefore requests two OpenAlex pages in one source turn.
    for _ in range((wanted + page_size - 1)//page_size):
        params={'api_key':key,'per-page':min(page_size,wanted-len(out)),'cursor':next_cursor}
        if adapter=='openalex_works':
            params.update({'filter':'type:article|review','select':'id,doi,title,publication_date,primary_location,authorships'})
        else:
            params.update({'filter':'type:journal','select':'id,display_name,homepage_url,host_organization_name,works_count,issn_l'})
        payload=_get(endpoint,params).json()
        results=payload.get('results',[]) or []
        for it in results:
            if adapter=='openalex_works':
                doi=it.get('doi'); loc=it.get('primary_location') or {}; landing=loc.get('landing_page_url') or it.get('id')
                authors=[a.get('author',{}).get('display_name','') for a in (it.get('authorships') or [])[:5]]
                journal=(loc.get('source') or {}).get('display_name') or ''
                desc=('Jurnal: '+journal+'. ' if journal else '')+('Penulis: '+', '.join(a for a in authors if a) if authors else '')
                x=_rec(it.get('title'),landing,desc,it.get('publication_date'),doi)
            else:
                desc='Penerbit: '+(it.get('host_organization_name') or 'Tidak diketahui')
                if it.get('issn_l'): desc+='; ISSN: '+it['issn_l']
                x=_rec(it.get('display_name'),it.get('homepage_url') or it.get('id'),desc)
            if x: out.append(x)
        meta=payload.get('meta') or {}
        next_cursor=meta.get('next_cursor')
        if not results or not next_cursor or len(results)<params['per-page']:
            exhausted=True
            break
    return out,next_cursor,(exhausted or not out or not next_cursor)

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