"""Delta Corp price logger - rebuild of notebook 147 (2021-02-19).

What the original did and what was wrong with it
-------------------------------------------------
* It fetched the Moneycontrol page **once** at the top of the notebook,
  then ``parsePrice()`` re-parsed that one stale soup on every call -
  so the "live" log was the same price (₹86.55) fifteen times in six
  seconds, and it would never have changed no matter how long it ran.
* ``workbook = xlsxwriter.Workbook('WebScarpe.xls')`` was followed by
  ``worksheet = wb.add_worksheet()`` - ``wb`` was never assigned, so
  the cell raises ``NameError: name 'wb' is not defined`` before
  anything is written.
* The only thing ever written to the workbook was placeholder text
  (``'Hello..'``, ``'Geeks'``, ``'For'``, ``'Geeks'``) - no timestamp
  and no price ever made it into a file.
* It sent no User-Agent header and had no error handling: any network
  hiccup or markup change killed the run with a bare traceback.

What this module does instead
-----------------------------
``parse_price()`` fetches a **fresh** page on every call, parses it
with the verified current Moneycontrol selectors (``#nsecp`` /
``#bsecp`` - the 2020 ``div_live_price_wrap`` selector is dead, see
``src/moneycontrol.py``), and ``log_prices()`` appends real
``timestamp, symbol, price`` rows to a CSV in append mode, with
dedupe and validation (``src/common.py``). Failures are caught per
poll and retried with backoff; a failed poll is logged to stderr and
counted, not fatal.

Original saved result (for the record): Delta Corp ₹86.55 in the
notebook's own saved output (the analysis report quotes ₹89.15,
which does not appear in the notebook file - the saved output in
the .ipynb is 86.55, repeated 15 times).
"""

from __future__ import annotations

import sys
import time

from .common import FetchError, PriceNotFoundError, PriceRow, append_row, now_ist_iso
from .moneycontrol import COMPANY_NAMES, fetch_moneycontrol_price
from .yahoo import fetch_yahoo_price

SYMBOL = "DELTACORP"


def parse_price(source: str = "moneycontrol") -> PriceRow:
    """Fetch Delta Corp's current price once, from a fresh page.

    ``source`` is ``"moneycontrol"`` (default) or ``"yahoo"``.
    Raises :class:`FetchError` / :class:`PriceNotFoundError` on failure
    instead of returning a stale or placeholder value.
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


def log_prices(
    output: str,
    iterations: int = 5,
    interval: int = 60,
    source: str = "moneycontrol",
) -> dict:
    """Poll Delta Corp ``iterations`` times, ``interval`` seconds apart.

    Each poll fetches fresh (the original's stale-soup bug, fixed) and
    appends a real timestamp+price row. A failed poll is reported and
    counted, not fatal; the loop always stops after ``iterations``
    polls. Returns ``{"written": n, "duplicates": n, "errors": n}``.
    """
    stats = {"written": 0, "duplicates": 0, "errors": 0}
    for i in range(iterations):
        try:
            row = parse_price(source)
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
