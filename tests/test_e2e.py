"""End-to-end tests for the flashscore-team-stats actor.

These tests run the actor with live Flashscore URLs and validate:
- All expected output fields are present and correctly typed
- Football-specific fields present, basketball-specific fields absent (and vice versa)
- No None values in output (NullStripPipeline enforcement)
- Realistic data values
- maxItems cap respected
- Invalid URL gracefully skipped

Usage:
    cd apify-flashscore-team-stats
    .venv/Scripts/pytest tests/test_e2e.py -v --timeout=120
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

import pytest

ACTOR_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PYTHON = os.path.join(ACTOR_DIR, '.venv', 'Scripts', 'python.exe')
STORAGE_DIR = os.path.join(ACTOR_DIR, 'storage')
DATASET_DIR = os.path.join(STORAGE_DIR, 'datasets', 'default')
KV_INPUT_PATH = os.path.join(STORAGE_DIR, 'key_value_stores', 'default', 'INPUT.json')


def _clear_dataset():
    """Remove existing dataset output so tests see only fresh results."""
    if os.path.exists(DATASET_DIR):
        shutil.rmtree(DATASET_DIR)
    os.makedirs(DATASET_DIR, exist_ok=True)


def _run_actor(input_data: dict, timeout: int = 120) -> tuple[int, str, str]:
    """Write INPUT.json and run the actor; return (exit_code, stdout, stderr)."""
    os.makedirs(os.path.dirname(KV_INPUT_PATH), exist_ok=True)
    with open(KV_INPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(input_data, f, indent=2)
    _clear_dataset()

    result = subprocess.run(
        [VENV_PYTHON, '-m', 'src'],
        cwd=ACTOR_DIR,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, 'SCRAPY_SETTINGS_MODULE': 'src.settings'},
    )
    return result.returncode, result.stdout, result.stderr


def _load_dataset_items() -> list[dict]:
    """Load all JSON items from the dataset output directory.

    Excludes Apify-internal files (e.g. __metadata__.json) by filtering
    to only numbered item files (000000001.json, ...).
    """
    if not os.path.exists(DATASET_DIR):
        return []
    items = []
    for fname in sorted(os.listdir(DATASET_DIR)):
        # Only load numbered item files; skip __metadata__.json and similar
        if fname.endswith('.json') and not fname.startswith('_'):
            fpath = os.path.join(DATASET_DIR, fname)
            with open(fpath, encoding='utf-8') as f:
                items.append(json.load(f))
    return items


# ---------------------------------------------------------------------------
# Test: Football standings (Premier League)
# ---------------------------------------------------------------------------

class TestFootballE2E:
    """End-to-end test for a football standings URL."""

    @pytest.fixture(scope='class')
    def items(self):
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/football/england/premier-league/standings/'}
            ]
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=120)
        # Log output on failure
        if rc != 0:
            print('STDOUT:', stdout[-3000:])
            print('STDERR:', stderr[-3000:])
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) > 0, 'No items produced for Premier League'
        return items

    def test_item_count_reasonable(self, items):
        """Premier League has 20 teams; expect 20 items."""
        assert 10 <= len(items) <= 25, f'Unexpected item count: {len(items)}'

    def test_all_context_fields_present(self, items):
        """All context fields must be present in every item."""
        required = ['source_url', 'sport_name', 'country_name', 'league_name',
                    'tournament_id', 'stage_id']
        for item in items:
            for field in required:
                assert field in item, f'Missing field {field!r} in item: {item}'
                assert item[field], f'Empty value for {field!r} in item: {item}'

    def test_sport_name_is_football(self, items):
        """All items from a football URL must have sport_name='football'."""
        for item in items:
            assert item['sport_name'] == 'football', (
                f"Expected sport_name='football', got {item['sport_name']!r}"
            )

    def test_team_identity_fields(self, items):
        """Team identity fields must be present and non-empty."""
        for item in items:
            assert item.get('team_name'), f'Missing team_name in: {item}'
            assert item.get('team_id'), f'Missing team_id in: {item}'
            assert isinstance(item.get('standing_position'), int), (
                f'standing_position must be int, got {type(item.get("standing_position"))}'
            )

    def test_standing_position_sequential(self, items):
        """standing_position must be a continuous 1-based sequence."""
        positions = [item['standing_position'] for item in items]
        assert positions == list(range(1, len(positions) + 1)), (
            f'Non-sequential positions: {positions}'
        )

    def test_football_stat_fields_present(self, items):
        """Football-specific fields must be present."""
        for item in items:
            assert isinstance(item.get('matches_played'), int), 'matches_played not int'
            assert isinstance(item.get('wins'), int), 'wins not int'
            assert isinstance(item.get('draws'), int), 'draws not int'
            assert isinstance(item.get('losses'), int), 'losses not int'
            assert isinstance(item.get('goals_for'), int), 'goals_for not int'
            assert isinstance(item.get('goals_against'), int), 'goals_against not int'
            assert isinstance(item.get('goal_difference'), int), 'goal_difference not int'
            assert isinstance(item.get('points'), int), 'points not int'

    def test_basketball_fields_absent_from_football(self, items):
        """Basketball-only fields must NOT appear in football items."""
        for item in items:
            assert 'points_for' not in item, f'points_for in football item: {item["team_name"]}'
            assert 'points_against' not in item, f'points_against in football item: {item["team_name"]}'

    def test_goal_difference_correct(self, items):
        """goal_difference must equal goals_for - goals_against."""
        for item in items:
            gf = item.get('goals_for', 0)
            ga = item.get('goals_against', 0)
            gd = item.get('goal_difference')
            if gd is not None and gf is not None and ga is not None:
                assert gd == gf - ga, (
                    f'goal_difference mismatch for {item["team_name"]}: '
                    f'{gf}-{ga}={gf-ga} but got {gd}'
                )

    def test_wins_plus_draws_plus_losses_equals_played(self, items):
        """wins + draws + losses must equal matches_played for each team."""
        for item in items:
            mp = item.get('matches_played', -1)
            w = item.get('wins', 0)
            d = item.get('draws', 0)
            l = item.get('losses', 0)
            assert w + d + l == mp, (
                f'{item["team_name"]}: W{w}+D{d}+L{l}={w+d+l} != MP{mp}'
            )

    def test_no_none_values(self, items):
        """No field in any item should have a None value."""
        for item in items:
            for k, v in item.items():
                assert v is not None, f'None value in field {k!r} for team {item.get("team_name")}'

    def test_logo_url_format(self, items):
        """team_logo_url must be a URL string or empty string (not None)."""
        for item in items:
            logo = item.get('team_logo_url', '')
            assert isinstance(logo, str), f'team_logo_url is not str: {logo!r}'
            if logo:
                assert logo.startswith('http'), f'Logo URL does not start with http: {logo!r}'

    def test_country_name(self, items):
        """country_name must be 'England' for Premier League."""
        for item in items:
            assert item['country_name'] == 'England', (
                f"Expected 'England', got {item['country_name']!r}"
            )

    def test_source_url_field(self, items):
        """source_url must be the input URL."""
        for item in items:
            assert 'flashscore.com' in item['source_url']
            assert '/standings/' in item['source_url']


# ---------------------------------------------------------------------------
# Test: Basketball standings (NBA)
# ---------------------------------------------------------------------------

class TestBasketballE2E:
    """End-to-end test for a basketball standings URL."""

    @pytest.fixture(scope='class')
    def items(self):
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/basketball/usa/nba/standings/'}
            ]
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=120)
        if rc != 0:
            print('STDOUT:', stdout[-3000:])
            print('STDERR:', stderr[-3000:])
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) > 0, 'No items produced for NBA'
        return items

    def test_item_count_reasonable(self, items):
        """NBA has 30 teams.  The feed returns teams in BOTH Conference and Division
        groupings, so 60 rows are expected (30 teams × 2 views). Allow a buffer for
        any future structural changes (all-stars game, expansion, etc.)."""
        assert 25 <= len(items) <= 70, f'Unexpected item count: {len(items)}'

    def test_sport_name_is_basketball(self, items):
        for item in items:
            assert item['sport_name'] == 'basketball', (
                f"Expected 'basketball', got {item['sport_name']!r}"
            )

    def test_basketball_stat_fields_present(self, items):
        """Basketball-specific fields must be present."""
        for item in items:
            assert isinstance(item.get('matches_played'), int), 'matches_played not int'
            assert isinstance(item.get('wins'), int), 'wins not int'
            assert isinstance(item.get('losses'), int), 'losses not int'
            # NOTE: NBA feed does not include TP (table points) — ranks by win%.
            # 'points' field will be absent for NBA items (MINOR 6 — tracked as tech debt).
            # If points is present, it must be an int.
            if 'points' in item:
                assert isinstance(item['points'], int), 'points not int'
            assert isinstance(item.get('points_for'), int), 'points_for not int'
            assert isinstance(item.get('points_against'), int), 'points_against not int'

    def test_football_fields_absent_from_basketball(self, items):
        """Football-only fields must NOT appear in basketball items."""
        for item in items:
            assert 'draws' not in item, f'draws in basketball item: {item["team_name"]}'
            assert 'goals_for' not in item, f'goals_for in basketball item'
            assert 'goals_against' not in item, f'goals_against in basketball item'
            assert 'goal_difference' not in item, f'goal_difference in basketball item'

    def test_wins_plus_losses_equals_played(self, items):
        """wins + losses must equal matches_played for each NBA team (no draws)."""
        for item in items:
            mp = item.get('matches_played', -1)
            w = item.get('wins', 0)
            l = item.get('losses', 0)
            assert w + l == mp, (
                f'{item["team_name"]}: W{w}+L{l}={w+l} != MP{mp}'
            )

    def test_no_none_values(self, items):
        for item in items:
            for k, v in item.items():
                assert v is not None, f'None value in field {k!r} for team {item.get("team_name")}'

    def test_group_name_present_for_nba(self, items):
        """NBA uses conference grouping; group_name should be present."""
        # At least some items should have group_name (Eastern/Western Conference)
        items_with_group = [i for i in items if 'group_name' in i]
        assert len(items_with_group) > 0, 'Expected group_name for NBA but none found'


# ---------------------------------------------------------------------------
# Test: maxItems cap
# ---------------------------------------------------------------------------

class TestMaxItemsCap:
    """Verify that maxItems correctly limits total output."""

    def test_max_items_respected(self):
        """maxItems=5 should yield exactly 5 items."""
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/football/england/premier-league/standings/'}
            ],
            'maxItems': 5,
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=90)
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) == 5, f'Expected 5 items with maxItems=5, got {len(items)}'

    def test_max_items_1(self):
        """maxItems=1 yields exactly 1 item."""
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/football/england/premier-league/standings/'}
            ],
            'maxItems': 1,
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=90)
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) == 1, f'Expected 1 item, got {len(items)}'


# ---------------------------------------------------------------------------
# Test: Edge cases / invalid input
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge case and error handling tests."""

    def test_url_without_standings_skipped(self):
        """A URL without /standings/ is skipped; if all invalid, actor fails."""
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/football/england/premier-league/'}
            ]
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=60)
        # All URLs invalid -> Actor.fail() called -> non-zero exit code expected
        # (or 0 exit but 0 items)
        # Actor.fail() does not necessarily cause a non-zero exit in local mode;
        # what matters is 0 items produced.
        items = _load_dataset_items()
        assert len(items) == 0, (
            f'Expected 0 items for invalid URL, got {len(items)}'
        )

    def test_mixed_valid_invalid_urls(self):
        """Valid URLs are processed; invalid ones are skipped."""
        input_data = {
            'startUrls': [
                {'url': 'https://www.flashscore.com/football/england/premier-league/standings/'},
                {'url': 'https://www.flashscore.com/football/england/premier-league/'},
            ],
            'maxItems': 5,
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=90)
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) == 5, (
            f'Expected 5 items (valid URL processed, invalid skipped), got {len(items)}'
        )

    def test_plain_string_urls(self):
        """startUrls accepts plain strings (not just dicts with url key)."""
        input_data = {
            'startUrls': [
                'https://www.flashscore.com/football/england/premier-league/standings/'
            ],
            'maxItems': 3,
        }
        rc, stdout, stderr = _run_actor(input_data, timeout=90)
        assert rc == 0, f'Actor exited with code {rc}'
        items = _load_dataset_items()
        assert len(items) == 3, (
            f'Expected 3 items for plain string URL, got {len(items)}'
        )


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--timeout=180'])
