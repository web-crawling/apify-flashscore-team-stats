"""Parser tests for the Flashscore Team Stats actor.

Tests _parse_standings(), _parse_logo_row(), _extract_field(),
_parse_tg_field(), _extract_season(), and _extract_sport() without
making any live HTTP requests.
"""

from __future__ import annotations

import pytest

from src.spiders.team_stats import TeamStatsSpider


# ---------------------------------------------------------------------------
# Feed text fixtures
# ---------------------------------------------------------------------------

def _kv(key: str, val: str) -> str:
    """Build a KEY÷VALUE pair."""
    return f'{key}\xf7{val}'


def _row(*cells: str) -> str:
    """Join cells with ¬ separator."""
    return '\xac'.join(cells)


def _feed(*rows: str) -> str:
    """Join rows with ~ separator."""
    return '~'.join(rows)


# Logo map row:  IPI÷<id>¬IPU÷<filename>  pairs (comma-separated)
LOGO_ROW = _row(
    _kv('IPI', 'hA1Zm19f'),
    _kv('IPU', 'hA1Zm19f_abc123.png'),
    _kv('IPI', 'bB2Xn37g'),
    _kv('IPU', 'bB2Xn37g_xyz789.png'),
)

# A typical football team row
FOOTBALL_TEAM_ROW = _row(
    _kv('TR', '1'),
    _kv('TN', 'Arsenal'),
    _kv('TI', 'hA1Zm19f'),
    _kv('TIU', 'arsenal'),
    _kv('TM', '36'),
    _kv('TW', '24'),
    _kv('TDR', '7'),
    _kv('TL', '5'),
    _kv('TG', '68:26'),
    _kv('TP', '79'),
)

# A typical basketball team row (no TDR = 0 implied)
BASKETBALL_TEAM_ROW = _row(
    _kv('TR', '1'),
    _kv('TN', 'Boston Celtics'),
    _kv('TI', 'bB2Xn37g'),
    _kv('TM', '64'),
    _kv('TW', '52'),
    _kv('TDR', '0'),
    _kv('TL', '12'),
    _kv('TG', '8542:7901'),
    _kv('TP', '104'),
)

# A football row with no TIU (team slug absent)
FOOTBALL_ROW_NO_SLUG = _row(
    _kv('TR', '2'),
    _kv('TN', 'Liverpool'),
    _kv('TI', 'cC3Pq58h'),
    _kv('TM', '36'),
    _kv('TW', '22'),
    _kv('TDR', '8'),
    _kv('TL', '6'),
    _kv('TG', '75:35'),
    _kv('TP', '74'),
)

# A group header row
GROUP_ROW = _row(_kv('TGN', 'Eastern Conference'))

# A minimal football feed with two groups
GROUPED_FOOTBALL_FEED = _feed(
    LOGO_ROW,
    GROUP_ROW,
    FOOTBALL_TEAM_ROW,
    FOOTBALL_ROW_NO_SLUG,
    _row(_kv('TGN', 'Western Conference')),
    _row(
        _kv('TR', '1'),
        _kv('TN', 'Chelsea'),
        _kv('TI', 'dD4Rr12i'),
        _kv('TM', '36'),
        _kv('TW', '20'),
        _kv('TDR', '6'),
        _kv('TL', '10'),
        _kv('TG', '55:40'),
        _kv('TP', '66'),
    ),
)

# A basketball feed (single group)
BASKETBALL_FEED = _feed(
    LOGO_ROW,
    BASKETBALL_TEAM_ROW,
)

# A feed row missing TI (should be skipped)
ROW_MISSING_TI = _row(
    _kv('TR', '1'),
    _kv('TN', 'UnknownTeam'),
    _kv('TM', '10'),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_spider() -> TeamStatsSpider:
    """Construct a TeamStatsSpider without triggering Scrapy startup."""
    spider = TeamStatsSpider.__new__(TeamStatsSpider)
    TeamStatsSpider.__init__(spider, start_urls=[])
    return spider


def _parse(spider, feed_text, sport='football', league_name='premier-league',
           source_url='https://www.flashscore.com/football/england/premier-league/standings/'):
    """Run _parse_standings and return a list of items."""
    return list(spider._parse_standings(
        feed_text,
        source_url=source_url,
        sport_name=sport,
        country_name='England',
        league_name=league_name,
        tournament_id='KKay4EE8',
        stage_id='OEEq9Yvp',
    ))


# ---------------------------------------------------------------------------
# Tests: _parse_logo_row
# ---------------------------------------------------------------------------

class TestParseLogoRow:
    def test_builds_logo_map(self):
        spider = _make_spider()
        logo_map = spider._parse_logo_row(LOGO_ROW)
        assert logo_map == {
            'hA1Zm19f': 'hA1Zm19f_abc123.png',
            'bB2Xn37g': 'bB2Xn37g_xyz789.png',
        }

    def test_empty_row_returns_empty_dict(self):
        spider = _make_spider()
        assert spider._parse_logo_row('') == {}

    def test_single_pair(self):
        spider = _make_spider()
        row = _row(_kv('IPI', 'teamX'), _kv('IPU', 'teamX.png'))
        assert spider._parse_logo_row(row) == {'teamX': 'teamX.png'}

    def test_ipi_without_ipu_ignored(self):
        """IPI with no following IPU cell is silently ignored."""
        spider = _make_spider()
        row = _row(_kv('IPI', 'teamX'), _kv('TR', 'ignored'))
        result = spider._parse_logo_row(row)
        assert 'teamX' not in result


# ---------------------------------------------------------------------------
# Tests: _extract_field
# ---------------------------------------------------------------------------

class TestExtractField:
    def test_extracts_present_field(self):
        spider = _make_spider()
        row = _row(_kv('TN', 'Arsenal'), _kv('TI', 'hA1Zm19f'))
        assert spider._extract_field(row, 'TN') == 'Arsenal'
        assert spider._extract_field(row, 'TI') == 'hA1Zm19f'

    def test_returns_empty_string_when_absent(self):
        spider = _make_spider()
        row = _row(_kv('TN', 'Arsenal'))
        assert spider._extract_field(row, 'TI') == ''

    def test_extracts_numeric_value(self):
        spider = _make_spider()
        row = _row(_kv('TM', '36'), _kv('TP', '79'))
        assert spider._extract_field(row, 'TM') == '36'
        assert spider._extract_field(row, 'TP') == '79'

    def test_extracts_colon_separated_value(self):
        """TG field contains colon which must not break extraction."""
        spider = _make_spider()
        row = _row(_kv('TG', '68:26'))
        assert spider._extract_field(row, 'TG') == '68:26'


# ---------------------------------------------------------------------------
# Tests: _extract_season
# ---------------------------------------------------------------------------

class TestExtractSeason:
    def test_extracts_season_from_url_with_suffix(self):
        spider = _make_spider()
        url = 'https://www.flashscore.com/football/england/premier-league-24-25/standings/'
        assert spider._extract_season(url) == '2024/2025'

    def test_returns_empty_string_when_absent(self):
        spider = _make_spider()
        url = 'https://www.flashscore.com/football/england/premier-league/standings/'
        assert spider._extract_season(url) == ''

    def test_extracts_season_from_segment(self):
        spider = _make_spider()
        url = 'https://www.flashscore.com/basketball/usa/nba-23-24/standings/OEEq9Yvp/standings/overall/'
        assert spider._extract_season(url) == '2023/2024'


# ---------------------------------------------------------------------------
# Tests: _parse_tg_field
# ---------------------------------------------------------------------------

class TestParseTgField:
    """Unit tests for the TG colon-split parsing helper."""

    def _loader(self):
        from src.itemloaders import TeamStatsItemLoader
        from src.items import TeamStatsItem
        return TeamStatsItemLoader(item=TeamStatsItem())

    def test_football_colon_split(self):
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '68:26', 'football')
        item = loader.load_item()
        assert item['goals_for'] == 68
        assert item['goals_against'] == 26
        assert item['goal_difference'] == 42

    def test_basketball_colon_split(self):
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '8542:7901', 'basketball')
        item = loader.load_item()
        assert item['points_for'] == 8542
        assert item['points_against'] == 7901
        assert 'goals_for' not in item
        assert 'goals_against' not in item

    def test_football_no_colon(self):
        """Plain integer TG value (edge case) populates goals_for only."""
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '42', 'football')
        item = loader.load_item()
        assert item['goals_for'] == 42
        assert 'goals_against' not in item

    def test_basketball_no_colon(self):
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '8542', 'basketball')
        item = loader.load_item()
        assert item['points_for'] == 8542
        assert 'points_against' not in item

    def test_empty_tg_yields_no_fields(self):
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '', 'football')
        item = loader.load_item()
        assert 'goals_for' not in item
        assert 'goals_against' not in item

    def test_malformed_tg_yields_no_fields(self):
        """Non-numeric TG value is silently ignored."""
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, 'abc:def', 'football')
        item = loader.load_item()
        assert 'goals_for' not in item

    def test_goal_difference_negative(self):
        """Negative goal difference (against > for) is correct."""
        spider = _make_spider()
        loader = self._loader()
        spider._parse_tg_field(loader, '20:40', 'football')
        item = loader.load_item()
        assert item['goal_difference'] == -20


# ---------------------------------------------------------------------------
# Tests: _parse_standings (integration of full parsing pipeline)
# ---------------------------------------------------------------------------

class TestParseStandings:

    def test_football_single_row(self):
        """Football feed produces one item with all expected fields."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)

        assert len(items) == 1
        item = items[0]

        # Context fields
        assert item['source_url'] == 'https://www.flashscore.com/football/england/premier-league/standings/'
        assert item['sport_name'] == 'football'
        assert item['country_name'] == 'England'
        assert item['league_name'] == 'premier-league'
        assert item['tournament_id'] == 'KKay4EE8'
        assert item['stage_id'] == 'OEEq9Yvp'

        # Team identity
        assert item['standing_position'] == 1
        assert item['team_name'] == 'Arsenal'
        assert item['team_id'] == 'hA1Zm19f'
        assert item['team_slug'] == 'arsenal'
        assert item['team_logo_url'] == 'https://static.flashscore.com/res/image/data/hA1Zm19f_abc123.png'

        # Statistics
        assert item['matches_played'] == 36
        assert item['wins'] == 24
        assert item['draws'] == 7
        assert item['losses'] == 5
        assert item['goals_for'] == 68
        assert item['goals_against'] == 26
        assert item['goal_difference'] == 42
        assert item['points'] == 79

        # Basketball fields absent from football item
        assert 'points_for' not in item
        assert 'points_against' not in item

    def test_basketball_single_row(self):
        """Basketball feed produces one item with basketball-specific fields."""
        spider = _make_spider()
        items = _parse(spider, BASKETBALL_FEED, sport='basketball')

        assert len(items) == 1
        item = items[0]

        assert item['sport_name'] == 'basketball'
        assert item['matches_played'] == 64
        assert item['wins'] == 52
        assert item['losses'] == 12
        assert item['points_for'] == 8542
        assert item['points_against'] == 7901
        assert item['points'] == 104

        # Football fields absent from basketball item
        assert 'draws' not in item
        assert 'goals_for' not in item
        assert 'goals_against' not in item
        assert 'goal_difference' not in item

    def test_basketball_draws_absent(self):
        """Basketball item does not include draws even when TDR=0 is present."""
        spider = _make_spider()
        items = _parse(spider, BASKETBALL_FEED, sport='basketball')
        assert len(items) == 1
        assert 'draws' not in items[0]

    def test_logo_url_constructed_correctly(self):
        """Logo URL is built from logo_map using static.flashscore.com base."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        assert items[0]['team_logo_url'] == 'https://static.flashscore.com/res/image/data/hA1Zm19f_abc123.png'

    def test_logo_url_empty_when_not_in_map(self):
        """Logo URL is empty string when team_id not found in logo_map."""
        spider = _make_spider()
        # Feed with empty logo row (no IPI/IPU pairs)
        feed = _feed('', FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        assert items[0]['team_logo_url'] == ''

    def test_team_slug_empty_when_absent(self):
        """team_slug is empty string when TIU field is absent."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_ROW_NO_SLUG)
        items = _parse(spider, feed)
        # FOOTBALL_ROW_NO_SLUG has no TIU field
        assert items[0].get('team_slug', '') == ''

    def test_row_missing_ti_is_skipped(self):
        """Row with missing TI field is silently skipped."""
        spider = _make_spider()
        feed = _feed('', ROW_MISSING_TI)
        items = _parse(spider, feed)
        assert len(items) == 0

    def test_standing_position_continuous_counter(self):
        """standing_position is a continuous counter that does NOT reset per group."""
        spider = _make_spider()
        items = _parse(spider, GROUPED_FOOTBALL_FEED)

        # 3 team rows total across 2 group headers
        assert len(items) == 3
        positions = [item['standing_position'] for item in items]
        assert positions == [1, 2, 3], f'Expected [1, 2, 3], got {positions}'

    def test_group_name_set_for_grouped_competition(self):
        """group_name field is set from TGN÷ header row."""
        spider = _make_spider()
        items = _parse(spider, GROUPED_FOOTBALL_FEED)

        assert len(items) == 3
        assert items[0]['group_name'] == 'Eastern Conference'
        assert items[1]['group_name'] == 'Eastern Conference'
        assert items[2]['group_name'] == 'Western Conference'

    def test_group_name_absent_for_ungrouped_competition(self):
        """group_name is absent when no TGN÷ row is present."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        assert 'group_name' not in items[0]

    def test_no_none_values_in_item(self):
        """No item field should have a None value (NullStripPipeline handles residuals)."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        for item in items:
            for field, value in item.items():
                assert value is not None, f'Field {field!r} has None value'

    def test_all_stat_fields_are_integers(self):
        """Numeric output fields must be int, not str."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        item = items[0]
        int_fields = [
            'standing_position', 'matches_played', 'wins', 'draws',
            'losses', 'goals_for', 'goals_against', 'goal_difference', 'points',
        ]
        for f in int_fields:
            assert isinstance(item[f], int), f'Field {f!r} expected int, got {type(item[f])}'

    def test_empty_feed_yields_nothing(self):
        """Completely empty feed text yields no items."""
        spider = _make_spider()
        items = _parse(spider, '')
        assert items == []

    def test_season_extracted_from_url_with_suffix(self):
        """Season label is parsed from league slug year suffix in source URL."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        url = 'https://www.flashscore.com/football/england/premier-league-24-25/standings/'
        items = list(spider._parse_standings(
            feed,
            source_url=url,
            sport_name='football',
            country_name='England',
            league_name='Premier League 24-25',
            tournament_id='KKay4EE8',
            stage_id='OEEq9Yvp',
        ))
        assert items[0]['season'] == '2024/2025'

    def test_season_empty_when_no_year_suffix(self):
        """Season label is empty string when URL has no year suffix."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW)
        items = _parse(spider, feed)
        assert items[0]['season'] == ''

    def test_multiple_rows_ordered(self):
        """Multiple team rows are emitted in feed order."""
        spider = _make_spider()
        feed = _feed(LOGO_ROW, FOOTBALL_TEAM_ROW, FOOTBALL_ROW_NO_SLUG)
        items = _parse(spider, feed)
        assert len(items) == 2
        assert items[0]['team_name'] == 'Arsenal'
        assert items[1]['team_name'] == 'Liverpool'
        assert items[0]['standing_position'] == 1
        assert items[1]['standing_position'] == 2

    def test_basketball_team_logo_url(self):
        """Basketball team logo URL is constructed correctly."""
        spider = _make_spider()
        items = _parse(spider, BASKETBALL_FEED, sport='basketball')
        assert items[0]['team_logo_url'] == 'https://static.flashscore.com/res/image/data/bB2Xn37g_xyz789.png'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
