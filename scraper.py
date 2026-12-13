"""Manual, incremental source adapters for IndoData Collector.
No scheduler or unattended/background collection is used.
"""
from __future__ import annotations

import email.utils
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote

import feedparser
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

TIMEOUT = (5, 18)
MAX_RETRIES = 1
HEADERS = {"User-Agent": "IndoDataCollector/3.0 (research metadata collector; contact: collector@example.org)"}

_SESSION = requests.Session()
_RETRY = Retry(total=MAX_RETRIES, connect=MAX_RETRIES, read=MAX_RETRIES,
               backoff_factor=0.25, status_forcelist=(429, 500, 502, 503, 504),
               allowed_methods=frozenset(["GET"]))
_ADAPTER = HTTPAdapter(max_retries=_RETRY, pool_connections=12, pool_maxsize=12)
_SESSION.mount("https://", _ADAPTER)
_SESSION.mount("http://", _ADAPTER)

def _get(url, **kwargs):
    kwargs.setdefault("timeout", TIMEOUT)
    kwargs.setdefault("headers", HEADERS)
    response = _SESSION.get(url, **kwargs)
    response.raise_for_status()
    return response

# Public feeds; each source is tried in rotation. A feed may contain only a
# limited recent window, so exhaustion is reported instead of fabricated.
NEWS_FEEDS = [
    ("ANTARA News", "https://www.antaranews.com/rss/terkini.xml"),
    ("ANTARA Ekonomi", "https://www.antaranews.com/rss/ekonomi.xml"),
    ("ANTARA Tekno", "https://www.antaranews.com/rss/tekno.xml"),
]


def _clean_html(value: str) -> str:
    return BeautifulSoup(value or "", "html.parser").get_text(" ", strip=True)


def _date(value):
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except Exception:
        return None


def _record(title, url, description="", published_at=None, doi=None):
    title = (title or "").strip()
    url = (url or "").strip()
    if not title or (not url and not doi):
        return None
    return {
        "title": title,
        "url": url or (f"https://doi.org/{doi}" if doi else ""),
        "description": (description or "").strip(),
        "published_at": published_at,
        "doi": doi,
    }


def fetch_news(source_name: str, url: str, cursor: str | None, limit: int):
    response = _get(url)
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    offset = int(cursor or 0)
    entries = feed.entries[offset:offset + limit]
    records = []
    for entry in entries:
        rec = _record(
            entry.get("title"), entry.get("link"),
            _clean_html(entry.get("summary", "")),
            _date(entry.get("published") or entry.get("updated")),
        )
        if rec:
            records.append(rec)
    next_cursor = str(offset + len(entries)) if offset + len(entries) < len(feed.entries) else None
    return records, next_cursor, len(entries) == 0 or next_cursor is None


def fetch_openalex_works(cursor: str | None, limit: int):
    params = {
        "filter": "type:article|review",
        "per-page": min(limit, 100),
        "cursor": cursor or "*",
        "select": "id,doi,title,publication_date,primary_location,authorships,biblio",
    }
    response = _get("https://api.openalex.org/works", params=params)
    response.raise_for_status()
    payload = response.json()
    records = []
    for item in payload.get("results", []):
        doi = (item.get("doi") or "").replace("https://doi.org/", "").strip() or None
        location = item.get("primary_location") or {}
        landing = location.get("landing_page_url") or item.get("id") or ""
        authors = [a.get("author", {}).get("display_name", "") for a in (item.get("authorships") or [])[:5]]
        journal = ((location.get("source") or {}).get("display_name") or "")
        desc = ""
        if journal:
            desc += f"Publikasi: {journal}. "
        if authors:
            desc += "Penulis: " + ", ".join(a for a in authors if a)
        records.append(_record(item.get("title"), landing, desc, item.get("publication_date"), doi))
    next_cursor = (payload.get("meta") or {}).get("next_cursor")
    exhausted = not payload.get("results") or not next_cursor
    return [r for r in records if r], next_cursor, exhausted


def fetch_crossref(cursor: str | None, limit: int):
    params = {
        "filter": "type:journal-article",
        "rows": min(limit, 1000),
        "cursor": cursor or "*",
        "select": "DOI,title,URL,abstract,published,created,author,container-title",
    }
    response = _get("https://api.crossref.org/works", params=params)
    response.raise_for_status()
    payload = response.json().get("message", {})
    records = []
    for item in payload.get("items", []):
        title = (item.get("title") or [""])[0]
        doi = item.get("DOI")
        published = item.get("published", {}).get("date-parts", [[None]])[0]
        pub_date = None
        if published and len(published) >= 1 and published[0]:
            try:
                pub_date = datetime(int(published[0]), int(published[1] or 1) if len(published) > 1 else 1,
                                    int(published[2] or 1) if len(published) > 2 else 1, tzinfo=timezone.utc)
            except Exception:
                pass
        authors = [" ".join(x for x in [a.get("given"), a.get("family")] if x) for a in item.get("author", [])[:5]]
        journal = (item.get("container-title") or [""])[0]
        abstract = _clean_html(item.get("abstract", ""))
        desc = " ".join(x for x in [f"Jurnal: {journal}." if journal else "", "Penulis: " + ", ".join(authors) if authors else "", abstract] if x)
        records.append(_record(title, item.get("URL"), desc, pub_date, doi))
    next_cursor = payload.get("next-cursor")
    exhausted = not payload.get("items") or not next_cursor
    return [r for r in records if r], next_cursor, exhausted


def fetch_openalex_sources(cursor: str | None, limit: int):
    params = {"filter": "type:journal", "per-page": min(limit, 100), "cursor": cursor or "*",
              "select": "id,display_name,homepage_url,host_organization_name,works_count,issn_l"}
    response = _get("https://api.openalex.org/sources", params=params)
    response.raise_for_status()
    payload = response.json()
    records = []
    for item in payload.get("results", []):
        title = item.get("display_name")
        url = item.get("homepage_url") or item.get("id")
        desc = "Jurnal/penerbit: " + (item.get("host_organization_name") or "Tidak diketahui")
        if item.get("issn_l"):
            desc += ". ISSN: " + item["issn_l"]
        if item.get("works_count") is not None:
            desc += f". Jumlah karya terindeks: {item['works_count']}"
        records.append(_record(title, url, desc))
    next_cursor = (payload.get("meta") or {}).get("next_cursor")
    exhausted = not payload.get("results") or not next_cursor
    return [r for r in records if r], next_cursor, exhausted


# Fixed rotation: journals -> research articles -> news, then repeat.
def source_plan():
    plan = [("journals", "OpenAlex Sources", "openalex_sources", None)]
    plan.append(("articles", "OpenAlex Works", "openalex_works", None))
    plan.append(("articles", "Crossref", "crossref", None))
    plan.extend(("news", name, "rss", url) for name, url in NEWS_FEEDS)
    return plan


def fetch_page(adapter: str, url: str | None, cursor: str | None, limit: int):
    if adapter == "rss":
        return fetch_news("", url, cursor, limit)
    if adapter == "openalex_works":
        return fetch_openalex_works(cursor, limit)
    if adapter == "openalex_sources":
        return fetch_openalex_sources(cursor, limit)
    if adapter == "crossref":
        return fetch_crossref(cursor, limit)
    raise ValueError(f"Adapter tidak dikenal: {adapter}")
