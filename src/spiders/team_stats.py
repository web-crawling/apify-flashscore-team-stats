"""Spider for extracting team season statistics from Flashscore standings."""

from __future__ import annotations

import json
import logging
import re
from typing import Generator
from urllib.parse import urlparse

import scrapy
from scrapy.exceptions import CloseSpider
from scrapy.http import Response

from ..itemloaders import TeamStatsItemLoader
from ..items import TeamStatsItem

logger = logging.getLogger(__name__)

# Static auth token embedded in every Flashscore page
FSIGN_TOKEN = 'SW9D1eZo'
FLASHSCORE_BASE = 'https://www.flashscore.com'

# Feed URL template: one response contains all teams in the standings
STANDINGS_FEED_URL = 'https://2.flashscore.ninja/2/x/feed/to_{tournament_id}_{stage_id}_1'

# Regex patterns for extracting IDs
_STAGE_ID_RE = re.compile(r'/([A-Za-z0-9]{7,10})/standings/')
_TOURNAMENT_ID_RE = re.compile(r'"tournamentId"\s*:\s*"([A-Za-z0-9]{7,10})"')


class TeamStatsSpider(scrapy.Spider):
    """Spider that extracts season-level team statistics from Flashscore standings.

    Input: one or more Flashscore standings page URLs (football or basketball).
    For each URL:
      1. Fetch the HTML standings page (follows redirect to resolved URL).
      2. Extract stageId from resolved URL path, tournamentId from page HTML.
      3. Fetch the to_* feed -- one response per league, N items output.

    Total requests per input URL: 2 (1 HTML page + 1 feed). No pagination needed --
    the to_* feed returns all teams in a single response.
    """

    name = 'team-stats'
    allowed_domains = ['flashscore.com', 'flashscore.ninja']

    # Class-level flag -- set True on HTTP 401; checked by main.py after crawl.
    # CloseSpider alone causes Apify to report SUCCEEDED; this flag + Actor.fail()
    # ensures the platform reports FAILED on auth errors.
    auth_failed: bool = False

    def __init__(
        self,
        start_urls: list[str] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.start_urls_input: list[str] = start_urls or []

    # ------------------------------------------------------------------
    # Step 1: Entry point -- validate and queue standings page requests
    # ------------------------------------------------------------------

    def start_requests(self) -> Generator[scrapy.Request, None, None]:
        """Validate input URLs and yield requests for valid standings pages."""
        valid_urls = []

        for url in self.start_urls_input:
            if '/standings/' not in url:
                logger.warning(
                    'Skipping URL without /standings/ in path (not a standings URL): %s', url
                )
                continue
            valid_urls.append(url)

        if not valid_urls:
            logger.error(
                'No valid standings URLs found in startUrls. '
                'Each URL must contain /standings/ in the path. '
                'Example: https://www.flashscore.com/football/england/premier-league/standings/'
            )
            raise CloseSpider('no_valid_urls')

        for url in valid_urls:
            logger.info('Queuing standings page: %s', url)
            yield scrapy.Request(
                url=url,
                callback=self.parse_standings_page,
                errback=self.errback_feed,
                cb_kwargs={'source_url': url},
            )

    # ------------------------------------------------------------------
    # Step 2: HTML standings page -- extract tournament/stage IDs
    # ------------------------------------------------------------------

    def parse_standings_page(
        self,
        response: Response,
        source_url: str,
    ) -> Generator[scrapy.Request, None, None]:
        """Parse the HTML standings page to extract IDs, then yield feed request.

        Flashscore returns HTTP 200 directly for friendly standings URLs — no redirect
        occurs. The stageId is therefore extracted from the HTML body (stages JSON array),
        with a URL-path fallback for historical season URLs.
        The tournamentId is extracted from a JSON script block in response.text.
        """
        if response.status != 200:
            logger.warning(
                'HTTP %s loading standings page -- skipping: %s',
                response.status, source_url,
            )
            return

        resolved_url = response.url

        # Extract sport name from the resolved URL path (first path segment)
        sport_name = _extract_sport(resolved_url)

        # Extract stageId from HTML body (stages JSON) or URL fallback
        stage_id = _extract_stage_id_from_html(response.text, resolved_url)
        if not stage_id:
            logger.warning(
                'Could not extract stageId from HTML or URL %r -- skipping: %s',
                resolved_url, source_url,
            )
            return

        # Extract tournamentId from the HTML script blocks
        m2 = _TOURNAMENT_ID_RE.search(response.text)
        if not m2:
            logger.warning(
                'Could not extract tournamentId from HTML at %r -- skipping: %s',
                resolved_url, source_url,
            )
            return
        tournament_id = m2.group(1)

        # Extract country and league names from URL path
        country_name, league_name = _extract_country_league(resolved_url)

        feed_url = STANDINGS_FEED_URL.format(
            tournament_id=tournament_id,
            stage_id=stage_id,
        )
        logger.info(
            'Fetching standings feed: tournament_id=%s stage_id=%s url=%s',
            tournament_id, stage_id, feed_url,
        )

        yield scrapy.Request(
            url=feed_url,
            callback=self.parse_standings_feed,
            errback=self.errback_feed,
            headers={
                'x-fsign': FSIGN_TOKEN,
                'Referer': FLASHSCORE_BASE + '/',
            },
            cb_kwargs={
                'source_url': source_url,
                'sport_name': sport_name,
                'country_name': country_name,
                'league_name': league_name,
                'tournament_id': tournament_id,
                'stage_id': stage_id,
            },
        )

    # ------------------------------------------------------------------
    # Step 3: Feed response -- check status and delegate to parser
    # ------------------------------------------------------------------

    def parse_standings_feed(
        self,
        response: Response,
        source_url: str,
        sport_name: str,
        country_name: str,
        league_name: str,
        tournament_id: str,
        stage_id: str,
    ) -> Generator[TeamStatsItem, None, None]:
        """Parse the to_* standings feed and yield TeamStatsItem records.

        HTTP 401 is treated as a fatal auth error -- sets the class-level
        auth_failed flag and raises CloseSpider. main.py checks this flag
        after the crawl and calls Actor.fail() so Apify reports FAILED
        instead of SUCCEEDED with 0 items.
        """
        if response.status == 401:
            logger.error(
                'HTTP 401 from Flashscore feed -- x-fsign token may have changed. '
                'Feed URL: %s', response.url,
            )
            TeamStatsSpider.auth_failed = True
            raise CloseSpider('auth_failed')

        if response.status != 200:
            logger.warning(
                'HTTP %s from standings feed -- standings skipped for: %s',
                response.status, source_url,
            )
            return

        logger.info(
            'Parsing standings feed: %d bytes for source_url=%s',
            len(response.text), source_url,
        )

        yield from self._parse_standings(
            feed_text=response.text,
            source_url=source_url,
            sport_name=sport_name,
            country_name=country_name,
            league_name=league_name,
            tournament_id=tournament_id,
            stage_id=stage_id,
        )

    # ------------------------------------------------------------------
    # Step 4: Parser -- full implementation
    # ------------------------------------------------------------------

    def _parse_standings(
        self,
        feed_text: str,
        source_url: str,
        sport_name: str,
        country_name: str,
        league_name: str,
        tournament_id: str,
        stage_id: str,
    ) -> Generator[TeamStatsItem, None, None]:
        """Parse Flashscore to_* feed text and yield TeamStatsItem records.

        Feed format: rows separated by ~, fields separated by ¬ (U+00AC),
        each field coded as CODE÷VALUE (U+00F7).

        Feed structure:
          Row 0:   IPI÷<teamId>¬IPU÷<imagePath>¬... (logo image map)
          TGN÷...: Group/conference header (stateful; absent for single-group leagues)
          TR÷...:  Team data row (one per team in standings)

        Field codes in TR rows:
          TR  - position rank (feed-supplied; we use a counter instead)
          TN  - team name
          TI  - team ID
          TIU - team URL slug
          TM  - matches played
          TW  - wins
          TDR - draws (football only; 0 or absent for basketball)
          TL  - losses
          TG  - goals (football gf:ga) or points (basketball pf:pa), colon-separated
          TP  - league table points
        """
        if not feed_text:
            return

        season = self._extract_season(source_url)
        rows = feed_text.split('~')

        # Phase 1: Build logo map from row 0
        logo_map: dict[str, str] = self._parse_logo_row(rows[0]) if rows else {}

        # Phase 2: Parse TR÷ rows (stateful group tracking, continuous position counter)
        current_group: str | None = None
        standing_position = 0

        for row in rows[1:]:
            row = row.strip()
            if not row:
                continue

            if row.startswith('TGN\xf7'):
                # Group/conference header row — update state, do NOT reset counter
                current_group = row.split('\xf7', 1)[1].split('\xac')[0].strip()
                continue

            if row.startswith('TB\xf7'):
                # Basketball conference header: TB÷<id>÷TC÷<conference_name>
                cells_dict = {
                    c.partition('\xf7')[0]: c.partition('\xf7')[2]
                    for c in row.split('\xac') if '\xf7' in c
                }
                tc_val = cells_dict.get('TC', '').strip()
                if tc_val:
                    current_group = tc_val
                continue

            if not row.startswith('TR\xf7'):
                # Not a team data row; skip (e.g. header or metadata rows)
                continue

            # Parse field dict from ¬-delimited cells
            fields: dict[str, str] = {}
            for cell in row.split('\xac'):
                if '\xf7' in cell:
                    code, _, value = cell.partition('\xf7')
                    fields[code.strip()] = value.strip()

            # team_id is mandatory — skip incomplete rows
            team_id = fields.get('TI', '')
            if not team_id:
                logger.debug('Skipping TR row with missing TI: %r', row[:80])
                continue

            team_name = fields.get('TN', '')
            if not team_name:
                logger.debug('Skipping TR row with missing TN: team_id=%s', team_id)
                continue

            standing_position += 1

            # Build logo URL
            logo_filename = logo_map.get(team_id, '')
            logo_url = (
                f'https://static.flashscore.com/res/image/data/{logo_filename}'
                if logo_filename else ''
            )

            # Construct and load item
            loader = TeamStatsItemLoader(item=TeamStatsItem())

            # Context fields (non-empty values go through loader)
            loader.add_value('source_url', source_url)
            loader.add_value('sport_name', sport_name)
            loader.add_value('country_name', country_name)
            loader.add_value('league_name', league_name)
            loader.add_value('tournament_id', tournament_id)
            loader.add_value('stage_id', stage_id)

            # Team identity
            loader.add_value('standing_position', standing_position)
            loader.add_value('team_name', team_name)
            loader.add_value('team_id', team_id)

            # Conditional group name
            if current_group is not None:
                loader.add_value('group_name', current_group)

            # Statistics (both sports)
            loader.add_value('matches_played', fields.get('TM', ''))
            loader.add_value('wins', fields.get('TW', ''))
            loader.add_value('losses', fields.get('TL', ''))
            # TP absent for basketball leagues that rank by win% (e.g. NBA) — skip gracefully
            tp_raw = fields.get('TP', '').strip()
            if tp_raw:
                loader.add_value('points', tp_raw)

            # Draws: football only, skip if basketball or TDR is 0/absent
            tdr_raw = fields.get('TDR', '').strip()
            if sport_name == 'football' and tdr_raw:
                loader.add_value('draws', tdr_raw)

            # TG field: sport-conditional (goals for football, points for basketball)
            tg_raw = fields.get('TG', '').strip()
            self._parse_tg_field(loader, tg_raw, sport_name)

            item = loader.load_item()

            # Set string fields that may legitimately be empty string (TakeFirst discards
            # empty strings, so we set these directly on the item after load_item()).
            item['season'] = season  # empty string fallback when no year suffix in URL
            item['team_slug'] = fields.get('TIU', '').strip()
            item['team_logo_url'] = logo_url  # empty string when team not in logo_map

            yield item

    # ------------------------------------------------------------------
    # Parser helpers
    # ------------------------------------------------------------------

    def _parse_logo_row(self, row_text: str) -> dict[str, str]:
        """Build a logo map {team_id: image_filename} from the feed's row 0.

        Row 0 contains IPI÷<teamId>¬IPU÷<filename> pairs interleaved.
        Only consecutive IPI→IPU pairs are captured; other cells are ignored.
        """
        logo_map: dict[str, str] = {}
        if not row_text:
            return logo_map

        cells = row_text.split('\xac')
        i = 0
        while i < len(cells):
            cell = cells[i]
            if cell.startswith('IPI\xf7'):
                team_id = cell.split('\xf7', 1)[1].strip()
                # Next cell must be IPU÷
                if i + 1 < len(cells) and cells[i + 1].startswith('IPU\xf7'):
                    filename = cells[i + 1].split('\xf7', 1)[1].strip()
                    logo_map[team_id] = filename
                    i += 2
                    continue
            i += 1

        return logo_map

    def _extract_field(self, row_text: str, field_code: str) -> str:
        """Extract the value for a given field code from a ¬-delimited row string.

        Returns empty string if the field is not present.
        """
        prefix = f'{field_code}\xf7'
        for cell in row_text.split('\xac'):
            if cell.startswith(prefix):
                return cell[len(prefix):]
        return ''

    def _parse_tg_field(
        self,
        loader: TeamStatsItemLoader,
        tg_raw: str,
        sport_name: str,
    ) -> None:
        """Parse the TG field and add the appropriate values to the loader.

        Football: TG = "goals_for:goals_against" → goals_for, goals_against, goal_difference
                  Plain integer → goals_for only
        Basketball: TG = "points_for:points_against" → points_for, points_against
                    Plain integer → points_for only
        Empty/malformed: no fields added.
        """
        if not tg_raw:
            return

        if ':' in tg_raw:
            left_str, _, right_str = tg_raw.partition(':')
            try:
                left_val = int(left_str.strip())
                right_val = int(right_str.strip())
            except ValueError:
                logger.debug('Malformed TG colon value: %r — skipping', tg_raw)
                return
            if sport_name == 'football':
                loader.add_value('goals_for', left_val)
                loader.add_value('goals_against', right_val)
                loader.add_value('goal_difference', left_val - right_val)
            else:
                loader.add_value('points_for', left_val)
                loader.add_value('points_against', right_val)
        else:
            try:
                plain_val = int(tg_raw.strip())
            except ValueError:
                logger.debug('Malformed TG plain value: %r — skipping', tg_raw)
                return
            if sport_name == 'football':
                loader.add_value('goals_for', plain_val)
            else:
                loader.add_value('points_for', plain_val)

    def _extract_season(self, url: str) -> str:
        """Extract season label from a Flashscore standings URL.

        Looks for a YY-YY suffix in the league slug (e.g. premier-league-24-25).
        Returns "20YY/20YY" format or empty string if not found.
        """
        # Extract the league slug from the URL path segment
        parts = urlparse(url).path.strip('/').split('/')
        # League slug is the 3rd segment (index 2): sport/country/league/...
        if len(parts) >= 3:
            league_slug = parts[2]
            m = re.search(r'(\d{2})-(\d{2})$', league_slug)
            if m:
                return f'20{m.group(1)}/20{m.group(2)}'
        return ''

    # ------------------------------------------------------------------
    # Error callback
    # ------------------------------------------------------------------

    def errback_feed(self, failure) -> None:
        """Handle network errors on feed or standings page requests."""
        logger.error('Request network error: %s', failure.getErrorMessage())


# ------------------------------------------------------------------
# Module-level URL utilities
# ------------------------------------------------------------------

def _extract_sport(url: str) -> str:
    """Extract sport name from the first path segment of a Flashscore URL.

    Examples:
      https://www.flashscore.com/football/england/premier-league/... -> "football"
      https://www.flashscore.com/basketball/usa/nba/...             -> "basketball"
    """
    parts = urlparse(url).path.strip('/').split('/')
    return parts[0] if parts else 'football'


def _extract_country_league(url: str) -> tuple[str, str]:
    """Extract country and league names from a Flashscore standings URL path.

    URL path shape: /{sport}/{country-slug}/{league-slug}/...
    Returns title-cased strings (hyphens replaced with spaces).

    Examples:
      /football/england/premier-league/... -> ("England", "Premier League")
      /basketball/usa/nba/...             -> ("Usa", "Nba")
    """
    parts = urlparse(url).path.strip('/').split('/')
    country_name = ''
    league_name = ''
    if len(parts) >= 2:
        country_name = ' '.join(w.capitalize() for w in parts[1].split('-'))
    if len(parts) >= 3:
        league_name = ' '.join(w.capitalize() for w in parts[2].split('-'))
    return country_name, league_name


_TOURNAMENT_STAGE_ID_RE = re.compile(r'tournamentStageId\s*:\s*"([A-Za-z0-9]{7,10})"')


def _extract_stage_id_from_html(text: str, fallback_url: str) -> str:
    """Extract the standings stageId from HTML body or URL fallback.

    Extraction order:
    1. tournamentStageId key in JS config block (fastest; present on current-season pages).
    2. Scan ALL "stages" JSON arrays in the HTML for the first stage with
       statsType=="table".  The page contains multiple "stages" keys — the sports-config
       ones hold numeric arrays, so we skip those and only process object arrays.
       Handles both football (one "table" stage) and basketball (multiple stages;
       "table" is the standings stage, "cup" is playoffs).
    3. URL regex fallback for historical season URLs that embed the stageId in the path.
    """
    # 1. tournamentStageId direct key (JS config block)
    m = _TOURNAMENT_STAGE_ID_RE.search(text)
    if m:
        return m.group(1)

    # 2. Scan all "stages" arrays for one containing objects with statsType
    search_start = 0
    while True:
        idx = text.find('"stages"', search_start)
        if idx == -1:
            break
        bracket_start = text.find('[', idx)
        if bracket_start == -1 or bracket_start - idx > 20:
            search_start = idx + 1
            continue
        depth = 0
        for i in range(bracket_start, len(text)):
            c = text[i]
            if c == '[':
                depth += 1
            elif c == ']':
                depth -= 1
                if depth == 0:
                    try:
                        stages = json.loads(text[bracket_start:i + 1])
                        # Only process arrays of objects (not arrays of ints from sports config)
                        if stages and isinstance(stages[0], dict) and 'statsType' in stages[0]:
                            for stage in stages:
                                if isinstance(stage, dict) and stage.get('statsType') == 'table':
                                    sid = stage.get('id', '')
                                    if sid:
                                        return sid
                    except (json.JSONDecodeError, TypeError, ValueError, IndexError):
                        pass
                    break
        search_start = idx + 1

    # 3. Fallback: stageId embedded in URL path (historical season URLs)
    m2 = _STAGE_ID_RE.search(fallback_url)
    if m2:
        return m2.group(1)

    return ''
