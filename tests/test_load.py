import sqlite3

import pytest

from ledger.load import load_all, row_counts

BUY = ["12/3/2026", "SCHD", "Buy", "2", "($56.00)"]
SELL = ["12/4/2026", "SCHD", "Sell", "1", "$29.00"]


def test_loading_twice_changes_nothing(conn, data):
    data.activity("MAIN", "a.csv", [BUY, SELL, ["12/1/2026", "", "REC", "", ""]])
    load_all(conn, data.root)
    first = row_counts(conn)
    load_all(conn, data.root)
    assert row_counts(conn) == first
    assert first["fact_activity"] == 2 and first["rejects"] == 1


def test_overlapping_exports_do_not_double_count(conn, data):
    data.activity("MAIN", "jan-nov.csv", [BUY])
    data.activity("MAIN", "jan-dec.csv", [SELL, BUY])
    load_all(conn, data.root)
    assert row_counts(conn)["fact_activity"] == 2


def test_two_identical_fills_are_both_kept(conn, data):
    data.activity("MAIN", "a.csv", [BUY, BUY])
    load_all(conn, data.root)
    assert row_counts(conn)["fact_activity"] == 2


def test_footer_lines_are_ignored(conn, data):
    data.activity("MAIN", "a.csv", [BUY, ["", "", "", "", ""], ["", "", "", "", "", "For information only."]])
    load_all(conn, data.root)
    assert row_counts(conn)["raw_activity"] == 1 and row_counts(conn)["rejects"] == 0


def test_a_recommendation_is_frozen_when_first_seen(conn, data):
    rec = {"rec_id": "2026-12-07-SCHD-buy", "account": "MAIN", "symbol": "SCHD", "action": "buy", "size_cents": 5000}
    data.audit("2026-12-07", [rec])
    data.audit("2026-12-14", [{**rec, "size_cents": 9000}])
    load_all(conn, data.root)
    rows = conn.execute("SELECT audit_day, size_cents FROM recommendations").fetchall()
    assert [tuple(r) for r in rows] == [("2026-12-07", 5000)]


def test_real_account_numbers_are_refused(conn, data):
    data.table("accounts.csv", ["account_id", "name", "kind"], [["123456789", "Main", "self"]])
    with pytest.raises(ValueError, match="nickname"):
        load_all(conn, data.root)


def test_a_failed_load_leaves_nothing_behind(conn, data):
    data.activity("MAIN", "a.csv", [BUY])
    data.activity("UNKNOWN", "b.csv", [BUY])  # not in accounts.csv
    with pytest.raises(sqlite3.IntegrityError):
        load_all(conn, data.root)
    assert sum(row_counts(conn).values()) == 0
