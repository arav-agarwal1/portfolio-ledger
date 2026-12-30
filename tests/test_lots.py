import random

import pytest

from ledger.lots import Match, Oversold, Trade, fifo

SHARE = 1_000_000


def buy(key, shares, cents):
    return Trade(key, "buy", int(shares * SHARE), cents)


def sell(key, shares, cents):
    return Trade(key, "sell", int(shares * SHARE), cents)


def test_a_sell_can_span_two_lots():
    matches, open_lots = fifo([buy("b1", 2, 20000), buy("b2", 2, 24000), sell("s1", 3, 39000)])
    assert matches == [Match("s1", "b1", 2 * SHARE, 20000, 26000), Match("s1", "b2", SHARE, 12000, 13000)]
    assert open_lots == [("b2", SHARE, 12000)]


def test_split_keeps_cost_and_spreads_shares():
    _, open_lots = fifo([buy("b1", 1, 40000), buy("b2", 3, 90000), Trade("x", "split", 12 * SHARE, 0)])
    assert open_lots == [("b1", 4 * SHARE, 40000), ("b2", 12 * SHARE, 90000)]


def test_overselling_is_an_error_not_a_guess():
    with pytest.raises(Oversold):
        fifo([buy("b1", 1, 10000), sell("s1", 1.5, 16000)])


def test_no_cent_is_ever_created_or_lost():
    rng = random.Random(7)
    for _ in range(300):
        trades, held, bought, sold = [], 0, 0, 0
        for i in range(12):
            if held and rng.random() < 0.5:
                qty, cents = rng.randint(1, held), rng.randint(1, 99999)
                trades.append(Trade(f"s{i}", "sell", qty, cents))
                held, sold = held - qty, sold + cents
            else:
                qty, cents = rng.randint(1, 5 * SHARE), rng.randint(1, 99999)
                trades.append(Trade(f"b{i}", "buy", qty, cents))
                held, bought = held + qty, bought + cents
        matches, open_lots = fifo(trades)
        assert sum(m.cost_cents for m in matches) + sum(lot[2] for lot in open_lots) == bought
        assert sum(m.proceeds_cents for m in matches) == sold
        assert sum(lot[1] for lot in open_lots) == held
