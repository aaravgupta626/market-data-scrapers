# Data

## Captured runs (real fetches, 2026-12-04)

### `delta_corp_prices.csv` - 3 rows

Delta Corp via live Moneycontrol, 5 polls 20 s apart starting
16:21 IST. Polls 1–2 failed: Moneycontrol returned HTTP 200 with an
unrelated news article ("JSW Combat SUV variants explained…") and
the scraper refused to scrape it (`WrongPageError`). Polls 3–5
succeeded. All three rows are ₹77.24 (NSE) - the market had closed
at 15:30 IST and the page is stamped "04 Dec, 2026 | 03:59", so the
flat price is the close, observed three times at distinct timestamps.

### `vodafone_idea_prices.csv` - 1 row

Vodafone Idea via Yahoo Finance, 3 polls 20 s apart. All three polls
returned the same daily close (₹11.94 for trading day 2026-12-04);
polls 2–3 were skipped as duplicates by design. Moneycontrol was not
used for IDEA: its page timed out once and twice served an unrelated
article that day.

## Samples

### `samples/moneycontrol_delta_2026-12-04.html`

The exact Delta Corp quote page fetched on 2026-12-04 (~1.3 MB) that
the fixed selectors were verified against: the 2020 selector
`div_live_price_wrap` occurs 0 times in it; the price is in
`#nsecp` (77.24) and `#bsecp` (77.19). Used by `tests/test_parsers.py`.
