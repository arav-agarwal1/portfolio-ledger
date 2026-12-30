from ledger import dashboard, demo
from ledger.build import build
from ledger.load import load_all, row_counts
from ledger.prices import undo_splits
from ledger.report import collect, scorecard


def test_demo_runs_end_to_end_and_finds_the_planted_problem(conn, tmp_path):
    demo.write_demo(tmp_path)
    load_all(conn, tmp_path)
    before = row_counts(conn)
    load_all(conn, tmp_path)
    assert row_counts(conn) == before
    build(conn)
    r = collect(conn, "SPY")

    # The gifted share is the only difference: splits, fractions and overlaps all reconcile.
    assert [(d["account_id"], d["symbol"], d["broker_micro"] - d["ledger_micro"])
            for d in r["differences"]] == [("MAIN", "HLTQ", 1_000_000)]
    total = r["series"]["ALL"]["value"][-1]
    assert total == r["series"]["MAIN"]["value"][-1] + r["series"]["SLEEVE"]["value"][-1]

    page = tmp_path / "d.html"
    dashboard.write(r, page)
    assert "__RESULTS__" not in page.read_text()


def test_scorecard_skips_advice_too_recent_to_judge():
    rows = [{"horizon": 5, "followed": 1, "edge_pct": e} for e in (2.0, -1.0, None)]
    assert scorecard(rows) == [{"horizon": 5, "followed": True, "n": 2, "hit_pct": 50, "avg_edge_pct": 0.5}]


def test_undo_splits_restores_the_price_people_paid():
    yahoo = [("d1", 100.0, 99.0, 0), ("d2", 101.0, 100.0, 4.0), ("d3", 102.0, 102.0, 0)]
    assert undo_splits(yahoo) == [("d1", 400.0, 99.0), ("d2", 101.0, 100.0), ("d3", 102.0, 102.0)]
