"""Vodafone Idea price tracker - rebuild of notebook 216 (2020-12-18).

What the original did and what was wrong with it
-------------------------------------------------
* ``priceTracker()`` was defined and **never called** - the notebook's
  only price (₹6.56 in its saved output; the analysis report quotes
  ₹9.85, which does not appear in the notebook file) came from a
  one-off cell, not from the function.
* No error handling at all: no timeout, no check on the HTTP status,
  no guard for a missing element - ``find_all(...)[0]`` raises
  ``IndexError`` the moment the markup changes, and it did change
  (the ``div_live_price_wrap`` selector is dead, see
  ``src/moneycontrol.py``).
* No loop, no stop condition, no output file: even called once, it
  printed a price and threw it away.

What this module does instead
-----------------------------
``price_tracker()`` is actually invoked (by ``track_prices()`` and by
the CLI), fetches fresh on every poll, retries network errors with
exponential backoff, validates the price, appends real timestamp+price
rows to CSV, and stops after ``iterations`` polls. A failed poll is
reported and counted; the run ends with a summary instead of a
traceback.

Default source is Yahoo Finance: Moneycontrol's Vodafone Idea page
could not be used on 2026-12-04 - it timed out once and twice
returned HTTP 200 with an unrelated news article. The Moneycontrol
path is still implemented and selectable with ``--source
moneycontrol``; it refuses to scrape a wrong page (``WrongPageError``)
rather than logging garbage.
"""

from __future__ import annotations

import sys
import time

from .common import FetchError, PriceNotFoundError, PriceRow, append_row, now_ist_iso
from .moneycontrol import COMPANY_NAMES, fetch_moneycontrol_price
from .yahoo import fetch_yahoo_price

SYMBOL = "IDEA"


def price_tracker(source: str = "yahoo") -> PriceRow:
    """Fetch Vodafone Idea's current price once, from a fresh fetch.

    ``source`` is ``"yahoo"`` (default - Moneycontrol's IDEA page is
    unreliable, see module docstring) or ``"moneycontrol"``.
    Raises :class:`FetchError` / :class:`PriceNotFoundError` on failure.
    """
    if source == "moneycontrol":
        result = fetch_moneycontrol_price(SYMBOL)
        src = "moneycontrol"
    elif source == "yahoo":
        result = fetch_yahoo_price(SYMBOL)
        src = "yahoo"
    else:
        raise ValueError(f"unknown source {source!r}; use 'moneycontrol' or 'yahoo'")
    return PriceRow(
        timestamp_ist=now_ist_iso(),
        symbol=SYMBOL,
        company=COMPANY_NAMES[SYMBOL],
        price_inr=result["price"],
        source=src,
        exchange=result["exchange"],
        as_of=result["as_of"],
    )


def track_prices(
    output: str,
    iterations: int = 5,
    interval: int = 60,
    source: str = "yahoo",
) -> dict:
    """Call :func:`price_tracker` ``iterations`` times, ``interval`` apart.

    The loop the original never had, with the stop condition the
    original never had. Each poll appends a real timestamp+price row;
    failures are reported and counted, not fatal. Returns
    ``{"written": n, "duplicates": n, "errors": n}``.
    """
    stats = {"written": 0, "duplicates": 0, "errors": 0}
    for i in range(iterations):
        try:
            row = price_tracker(source)
        except (FetchError, PriceNotFoundError) as exc:
            stats["errors"] += 1
            print(f"[{i + 1}/{iterations}] error: {exc}", file=sys.stderr)
        else:
            if append_row(output, row):
                stats["written"] += 1
                print(f"[{i + 1}/{iterations}] {row.timestamp_ist} {row.company} "
                      f"₹{row.price_inr:.2f} ({row.source}, {row.exchange or 'close'})")
            else:
                stats["duplicates"] += 1
                print(f"[{i + 1}/{iterations}] duplicate skipped: "
                      f"₹{row.price_inr:.2f} as of {row.as_of or row.timestamp_ist}")
        if i < iterations - 1:
            time.sleep(interval)
    return stats
