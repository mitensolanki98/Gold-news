"""Checks US news and gold headlines, then pushes to your iPhone through the ntfy app."""
import json, os, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
CAL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
RSS = "https://news.google.com/rss/search?hl=en-IN&gl=IN&ceid=IN:en&q="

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


def main():
    url = "https://ntfy.sh/" + os.environ["NTFY_TOPIC"]
    history = get(url + "/json?poll=1&since=12h").decode().splitlines()
    sent = [json.loads(x).get("message", "") for x in history if x]
    def send(text, agent="High-impact news"):
        req = urllib.request.Request(url, data=text.encode(), headers={"Title": agent})
        urllib.request.urlopen(req, timeout=20)
    now = datetime.now(IST)
    for msg in plan(json.loads(get(CAL)), now, sent):
        send(msg)
    for name, (on, query, words) in AGENTS.items():
        if not on:
            continue
        try:
            link = RSS + urllib.parse.quote(query + " when:1h")
            items = ET.fromstring(get(link)).findall("./channel/item")
        except Exception as e:
            print(name, "failed:", e)
            continue
        for title in pick(items, words, sent)[:1]:      # at most one per agent per check
            send(title, name)
            sent.append(title)
    if os.environ.get("TEST") == "true":
        send("Test: your gold news checker is working.")


if __name__ == "__main__":
    main()
