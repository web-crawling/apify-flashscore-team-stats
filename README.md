# apify-flashscore-team-stats

Internal development documentation for the Flashscore team season statistics actor.

## Overview

This actor extracts season-level aggregated team statistics from Flashscore league standings pages. Given one or more Flashscore standings URLs (for football or basketball), it makes two HTTP requests per URL:

1. GET the standings page (HTML) to extract the tournament ID and stage ID
2. GET the `to_*` feed (proprietary Flashscore format) to extract all team rows

Output: One item per team row, with 23 fields covering matches played, wins, draws (football), losses, goals/points for and against, total points, team identity, league/country context, and season information.

## Actor Details

- **Actor slug:** `flashscore-team-stats`
- **Repository:** https://github.com/web-crawling/apify-flashscore-team-stats
- **Pricing:** $1 per 1,000 results (PPR)
- **Supported sports:** Football, basketball
- **Proxy required:** No
- **Authentication:** Static `x-fsign: SW9D1eZo` header

## Input Parameters

- **startUrls** (required, array): One or more Flashscore standings page URLs. Must contain `/standings/` in the path.
  - Examples: `https://www.flashscore.com/football/england/premier-league/standings/`
  - Historical seasons supported (season encoded in URL's stage ID)
- **maxItems** (optional, integer): Global cap on total output items. Leave empty for unlimited.

## Output Fields (23 total)

### Context
- `source_url`: Input URL
- `sport_name`: "football" or "basketball"
- `country_name`: Title-cased country name
- `league_name`: Title-cased league/tournament name
- `tournament_id`: Flashscore internal tournament ID
- `stage_id`: Flashscore internal stage/season ID
- `season`: Season label (YYYY/YYYY format, may be empty)

### Team Identity
- `standing_position`: Position in standings (integer)
- `team_name`: Team display name
- `team_id`: Flashscore internal team ID
- `team_slug`: URL slug (empty string if absent)
- `team_logo_url`: Logo image URL (empty string if absent)
- `group_name`: Division/conference name (absent for single-group leagues)

### Statistics (both sports)
- `matches_played`: Integer
- `wins`: Integer
- `losses`: Integer
- `points`: Integer (3 for win in football, 2 in basketball, etc.)

### Football Only (absent for basketball)
- `draws`: Integer
- `goals_for`: Integer
- `goals_against`: Integer
- `goal_difference`: Integer (computed: goals_for - goals_against)

### Basketball Only (absent for football)
- `points_for`: Total points scored
- `points_against`: Total points conceded

## Architecture Notes

### Feed Format

The `to_*` feed is proprietary Flashscore text format with rows separated by `~` and fields by `¬`, encoded as `CODE÷value` pairs:

```
IPI÷<teamId>¬IPU÷<logoFile>¬...   ← logo map (row 0)
TGN÷Eastern Conference¬            ← group header (stateful)
TR÷1¬TN÷Arsenal¬TI÷hA1Zm19f¬TM÷36¬TW÷24¬TDR÷7¬TL÷5¬TG÷68:26¬TP÷79¬  ← team row
```

Key fields:
- `TR÷`: Row type (team row)
- `TN÷`: Team name
- `TI÷`: Team ID
- `TM÷`: Matches played
- `TW÷`: Wins
- `TDR÷`: Draws (football only)
- `TL÷`: Losses
- `TG÷`: Goals/points (colon-separated for for/against)
- `TP÷`: Total league points
- `TGN÷`: Group/division name (conditional)
- `IPI÷/IPU÷`: Logo map (row 0)

### Sport-Conditional Logic

- **Football:** Parses `TDR÷` into `draws` field; `TG` colon-split becomes `goals_for` and `goals_against`
- **Basketball:** Omits `draws` field; `TG` colon-split becomes `points_for` and `points_against`

### URL Parsing

Flashscore standings URLs redirect to a canonical form:
- Input: `https://www.flashscore.com/football/england/premier-league/standings/`
- Resolved: `https://www.flashscore.com/football/england/premier-league/{stageId}/standings/overall/`

The spider extracts:
- `sport_name`: First path segment (`football`, `basketball`, etc.)
- `country_name`/`league_name`: From URL path components (title-cased)
- `stage_id`: Regex match on resolved URL path (8-char alphanumeric before `/standings/`)
- `tournament_id`: Extracted from HTML `<script>` JSON blocks

### Error Handling

| Scenario | Behaviour |
|----------|-----------|
| Input URL missing `/standings/` | Skip with warning |
| No valid input URLs | Close spider with `no_valid_urls` |
| HTML page non-200 | Skip URL with warning |
| Could not extract IDs | Skip URL with warning |
| Feed returns HTTP 401 | Set `auth_failed` flag; `main.py` calls `Actor.fail()` |
| Feed returns other non-200 | Skip URL with warning |
| `maxItems` reached | Close spider via `CLOSESPIDER_ITEMCOUNT` |

## Project Conventions Followed

- **Python 3.14** (matches Apify base image)
- **Scrapy + apify[scrapy]** for HTTP and item handling
- **MatchItemLoader** pattern for data cleaning
- **`NullStripPipeline`** (priority 50) to strip None values before Apify dataset push
- **No proxies** by default (direct Flashscore requests only)
- **Snake_case** field naming throughout
- **`.actor/` paths** relative to `.actor/` folder (e.g., `"input": "./input_schema.json"`)

## Files Structure

```
apify-flashscore-team-stats/
├── .actor/
│   ├── actor.json
│   ├── input_schema.json
│   ├── dataset_schema.json
│   ├── output_schema.json
│   ├── key_value_store_schema.json
│   ├── README.md                   (end-user/marketplace docs)
│   └── CHANGELOG.md
├── README.md                        (this file — dev/internal docs)
├── Dockerfile
├── requirements.txt
├── scrapy.cfg
├── main.py                          (Apify entrypoint)
├── src/
│   ├── __init__.py
│   ├── items.py                     (TeamStatsItem definition)
│   ├── itemloaders.py               (TeamStatsItemLoader)
│   ├── settings.py                  (Scrapy settings)
│   ├── pipelines.py                 (NullStripPipeline)
│   ├── middlewares.py               (minimal)
│   ├── spiders/
│   │   ├── __init__.py
│   │   └── team_stats.py            (TeamStatsSpider)
│   └── helpers/
│       ├── __init__.py
│       └── re.py                    (re.first() helper)
├── tests/
│   └── __init__.py
└── scripts/
    ├── configure_flashscore_team_stats.py
    └── update_actor_meta_flashscore_team_stats.py
```

## Local Testing

See crawler-implementer and parser-implementer roles for implementation and testing instructions.
