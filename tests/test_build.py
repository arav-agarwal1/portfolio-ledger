import pytest

from ledger.build import build
from ledger.db import run_query
from ledger.load import load_all
from ledger.returns import twr_index

FLAT = {f"2026-01-{d:02d}": 100 for d in range(5, 31)}


def load(conn, data):
    load_all(conn, data.root)
    build(conn)


def rows(conn, name, **params):
    return [tuple(r) for r in run_query(conn, name, **params)]


def test_twr_ignores_deposits():
    # +10%, then a deposit that doubles the account on a flat day, then +10%.
    assert twr_index([(100, 100), (110, 0), (220, 110), (242, 0)]) == pytest.approx([1, 1.1, 1.1, 1.21])


def test_weekend_deposit_lands_on_the_next_trading_day(conn, data):
    data.activity("MAIN", "a.csv", [["1/3/2026", "", "ACH", "", "$500.00"]])  # a Saturday
    data.prices({"SPY": {"2026-01-02": 100, "2026-01-05": 101, "2026-01-06": 102}})
    load(conn, data)
    got = conn.execute("SELECT day, value_cents, flow_cents FROM fact_account_daily").fetchall()
    assert [tuple(r) for r in got] == [("2026-01-05", 50000, 50000), ("2026-01-06", 50000, 0)]


def test_a_split_does_not_change_account_value(conn, data):
    data.activity("MAIN", "a.csv", [
        ["1/5/2026", "", "ACH", "", "$400.00"], ["1/5/2026", "NVDA", "Buy", "1", "($400.00)"],
        ["1/7/2026", "NVDA", "SPL", "3", ""]])
    data.prices({"SPY": FLAT, "NVDA": {"2026-01-05": 400, "2026-01-06": 400, "2026-01-07": 100}})
    load(conn, data)
    values = [r[0] for r in conn.execute("SELECT DISTINCT value_cents FROM fact_account_daily")]
    assert values == [40000]


def test_overselling_is_reported_and_does_not_stop_the_build(conn, data):
    data.activity("MAIN", "a.csv", [["1/5/2026", "KO", "Sell", "1", "$70.00"], ["1/5/2026", "MU", "Buy", "1", "($90.00)"]])
    data.prices({"SPY": FLAT, "MU": FLAT, "KO": FLAT})
    load(conn, data)
    issues = [r[2] for r in rows(conn, "08_data_quality") if r[1] == "KO"]
    assert "sold 1 more shares than were bought" in issues
    assert rows(conn, "04_contributed_capital") == []
    assert conn.execute("SELECT symbol FROM holdings").fetchall()[0][0] == "MU"


def test_reconciliation_uses_the_latest_load_and_finds_both_sides(conn, data):
    data.activity("MAIN", "a.csv", [["1/5/2026", "MU", "Buy", "2", "($180.00)"], ["1/5/2026", "KO", "Buy", "1", "($70.00)"]])
    data.prices({"SPY": FLAT})
    data.table("positions/p.csv", ["snapshot_day", "account_id", "symbol", "quantity", "loaded_at"], [
        ["2026-01-06", "MAIN", "MU", "1", "2026-01-06 18:00"],
        ["2026-01-06", "MAIN", "MU", "2", "2026-01-06 19:00"],   # the rerun is right
        ["2026-01-06", "MAIN", "GIFT", "1", "2026-01-06 19:00"]])
    load(conn, data)
    assert rows(conn, "11_reconciliation") == [("MAIN", "GIFT", 0, 1_000_000), ("MAIN", "KO", 1_000_000, 0)]


def test_current_advice_comes_from_the_newest_audit_and_shows_what_is_done(conn, data):
    rec = {"account": "MAIN", "size_cents": 5000, "reason": "Example."}
    mu = {**rec, "rec_id": "r1", "symbol": "MU", "action": "sell"}
    data.audit("2026-01-05", [mu, {**rec, "rec_id": "r2", "symbol": "KO", "action": "buy"}])
    data.audit("2026-01-12", [mu, {**rec, "rec_id": "r3", "symbol": "SPY", "action": "buy"}])
    data.activity("MAIN", "a.csv", [["1/5/2026", "MU", "Buy", "1", "($100.00)"], ["1/13/2026", "SPY", "Buy", "1", "($100.00)"]])
    data.prices({"SPY": FLAT, "MU": FLAT})
    load(conn, data)
    got = [(r[1], r[2], r[6], r[7]) for r in rows(conn, "13_current_advice")]
    assert got == [("MU", "sell", "2026-01-05", None),       # repeated, still open; buying it doesn't count
                   ("SPY", "buy", "2026-01-12", "2026-01-13")]  # KO dropped out of the newest audit


@pytest.mark.parametrize("traded_at, issued_at, counts", [
    ("2026-01-05T15:00:00Z", "2026-01-05T16:00:00Z", False),   # bought an hour before the audit
    ("2026-01-05T17:00:00Z", "2026-01-05T16:00:00Z", True),
    ("", "2026-01-05T16:00:00Z", True),                        # a plain export has no times
    ("2026-01-05T15:00:00Z", None, True)])
def test_a_trade_made_before_the_audit_does_not_follow_it(conn, data, traded_at, issued_at, counts):
    data.audit("2026-01-05", [{"rec_id": "r1", "account": "MAIN", "symbol": "KO", "action": "buy",
                               "size_cents": 5000, "reason": "Example."}], issued_at)
    data.activity("MAIN", "a.csv", [["1/5/2026", "KO", "Buy", "1", "($70.00)", traded_at]])
    data.prices({"SPY": FLAT, "KO": FLAT})
    load(conn, data)
    day = "2026-01-05" if counts else None
    assert rows(conn, "13_current_advice")[0][7] == day
    assert rows(conn, "07_follow_through")[0][3] == day
    assert {r[6] for r in rows(conn, "12_recommendation_outcomes", benchmark="SPY")} == {int(counts)}


def test_theme_uses_the_label_of_that_day(conn, data):
    data.activity("MAIN", "a.csv", [["1/5/2026", "MU", "Buy", "1", "($100.00)"]])
    data.prices({"SPY": FLAT, "MU": FLAT})
    data.table("themes.csv", ["symbol", "theme", "effective_day"],
               [["MU", "non_ai", "2000-01-01"], ["MU", "ai", "2026-01-10"]])
    load(conn, data)
    theme = {r[1]: r[2] for r in rows(conn, "10_theme_exposure")}
    assert len(theme) == len(FLAT)  # every day has exactly one label
    assert theme["2026-01-09"] == "non_ai" and theme["2026-01-10"] == "ai"


def test_outcome_enters_after_the_audit_and_flips_sign_for_a_sell(conn, data):
    days = list(FLAT)
    falling = dict(zip(days, [500, 200, *[190] * 24]))  # the audit-day price must not be used
    data.prices({"SPY": FLAT, "MU": falling})
    data.audit(days[0], [
        {"rec_id": "r1", "account": "MAIN", "symbol": "MU", "action": "sell", "size_cents": 100},
        {"rec_id": "r2", "account": "MAIN", "symbol": "MU", "action": "buy", "size_cents": 100},
        {"rec_id": "r3", "account": "MAIN", "symbol": "MU", "action": "hold", "size_cents": None}])
    data.audit(days[-3], [{"rec_id": "r4", "account": "MAIN", "symbol": "MU", "action": "buy", "size_cents": 1}])
    load(conn, data)
    got = {(r[0], r[5]): r[7] for r in rows(conn, "12_recommendation_outcomes", benchmark="SPY")}
    assert got == {("r1", 5): 5.0, ("r1", 20): 5.0, ("r2", 5): -5.0, ("r2", 20): -5.0,
                   ("r4", 5): None, ("r4", 20): None}  # too recent to judge


def test_position_lookup_uses_the_index(conn):
    plan = conn.execute("""EXPLAIN QUERY PLAN SELECT * FROM fact_activity
                           WHERE account_id = 'MAIN' AND symbol = 'MU' AND day >= '2026-01-01'""").fetchall()
    assert "idx_activity_account_symbol_day (account_id=? AND symbol=? AND day>?)" in plan[0]["detail"]
