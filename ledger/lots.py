"""First in, first out: the oldest shares are sold first."""
from collections import deque
from typing import NamedTuple


class Oversold(ValueError):
    """More shares were sold than the ledger ever saw bought."""


class Trade(NamedTuple):
    key: str
    kind: str          # buy, sell or split
    qty_micro: int     # for a split: the extra shares received
    amount_cents: int  # always positive


class Match(NamedTuple):
    sell_key: str
    buy_key: str
    qty_micro: int
    cost_cents: int
    proceeds_cents: int


def fifo(trades):
    """Match sells to buys for one symbol in one account, in time order.

    Returns (matches, open_lots), where a lot is (buy_key, qty_micro, cost_cents).
    """
    lots = deque()
    matches = []
    for t in trades:
        if t.kind == "buy":
            lots.append([t.key, t.qty_micro, t.amount_cents])
        elif t.kind == "split":
            _split(lots, t.qty_micro)
        else:
            matches += _sell(lots, t)
    return matches, [tuple(lot) for lot in lots]


def _sell(lots, t):
    shares, proceeds = t.qty_micro, t.amount_cents
    while shares > 0:
        if not lots:
            raise Oversold(f"sold {shares / 1e6:g} more shares than were bought")
        lot = lots[0]
        take = min(shares, lot[1])
        # Take a share of what's left, then subtract it. Rounding can move a cent
        # between pieces, but the pieces always add back up to the original.
        cost = lot[2] * take // lot[1]
        got = proceeds * take // shares
        yield Match(t.key, lot[0], take, cost, got)
        lot[1] -= take
        lot[2] -= cost
        shares -= take
        proceeds -= got
        if lot[1] == 0:
            lots.popleft()


def _split(lots, extra):
    """Spread the new shares over the open lots. Cost doesn't change."""
    held = sum(lot[1] for lot in lots)
    if held == 0:
        raise Oversold("split on a symbol with no shares")
    for lot in lots:
        add = extra * lot[1] // held
        held -= lot[1]
        extra -= add
        lot[1] += add
