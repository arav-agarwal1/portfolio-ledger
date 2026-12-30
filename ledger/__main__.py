"""python -m ledger demo | run | prices"""
import argparse
import datetime as dt
import shutil
from pathlib import Path

from . import dashboard, demo, prices
from .build import build
from .db import ROOT, connect
from .load import load_all, row_counts
from .report import collect, print_report


def run(data, benchmark, synthetic=False):
    conn = connect(data / "ledger.db")
    load_all(conn, data)
    print("Loaded:", ", ".join(f"{n} {t}" for t, n in row_counts(conn).items()))
    build(conn, benchmark)
    results = {**collect(conn, benchmark), "synthetic": synthetic}
    conn.close()
    print_report(results)
    page = data / "dashboard.html"
    dashboard.write(results, page)
    print(f"\nDashboard: {page}")


def main():
    parser = argparse.ArgumentParser(prog="python -m ledger", description="Portfolio ledger and advice scorecard")
    parser.add_argument("--benchmark", default="SPY")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="generate synthetic data and run on it")
    for name, text in (("run", "load a data folder, rebuild, and report"),
                       ("prices", "download daily closes for every symbol traded")):
        commands.add_parser(name, help=text).add_argument("--data", type=Path, default=ROOT / "data")
    args = parser.parse_args()

    if args.command == "demo":
        folder = ROOT / "build" / "demo"
        shutil.rmtree(folder, ignore_errors=True)
        demo.write_demo(folder)
        run(folder, args.benchmark, synthetic=True)
    elif args.command == "run":
        run(args.data, args.benchmark)
    else:
        prices.download(args.data, args.benchmark, dt.date.today())


if __name__ == "__main__":
    main()
