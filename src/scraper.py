
"""
Selenium-based scraper for X (Twitter) search streams.

Scrapes live search pages for given hashtags, collecting tweets from the last 24h.
Designed to run headless with anti-bot jitter and resilient locators.

Outputs rows as dicts to the Storage layer.
"""

import time
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException

from .config import CONF
from .logging_utils import setup_logging

logger = setup_logging(CONF.log_dir, "scraper")

UA_LIST = [
    # A small rotating pool of modern desktop UAs
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

SEARCH_TMPL = "https://x.com/search?q=%23{hashtag}%20lang%3Aen&src=typed_query&f=live"

def _rand_wait(a=0.4, b=1.2):
    time.sleep(random.uniform(a, b))

def _within_24h(dt: datetime) -> bool:
    return (datetime.now(timezone.utc) - dt) <= timedelta(hours=24)

def _parse_timestamp(el) -> Optional[datetime]:
    try:
        # Time is in <time datetime="2025-11-05T12:34:56.000Z">
        time_el = el.find_element(By.TAG_NAME, "time")
        iso = time_el.get_attribute("datetime")
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except Exception:
        return None

def _extract_counts(container_text: str) -> Dict[str, int]:
    # Heuristic parse (aria-labels/locales vary); fall back to digits in text
    def _num(s):
        s = s.replace(",", "").strip()
        try:
            if s.endswith("K"):
                return int(float(s[:-1]) * 1000)
            if s.endswith("M"):
                return int(float(s[:-1]) * 1_000_000)
            return int(s)
        except Exception:
            return 0
    # Minimal; reliable across UI variants
    likes = 0
    reposts = 0
    replies = 0
    m = re.findall(r"(\d+(?:[.,]\d+)?[KM]?)\s*(?:Likes?|Hearts?)", container_text, flags=re.I)
    if m:
        likes = _num(m[0])
    m = re.findall(r"(\d+(?:[.,]\d+)?[KM]?)\s*(?:Reposts?|Retweets?)", container_text, flags=re.I)
    if m:
        reposts = _num(m[0])
    m = re.findall(r"(\d+(?:[.,]\d+)?[KM]?)\s*(?:Replies?)", container_text, flags=re.I)
    if m:
        replies = _num(m[0])
    return {"likes": likes, "reposts": reposts, "replies": replies}

def _mentions_and_hashtags(text: str):
    mentions = re.findall(r"@([A-Za-z0-9_]{1,15})", text)
    hashtags = [h.lstrip("#") for h in re.findall(r"#([^\s#]+)", text)]
    return mentions, hashtags

def _launch_browser() -> uc.Chrome:
    opts = uc.ChromeOptions()
    if CONF.headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--window-size=1366,900")
    opts.add_argument(f"--user-agent={random.choice(UA_LIST)}")
    if CONF.proxy:
        opts.add_argument(f"--proxy-server={CONF.proxy}")
    driver = uc.Chrome(options=opts, headless=CONF.headless)
    driver.set_page_load_timeout(60)
    driver.implicitly_wait(2)
    return driver

def _scroll_burst(driver, min_scrolls=2, max_scrolls=5):
    body = driver.find_element(By.TAG_NAME, "body")
    for _ in range(random.randint(min_scrolls, max_scrolls)):
        body.send_keys(Keys.END)
        _rand_wait(0.6, 1.5)

def _tweet_cards(driver):
    # X uses article role for tweets in search
    return driver.find_elements(By.XPATH, "//article[@role='article']")

def scrape_hashtag(hashtag: str, target_rows: int) -> Iterable[dict]:
    """Generator yielding tweet dicts for a single hashtag search."""
    url = SEARCH_TMPL.format(hashtag=hashtag.lstrip("#"))
    driver = _launch_browser()
    try:
        logger.info("Navigating to %s", url)
        driver.get(url)
        WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.TAG_NAME, "article")))
        seen_ids = set()
        last_new = time.time()
        total = 0
        start = time.time()
        safety_deadline = start + CONF.scrape_max_minutes * 60

        while total < target_rows and time.time() < safety_deadline:
            cards = _tweet_cards(driver)
            for card in cards:
                try:
                    ts = _parse_timestamp(card)
                    if not ts or not _within_24h(ts):
                        continue
                    # Username/handle
                    # Prefer aria-label on clickable user link
                    user_el = card.find_element(By.XPATH, ".//a[contains(@href,'/status')]/ancestor::article//a[contains(@href,'/')]")
                    # As a fallback, grab the first profile link in the card header
                except Exception:
                    # Fallback locator block
                    try:
                        user_el = card.find_element(By.XPATH, ".//div[@role='group']//a[contains(@href,'/')]")
                    except Exception:
                        user_el = None
                try:
                    handle = None
                    username = None
                    if user_el:
                        href = user_el.get_attribute("href") or ""
                        handle = href.split("/")[-1] if "/" in href else None
                        username = user_el.get_attribute("aria-label") or handle
                except Exception:
                    handle = username = None

                # Content text
                try:
                    text_el = card.find_element(By.XPATH, ".//div[@data-testid='tweetText']")
                    content = text_el.text
                except Exception:
                    try:
                        content = card.text
                    except Exception:
                        content = ""

                # Tweet id from permalink
                tweet_id = None
                try:
                    perm = card.find_element(By.XPATH, ".//a[contains(@href,'/status/')]").get_attribute("href")
                    m = re.search(r"/status/(\d+)", perm or "")
                    tweet_id = m.group(1) if m else None
                except Exception:
                    pass

                if not tweet_id or tweet_id in seen_ids:
                    continue

                # Engagement counts (best effort)
                counts = _extract_counts(card.text)

                mentions, tags = _mentions_and_hashtags(content or "")
                row = {
                    "tweet_id": tweet_id,
                    "hashtag": hashtag.lower(),
                    "username": username,
                    "handle": handle,
                    "timestamp_utc": ts.isoformat(),
                    "content": content,
                    "likes": counts["likes"],
                    "reposts": counts["reposts"],
                    "replies": counts["replies"],
                    "mentions": mentions,
                    "hashtags_in_text": tags,
                    "permalink": perm if 'perm' in locals() else None,
                    "scraped_at_utc": datetime.utcnow().isoformat(timespec="seconds"),
                }
                seen_ids.add(tweet_id)
                total += 1
                last_new = time.time()
                yield row

            # If we haven't seen new tweets recently, nudge scroll
            _scroll_burst(driver)
            # Backoff if stale
            if time.time() - last_new > 20:
                _rand_wait(2, 4)

    finally:
        try:
            driver.quit()
        except Exception:
            pass

def scrape_all() -> Iterable[dict]:
    """Scrape across all configured hashtags, yielding rows."""
    target = max(CONF.min_tweets // max(1, len(CONF.hashtags)), 400)
    tags = list(CONF.hashtags)
    random.shuffle(tags)
    for tag in tags:
        for row in scrape_hashtag(tag, target_rows=target):
            yield row
