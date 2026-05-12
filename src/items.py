"""Scrapy item definitions for team statistics."""

import scrapy


class TeamStatsItem(scrapy.Item):
    """Team season statistics item."""

    # Context fields
    source_url = scrapy.Field()  # str
    sport_name = scrapy.Field()  # str
    country_name = scrapy.Field()  # str
    league_name = scrapy.Field()  # str
    tournament_id = scrapy.Field()  # str
    stage_id = scrapy.Field()  # str
    season = scrapy.Field()  # str

    # Team identity
    standing_position = scrapy.Field()  # int
    team_name = scrapy.Field()  # str
    team_id = scrapy.Field()  # str
    team_slug = scrapy.Field()  # str
    team_logo_url = scrapy.Field()  # str

    # Conditional group field
    group_name = scrapy.Field()  # str | None

    # Statistics (both sports)
    matches_played = scrapy.Field()  # int
    wins = scrapy.Field()  # int
    losses = scrapy.Field()  # int
    points = scrapy.Field()  # int

    # Football-only statistics
    draws = scrapy.Field()  # int | None
    goals_for = scrapy.Field()  # int | None
    goals_against = scrapy.Field()  # int | None
    goal_difference = scrapy.Field()  # int | None

    # Basketball-only statistics
    points_for = scrapy.Field()  # int | None
    points_against = scrapy.Field()  # int | None
