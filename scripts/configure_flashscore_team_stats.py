"""Configure actor platform settings: categories and git source."""

import json
import urllib.request

with open(r"C:\Users\georg\.apify\auth.json") as f:
    token = json.load(f)["token"]

actor_id = "WP4tx8R13t9bawQKf"
base = f"https://api.apify.com/v2/acts/{actor_id}"

# Categories
categories_payload = {"categories": ["NEWS", "OTHER"]}
data = json.dumps(categories_payload).encode("utf-8")
req = urllib.request.Request(f"{base}?token={token}", data=data, method="PUT")
req.add_header("Content-Type", "application/json")
with urllib.request.urlopen(req) as r:
    print("categories:", json.loads(r.read())["data"].get("categories"))

# Git repo source
version_payload = {
    "sourceType": "GIT_REPO",
    "gitRepoUrl": "git@github.com:web-crawling/apify-flashscore-team-stats.git",
}
data = json.dumps(version_payload).encode("utf-8")
req = urllib.request.Request(f"{base}/versions/1.0?token={token}", data=data, method="PUT")
req.add_header("Content-Type", "application/json")
with urllib.request.urlopen(req) as r:
    result = json.loads(r.read())["data"]
    print("sourceType:", result.get("sourceType"))
    print("gitRepoUrl:", result.get("gitRepoUrl"))

# Pricing — $1 per 1000 results (PPR) — API endpoint returns 404, must be set manually
print("pricing: set manually via Apify console > Actor > Monetization tab ($1 per 1000 results)")
