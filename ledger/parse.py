"""Turn one row of a brokerage activity export into a clean record, or say why not."""
import datetime as dt
from typing import NamedTuple, Optional

# Broker transaction code -> what it means for the ledger. Anything not listed is
# rejected with a reason, so an unknown code is visible instead of silently dropped.
KINDS = {
    "Buy": "buy",
    "Sell": "sell",
    "SPL": "split",
    "CDIV": "dividend",
    "INT": "interest",
    "SLIP": "interest",
    "GOLD": "fee",
    "DFEE": "fee",
    "DTAX": "fee",
    "ACH": "transfer",
    "RTP": "transfer",
    "ITRF": "transfer",
}
NEEDS_SHARES = {"buy", "sell", "split"}
NEEDS_SYMBOL = NEEDS_SHARES | {"dividend"}


class Reject(ValueError):
    """The row can't be used. The message is stored in the rejects table."""


class Activity(NamedTuple):
    day: str
    kind: str
    symbol: Optional[str]
    qty_micro: int
    amount_cents: int


def scaled_int(text, places):
    """'12.5' with places=2 -> 1250. Works on the digits, so no float rounding."""
    if text in ("", "."):
        return None
    whole, dot, frac = text.partition(".")
    whole = whole or "0"
    digits_ok = whole.isascii() and whole.isdigit() and (not dot or (frac.isascii() and frac.isdigit()))
    if not digits_ok or len(frac) > places:
        return None
    return int(whole) * 10**places + int(frac.ljust(places, "0"))


def parse_money(text):
    """'($1,234.50)' -> -123450. None if malformed."""
    s = text.strip()
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1]
    elif s.startswith("-"):
        negative, s = True, s[1:]
    cents = scaled_int(s.replace("$", "").replace(",", ""), 2)
    if cents is None:
        return None
    return -cents if negative else cents


def parse_day(text):
    """'12/3/2026' -> '2026-12-03'. None if it isn't a real date."""
    try:
        return dt.datetime.strptime(text.strip(), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return None


def parse_activity(row):
    code = (row.get("Trans Code") or "").strip()
    kind = KINDS.get(code)
    if kind is None:
        raise Reject(f"unsupported code: {code or '(blank)'}")

    day = parse_day(row.get("Activity Date") or "")
    if day is None:
        raise Reject("bad date")

    symbol = (row.get("Instrument") or "").strip().upper() or None
    if kind in NEEDS_SYMBOL and symbol is None:
        raise Reject("missing symbol")

    qty = 0
    if kind in NEEDS_SHARES:
        qty = scaled_int((row.get("Quantity") or "").strip().replace(",", ""), 6)
        if not qty:
            raise Reject("bad quantity")

    amount_text = row.get("Amount") or ""
    if kind == "split" and not amount_text.strip():
        amount = 0
    else:
        amount = parse_money(amount_text)
        if amount is None:
            raise Reject("bad amount")
    if (kind == "buy" and amount > 0) or (kind == "sell" and amount < 0):
        raise Reject("amount has the wrong sign")

    return Activity(day, kind, symbol if kind in NEEDS_SYMBOL else None, qty, amount)
