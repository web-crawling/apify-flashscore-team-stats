"""Module defines the main entry point for the Apify Actor.

Processes the Actor's input, validates it, and executes the TeamStatsSpider.
"""

from __future__ import annotations

from apify import Actor
from apify.scrapy import apply_apify_settings
from scrapy.crawler import CrawlerRunner
from scrapy.utils.defer import deferred_to_future

from .spiders.team_stats import TeamStatsSpider


async def main() -> None:
    """Apify Actor main coroutine for executing the Scrapy spider."""
    async with Actor:
        actor_input = await Actor.get_input() or {}

        # --- startUrls ---
        start_urls = actor_input.get('startUrls') or []
        if not start_urls:
            await Actor.fail(
                status_message=(
                    'No startUrls provided. Please add at least one Flashscore standings URL. '
                    'Example: https://www.flashscore.com/football/england/premier-league/standings/'
                )
            )
            return

        # Normalise startUrls: accept both plain strings and {url: ...} objects
        # (Apify requestListSources editor emits objects with a 'url' key)
        normalised_urls: list[str] = []
        for entry in start_urls:
            if isinstance(entry, str):
                normalised_urls.append(entry)
            elif isinstance(entry, dict) and entry.get('url'):
                normalised_urls.append(entry['url'])
            else:
                Actor.log.warning('Ignoring unrecognised startUrls entry: %r', entry)

        if not normalised_urls:
            await Actor.fail(
                status_message=(
                    'No valid URLs found in startUrls. '
                    'Each entry must be a URL string or a {url: "..."} object.'
                )
            )
            return

        # --- maxItems (global cap) ---
        max_items = actor_input.get('maxItems')

        # --- Build Scrapy settings via Apify helper ---
        settings = apply_apify_settings()
        if max_items:
            settings.set('CLOSESPIDER_ITEMCOUNT', max_items)

        # --- Run spider ---
        TeamStatsSpider.auth_failed = False  # reset before each run
        crawler_runner = CrawlerRunner(settings)
        crawl_deferred = crawler_runner.crawl(
            TeamStatsSpider,
            start_urls=normalised_urls,
        )
        await deferred_to_future(crawl_deferred)

        if TeamStatsSpider.auth_failed:
            await Actor.fail(
                status_message=(
                    'Authentication failed -- the Flashscore feed token may have changed. '
                    'Please report this to the actor maintainer.'
                )
            )
