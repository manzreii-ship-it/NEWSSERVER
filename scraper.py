"""Manual incremental adapters. Collection only runs when the user clicks Start."""
import os, email.utils, time
from datetime import datetime, timezone
from urllib.parse import urlparse
import feedparser, requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

TIMEOUT=(4,14)
HEADERS={'User-Agent': os.getenv('COLLECTOR_USER_AGENT','IndoDataCollector/4.0 (metadata research collector)')}
_retry=Retry(total=1,connect=1,read=0,backoff_factor=0.25,status_forcelist=(429,500,502,503,504),allowed_methods=frozenset(['GET']),respect_retry_after_header=True)
_SESSION=requests.Session(); _SESSION.mount('https://',HTTPAdapter(max_retries=_retry,pool_connections=8,pool_maxsize=8)); _SESSION.mount('http://',HTTPAdapter(max_retries=_retry,pool_connections=8,pool_maxsize=8))

def _get(url,params=None):
    try:
        response=_SESSION.get(url,params=params,headers=HEADERS,timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise RuntimeError(f'Koneksi {urlparse(url).netloc} gagal: {type(exc).__name__}: {str(exc)[:220]}') from exc
    if response.status_code in (401,403) and 'openalex.org' in url:
        raise RuntimeError(f'OpenAlex HTTP {response.status_code}: periksa OPENALEX_API_KEY di Secrets (nilai harus tanpa tanda kutip tambahan). Respons: {response.text[:180]}')
    if response.status_code==429:
        raise RuntimeError('HTTP 429: batas permintaan tercapai; sumber dilewati untuk sesi ini.')
    if response.status_code>=400:
        raise RuntimeError(f'HTTP {response.status_code} dari {urlparse(url).netloc}: {response.text[:240]}')
    return response

def _clean(value): return BeautifulSoup(value or '', 'html.parser').get_text(' ',strip=True)
def _date(value):
    if not value: return None
    try:
        dt=email.utils.parsedate_to_datetime(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        try: return datetime.fromisoformat(str(value)).replace(tzinfo=timezone.utc)
        except Exception: return None

def _record(title,url,description='',published_at=None,doi=None):
    title=(title or '').strip(); url=(url or '').strip()
    if not title or (not url and not doi): return None
    return {'title':title,'url':url or ('https://doi.org/'+doi if doi else ''),'description':(description or '').strip(),'published_at':published_at,'doi':doi}

NEWS_FEEDS=[
 ('ANTARA News','https://www.antaranews.com/rss/terkini.xml'),
 ('ANTARA Ekonomi','https://www.antaranews.com/rss/ekonomi.xml'),
 ('ANTARA Tekno','https://www.antaranews.com/rss/tekno.xml'),
]

def fetch_news(url,cursor,limit):
    response=_get(url)
    feed=feedparser.parse(response.content)
    if getattr(feed,'bozo',False) and not feed.entries:
        raise RuntimeError('RSS tidak valid atau tidak dapat dibaca: '+str(getattr(feed,'bozo_exception','unknown'))[:250])
    offset=int(cursor or 0); entries=feed.entries[offset:offset+limit]
    out=[]
    for e in entries:
        rec=_record(e.get('title'),e.get('link'),_clean(e.get('summary') or e.get('description') or ''),_date(e.get('published') or e.get('updated')))
        if rec: out.append(rec)
    next_offset=offset+len(entries)
    # RSS is a rolling recent feed, not an archive. Re-read from its beginning on the next manual run.
    exhausted=(not entries) or next_offset>=len(feed.entries)
    return out, (str(next_offset) if not exhausted else '0'), exhausted

def fetch_openalex(adapter,cursor,limit):
    params={'per-page':min(limit,100),'cursor':cursor or '*'}
    api_key=os.getenv('OPENALEX_API_KEY','').strip()
    if api_key: params['api_key']=api_key
    if adapter=='openalex_works':
        params.update({'filter':'type:article|review','select':'id,doi,title,publication_date,primary_location,authorships,biblio'})
        endpoint='https://api.openalex.org/works'
    else:
        params.update({'filter':'type:journal','select':'id,display_name,homepage_url,host_organization_name,works_count,issn_l'})
        endpoint='https://api.openalex.org/sources'
    payload=_get(endpoint,params).json(); out=[]
    for item in payload.get('results',[]):
        if adapter=='openalex_works':
            doi=(item.get('doi') or '').replace('https://doi.org/','').strip() or None
            loc=item.get('primary_location') or {}; landing=loc.get('landing_page_url') or item.get('id') or ''
            authors=[a.get('author',{}).get('display_name','') for a in (item.get('authorships') or [])[:5]]
            journal=(loc.get('source') or {}).get('display_name') or ''
            desc=('Publikasi: '+journal+'. ' if journal else '')+('Penulis: '+', '.join(a for a in authors if a) if authors else '')
            rec=_record(item.get('title'),landing,desc,item.get('publication_date'),doi)
        else:
            desc='Penerbit: '+(item.get('host_organization_name') or 'Tidak diketahui')
            if item.get('issn_l'): desc+='. ISSN: '+item['issn_l']
            if item.get('works_count') is not None: desc+=f". Jumlah karya terindeks: {item['works_count']}"
            rec=_record(item.get('display_name'),item.get('homepage_url') or item.get('id'),desc)
        if rec: out.append(rec)
    next_cursor=(payload.get('meta') or {}).get('next_cursor')
    return out,next_cursor,(not payload.get('results') or not next_cursor)

def fetch_crossref(cursor,limit):
    rows=min(max(int(limit),100),1000)
    params={'filter':'type:journal-article','rows':rows,'cursor':cursor or '*',
            'select':'DOI,title,URL,abstract,published,created,author,container-title'}
    mailto=os.getenv('CROSSREF_MAILTO','').strip()
    if mailto: params['mailto']=mailto
    payload=_get('https://api.crossref.org/works',params).json().get('message',{})
    out=[]
    for item in payload.get('items',[]):
        title=(item.get('title') or [''])[0]; doi=item.get('DOI')
        parts=item.get('published',{}).get('date-parts',[[None]])[0]
        pub=None
        if parts and parts[0]:
            try: pub=datetime(int(parts[0]),int(parts[1] or 1) if len(parts)>1 else 1,int(parts[2] or 1) if len(parts)>2 else 1,tzinfo=timezone.utc)
            except Exception: pass
        authors=[' '.join(x for x in (a.get('given'),a.get('family')) if x) for a in item.get('author',[])[:5]]
        journal=(item.get('container-title') or [''])[0]
        abstract=_clean(item.get('abstract',''))
        desc=' '.join(x for x in ([f'Jurnal: {journal}.' if journal else '', 'Penulis: '+', '.join(authors) if authors else '', abstract]) if x)
        rec=_record(title,item.get('URL'),desc,pub,doi)
        if rec: out.append(rec)
    next_cursor=payload.get('next-cursor')
    exhausted=(not payload.get('items')) or len(payload.get('items',[]))<rows or not next_cursor
    return out,next_cursor,exhausted

def source_plan():
    return [('journals','OpenAlex Sources','openalex_sources',None),
            ('articles','OpenAlex Works','openalex_works',None),
            ('articles','Crossref','crossref',None)] + [('news',n,'rss',u) for n,u in NEWS_FEEDS]

def fetch_page(adapter,url,cursor,limit):
    if adapter=='rss': return fetch_news(url,cursor,limit)
    if adapter in ('openalex_sources','openalex_works'): return fetch_openalex(adapter,cursor,limit)
    if adapter=='crossref': return fetch_crossref(cursor,limit)
    raise ValueError('Adapter tidak dikenal: '+str(adapter))
