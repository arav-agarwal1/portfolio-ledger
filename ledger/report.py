"""Gather every result once, for the terminal report and the dashboard."""
from collections import defaultdict
from statistics import mean

from .db import run_query
from .returns import twr_index

ENOUGH = 30  # below this many judged recommendations, a hit rate is mostly noise


def scorecard(outcomes):
    """Group judged recommendations by horizon and by whether they were followed."""
    groups = defaultdict(list)
    for r in outcomes:
        if r["edge_pct"] is not None:
            groups[r["horizon"], bool(r["followed"])].append(r["edge_pct"])
    return [{"horizon": h, "followed": f, "n": len(edges),
             "hit_pct": 100 * sum(e > 0 for e in edges) / len(edges), "avg_edge_pct": mean(edges)}
            for (h, f), edges in sorted(groups.items(), key=lambda g: (g[0][0], not g[0][1]))]


def account_series(conn, benchmark):
    """Daily value, money added and return index per account, plus ALL combined."""
    by_account = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for r in conn.execute("SELECT * FROM fact_account_daily ORDER BY day, account_id"):
        for name in ("ALL", r["account_id"]):
            total = by_account[name][r["day"]]
            for i, column in enumerate(("value_cents", "contributed_cents", "flow_cents")):
                total[i] += r[column]
    bench = dict(conn.execute("SELECT day, adj_close FROM fact_price_daily WHERE symbol = ?", (benchmark,)).fetchall())

    series = {}
    for name, by_day in by_account.items():
        days = sorted(by_day)
        rows = [by_day[d] for d in days]
        series[name] = {
            "days": days,
            "value": [r[0] for r in rows],
            "contributed": [r[1] for r in rows],
            "twr": twr_index([(r[0], r[2]) for r in rows]),
            "bench": [bench[d] / bench[days[0]] for d in days],
        }
    return series


def theme_mix(conn, day):
    mix = defaultdict(lambda: defaultdict(int))
    for r in run_query(conn, "11_theme_exposure"):
        if r["day"] == day and r["value_cents"]:
            for name in ("ALL", r["account_id"]):
                mix[name][r["theme"]] += r["value_cents"]
    return {name: dict(themes) for name, themes in mix.items()}


def collect(conn, benchmark):
    as_of = conn.execute("SELECT MAX(day) FROM fact_account_daily").fetchone()[0]
    if as_of is None:
        raise ValueError("no activity on or before the last benchmark price")
    outcomes = [dict(r) for r in run_query(conn, "13_recommendation_outcomes", benchmark=benchmark)]
    advised = conn.execute("SELECT COUNT(*) FROM recommendations WHERE action <> 'hold'").fetchone()[0]
    acted = sum(r["first_fill_day"] is not None for r in run_query(conn, "07_follow_through"))
    return {
        "benchmark": benchmark,
        "as_of": as_of,
        "series": account_series(conn, benchmark),
        "themes": theme_mix(conn, as_of),
        "realized": {r["account_id"]: r["cents"] for r in conn.execute(
            "SELECT account_id, SUM(realized_cents) AS cents FROM orders WHERE side = 'sell' GROUP BY account_id")},
        "wash_sales": [dict(r) for r in run_query(conn, "09_wash_sales")],
        "differences": [dict(r) for r in run_query(conn, "12_reconciliation")],
        "snapshots": conn.execute("SELECT COUNT(DISTINCT account_id) FROM raw_positions").fetchone()[0],
        "issues": [dict(r) for r in run_query(conn, "08_data_quality")],
        "advised": advised,
        "acted": acted,
        "scorecard": scorecard(outcomes),
        "enough": ENOUGH,
    }


def dollars(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) / 100:,.2f}"


def print_report(r):
    print(f"\nAs of {r['as_of']}")
    print(f"  {'account':<9}{'value':>12}{'added':>12}{'return':>9}{r['benchmark']:>9}{'realized':>12}")
    for name, s in r["series"].items():
        realized = sum(r["realized"].values()) if name == "ALL" else r["realized"].get(name, 0)
        # Both indexes start at the close of the first day, so they cover the same period.
        print(f"  {name:<9}{dollars(s['value'][-1]):>12}{dollars(s['contributed'][-1]):>12}"
              f"{100 * (s['twr'][-1] / s['twr'][0] - 1):>8.1f}%{100 * (s['bench'][-1] - 1):>8.1f}%{dollars(realized):>12}")

    print("\nAdvice scorecard")
    if r["advised"]:
        print(f"  Followed {r['acted']} of {r['advised']} recommendations within 7 days")
    for g in r["scorecard"]:
        caveat = "" if g["n"] >= r["enough"] else "  (too few to tell)"
        print(f"  {g['horizon']:>2} days, {'followed' if g['followed'] else 'ignored ':<8}  n={g['n']:<4}"
              f"beat {r['benchmark']} {g['hit_pct']:.0f}% of the time, average edge {g['avg_edge_pct']:+.2f}%{caveat}")

    print(f"\nPossible wash sales: {len(r['wash_sales'])}")
    for w in r["wash_sales"][:5]:
        print(f"  {w['symbol']} sold {w['sell_day']} in {w['sell_account']} at {dollars(w['loss_cents'])}, "
              f"bought {w['buy_day']} in {w['buy_account']}")
    if len(r["wash_sales"]) > 5:
        print(f"  ... and {len(r['wash_sales']) - 5} more (see the dashboard)")

    if not r["snapshots"]:
        print("\nReconciliation: no broker snapshot loaded, so positions are unchecked")
    else:
        print(f"\nReconciliation differences: {len(r['differences'])}")
    for d in r["differences"]:
        print(f"  {d['account_id']} {d['symbol']}: ledger {d['ledger_micro'] / 1e6:g}, broker {d['broker_micro'] / 1e6:g}")
    for i in r["issues"]:
        print(f"  note: {i['account_id']} {i['symbol'] or ''} {i['issue']}".replace("  ", " "))
