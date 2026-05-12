"""Top-level entry shim -- not used by Docker (CMD runs python3 -m src).

This file exists for convenience during local development. The real entry
point is src/__main__.py which installs the Twisted asyncio reactor before
importing anything else.

To run locally:
    python -m src
"""
