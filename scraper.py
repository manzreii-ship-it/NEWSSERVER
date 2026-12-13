"""IndoData Collector V8: manual-only source adapters. No scheduler/background collection."""
import os, email.utils
from datetime import datetime,timezone,timedelta
from urllib.parse import urlparse
import requests, feedparser
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

TIMEOUT=(3,12)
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
        if hasattr(v, 'tm_year'):
            import calendar
            return datetime.fromtimestamp(calendar.timegm(v), timezone.utc)
        d=email.utils.parsedate_to_datetime(v); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        try:
            d=datetime.fromisoformat(str(v).replace('Z','+00:00')); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception:return None
def _rec(title,url,desc='',published=None,doi=None):
    title=(title or '').strip(); url=(url or '').strip(); doi=(doi or '').replace('https://doi.org/','').strip() or None
    if not title or (not url and not doi):return None
    return {'title':title,'url':url or 'https://doi.org/'+doi,'description':(desc or '').strip(),'published_at':published,'doi':doi}

# NEWS uses publisher RSS/Atom feeds only. Domain is retained as the source key;
# feed URL is discovered and stored in the permanent checkpoint.
NEWS_SOURCES=[
    ('ANTARA','antaranews.com'),('CNN Indonesia','cnnindonesia.com'),
    ('CNBC Indonesia','cnbcindonesia.com'),('Tempo','tempo.co'),
    ('Liputan6','liputan6.com'),('Kontan','kontan.co.id'),
    ('Suara.com','suara.com'),('Republika','republika.co.id'),
    ('Media Indonesia','mediaindonesia.com'),('Tribunnews','tribunnews.com'),
    ('SINDOnews','sindonews.com'),('Okezone','okezone.com'),
    ('Kumparan','kumparan.com'),('Mongabay Indonesia','mongabay.co.id'),
    ('RRI','rri.co.id'),('VIVA','viva.co.id'),('VOI','voi.id'),('CNA Indonesia','cna.id'),
]

# Known publisher feed endpoints are tried first. RSS auto-discovery on the
# publisher homepage is the fallback. No search/index APIs are used for news.
RSS_CANDIDATES={
 'antaranews.com':['https://www.antaranews.com/rss/terkini'],
 'cnnindonesia.com':['https://www.cnnindonesia.com/rss'],
 'cnbcindonesia.com':['https://www.cnbcindonesia.com/news/rss'],
 'tempo.co':['https://rss.tempo.co/terkini'],
 'liputan6.com':['https://www.liputan6.com/rss'],
 'kontan.co.id':['https://www.kontan.co.id/rss'],
 'suara.com':['https://www.suara.com/rss'],
 'republika.co.id':['https://www.republika.co.id/rss'],
 'mediaindonesia.com':['https://mediaindonesia.com/rss'],
 'tribunnews.com':['https://www.tribunnews.com/rss'],
 'sindonews.com':['https://www.sindonews.com/rss'],
 'okezone.com':['https://news.okezone.com/feed'],
 'kumparan.com':['https://kumparan.com/rss'],
 'mongabay.co.id':['https://www.mongabay.co.id/feed/'],
 'rri.co.id':['https://rri.co.id/rss'],
 'viva.co.id':['https://www.viva.co.id/rss'],
 'voi.id':['https://voi.id/rss'],
 'cna.id':['https://www.cna.id/rss'],
}

_feed_cache={}
def _is_feed(parsed,response):
    content_type=(response.headers.get('Content-Type') or '').lower()
    body=(response.text or '').lstrip().lower()[:1000]
    return bool(parsed.entries) or any(x in content_type for x in ('rss','atom','xml')) or body.startswith(('<?xml','<rss','<feed','<rdf:rdf'))

def _discover_feed(domain):
    domain=str(domain).strip()
    if domain.startswith(('http://','https://')):
        candidates=[domain]
        host=urlparse(domain).netloc
        homepage=f'https://{host}/'
    else:
        candidates=list(RSS_CANDIDATES.get(domain,[]))
        homepage='https://www.'+domain+'/'
    errors=[]
    for candidate in candidates:
        try:
            response=_get(candidate); parsed=feedparser.parse(response.content)
            if _is_feed(parsed,response): return response.url or candidate
            errors.append(candidate+' bukan feed RSS/Atom')
        except Exception as exc: errors.append(candidate+': '+str(exc)[:100])
    # Discover <link rel="alternate" type="application/rss+xml|atom+xml">.
    homepages=[homepage]
    if not str(domain).startswith(('http://','https://')):
        homepages.append('https://'+domain+'/')
    for home in homepages:
        try:
            response=_get(home)
            soup=BeautifulSoup(response.text or '', 'html.parser')
            links=[]
            for tag in soup.find_all('link'):
                rel=[str(x).lower() for x in (tag.get('rel') or [])]
                typ=(tag.get('type') or '').lower()
                href=tag.get('href')
                if href and 'alternate' in rel and ('rss' in typ or 'atom' in typ or 'xml' in typ):
                    from urllib.parse import urljoin
                    links.append(urljoin(response.url or home,href))
            for candidate in links:
                try:
                    test=_get(candidate); parsed=feedparser.parse(test.content)
                    if _is_feed(parsed,test): return test.url or candidate
                except Exception as exc: errors.append(candidate+': '+str(exc)[:100])
        except Exception as exc: errors.append('homepage discovery '+home+': '+str(exc)[:120])
    raise RuntimeError('RSS feed tidak ditemukan untuk '+domain+'. '+ ' | '.join(errors[:4]))

def _entry_identity_fields(entry,feed_url):
    guid=str(entry.get('id') or entry.get('guid') or '').strip()
    links=entry.get('links') or []
    canonical=''
    for link in links:
        rel=str(link.get('rel') or '').lower()
        typ=str(link.get('type') or '').lower()
        if rel=='canonical' or (rel=='alternate' and 'html' in typ):
            canonical=str(link.get('href') or '').strip()
            if canonical: break
    link=str(entry.get('link') or '').strip()
    url=canonical or link or (guid if guid.startswith(('http://','https://')) else '')
    published=_date(entry.get('published') or entry.get('updated') or entry.get('created') or entry.get('published_parsed') or entry.get('updated_parsed'))
    return guid,url,canonical,published

def fetch_news(domain,cursor,limit):
    """Scan RSS metadata; resume real pagination within a run and recheck the
    rolling first-page window on the next manual run. DB identities prevent
    previously stored stories from being inserted again.
    """
    import json
    from urllib.parse import urljoin
    state={}
    if cursor and str(cursor) not in ('0','DONE'):
        try: state=json.loads(cursor) if str(cursor).startswith('{') else {}
        except Exception: state={}
    feed_url=state.get('feed_url') or _feed_cache.get(str(domain)) or _discover_feed(domain)
    _feed_cache[str(domain)]=feed_url
    # RSS is a rolling window, not an archive. At the start of each NEW manual
    # run, re-read the current first page to discover newly published items.
    # Historical rows are still protected by permanent DB identity checks.
    # Preserve the last-seen watermark and cumulative counters; reset only the
    # per-scan traversal position after a completed scan.
    if state.get('cycle_complete'):
        state.update({'page_url':feed_url,'offset':0,'visited_pages':[],
                      'cycle_complete':False,'status':'rechecking_latest_feed',
                      'last_scan_reopened_at':datetime.now(timezone.utc).isoformat()})
    page_url=state.get('page_url') or feed_url
    offset=max(0,int(state.get('offset') or 0))
    visited_pages=list(state.get('visited_pages') or [])
    if offset == 0 and page_url in visited_pages:
        state.update({'feed_url':feed_url,'page_url':feed_url,'offset':0,'cycle_complete':True,'status':'pagination_cycle_detected',
                      'last_fetch_at':datetime.now(timezone.utc).isoformat()})
        return [],json.dumps(state,separators=(',',':')),True
    if offset == 0:
        visited_pages.append(page_url)
    response=_get(page_url)
    parsed=feedparser.parse(response.content)
    entries=list(getattr(parsed,'entries',[]) or [])
    if getattr(parsed,'bozo',False) and not entries:
        raise RuntimeError('RSS tidak valid/tidak bisa diparse: '+str(parsed.bozo_exception)[:220])
    if not entries:
        body=(response.text or '').lower()
        if '<html' in body or '<!doctype html' in body or not _is_feed(parsed,response):
            raise RuntimeError('Endpoint tidak mengembalikan RSS/XML yang valid.')
        next_state={'feed_url':feed_url,'page_url':page_url,'offset':0,'last_guid':state.get('last_guid'),
                    'last_url':state.get('last_url'),'last_published_at':state.get('last_published_at'),
                    'last_fetch_at':datetime.now(timezone.utc).isoformat(),'status':'empty','saved_count':int(state.get('saved_count') or 0),
                    'cycle_complete':True}
        return [],json.dumps(next_state,separators=(',',':')),True

    take=max(1,int(limit)); selected=entries[offset:offset+take]
    out=[]; last_guid=state.get('last_guid'); last_url=state.get('last_url'); last_pub=state.get('last_published_at')
    for entry in selected:
        guid,url,canonical,published=_entry_identity_fields(entry,feed_url)
        title=(entry.get('title') or '').strip()
        description=_clean(entry.get('summary') or entry.get('description') or '')
        doi=str(entry.get('doi') or '').strip() or None
        rec=_rec(title,url or (guid if guid.startswith(('http://','https://')) else ''),description,published,doi)
        if not rec and title and (guid or published):
            rec={'title':title,'url':'','description':description,'published_at':published,'doi':doi}
        if not rec: continue
        rec.update({'rss_guid':guid or None,'rss_feed_url':feed_url,'canonical_url':canonical or url or None})
        out.append(rec)
        if guid: last_guid=guid
        if url: last_url=url
        if published: last_pub=published.isoformat()

    new_offset=offset+len(selected)
    next_link=None
    for link in (getattr(parsed,'feed',{}) or {}).get('links',[]) or []:
        if str(link.get('rel') or '').lower()=='next' and link.get('href'):
            next_link=urljoin(response.url or page_url,link['href']); break
    if new_offset < len(entries):
        next_page=page_url; next_offset=new_offset; done=False
    elif next_link and next_link != page_url and next_link not in visited_pages:
        next_page=next_link; next_offset=0; done=False
    else:
        # No real publisher pagination remains. Mark this scan complete; the
        # next manual click will recheck the rolling RSS window for new stories.
        next_page=feed_url; next_offset=0; done=True
    next_state={'feed_url':feed_url,'page_url':next_page,'offset':next_offset,
                'last_guid':last_guid,'last_url':last_url,'last_published_at':last_pub,
                'last_fetch_at':datetime.now(timezone.utc).isoformat(),'status':'cycle_complete' if done else 'scanning',
                'saved_count':int(state.get('saved_count') or 0),'cycle_complete':done,
                'visited_pages':[] if done else visited_pages,'last_page_scanned':len(selected)}
    return out,json.dumps(next_state,separators=(',',':')),done

def benchmark_news_sources():
    """Probe publisher RSS candidates and return valid feeds ordered by latency."""
    import time
    results=[]
    for name,domain in NEWS_SOURCES:
        started=time.monotonic()
        try:
            feed_url=_discover_feed(domain)
            response=_get(feed_url)
            parsed=feedparser.parse(response.content)
            if not parsed.entries:
                raise RuntimeError('Feed valid tetapi tidak memiliki item yang terlihat')
            results.append({'name':name,'domain':domain,'feed_url':feed_url,'latency_ms':round((time.monotonic()-started)*1000),'items':len(parsed.entries),'valid':True,'error':''})
        except Exception as exc:
            results.append({'name':name,'domain':domain,'feed_url':'','latency_ms':round((time.monotonic()-started)*1000),'items':0,'valid':False,'error':str(exc)[:240]})
    return sorted(results,key=lambda x:(not x['valid'],x['latency_ms']))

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
    return [('journals','OpenAlex Sources','openalex_sources',None),('articles','OpenAlex Works','openalex_works',None),('articles','Crossref','crossref',None)]+[('news','News RSS — '+name,'rss',domain) for name,domain in NEWS_SOURCES]
def fetch_page(adapter,url,cursor,limit):
    if adapter=='rss':return fetch_news(url,cursor,limit)
    if adapter in ('openalex_sources','openalex_works'):return fetch_openalex(adapter,cursor,limit)
    if adapter=='crossref':return fetch_crossref(cursor,limit)
    raise ValueError('Adapter tidak dikenal: '+str(adapter))