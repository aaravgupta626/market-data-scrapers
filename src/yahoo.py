"""Yahoo Finance price source (via yfinance) - the reliable fallback.

Moneycontrol is the original source for both scrapers, but on
2026-12-04 its Vodafone Idea page served an unrelated article (see
``src/moneycontrol.py``), and its markup has already changed once
since 2020. Yahoo Finance, via ``yfinance``, is the source that
actually returns a price for both symbols every time.

Caveat, stated honestly: ``Ticker.fast_info`` returns ``None`` for
both Indian tickers (a known yfinance gap - the same ``fast_info``
all-``None`` behaviour seen in the sibling ``nse-market-dashboard``
work), so this module reads the latest daily close from
``Ticker.history(period="1d")`` instead. That is a *daily close*, not
a live tick: polling it five times on the same trading day returns
the same price five times, and the CSV dedupe in ``common.append_row``
collapses those to one row. Use it for end-of-day logging, not for
intraday tracking.

Cross-check, 2026-12-04: Yahoo's DELTACORP.NS close (₹77.24) matches
Moneycontrol's NSE price (₹77.24) to the paisa.
"""

from __future__ import annotations

import yfinance as yf

from .common import PriceNotFoundError

YAHOO_TICKERS = {
    "DELTACORP": "DELTACORP.NS",
    "IDEA": "IDEA.NS",
}

COMPANY_NAMES = {
    "DELTACORP": "Delta Corp",
    "IDEA": "Vodafone Idea",
}


def fetch_yahoo_price(symbol: str) -> dict:
    """Return the latest Yahoo daily close for ``symbol``.

    Returns ``{"price": float, "exchange": "", "as_of": "YYYY-MM-DD"}``
    where ``as_of`` is the trading day the close belongs to.
    Raises :class:`PriceNotFoundError` when Yahoo returns no data.
    """
    symbol = symbol.upper()
    if symbol not in YAHOO_TICKERS:
        raise ValueError(f"unknown symbol {symbol!r}; known: {sorted(YAHOO_TICKERS)}")
    ticker = YAHOO_TICKERS[symbol]
    try:
        hist = yf.Ticker(ticker).history(period="1d")
    except Exception as exc:  # network / yfinance failure
        raise PriceNotFoundError(f"yfinance failed for {ticker}: {exc}") from exc
    if hist is None or len(hist) == 0:
        raise PriceNotFoundError(f"yfinance returned no history for {ticker}")
    last = hist.iloc[-1]
    try:
        price = float(last["Close"])
    except (KeyError, TypeError, ValueError):
        raise PriceNotFoundError(f"yfinance history for {ticker} has no Close value")
    if price <= 0:
        raise PriceNotFoundError(f"yfinance returned non-positive close {price} for {ticker}")
    as_of = str(hist.index[-1].date()) if hasattr(hist.index[-1], "date") else str(hist.index[-1])
    return {"price": price, "exchange": "", "as_of": as_of}
