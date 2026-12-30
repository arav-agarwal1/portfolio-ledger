import pytest

from ledger.parse import Activity, Reject, parse_activity, parse_money


def row(day="12/3/2026", symbol="SCHD", code="Buy", qty="2", amount="($56.00)"):
    return {"Activity Date": day, "Instrument": symbol, "Trans Code": code,
            "Quantity": qty, "Amount": amount}


@pytest.mark.parametrize("given, want", [
    (row(), Activity("2026-12-03", "buy", "SCHD", 2_000_000, -5600)),
    (row(code="Sell", qty="1", amount="$1,180.00"), Activity("2026-12-03", "sell", "SCHD", 1_000_000, 118000)),
    (row(qty="0.123456", amount="($3.46)"), Activity("2026-12-03", "buy", "SCHD", 123_456, -346)),
    (row(code="CDIV", qty="", amount="$4.12"), Activity("2026-12-03", "dividend", "SCHD", 0, 412)),
    (row(code="ACH", symbol="", qty="", amount="$200.00"), Activity("2026-12-03", "transfer", None, 0, 20000)),
    (row(code="ACH", symbol="", qty="", amount="($50.00)"), Activity("2026-12-03", "transfer", None, 0, -5000)),
    (row(code="SPL", qty="3", amount=""), Activity("2026-12-03", "split", "SCHD", 3_000_000, 0)),
    (row(day=" 1/4/2026 ", symbol=" schd ", code=" Buy ", qty=" 4 ", amount=" ($112) "),
     Activity("2026-01-04", "buy", "SCHD", 4_000_000, -11200)),
])
def test_good_rows(given, want):
    assert parse_activity(given) == want


@pytest.mark.parametrize("given, reason", [
    (row(code="REC"), "unsupported code: REC"),
    (row(day="2026-12-03"), "bad date"),
    (row(day="2/30/2026"), "bad date"),
    (row(symbol=""), "missing symbol"),
    (row(qty="0"), "bad quantity"),
    (row(qty="1.2345678"), "bad quantity"),
    (row(amount=""), "bad amount"),
    (row(amount="($56.001)"), "bad amount"),
    (row(amount="$56.00"), "wrong sign"),
])
def test_rejected_rows_say_why(given, reason):
    with pytest.raises(Reject, match=reason):
        parse_activity(given)


def test_money_is_exact():
    assert int(float("19.99") * 100) == 1998  # the bug this parser avoids
    assert parse_money("$19.99") == 1999
