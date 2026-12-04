"""Shared helpers for the market-data scrapers.

Everything both scrapers need: a polite HTTP fetch with retries, a
validated price row, and an append-only CSV log that never writes a
placeholder or a duplicate row.
"""

from __future__ import annotations

import csv
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests

# A real browser User-Agent. The 2020 notebooks sent no headers at all
# (requests' default ``python-requests`` UA); sites are far more likely
# to serve a bot page to that today.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# Minimum gap between two HTTP requests to the same host (seconds).
# Moneycontrol's pages are heavy (the Delta Corp page is ~1.3 MB); there
# is no reason to hammer it, and the original 5-second schedule loop was
# already aggressive. The CLI default interval is 60 s.
MIN_REQUEST_GAP_SECONDS = 5.0

_last_fetch_at: float = 0.0


class FetchError(Exception):
    """A network-level failure (timeout, DNS, connection error, HTTP 4xx/5xx)."""


class PriceNotFoundError(Exception):
    """The page loaded but no usable price could be found in it."""


class WrongPageError(PriceNotFoundError):
    """The page loaded but is not the quote page we asked for at all
    (e.g. an unrelated article served with HTTP 200)."""


@dataclass(frozen=True)
class PriceRow:
    """One logged price observation."""

    timestamp_ist: str  # ISO 8601, Asia/Kolkata, e.g. 2026-12-04T16:25:03+05:30
    symbol: str         # DELTACORP | IDEA
    company: str        # Delta Corp | Vodafone Idea
    price_inr: float
    source: str         # moneycontrol | yahoo
    exchange: str = ""  # NSE | BSE | "" (yahoo daily close has no exchange split)
    as_of: str = ""     # source's own as-of stamp, when the page carries one

    def to_csv_row(self) -> list[str]:
        return [
            self.timestamp_ist,
            self.symbol,
            self.company,
            f"{self.price_inr:.2f}",
            self.source,
            self.exchange,
            self.as_of,
        ]

    @staticmethod
    def csv_header() -> list[str]:
        return ["timestamp_ist", "symbol", "company", "price_inr",
                "source", "exchange", "as_of"]


def now_ist_iso() -> str:
    """Current time as an ISO-8601 string in Asia/Kolkata."""
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Asia/Kolkata")
    except Exception:  # pragma: no cover - very old Pythons
        tz = timezone.utc
    return datetime.now(tz).isoformat(timespec="seconds")


def fetch_html(url: str, timeout: int = 30, max_retries: int = 3) -> str:
    """GET ``url`` with a browser User-Agent, retries, and backoff.

    Retries use exponential backoff (2 s, 4 s, 8 s) and a minimum gap
    between requests so a polling loop cannot flood the host. Raises
    :class:`FetchError` after the last attempt.
    """
    global _last_fetch_at
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        gap = time.time() - _last_fetch_at
        if gap < MIN_REQUEST_GAP_SECONDS:
            time.sleep(MIN_REQUEST_GAP_SECONDS - gap)
        try:
            resp = requests.get(url, headers=BROWSER_HEADERS, timeout=timeout)
            _last_fetch_at = time.time()
            if resp.status_code != 200:
                raise FetchError(f"HTTP {resp.status_code} for {url}")
            return resp.text
        except (requests.RequestException, FetchError) as exc:
            last_exc = exc
            _last_fetch_at = time.time()
            if attempt < max_retries:
                time.sleep(2 ** attempt)
    raise FetchError(f"failed to fetch {url} after {max_retries} attempts: {last_exc}")


def validate_price(raw: str) -> float:
    """Parse a scraped price string into a float, rejecting junk.

    Strips commas, whitespace and the rupee sign. Raises
    :class:`PriceNotFoundError` on empty, non-numeric, or non-positive
    values — a scraper must never log a placeholder as a price.
    """
    if raw is None:
        raise PriceNotFoundError("price element was empty")
    cleaned = raw.replace(",", "").replace("₹", "").strip()
    if not cleaned:
        raise PriceNotFoundError("price element was empty")
    try:
        price = float(cleaned)
    except ValueError:
        raise PriceNotFoundError(f"price text is not a number: {raw!r}")
    if price <= 0:
        raise PriceNotFoundError(f"implausible non-positive price: {price}")
    return price


def append_row(csv_path: str | Path, row: PriceRow) -> bool:
    """Append ``row`` to a CSV log, creating it (with a header) if needed.

    Dedupe rule: a row is skipped when an identical
    (timestamp, symbol, price, source) row is already in the file, or —
    for the Yahoo source only — when the row carries the same ``as_of``
    trading day and price as an existing row for that symbol. The
    Yahoo daily close does not change between polls on the same
    trading day, and logging it five times would be five copies of one
    observation, not five observations. A repeated Moneycontrol price
    at a *new* timestamp is kept: that is what a price logger is for
    (the 2020 run logged ₹86.55 fifteen times in six seconds).

    Returns True when the row was written, False when skipped as a duplicate.
    """
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: set[tuple[str, ...]] = set()
    existing_asof: set[tuple[str, ...]] = set()
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.reader(fh):
                if len(r) >= 7:
                    existing.add((r[0], r[1], r[3], r[4]))          # timestamp/symbol/price/source
                    # As-of dedupe applies ONLY to the Yahoo daily close:
                    # Moneycontrol's as-of stamp is static after the
                    # market closes, but its rows are still distinct
                    # observations at distinct poll times.
                    if r[4] == "yahoo" and r[6]:
                        existing_asof.add((r[1], r[3], r[6]))       # symbol/price/as-of
    key = (row.timestamp_ist, row.symbol, f"{row.price_inr:.2f}", row.source)
    asof_key = (row.symbol, f"{row.price_inr:.2f}", row.as_of) \
        if row.source == "yahoo" and row.as_of else None
    if key in existing or (asof_key and asof_key in existing_asof):
        return False
    write_header = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if write_header:
            writer.writerow(PriceRow.csv_header())
        writer.writerow(row.to_csv_row())
    return True
