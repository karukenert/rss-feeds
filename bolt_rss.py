import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

from feedgen.feed import FeedGenerator

RAW_BASE = "https://raw.githubusercontent.com/karukenert/rss-feeds/main"
SITE = "https://bolt.eu"
BLOG_URL = f"{SITE}/en/blog/category/tech-at-bolt/"
MAX_PAGES = 10
FEED_FILENAME = "bolt_tech_rss.xml"

DATE_RE = re.compile(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$")


class ArticleCardParser(HTMLParser):
    """Collect title, link and date from each article card on a blog listing page"""

    def __init__(self):
        super().__init__()
        self.articles = []
        self.current = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.current is None:
            if tag == "article" and attrs.get("data-testid", "").endswith("ArticleCard"):
                self.current = {"title": None, "href": None, "date": None}
                self.depth = 1
            return
        if tag == "article":
            self.depth += 1
        if tag == "a" and self.current["href"] is None and attrs.get("href"):
            self.current["href"] = attrs["href"]
            self.current["title"] = attrs.get("aria-label")

    def handle_endtag(self, tag):
        if self.current is not None and tag == "article":
            self.depth -= 1
            if self.depth == 0:
                self.articles.append(self.current)
                self.current = None

    def handle_data(self, data):
        if self.current is not None and self.current["date"] is None and DATE_RE.match(data.strip()):
            self.current["date"] = data.strip()


def fetch_page(page):
    req = urllib.request.Request(f"{BLOG_URL}?page={page}", headers={"User-Agent": "Mozilla/5.0 (rss-feed-generator)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def fetch_posts():
    """Scrape posts from every page of the Bolt tech blog category"""
    articles = []
    seen_urls = set()
    for page in range(1, MAX_PAGES + 1):
        parser = ArticleCardParser()
        parser.feed(fetch_page(page))
        if not parser.articles:
            break
        for card in parser.articles:
            try:
                if not card["href"] or not card["title"]:
                    continue
                url = card["href"] if card["href"].startswith("http") else f"{SITE}{card['href']}"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                if card["date"]:
                    date = datetime.strptime(card["date"], "%b %d, %Y").replace(tzinfo=timezone.utc)
                else:
                    date = datetime.now(timezone.utc)
                title = card["title"].strip()
                articles.append({"title": title, "url": url, "date": date})
                print(f"[bolt] Found: {title} - {card['date']}")
            except Exception as e:
                print(f"[bolt] Error processing card {card}: {e}")

    articles.sort(key=lambda x: x["date"], reverse=True)
    return articles


def generate_rss(articles):
    feed = FeedGenerator()
    feed.title("Bolt Tech Blog")
    # feedgen uses the last link added as the channel <link>, so add self first
    feed.link(href=f"{RAW_BASE}/{FEED_FILENAME}", rel="self")
    feed.link(href=BLOG_URL, rel="alternate")
    feed.image(url=f"{RAW_BASE}/icons/bolt.png", title="Bolt Tech Blog", link=BLOG_URL, width="144", height="144")
    feed.description("Latest posts from Tech at Bolt")
    feed.language("en")

    for article in articles:
        entry = feed.add_entry(order="append")
        entry.title(article["title"])
        entry.link(href=article["url"])
        entry.pubDate(article["date"])
        entry.description(article["title"])
        entry.guid(article["url"], permalink=True)

    return feed.rss_str(pretty=True)


def main():
    articles = fetch_posts()
    if not articles:
        raise SystemExit("No Bolt posts found; not overwriting feed")
    with open(FEED_FILENAME, "wb") as f:
        f.write(generate_rss(articles))
    print(f"Bolt tech feed generated ({len(articles)} articles)")


if __name__ == "__main__":
    main()
