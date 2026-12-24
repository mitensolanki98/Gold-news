"""Checks US news and gold headlines, then pushes to your iPhone through the ntfy app."""
import json, os, re, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

IST = timezone(timedelta(hours=5, minutes=30))
CAL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
RSS = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="

# name: (switched on, search words, the headline must contain one of these)
AGENTS = {
    "Geopolitics Agent": (True, "war OR missile OR ceasefire", "war,missile,attack,strike,ceasefire,sanction,invasion"),
    "Trump Agent": (True, "Trump tariffs OR Trump markets", "trump"),
    "Fed Agent": (True, "Federal Reserve rates", "fed ,fed's,federal reserve,fomc,powell,rate cut,rate hike"),
    "Data Agent": (True, "US inflation OR jobs OR GDP data", "cpi,inflation,payroll,jobs,jobless,gdp,pce,retail sales"),
    "Gold Agent": (True, "gold price", "surge,soar,jump,plunge,slump,tumble,crash,record"),
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read()


def plan(events, now, sent):
    """Which event warnings are due and not already sent."""
    out = []
    for e in events:
        if e["country"] != "USD" or e["impact"] != "High":
            continue
        when = datetime.fromisoformat(e["date"]).astimezone(IST)
        left = when - now
        if timedelta(0) < left <= timedelta(hours=12):
            tag = "within 1 hour" if left <= timedelta(hours=1) else "within 12 hours"
            msg = f"US news {tag}: {e['title']} at {when:%d %b %H:%M} IST"
            if msg not in sent:
                out.append(msg)
    return out


def pick(items, words, sent):
    titles = [i.findtext("title") or "" for i in items]
    keys = words.split(",")
    return [t for t in titles if t not in sent and any(k in t.lower() for k in keys)]


# local-market stories that don't belong on a spot gold / US dollar list
LOCAL = re.compile(r"\b(india|indian|rupees?|rs|inr|mcx|sensex|nifty|delhi|mumbai|chennai|kolkata|bengaluru|hyderabad|"
                   r"2[24]k|2[24] ?carat|sona|pakistan|dubai|vietnam|philippines|moneycontrol|"
                   r"economic times|mint|ndtv|news18|business standard|hindustan)\b|\u20b9|10 ?grams?|per tola", re.I)


def market_gold(title):
    t = title.lower()
    return any(k in t for k in ("gold", "xau", "bullion")) and not LOCAL.search(title)


def main():
    url = "https://ntfy.sh/" + os.environ["NTFY_TOPIC"]
    history = get(url + "/json?poll=1&since=12h").decode().splitlines()
    sent = [json.loads(x).get("message", "") for x in history if x]
    def send(text, agent="High-impact news"):
        req = urllib.request.Request(url, data=text.encode(), headers={"Title": agent})
        urllib.request.urlopen(req, timeout=20)
    now = datetime.now(IST)
    try:
        events = json.loads(get(CAL))
        due = plan(events, now, sent)
        high = sum(e["country"] == "USD" and e["impact"] == "High" for e in events)
        print(f"Calendar: {high} high-impact US events this week, {len(due)} new warning(s)")
        for msg in due:
            send(msg)
    except Exception as e:
        print("Calendar failed:", e)
    for name, (on, query, words) in AGENTS.items():
        if not on:
            continue
        try:
            link = RSS + urllib.parse.quote(query + " when:1h")
            items = ET.fromstring(get(link)).findall("./channel/item")
        except Exception as e:
            print(name, "failed:", e)
            continue
        found = pick(items, words, sent)
        print(f"{name}: read {len(items)} headlines, {len(found)} new match(es), sending {min(len(found), 1)}")
        for title in found[:1]:      # at most one per agent per check
            send(title, name)
            sent.append(title)
    try:                                    # headline list for the dashboard
        items = ET.fromstring(get(RSS + urllib.parse.quote('"spot gold" OR XAUUSD OR "gold prices" (dollar OR Fed OR yields) when:1d'))).findall("./channel/item")
        items = [i for i in items if market_gold(i.findtext("title") or "")]
        rows = sorted(([int(parsedate_to_datetime(i.findtext("pubDate")).timestamp()), (i.findtext("title") or "")[:150]]
                       for i in items), reverse=True)[:20]
        while rows and len(json.dumps(rows, ensure_ascii=False).encode()) > 3500:
            rows.pop()
        urllib.request.urlopen(urllib.request.Request(url + "-news", data=json.dumps(rows, ensure_ascii=False).encode()), timeout=20)
        print(f"Dashboard news: sent {len(rows)} headlines")
    except Exception as e:
        print("Dashboard news failed:", e)
    if os.environ.get("TEST") == "true":
        send("Test: your gold news checker is working.")


if __name__ == "__main__":
    main()
