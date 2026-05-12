# Changelog

## v1.0 (2026-05-12)

### Initial Release

- Extract season-level aggregated team statistics from Flashscore standings pages
- Support for football and basketball sports (auto-detected from URL)
- Outputs 23 fields per team: matches played, wins, draws (football), losses, goals for/against (football), points for/against (basketball), total points, and team/league context
- Accepts both current and historical season standings URLs
- Global item cap via `maxItems` parameter
- No proxy required; uses static `x-fsign` header for Flashscore feed access
- Pricing: $1 per 1,000 results (PPR)
