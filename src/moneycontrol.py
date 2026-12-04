"""Moneycontrol quote-page scraper (fixed 2020 selectors).

Original notebooks (147, 216) read the price from::

    soup.find_all('div', {'class': 'pcnsb div_live_price_wrap'})[0].find('span')

That selector is DEAD. Verified live 2026-12-04: the Delta Corp quote
page returns HTTP 200 with ~1.3 MB of real HTML, but the string
``div_live_price_wrap`` occurs 0 times in it. The price now lives in::

    <div id="nsecp" class="inprice1 nsecp">77.24</div>   (NSE)
    <div id="bsecp" class="inprice1 bsecp">77.19</div>   (BSE)

with the change in ``#nsechange`` / ``#bsechange`` and the page stamped
"As on 04 Dec, 2026 | 03:59" (see
``data/samples/moneycontrol_delta_2026-12-04.html``).

The Vodafone Idea page is a different story: on 2026-12-04 it timed
out once and then twice returned HTTP 200 with a 28 KB *unrelated news
article* (zero mentions of Vodafone). ``fetch_moneycontrol_price``
therefore checks that the page is actually the requested quote page
and raises :class:`WrongPageError` when it is not, instead of
silently scraping the wrong content.

Rate limiting / respect: one request per poll, a minimum 5 s gap
between requests (``common.MIN_REQUEST_GAP_SECONDS``), a browser
User-Agent, and exponential-backoff retries. Moneycontrol's robots
rules and terms apply - this scraper is for light personal polling
(default 60 s interval), not bulk harvesting. If Moneycontrol starts
serving a bot wall, use the Yahoo source instead (``src/yahoo.py``).
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .common import (
    PriceNotFoundError,
    WrongPageError,
    fetch_html,
    validate_price,
)

# The 2020 selector, kept only so we can detect it and say so.
LEGACY_SELECTOR_CLASS = "div_live_price_wrap"

MONEYCONTROL_URLS = {
    "DELTACORP": "https://www.moneycontrol.com/india/stockpricequote/"
                 "constructioncontracting-real-estate/deltacorp/DC11",
    "IDEA": "https://www.moneycontrol.com/india/stockpricequote/"
            "telecommunications-service/vodafoneidealimited/IC8",
}

COMPANY_NAMES = {
    "DELTACORP": "Delta Corp",
    "IDEA": "Vodafone Idea",
}


def parse_moneycontrol_price(html: str, symbol: str) -> dict:
    """Extract the price from a Moneycontrol quote page's HTML.

    Returns ``{"price": float, "exchange": "NSE"|"BSE", "as_of": str}``.
    Prefers the NSE price (``#nsecp``), falls back to BSE (``#bsecp``).
    Raises :class:`WrongPageError` if the page is not the requested
    company's quote page, and :class:`PriceNotFoundError` if the price
    elements are missing (e.g. the markup changed again).
    """
    company = COMPANY_NAMES[symbol]
    soup = BeautifulSoup(html, "lxml")

    # Guard against the wrong-page failure mode seen live for IDEA on
    # 2026-12-04: HTTP 200, but an unrelated news article.
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    body_text = soup.get_text(" ", strip=True)
    if company.lower() not in title.lower() and company.lower() not in body_text[:2000].lower():
        raise WrongPageError(
            f"fetched page is not the {company} quote page "
            f"(title: {title[:100]!r}); refusing to scrape it"
        )

    if LEGACY_SELECTOR_CLASS in html:
        # The old markup is back (or a cached old page). Say so rather
        # than silently using a selector we believed dead.
        raise PriceNotFoundError(
            "legacy selector 'div_live_price_wrap' is present again; "
            "the parser needs re-verification before trusting it"
        )

    # "As on 04 Dec, 2026 | 03:59" appears in the NSE price block, but
    # the block's text runs on into day-range/volume tables, so pull
    # just the date + time with a regex. (The raw text has no space
    # after "As on": "As on04 Dec, 2026 | 03:59".)
    as_of = ""
    stamp = soup.select_one(".inindi_price")
    if stamp:
        text = stamp.get_text(" ", strip=True)
        match = re.search(r"As on\s*(\d{2} \w{3}, \d{4}\s*\|\s*\d{1,2}:\d{2})", text)
        if match:
            as_of = match.group(1)

    for element_id, exchange in (("nsecp", "NSE"), ("bsecp", "BSE")):
        el = soup.find(id=element_id)
        if el is not None:
            return {
                "price": validate_price(el.get_text()),
                "exchange": exchange,
                "as_of": as_of,
            }
    raise PriceNotFoundError(
        "neither #nsecp nor #bsecp found on the Moneycontrol page; "
        "the markup has changed again - re-verify the selectors"
    )


def fetch_moneycontrol_price(symbol: str, html: str | None = None) -> dict:
    """Fetch ``symbol``'s price from Moneycontrol (live, or from ``html``).

    ``html`` is for tests and for the saved sample page; when omitted,
    the live quote page is fetched with retries and backoff.
    Returns the same dict as :func:`parse_moneycontrol_price`.
    """
    symbol = symbol.upper()
    if symbol not in MONEYCONTROL_URLS:
        raise ValueError(f"unknown symbol {symbol!r}; known: {sorted(MONEYCONTROL_URLS)}")
    if html is None:
        html = fetch_html(MONEYCONTROL_URLS[symbol])
    return parse_moneycontrol_price(html, symbol)
