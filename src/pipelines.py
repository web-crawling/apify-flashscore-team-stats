"""Scrapy pipelines for team statistics actor."""

from scrapy.exceptions import DropItem


class NullStripPipeline:
    """Strip None values from items before Apify dataset push.

    Apify dataset schema rejects null values for typed fields.
    Absent fields are valid; null fields are not.
    Priority: 50 (runs before Apify's internal push pipeline).
    """

    def process_item(self, item, spider):
        """Remove None values from item dict."""
        return {k: v for k, v in item.items() if v is not None}


class MaxItemsPipeline:
    """Hard cap on total items pushed to the Apify dataset.

    Scrapy's CLOSESPIDER_ITEMCOUNT fires *after* N items but a single feed
    response emits all items in one batch before the close signal propagates.
    This pipeline enforces the cap by raising DropItem once the limit is hit.
    Priority: 10 (runs before NullStripPipeline so dropped items are never pushed).
    """

    def __init__(self, max_items: int | None):
        self._max_items = max_items
        self._count = 0

    @classmethod
    def from_crawler(cls, crawler):
        max_items = crawler.settings.getint('CLOSESPIDER_ITEMCOUNT', 0) or None
        return cls(max_items)

    def process_item(self, item, spider):
        if self._max_items is None:
            return item
        self._count += 1
        if self._count > self._max_items:
            raise DropItem(f'maxItems cap ({self._max_items}) reached')
        return item
