"""Command-line interface for the market-data scrapers.

Examples::

    # Delta Corp from Moneycontrol, 5 polls 60 s apart (the default)
    python -m src.cli --symbol DELTACORP

    # Vodafone Idea from Yahoo Finance, 3 polls 30 s apart
    python -m src.cli --symbol IDEA --source yahoo --iterations 3 --interval 30

    # One-shot fetch, print only, write nothing
    python -m src.cli --symbol DELTACORP --iterations 1 --dry-run

    # Log both symbols (run twice, or use --symbol ALL)
    python -m src.cli --symbol ALL --iterations 3 --interval 30

``--source moneycontrol`` is the original 2020 approach with the
selectors fixed; ``--source yahoo`` is the reliable fallback. For
IDEA, ``yahoo`` is the default because Moneycontrol's IDEA page
served an unrelated article on 2026-12-04 (see README).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .common import FetchError, PriceNotFoundError
from .delta_corp import SYMBOL as DELTA_SYMBOL, log_prices, parse_price
from .vodafone_idea import SYMBOL as IDEA_SYMBOL, price_tracker, track_prices

SYMBOLS = (DELTA_SYMBOL, IDEA_SYMBOL)

DEFAULT_OUTPUTS = {
    DELTA_SYMBOL: "data/delta_corp_prices.csv",
    IDEA_SYMBOL: "data/vodafone_idea_prices.csv",
}


def _default_source(symbol: str) -> str:
    return "moneycontrol" if symbol == DELTA_SYMBOL else "yahoo"


def run_one(
    symbol: str,
    output: str | None,
    iterations: int,
    interval: int,
    source: str | None,
    dry_run: bool,
) -> dict:
    """Run one symbol's logger; returns its stats dict."""
    source = source or _default_source(symbol)
    if dry_run:
        row = parse_price(source) if symbol == DELTA_SYMBOL else price_tracker(source)
        print(f"{row.timestamp_ist} {row.company} ₹{row.price_inr:.2f} "
              f"({row.source}, {row.exchange or 'close'}, as of {row.as_of or 'now'})")
        return {"written": 0, "duplicates": 0, "errors": 0}
    out = output or DEFAULT_OUTPUTS[symbol]
    if symbol == DELTA_SYMBOL:
        return log_prices(out, iterations=iterations, interval=interval, source=source)
    return track_prices(out, iterations=iterations, interval=interval, source=source)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Log an Indian stock's price to CSV, one fresh fetch per poll."
    )
    parser.add_argument(
        "--symbol", default="DELTACORP",
        help="DELTACORP, IDEA, or ALL (default: DELTACORP)",
    )
    parser.add_argument(
        "--source", choices=["moneycontrol", "yahoo"], default=None,
        help="price source; default is moneycontrol for DELTACORP, yahoo for IDEA",
    )
    parser.add_argument(
        "--interval", type=int, default=60,
        help="seconds between polls (default: 60; minimum 5 is enforced per request)",
    )
    parser.add_argument(
        "--iterations", type=int, default=5,
        help="number of polls before stopping (default: 5)",
    )
    parser.add_argument(
        "--output", default=None,
        help="CSV file to append to (default: data/<symbol>_prices.csv; "
             "ignored with --symbol ALL)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="fetch once, print the price, write nothing",
    )
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    if args.iterations < 1:
        parser.error("--iterations must be at least 1")
    if args.interval < 0:
        parser.error("--interval must be non-negative")
    if symbol == "ALL":
        symbols = list(SYMBOLS)
    elif symbol in SYMBOLS:
        symbols = [symbol]
    else:
        parser.error(f"--symbol must be DELTACORP, IDEA, or ALL (got {args.symbol!r})")

    total = {"written": 0, "duplicates": 0, "errors": 0}
    for sym in symbols:
        try:
            stats = run_one(sym, args.output, args.iterations, args.interval,
                            args.source, args.dry_run)
        except (FetchError, PriceNotFoundError) as exc:
            print(f"{sym}: failed: {exc}", file=sys.stderr)
            total["errors"] += 1
            continue
        for key in total:
            total[key] += stats[key]
    print(f"done: {total['written']} rows written, "
          f"{total['duplicates']} duplicates skipped, {total['errors']} errors")
    return 0 if total["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
