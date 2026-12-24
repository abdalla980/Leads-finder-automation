"""Searches Kleinanzeigen for people who need SEO or website help
and sends new matches to Telegram.

Each run does one check. Searches and filters live in filters.toml.
Without Telegram settings it only prints the matches.
"""
import os
import random
import re
import sqlite3
import sys
import time
import tomllib
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
SITE = "https://www.kleinanzeigen.de"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

CONFIG = tomllib.loads((BASE_DIR / "filters.toml").read_text(encoding="utf-8"))
TOPICS = re.compile("|".join(CONFIG["topics"]))
EXCLUDE = re.compile("|".join(CONFIG["exclude"]))


# --- Reading the search pages ------------------------------------------------
def fetch(query):
    """Newest wanted ads ("Gesuche") for one search term, all of Germany."""
    url = f"{SITE}/s-anzeige:gesuche/{quote(query.replace(' ', '-'))}/k0?sortingField=SORTING_DATE"
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    time.sleep(random.uniform(2, 3))  # go easy on the site
    return response.text


def parse_date(text, today):
    if text.startswith("Heute"):
        return today
    if text.startswith("Gestern"):
        return today - timedelta(days=1)
    try:
        return datetime.strptime(text, "%d.%m.%Y").date()
    except ValueError:
        return None


def parse_page(html, today):
    ads = []
    for card in BeautifulSoup(html, "html.parser").select("article[data-adid]"):
        title, href = card.find("h3"), card.get("data-href")
        if not (title and href):
            continue
        spans = [s.get_text(" ", strip=True) for s in card.find_all("span")]
        paragraphs = [p.get_text(" ", strip=True) for p in card.find_all("p")]
        category = re.search(r"/\d+-(\d+)-\d+", href)
        ads.append({
            "id": card["data-adid"],
            "title": title.get_text(" ", strip=True),
            "desc": paragraphs[0] if paragraphs else "",
            "price": paragraphs[1] if len(paragraphs) > 2 else "",
            "location": next((s for s in spans if re.match(r"\d{5}\b", s)), ""),
            "posted": next((d for d in (parse_date(s, today) for s in spans) if d), None),
            "category": int(category[1]) if category else None,
            "wanted": "Gesuch" in spans,
            "link": SITE + href,
        })
    return ads


# --- Filtering ---------------------------------------------------------------
def normalise(text):
    text = " ".join(text.lower().split())
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(umlaut, plain)
    return text


def is_lead(ad, today):
    if not ad["wanted"] or ad["category"] in CONFIG["skip_categories"]:
        return False
    if ad["posted"] and (today - ad["posted"]).days > CONFIG["max_age_days"]:
        return False
    text = normalise(f"{ad['title']} {ad['desc']}")
    return bool(TOPICS.search(text)) and not EXCLUDE.search(text)


# --- Storage and Telegram ----------------------------------------------------
def open_db(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS seen (ad_id TEXT PRIMARY KEY, seen_at INTEGER)")
    return db


def format_message(ad):
    facts = [ad["location"], ad["price"], ad["posted"] and ad["posted"].strftime("%d.%m.%Y")]
    return "\n\n".join(filter(None, [
        f"🎯 {ad['title']}", ad["desc"], " · ".join(filter(None, facts)), ad["link"]]))


def send_telegram(token, chat_id, text):
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                 json={"chat_id": chat_id, "text": text}, timeout=15)
    except requests.RequestException as error:
        # the original error text contains the bot token
        raise RuntimeError(f"Telegram not reachable: {type(error).__name__}") from None
    if not response.ok:
        raise RuntimeError(f"Telegram error {response.status_code}: {response.text[:200]}")
    time.sleep(1)


# --- Main --------------------------------------------------------------------
def check(db, searches, fetch, send, today):
    found, sent = 0, 0
    for query in searches:
        try:
            ads = parse_page(fetch(query), today)
        except requests.RequestException as error:
            print(f"Search '{query}' failed: {error}")
            continue
        found += len(ads)
        for ad in ads:
            if db.execute("SELECT 1 FROM seen WHERE ad_id = ?", (ad["id"],)).fetchone():
                continue
            if is_lead(ad, today):
                send(format_message(ad))
                sent += 1
            db.execute("INSERT INTO seen VALUES (?, ?)", (ad["id"], int(time.time())))
            db.commit()
    if not found:
        raise SystemExit("No ads found in any search: blocked, or the page layout changed.")
    print(f"{found} ads checked, {sent} new leads sent")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles choke on emoji
    token, chat_id = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        def send(text):
            send_telegram(token, chat_id, text)
    elif os.environ.get("GITHUB_ACTIONS"):
        raise SystemExit("Secrets TELEGRAM_TOKEN / TELEGRAM_CHAT_ID are missing.")
    else:
        def send(text):
            print(f"{text}\n{'-' * 40}")
    db = open_db(BASE_DIR / "seen_ads.db")
    try:
        check(db, CONFIG["searches"], fetch, send, date.today())
    finally:
        db.close()


if __name__ == "__main__":
    main()
