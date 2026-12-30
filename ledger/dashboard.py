"""Write the results into a single self-contained HTML page."""
import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("dashboard.html")


def write(results, path):
    # "</script>" inside the data would end the script block early.
    data = json.dumps(results).replace("<", "\\u003c")
    path.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__RESULTS__", data), encoding="utf-8")
