"""Item loaders for team statistics."""

from itemloaders import ItemLoader
from itemloaders.processors import MapCompose, TakeFirst


def strip_and_remove_consecutive_spaces(text: str) -> str:
    """Strip leading/trailing whitespace and collapse multiple spaces."""
    if not isinstance(text, str):
        return text
    return ' '.join(text.split())


class TeamStatsItemLoader(ItemLoader):
    """Loader for TeamStatsItem with field-specific processors."""

    default_input_processor = MapCompose(strip_and_remove_consecutive_spaces)
    default_output_processor = TakeFirst()

    # Integer fields: MapCompose(int) input, TakeFirst() output (scalar)
    standing_position_in = MapCompose(int)
    matches_played_in = MapCompose(int)
    wins_in = MapCompose(int)
    draws_in = MapCompose(int)
    losses_in = MapCompose(int)
    goals_for_in = MapCompose(int)
    goals_against_in = MapCompose(int)
    goal_difference_in = MapCompose(int)
    points_for_in = MapCompose(int)
    points_against_in = MapCompose(int)
    points_in = MapCompose(int)

    # String fields: default processor fine
    # source_url, sport_name, country_name, league_name, tournament_id, stage_id,
    # season, team_name, team_id, team_slug, team_logo_url, group_name
