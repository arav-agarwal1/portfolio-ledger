"""Download daily closes with yfinance (optional: pip install yfinance)."""
import csv

from .db import connect
from .load import load_all


def undo_splits(rows):
    """Yahoo rewrites old closes after a split. Turn them back into the prices of that day.

    rows: (day, close, adj_close, split_ratio) in date order; the ratio is 0 on normal days.
    """
    factor, out = 1.0, []
    for day, close, adj_close, ratio in reversed(rows):
        out.append((day, round(close * factor, 4), adj_close))
        if ratio:
            factor *= ratio  # days before the split traded at the old, higher price
    return out[::-1]


def download(data, benchmark, today):
    try:
        import yfinance
    except ImportError:
        raise SystemExit("This command needs yfinance: pip install yfinance")

    conn = connect(data / "ledger.db")
    load_all(conn, data)
    start = conn.execute("SELECT MIN(day) FROM fact_activity").fetchone()[0]
    symbols = {r[0] for r in conn.execute(
        "SELECT symbol FROM fact_activity WHERE symbol IS NOT NULL UNION SELECT symbol FROM recommendations")}
    conn.close()
    if start is None:
        raise SystemExit(f"No activity found in {data / 'activity'}")

    rows, missing = [], []
    for symbol in sorted(symbols | {benchmark}):
        # end is exclusive, which leaves out today's unfinished bar.
        history = yfinance.Ticker(symbol).history(start=start, end=today.isoformat(), auto_adjust=False)
        history = history.dropna(subset=["Close", "Adj Close"])
        if history.empty:
            missing.append(symbol)
            continue
        days = [(d.date().isoformat(), float(r["Close"]), float(r["Adj Close"]), float(r["Stock Splits"]))
                for d, r in history.iterrows()]
        rows += [(symbol, *day) for day in undo_splits(days)]

    path = data / "prices" / "yahoo.csv"
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows([("symbol", "day", "close", "adj_close"), *rows])
    print(f"Wrote {len(rows)} prices to {path}")
    if missing:
        print("No prices found for:", ", ".join(missing))
