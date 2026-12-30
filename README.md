# Portfolio ledger

Every week an AI audit of my brokerage account tells me what to buy, sell or trim. I wanted to know if that advice is actually any good.

You can't answer that without numbers you trust, so most of this project is the pipeline underneath. It loads messy brokerage exports into SQLite, checks the share counts against what the broker says I own, works out my real return, and then scores every recommendation against SPY.

My audits only started in December 2026, so there's no verdict yet. The pipeline is ready for when there is.

![Dashboard with made-up data](docs/dashboard.png)

Everything shown here is made-up data. My real exports never go in this repo.

## The weekly audit

Every Monday a scheduled AI agent reads my account, checks the news, and asks two questions. Is there anything I own that I wouldn't buy today? And where should new money go? It compares at least 8 candidates against just buying a broad fund, then writes down what to buy or sell, how much, and why.

Those go at the top of the dashboard, with whether I've done each one yet. The agent is told to only read. I make every trade myself.

## Try it

You need Python 3.11+ (with SQLite 3.39 or newer). Nothing else to install.

```
git clone https://github.com/arav-agarwal1/portfolio-ledger
cd portfolio-ledger
python -m ledger demo
```

That makes up a year of trading, runs the whole pipeline on it, prints a report and writes a dashboard to `build/demo/dashboard.html`. To run the tests: `pip install pytest`, then `pytest`.

## How it works

```mermaid
flowchart LR
  A[Activity exports] --> R[raw_activity]
  R --> F[fact_activity]
  R --> X[rejects, with a reason]
  F --> L[FIFO lots]
  F --> D[Daily positions and value]
  P[Prices] --> D
  B[Broker snapshot] --> C{Reconcile}
  F --> C
  W[Weekly audits] --> S[Scorecard]
  W --> T[What to do this week]
  L --> O[Report and dashboard]
  D --> O
  C --> O
  P --> S
  F --> S
  S --> O
  T --> O
```

| Step | Code |
|---|---|
| Read a row, or say why it's rejected | `ledger/parse.py` |
| Load files in one transaction | `ledger/load.py` |
| Match sells to the oldest shares | `ledger/lots.py` |
| Daily positions, value and cash flows | `ledger/build.py` |
| Time-weighted return | `ledger/returns.py` |
| Reconciliation, themes, current advice, scoring | `sql/` |

## Choices I'd defend

**Loading the same file twice changes nothing.** Broker rows have no ID, so each one gets a key hashed from its content. Overlapping exports don't double count. Two identical fills on the same day still both count.

**Money is never a float.** Dollars are whole cents and shares are whole millionths. A test runs 300 random trade histories and checks that no cent appears or disappears.

**Bad rows don't vanish.** If the loader doesn't know a code, the row goes to `rejects` with a reason. The demo hides a gifted share in the data, and the broker check finds it.

**Old labels stay true.** If I relabel a stock as AI in August, my March AI exposure doesn't change.

**The scorecard can't cheat.** Advice is saved once and never edited. Scoring starts at the first close after the audit, not a price I could have missed. Advice that's too recent isn't counted, and any group under 30 is marked "too few to tell".

## How it came together

I started in mid December 2026 with just the SQL: volume, deposits, top holdings, price changes, and whether I acted on each recommendation. Those first queries had hard-coded dates and only ran on a tiny practice dataset. At the end of December I built the pipeline around them so they could run on real exports, and moved them onto the real tables. They're still in `sql/`, numbers 01 to 08.

## Use your own data

```
data/accounts.csv              account_id,name,kind        kind: self, managed or agentic
data/themes.csv                symbol,theme,effective_day
data/activity/MAIN/*.csv       the broker's activity export for the account you call MAIN
data/positions/*.csv           snapshot_day,account_id,symbol,quantity,loaded_at
data/audits/*.txt              audits ending in a BEGIN_RECS_JSON ... END_RECS_JSON block
```

The demo writes an example of every file to `build/demo`. `data/` is git-ignored. Use nicknames for accounts, because the loader refuses anything that looks like a real account number. Two times are optional, both in UTC like `2026-01-05T15:00:00Z`: a `Time (UTC)` column in the activity file, and an `ISSUED_AT` line above the audit's block. With both, a trade made before the audit that day doesn't count as following it. Then:

```
pip install yfinance
python -m ledger prices
python -m ledger run
```

## What it doesn't do

- Exports have dates but no times, so it assumes buys come before sells on the same day.
- No options, share transfers, mergers or reverse splits. They land in `rejects`.
- Advice from the same week tends to move together, so the real sample is smaller than the count.

## If this had to scale

One person's trades are a few megabytes, so SQLite is the right tool. For a lot of users I'd move the raw files to object storage split by date and the tables to a warehouse. The keys, the raw and clean layers, and most of the SQL would carry over.
