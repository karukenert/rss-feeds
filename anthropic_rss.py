import asyncio
from datetime import datetime, timezone
from feedgen.feed import FeedGenerator
from playwright.async_api import async_playwright
from dateutil import parser as date_parser

RAW_BASE = "https://raw.githubusercontent.com/karukenert/rss-feeds/main"


def parse_date(date_text):
    """Parse date text and return a datetime object with timezone"""
    try:
        date_text = date_text.strip()
        parsed_date = date_parser.parse(date_text)
        if parsed_date.tzinfo is None:
            parsed_date = parsed_date.replace(tzinfo=timezone.utc)
        return parsed_date
    except Exception as e:
        print(f"Error parsing date '{date_text}': {e}")
        return datetime.now(timezone.utc)


# Each post on /news and /engineering is an <article> (featured tiles, engineering
# cards) or an <li data-listing-row> (news list) holding an <h3> title, a link and
# a <time>. Class names are build hashes, so match on structure instead.
EXTRACT_POSTS_JS = """
() => [...document.querySelectorAll('main article, main li[data-listing-row]')].map(el => {
    const h3 = el.querySelector('h3');
    const time = el.querySelector('time');
    const link = h3 && (h3.closest('a[href]') || h3.querySelector('a[href]'));
    if (!link || !time) return null;
    return {title: h3.textContent.trim(), href: link.getAttribute('href'), date: time.textContent.trim()};
}).filter(Boolean)
"""


async def fetch_listing(page, url, label):
    """Scrape post title, URL and date from an anthropic.com listing page"""
    await page.goto(url)
    await page.wait_for_selector("main [data-listing-row] time", state="attached")

    seen_urls = set()
    articles = []
    for post in await page.evaluate(EXTRACT_POSTS_JS):
        try:
            href = post['href']
            post_url = href if href.startswith("http") else f"https://www.anthropic.com{href}"
            if post_url in seen_urls:
                continue
            seen_urls.add(post_url)
            articles.append({'title': post['title'], 'url': post_url, 'date': parse_date(post['date'])})
            print(f"[{label}] Found: {post['title']} - {post['date']}")
        except Exception as e:
            print(f"[{label}] Error processing post {post}: {e}")

    if not articles:
        raise RuntimeError(f"No posts found on {url}")
    articles.sort(key=lambda x: x['date'], reverse=True)
    return articles


def generate_rss(articles, title, description, page_url, feed_filename):
    feed = FeedGenerator()
    feed.title(title)
    # feedgen uses the last link added as the channel <link>, so add self first
    feed.link(href=f"{RAW_BASE}/{feed_filename}", rel='self')
    feed.link(href=page_url, rel='alternate')
    feed.description(description)
    feed.image(url=f"{RAW_BASE}/icons/anthropic.png", title=title, link=page_url, width='144', height='144')
    feed.language('en')

    for article in articles:
        entry = feed.add_entry()
        entry.title(article['title'])
        entry.link(href=article['url'])
        entry.pubDate(article['date'])
        entry.description(article['title'])
        entry.guid(article['url'], permalink=True)

    return feed.rss_str(pretty=True)


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        news_articles = await fetch_listing(page, "https://www.anthropic.com/news", "news")
        eng_articles = await fetch_listing(page, "https://www.anthropic.com/engineering", "engineering")

        await browser.close()

    news_rss = generate_rss(
        news_articles,
        title='Anthropic News',
        description='Latest news and announcements from Anthropic',
        page_url='https://www.anthropic.com/news',
        feed_filename='anthropic_news_rss.xml',
    )
    with open('anthropic_news_rss.xml', 'wb') as f:
        f.write(news_rss)
    print(f"News feed generated ({len(news_articles)} articles)")

    eng_rss = generate_rss(
        eng_articles,
        title='Anthropic Engineering Blog',
        description='Latest engineering posts from Anthropic',
        page_url='https://www.anthropic.com/engineering',
        feed_filename='anthropic_engineering_rss.xml',
    )
    with open('anthropic_engineering_rss.xml', 'wb') as f:
        f.write(eng_rss)
    print(f"Engineering feed generated ({len(eng_articles)} articles)")


if __name__ == "__main__":
    asyncio.run(main())
