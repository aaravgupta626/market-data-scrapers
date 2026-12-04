# market-data-scrapers

Two Indian-stock price loggers, rebuilt from 2020–2021 course notebooks
into one honest, working tool: **Delta Corp** (notebook 147) and
**Vodafone Idea** (notebook 216). Each poll fetches fresh, validates
the price, and appends a real `timestamp, symbol, price` row to CSV.

## What was wrong with the originals - and what changed

| Notebook | Original bug | Fix in this repo |
|---|---|---|
| 147 Delta Corp | `wb` NameError (`wb.add_worksheet()` - `wb` never assigned) | No workbook code; CSV append via `src/common.py` |
| 147 | `parsePrice()` re-parsed **one stale soup** fetched at the top, so the "live" log was ₹86.55 fifteen times in six seconds | `parse_price()` fetches a fresh page on **every** call |
| 147 | Wrote placeholder text (`'Hello..'`, `'Geeks'`, …) instead of timestamp+price rows | Real CSV rows: `timestamp_ist, symbol, company, price_inr, source, exchange, as_of` |
| 216 Vodafone Idea | `priceTracker()` defined and **never called** | `price_tracker()` is called by `track_prices()` and by the CLI |
| 216 | No error handling, no loop, no stop condition, no output file | Retries with exponential backoff, per-poll error reporting, `--iterations` stop condition, CSV output |
| Both | No User-Agent header; bare `find_all(...)[0]` on a 2020 selector | Browser UA, minimum 5 s gap between requests, validated parsing, explicit errors when the markup changes |

Original saved results (for the record): notebook 147's saved output
shows Delta Corp **₹86.55** (repeated 15 times); notebook 216's saved
output shows Vodafone Idea **₹6.56**. (The analysis report quotes
₹89.15 and ₹9.85 for these notebooks; neither figure appears in the
`.ipynb` files themselves - the saved outputs in the files are 86.55
and 6.56, so those are the numbers quoted here.)

## Verified live run - 2026-12-04

Run from the repo root with the shared venv (see below):

```
python -m src.cli --symbol DELTACORP --iterations 5 --interval 20
python -m src.cli --symbol IDEA --iterations 3 --interval 20
```

Results (real fetches, real timestamps; full rows in `data/`):

- **Delta Corp - ₹77.24 (NSE)**, Moneycontrol, 3 rows logged at
  16:22:13, 16:22:36, 16:22:57 IST on 2026-12-04. The price is the
  market close (page stamped "04 Dec, 2026 | 03:59"; the market had
  closed at 15:30 IST), so all three polls agree - that is a real
  repeated observation, not a stale parse.
- **Vodafone Idea - ₹11.94**, Yahoo Finance daily close for
  2026-12-04, 1 row logged at 16:23:00 IST. Polls 2–3 returned the
  same daily close and were **skipped as duplicates** by design (a
  daily close logged twice is one observation, not two).
- **Cross-check:** Yahoo's DELTACORP.NS close (₹77.24) matches
  Moneycontrol's NSE price (₹77.24) to the paisa.

## The Moneycontrol selector situation (verified live, 2026-12-04)

**The 2020 selector is dead.** The Delta Corp quote page returns
HTTP 200 with ~1.3 MB of real HTML, but the string
`div_live_price_wrap` occurs **0 times** in it. The price now lives in:

```html
<div id="nsecp" class="inprice1 nsecp">77.24</div>   <!-- NSE -->
<div id="bsecp" class="inprice1 bsecp">77.19</div>   <!-- BSE -->
```

with the change in `#nsechange` / `#bsechange` and the page stamped
"As on 04 Dec, 2026 | 03:59". This repo parses those selectors, and
`data/samples/moneycontrol_delta_2026-12-04.html` is the exact page
they were verified against. The parser raises a clear error (not a
silent wrong number) if `#nsecp`/`#bsecp` disappear again, and
refuses to use the legacy selector if it ever reappears.

**Moneycontrol also serves wrong pages intermittently.** During the
verified run above, 2 of the 5 Delta Corp polls returned HTTP 200
with a 28 KB **unrelated news article** (title: "JSW Combat SUV
variants explained…", zero mentions of Delta Corp). The Vodafone
Idea page did the same on all three attempts that day (one read
timeout, then two wrong-article 200s). The scraper detects this
(`WrongPageError`: the page must mention the company) and counts the
poll as an error instead of logging garbage. **Do not trust a
Moneycontrol scrape that does not validate the page** - a 200 status
means nothing here.

Because of that flakiness, the defaults are: **Moneycontrol for
Delta Corp, Yahoo Finance for Vodafone Idea** (`--source` overrides
either). Yahoo's `fast_info` returns `None` for both tickers, so the
Yahoo source reads the latest daily close from
`Ticker.history(period="1d")` - an end-of-day figure, not a live
tick; see `src/yahoo.py`.

## Usage

```bash
python -m src.cli --symbol DELTACORP                    # 5 polls, 60 s apart
python -m src.cli --symbol IDEA --iterations 3 --interval 30
python -m src.cli --symbol ALL --iterations 3 --interval 30
python -m src.cli --symbol DELTACORP --source yahoo --iterations 1 --dry-run
python -m src.cli --symbol DELTACORP --output my_log.csv --iterations 10 --interval 120
```

Options: `--symbol DELTACORP | IDEA | ALL`, `--source moneycontrol |
yahoo`, `--interval` seconds between polls (default 60),
`--iterations` polls before stopping (default 5), `--output` CSV
path (default `data/<symbol>_prices.csv`), `--dry-run` (fetch once,
print, write nothing). Exit code is 1 if any poll failed.

As a library:

```python
from src.delta_corp import parse_price, log_prices
from src.vodafone_idea import price_tracker, track_prices

row = parse_price()                 # one fresh Delta Corp fetch
log_prices("data/delta_corp_prices.csv", iterations=5, interval=60)
row = price_tracker()               # one fresh Vodafone Idea fetch
```

## Design

```
src/
  common.py         fetch with retries/backoff + rate limiting,
                    PriceRow, CSV append with validation + dedupe
  moneycontrol.py   Moneycontrol parser (current #nsecp/#bsecp selectors,
                    legacy-selector detection, wrong-page guard)
  yahoo.py          yfinance source (daily close; fast_info is None)
  delta_corp.py     notebook 147 rebuild: parse_price() + log_prices()
  vodafone_idea.py  notebook 216 rebuild: price_tracker() + track_prices()
  cli.py            --symbol / --interval / --iterations / --output
tests/
  test_parsers.py   8 tests incl. parsing the real saved Moneycontrol page
data/
  delta_corp_prices.csv        real run, 2026-12-04 (3 rows, ₹77.24)
  vodafone_idea_prices.csv     real run, 2026-12-04 (1 row, ₹11.94)
  samples/moneycontrol_delta_2026-12-04.html   the page the selectors
                                               were verified against
```

Dedupe rule (`common.append_row`): an identical
(timestamp, symbol, price, source) row is skipped, and for the Yahoo
source a row with the same trading-day `as_of` and price is skipped.
A repeated Moneycontrol price at a new timestamp is kept - that is
what a price logger is for.

## Rate limiting and respecting the source

- One request per poll, minimum 5 s between requests, exponential
  backoff (2 s / 4 s / 8 s) on failure, browser User-Agent, 30 s
  timeout. The default 60 s interval is deliberately gentle; the
  original's 5-second loop was already aggressive for a ~1.3 MB page.
- Moneycontrol's robots rules and terms of service apply. This is a
  light personal polling tool, not a bulk harvester. If Moneycontrol
  starts serving a bot wall, use `--source yahoo`.
- Yahoo data comes from Yahoo Finance via `yfinance`; respect its
  terms and rate limits the same way.

## Requirements

Python 3.10+, `pip install -r requirements.txt`:

- `requests` - HTTP with retries
- `beautifulsoup4` + `lxml` - HTML parsing
- `yfinance` - Yahoo Finance source

Tests: `python -m unittest discover -s tests -v` (8 tests, no network
needed except the Yahoo module itself - the Moneycontrol tests run
against the saved sample page).

## What is deliberately not in this repo

- **Notebook 217 (KJPL gold scrape) is excluded.** Its site
  (kjpl.in) loads, but every `ratevalue2` cell in the static HTML
  contains only a `-` placeholder - prices are pushed by Lightstreamer
  JavaScript, so a plain scrape returns nothing, exactly as the
  analysis report said. No working data source was found, so there is
  nothing honest to include.
- **No cleaned `.ipynb`.** The two `.py` scraper modules plus the CLI
  are the rebuild; a notebook would add nothing but a second copy of
  the same code.
- **No intraday Yahoo prices.** `yfinance` 1-minute bars exist, but
  for these tickers the reliable, demonstrated call is the daily
  close; intraday polling is listed under "What I'd do next".

## What I'd do next

- Re-check the Moneycontrol selectors monthly - they have already
  changed once since 2020, and the wrong-page serves may be a
  CDN/bot-mitigation behaviour that gets worse.
- Add a `--source` auto-fallback: Moneycontrol first, Yahoo on
  `WrongPageError`, instead of failing the poll.
- Log during market hours (09:15–15:30 IST) to capture real intraday
  movement instead of a flat close price.
- Add the KJPL gold price back if a working source appears (an API
  or a Lightstreamer client, not a plain scrape).
