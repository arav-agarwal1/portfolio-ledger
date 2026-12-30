import csv
import json

import pytest

from ledger.db import connect

HEADER = ["Activity Date", "Instrument", "Trans Code", "Quantity", "Amount"]


class DataFolder:
    """Builds a small data folder one file at a time."""

    def __init__(self, root):
        self.root = root
        self.table("accounts.csv", ["account_id", "name", "kind"],
                   [["MAIN", "Main", "self"], ["SLEEVE", "Sleeve", "agentic"]])

    def table(self, name, header, rows):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="") as f:
            csv.writer(f).writerows([header, *rows])

    def activity(self, account, name, rows):
        self.table(f"activity/{account}/{name}", [*HEADER, "Time (UTC)"], rows)

    def prices(self, closes):
        """closes: {symbol: {day: close}}, with adj_close equal to close."""
        self.table("prices/p.csv", ["symbol", "day", "close", "adj_close"],
                   [[s, d, c, c] for s, days in closes.items() for d, c in days.items()])

    def audit(self, day, recs, issued_at=None):
        path = self.root / "audits" / f"{day}.txt"
        path.parent.mkdir(exist_ok=True)
        block = json.dumps({"audit_day": day, "recs": recs, "prior_status": []})
        issued = f"ISSUED_AT {issued_at}\n" if issued_at else ""
        path.write_text(f"Weekly audit\n\n{issued}BEGIN_RECS_JSON\n{block}\nEND_RECS_JSON\n")


@pytest.fixture
def data(tmp_path):
    return DataFolder(tmp_path)


@pytest.fixture
def conn():
    c = connect(":memory:")
    yield c
    c.close()
