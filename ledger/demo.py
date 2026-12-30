"""Generate a synthetic data folder. Every symbol, price, trade and audit is made up.

The files have the same mess real ones do: overlapping exports, a stock split, a job
that reran, a code the loader doesn't know, and one share the ledger never saw arrive.
"""
import csv
import datetime as dt
import json
import random

START, END = dt.date(2026, 1, 2), dt.date(2026, 12, 23)
SHARE = 1_000_000

# symbol: (first price, yearly drift, daily volatility, market beta, theme)
SYMBOLS = {
    "SPY": (580.0, 0.10, 0.000, 1.0, "broad"),
    "CHPX": (420.0, 0.35, 0.022, 1.6, "ai"),
    "MEMR": (95.0, 0.15, 0.024, 1.5, "broad"),
    "CLDQ": (310.0, 0.12, 0.013, 1.1, "ai"),
    "LEVX": (48.0, -0.60, 0.038, 2.4, "ai"),
    "DVDY": (27.0, 0.07, 0.006, 0.6, "broad"),
    "HLTQ": (140.0, 0.06, 0.009, 0.5, "broad"),
    "GRDP": (72.0, 0.18, 0.016, 0.9, "broad"),
}
SPLIT_SYMBOL, SPLIT_DAY, SPLIT_RATIO = "CHPX", dt.date(2026, 6, 10), 4
DIVIDENDS = {("DVDY", dt.date(2026, m, 16)): 0.24 for m in (3, 6, 9, 12)}
REASONS = {"buy": "Made-up case for buying: sales are growing and the price is fair.",
           "sell": "Made-up case for selling: the outlook got worse and there are better uses for the money.",
           "trim": "Made-up case for trimming: it has grown into too much of the account.",
           "hold": "Made-up case for waiting: earnings are close, so don't add yet."}
HEADER = ["Activity Date", "Process Date", "Settle Date", "Instrument", "Description",
          "Trans Code", "Quantity", "Price", "Amount"]


def make_prices(rng, days):
    """Returns closes[symbol][day] in cents, and total-return adjusted closes."""
    price = {s: spec[0] for s, spec in SYMBOLS.items()}
    closes = {s: {} for s in SYMBOLS}
    for day in days:
        market = rng.gauss(0, 0.008)
        for s, (_, drift, vol, beta, _) in SYMBOLS.items():
            price[s] *= 1 + drift / 252 + beta * market + rng.gauss(0, vol)
            if s == SPLIT_SYMBOL and day == SPLIT_DAY:
                price[s] /= SPLIT_RATIO
            price[s] -= DIVIDENDS.get((s, day), 0)
            closes[s][day] = round(price[s] * 100)

    adjusted = {s: {} for s in SYMBOLS}
    for s in SYMBOLS:
        factor = 1.0
        for i in range(len(days) - 1, -1, -1):  # walk back from today
            day = days[i]
            adjusted[s][day] = closes[s][day] / 100 * factor
            if s == SPLIT_SYMBOL and day == SPLIT_DAY:
                factor /= SPLIT_RATIO
            if (s, day) in DIVIDENDS:
                factor *= 1 - DIVIDENDS[s, day] * 100 / closes[s][days[i - 1]]
    return closes, adjusted


class Account:
    """Tracks cash and shares while writing down activity the way a broker would."""

    def __init__(self, closes):
        self.closes, self.cash, self.shares, self.rows = closes, 0, {}, []

    def record(self, day, code, symbol="", qty=0, cents=None, note=""):
        date = f"{day.month}/{day.day}/{day.year}"
        amount = "" if cents is None else f"(${-cents / 100:,.2f})" if cents < 0 else f"${cents / 100:,.2f}"
        shares = f"{qty / SHARE:.6f}".rstrip("0").rstrip(".") if qty else ""
        self.rows.append((day, [date, date, date, symbol, note, code, shares, "", amount]))
        self.cash += cents or 0

    def buy(self, day, symbol, cents):
        cents = min(cents, self.cash)
        qty = cents * SHARE // self.closes[symbol][day]
        if qty > 0:
            self.shares[symbol] = self.shares.get(symbol, 0) + qty
            self.record(day, "Buy", symbol, qty, -cents)

    def sell(self, day, symbol, part=1.0):
        qty = int(self.shares.get(symbol, 0) * part)
        if qty > 0:
            self.shares[symbol] -= qty
            self.record(day, "Sell", symbol, qty, qty * self.closes[symbol][day] // SHARE)


def simulate(rng, days, closes):
    main, sleeve = Account(closes), Account(closes)
    audits = []
    stocks = [s for s in SYMBOLS if s != "SPY"]
    pending = []  # (day to act, symbol, action)
    for i, day in enumerate(days):
        for account in (main, sleeve):
            if day == SPLIT_DAY and account.shares.get(SPLIT_SYMBOL):
                extra = account.shares[SPLIT_SYMBOL] * (SPLIT_RATIO - 1)
                account.shares[SPLIT_SYMBOL] += extra
                account.record(day, "SPL", SPLIT_SYMBOL, extra)
            for (s, ex_day), dollars in DIVIDENDS.items():
                if ex_day == day and account.shares.get(s):
                    account.record(day, "CDIV", s, cents=round(account.shares[s] * dollars * 100 / SHARE))

        if i == 0:
            main.record(day, "ACH", cents=250_000, note="ACH Deposit")
            for s, cents in (("CHPX", 70_000), ("CLDQ", 50_000), ("LEVX", 40_000), ("MEMR", 45_000)):
                main.buy(day, s, cents)
        elif day.month != days[i - 1].month:
            main.record(day, "ACH", cents=30_000, note="ACH Deposit")
            main.record(day, "GOLD", cents=-500, note="Subscription fee")
            main.buy(day, rng.choice(["DVDY", "GRDP", "CLDQ", "HLTQ"]), 22_000)
        if i == 60:
            sleeve.record(day, "ACH", cents=60_000, note="ACH Deposit")
        if i >= 60 and i % 15 == 0:
            sleeve.sell(day, rng.choice(stocks), 0.5)
            sleeve.buy(day, rng.choice(stocks), 14_000)

        for _, s, action in [p for p in pending if p[0] == day]:
            if action == "buy":
                main.buy(day, s, 9_000)
            else:
                main.sell(day, s, 1.0 if action == "sell" else 0.4)
        pending = [p for p in pending if p[0] > day]

        if day.weekday() == 0 and i > 20:
            held = sorted(s for s, q in main.shares.items() if q > 0)
            recs = []
            for s in rng.sample(stocks, 2):
                action = rng.choice(["sell", "trim", "hold"]) if s in held and rng.random() < 0.5 else "buy"
                recs.append({"rec_id": f"{day}-{s}-{action}", "account": "MAIN", "symbol": s, "action": action,
                             "size_cents": None if action == "hold" else 9_000, "reason": REASONS[action]})
                if action != "hold" and rng.random() < 0.45 and i + 4 < len(days):
                    pending.append((days[i + rng.randint(1, 4)], s, action))
            audits.append((day, recs))
    return {"MAIN": main, "SLEEVE": sleeve}, audits


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows([header, *rows])


def write_demo(root, seed=11):
    rng = random.Random(seed)
    days = [START + dt.timedelta(n) for n in range((END - START).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    closes, adjusted = make_prices(rng, days)
    accounts, audits = simulate(rng, days, closes)

    write_csv(root / "accounts.csv", ["account_id", "name", "kind"],
              [["MAIN", "Main brokerage (synthetic)", "self"], ["SLEEVE", "Agentic sleeve (synthetic)", "agentic"]])
    write_csv(root / "themes.csv", ["symbol", "theme", "effective_day"],
              [[s, spec[4], "2000-01-01"] for s, spec in SYMBOLS.items()] + [["MEMR", "ai", "2026-08-03"]])
    write_csv(root / "prices" / "synthetic.csv", ["symbol", "day", "close", "adj_close"],
              [[s, d, f"{closes[s][d] / 100:.2f}", f"{adjusted[s][d]:.6f}"] for s in SYMBOLS for d in days])

    # A share that arrived as a gift: the broker counts it, the export's code isn't one we load.
    accounts["MAIN"].record(dt.date(2026, 5, 4), "REC", "HLTQ", SHARE, note="Received as a gift")
    footer = [[], [""] * 9 + ["Synthetic data for demonstration only."]]
    for name, account in accounts.items():
        rows = [r for _, r in sorted(account.rows, key=lambda r: r[0], reverse=True)]  # newest first
        first_half = [r for d, r in sorted(account.rows, key=lambda r: r[0], reverse=True) if d.month <= 6]
        folder = root / "activity" / name
        write_csv(folder / "2026-h1.csv", HEADER, first_half + footer)
        write_csv(folder / "2026-full-year.csv", HEADER, rows + footer)  # overlaps h1

    snapshot = []
    for name, account in accounts.items():
        for s, qty in sorted(account.shares.items()):
            if qty:
                qty += SHARE if (name, s) == ("MAIN", "HLTQ") else 0
                snapshot.append([days[-1], name, s, f"{qty / SHARE:.6f}", f"{days[-1]} 18:30"])
    stale = [[*snapshot[0][:3], "0.5", f"{days[-1]} 18:00"]]  # an earlier load, later corrected
    write_csv(root / "positions" / "snapshot.csv",
              ["snapshot_day", "account_id", "symbol", "quantity", "loaded_at"], stale + snapshot)

    folder = root / "audits"
    folder.mkdir(parents=True, exist_ok=True)
    for day, recs in audits:
        block = json.dumps({"audit_day": str(day), "recs": recs, "prior_status": []})
        (folder / f"audit-{day}.txt").write_text(
            f"Weekly audit {day} (synthetic)\n\nBEGIN_RECS_JSON\n{block}\nEND_RECS_JSON\n")
