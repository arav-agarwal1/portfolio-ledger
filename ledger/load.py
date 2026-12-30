"""Load a data folder into the database. Safe to run any number of times.

    <data>/accounts.csv             account_id,name,kind
    <data>/themes.csv               symbol,theme,effective_day
    <data>/activity/<ACCOUNT>/*.csv broker activity exports
    <data>/positions/*.csv          snapshot_day,account_id,symbol,quantity,loaded_at
    <data>/prices/*.csv             symbol,day,close,adj_close
    <data>/audits/*.txt             weekly audits ending in a RECS_JSON block
"""
import csv
import hashlib
import json
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from .parse import Reject, parse_activity, scaled_int

ISSUED_AT = re.compile(r"^ISSUED_AT (\S+)$", re.MULTILINE)   # optional, UTC
RECS_BLOCK = re.compile(r"BEGIN_RECS_JSON\s*(.*?)\s*END_RECS_JSON", re.DOTALL)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def activity_key(account_id, activity, occurrence):
    """The same trade always gets the same key, whichever export it arrives in.

    Two genuinely identical fills on one day differ only by occurrence (1st, 2nd).
    This relies on an export containing whole days, which broker exports do.
    """
    parts = [account_id, *map(str, activity), str(occurrence)]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def load_accounts(conn, path):
    for r in read_csv(path):
        if re.search(r"\d{6,}", r["account_id"]):
            raise ValueError("account_id looks like a real account number; use a nickname such as MAIN")
        conn.execute(
            """INSERT INTO dim_account (account_id, name, kind) VALUES (?, ?, ?)
               ON CONFLICT (account_id) DO UPDATE SET name = excluded.name, kind = excluded.kind""",
            (r["account_id"], r["name"], r["kind"]))


def load_themes(conn, path):
    conn.execute("DELETE FROM theme_label")
    conn.executemany("INSERT INTO theme_label (symbol, theme, effective_day) VALUES (?, ?, ?)",
                     [(r["symbol"], r["theme"], r["effective_day"]) for r in read_csv(path)])


def is_footer(row):
    """Exports end with blank lines and a disclaimer; neither has a date or a code."""
    return not (row.get("Activity Date") or "").strip() and not (row.get("Trans Code") or "").strip()


def load_activity_file(conn, account_id, path):
    # Raw rows and rejects belong to one file, so reloading the file replaces them.
    for table in ("raw_activity", "rejects"):
        conn.execute(f"DELETE FROM {table} WHERE account_id = ? AND source_file = ?", (account_id, path.name))

    seen = Counter()
    for line_no, row in enumerate(read_csv(path), start=2):
        if is_footer(row):
            continue
        payload = json.dumps(row)
        conn.execute("INSERT INTO raw_activity VALUES (?, ?, ?, ?)", (account_id, path.name, line_no, payload))
        try:
            activity = parse_activity(row)
        except Reject as e:
            conn.execute("INSERT INTO rejects VALUES (?, ?, ?, ?, ?)",
                         (account_id, path.name, line_no, str(e), payload))
            continue
        seen[activity] += 1
        # The key is a hash of the content, so a conflict means "already loaded".
        conn.execute(
            """INSERT INTO fact_activity (activity_key, account_id, day, kind, symbol, qty_micro, amount_cents, traded_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (activity_key) DO NOTHING""",
            (activity_key(account_id, activity, seen[activity]), account_id, *activity,
             row.get("Time (UTC)") or None))


def load_positions(conn, path):
    for r in read_csv(path):
        qty = scaled_int(r["quantity"].strip(), 6)
        if qty is None:
            raise ValueError(f"{path.name}: bad quantity {r['quantity']!r} for {r['symbol']}")
        conn.execute(
            """INSERT INTO raw_positions (snapshot_day, account_id, symbol, qty_micro, loaded_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (snapshot_day, account_id, symbol, loaded_at) DO UPDATE SET qty_micro = excluded.qty_micro""",
            (r["snapshot_day"], r["account_id"], r["symbol"], qty, r["loaded_at"]))


def load_prices(conn, path):
    conn.executemany(
        """INSERT INTO fact_price_daily (symbol, day, close_cents, adj_close) VALUES (?, ?, ?, ?)
           ON CONFLICT (symbol, day) DO UPDATE
           SET close_cents = excluded.close_cents, adj_close = excluded.adj_close""",
        [(r["symbol"], r["day"],
          int((Decimal(r["close"]) * 100).quantize(Decimal(1), ROUND_HALF_UP)),
          float(r["adj_close"])) for r in read_csv(path)])


def load_audit(conn, path):
    text = path.read_text(encoding="utf-8-sig")
    match, issued = RECS_BLOCK.search(text), ISSUED_AT.search(text)
    if match is None:
        raise ValueError(f"{path.name}: no RECS_JSON block")
    audit = json.loads(match.group(1))
    conn.execute("DELETE FROM current_advice")  # files load in date order, so the newest audit wins
    for r in audit["recs"]:
        # A rec is judged as it was first written, so a later edit must not replace it.
        # A carried-over rec keeps its first audit_day because files load in date order.
        conn.execute(
            """INSERT INTO recommendations (rec_id, audit_day, account_id, symbol, action, size_cents, issued_at)
               VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (rec_id) DO NOTHING""",
            (r["rec_id"], audit["audit_day"], r["account"], r["symbol"], r["action"], r.get("size_cents"),
             issued and issued.group(1)))
        conn.execute("INSERT INTO current_advice VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (r["rec_id"], audit["audit_day"], r["account"], r["symbol"], r["action"],
                      r.get("size_cents"), r.get("reason", "")))


def load_all(conn, data):
    """Everything lands in one transaction: a bad file leaves the database as it was."""
    with conn:
        load_accounts(conn, data / "accounts.csv")
        if (data / "themes.csv").exists():
            load_themes(conn, data / "themes.csv")
        for folder in sorted(p for p in (data / "activity").glob("*") if p.is_dir()):
            for path in sorted(folder.glob("*.csv")):
                load_activity_file(conn, folder.name, path)
        for path in sorted((data / "positions").glob("*.csv")):
            load_positions(conn, path)
        for path in sorted((data / "prices").glob("*.csv")):
            load_prices(conn, path)
        for path in sorted((data / "audits").glob("*.txt")):
            load_audit(conn, path)


TABLES = ("raw_activity", "rejects", "fact_activity", "raw_positions", "fact_price_daily", "recommendations")


def row_counts(conn):
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
