import requests
import feedparser

from bs4 import BeautifulSoup


def scrape_rss(url, keyword=""):

    response = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": "IndoDataCollector/1.0"
        }
    )

    response.raise_for_status()

    feed = feedparser.parse(response.content)

    results = []

    for entry in feed.entries:

        title = entry.get("title", "")

        link = entry.get("link", "")

        description = BeautifulSoup(
            entry.get("summary", ""),
            "html.parser"
        ).get_text(" ", strip=True)

        if keyword:

            text = title + " " + description

            if keyword.lower() not in text.lower():
                continue

        results.append({

            "title": title,

            "url": link,

            "description": description,

            "published_at": None

        })

    return results
