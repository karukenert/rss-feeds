import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from feedgen.feed import FeedGenerator

RAW_BASE = "https://raw.githubusercontent.com/karukenert/rss-feeds/main"
SITE = "https://careers.wolt.com"
API_URL = f"{SITE}/api/v1/blogs/paginated"
CATEGORIES = ["tech", "security", "engineering", "product", "talks", "design"]
LIMIT = 50
FEED_FILENAME = "wolt_tech_rss.xml"


def fetch_posts():
    """Fetch the latest posts in any of CATEGORIES from the Wolt careers blog API"""
    # Repeating the category parameter returns posts in any of the categories
    query = urllib.parse.urlencode({"offset": 0, "limit": LIMIT, "category": CATEGORIES}, doseq=True)
    req = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": "Mozilla/5.0 (rss-feed-generator)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)

    articles = []
    seen_urls = set()
    for item in data.get("items", []):
        try:
            title = (item.get("title") or "").strip()
            if not title:
                continue

            if item.get("slug"):
                category = (item.get("mainCategory") or {}).get("slug", CATEGORIES[0])
                url = f"{SITE}/en/blog/{category}/{item['slug']}"
            elif item.get("url"):
                # External posts (talks, videos, podcasts) link straight out
                url = item["url"]
            else:
                continue
            if url in seen_urls:
                continue
            seen_urls.add(url)

            date = datetime.strptime(item["published"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            author = item.get("author")
            if isinstance(author, dict):
                author = (author.get("fields") or {}).get("name")

            articles.append({"title": title, "url": url, "date": date, "author": author})
            print(f"[wolt] Found: {title} - {item['published']}")
        except Exception as e:
            print(f"[wolt] Error processing item {item.get('id')}: {e}")

    articles.sort(key=lambda x: x["date"], reverse=True)
    return articles


def generate_rss(articles):
    feed = FeedGenerator()
    feed.title("Wolt Tech Blog")
    # feedgen uses the last link added as the channel <link>, so add self first
    feed.link(href=f"{RAW_BASE}/{FEED_FILENAME}", rel="self")
    page_query = urllib.parse.urlencode({"category": CATEGORIES}, doseq=True)
    feed.link(href=f"{SITE}/en/blog?{page_query}", rel="alternate")
    feed.image(url=f"{RAW_BASE}/icons/wolt.png", title="Wolt Tech Blog", link=f"{SITE}/en/blog?{page_query}", width="144", height="144")
    feed.description(f"Latest posts from the Wolt careers blog ({', '.join(CATEGORIES)})")
    feed.language("en")

    for article in articles:
        entry = feed.add_entry(order="append")
        entry.title(article["title"])
        entry.link(href=article["url"])
        entry.pubDate(article["date"])
        entry.description(f'{article["title"]} (by {article["author"]})' if article["author"] else article["title"])
        entry.guid(article["url"], permalink=True)

    return feed.rss_str(pretty=True)


def main():
    articles = fetch_posts()
    if not articles:
        raise SystemExit("No Wolt posts found; not overwriting feed")
    with open(FEED_FILENAME, "wb") as f:
        f.write(generate_rss(articles))
    print(f"Wolt tech feed generated ({len(articles)} articles)")


if __name__ == "__main__":
    main()
