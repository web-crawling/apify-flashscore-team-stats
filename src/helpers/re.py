"""Regex helper utilities."""

import re as re_module


def first(pattern: str, text: str, group: int = 1) -> str:
    """Extract first regex match or return empty string.

    Args:
        pattern: Regex pattern to match.
        text: Text to search.
        group: Capture group index (default 1 = first capture group, 0 = whole match).

    Returns:
        Matched string or empty string if no match.
    """
    match = re_module.search(pattern, text)
    if not match:
        return ''
    try:
        return match.group(group)
    except IndexError:
        return ''
