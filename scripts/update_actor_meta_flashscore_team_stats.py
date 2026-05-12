"""Update actor title, description and SEO fields via Apify API."""

import json
import urllib.request

with open(r"C:\Users\georg\.apify\auth.json") as f:
    token = json.load(f)["token"]

actor_id = "WP4tx8R13t9bawQKf"

payload = {
    "title": "Flashscore Team Statistics Scraper - Football & Basketball",
    "description": (
        "Extract season-level team stats from Flashscore standings: wins, losses, goals, "
        "points and more. Supports football and basketball. No proxy required."
    ),
    "seoTitle": "Flashscore Team Statistics Scraper - Football & Basketball",
    "seoDescription": (
        "Extract Flashscore team standings data: wins, losses, goals, points and more. "
        "Football and basketball. Historical seasons supported. No proxy."
    ),
}

assert len(payload["title"]) <= 63, f"title too long: {len(payload['title'])}"
assert len(payload["seoTitle"]) <= 60, f"seoTitle too long: {len(payload['seoTitle'])}"
assert len(payload["seoDescription"]) <= 160, f"seoDescription too long: {len(payload['seoDescription'])}"

print(f"title ({len(payload['title'])} chars): {payload['title']}")
print(f"seoTitle ({len(payload['seoTitle'])} chars): {payload['seoTitle']}")
print(f"seoDescription ({len(payload['seoDescription'])} chars): {payload['seoDescription']}")

data = json.dumps(payload).encode("utf-8")
req = urllib.request.Request(
    f"https://api.apify.com/v2/acts/{actor_id}?token={token}",
    data=data,
    method="PUT",
)
req.add_header("Content-Type", "application/json")
try:
    with urllib.request.urlopen(req) as r:
        result = json.loads(r.read())["data"]
        print("title:", result["title"])
        print("seoTitle:", result.get("seoTitle"))
        print("seoDescription:", result.get("seoDescription"))
except urllib.error.HTTPError as e:
    print(f"HTTP {e.code}: {e.read().decode()}")
