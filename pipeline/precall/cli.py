import argparse
import multiprocessing
import sys


def main():
    # Linux would copy this process, and a copy made while Polars' threads are busy waits for them forever.
    multiprocessing.set_start_method("spawn", force=True)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="precall")
    sub = parser.add_subparsers(dest="command", required=True)
    step = sub.add_parser("ingest", help="download and check NHTSA's files")
    step.add_argument("--only", nargs="*", choices=["complaints", "recalls", "investigations", "bulletins"])
    sub.add_parser("build", help="build and test the tables with dbt")
    sub.add_parser("facts", help="write the counts the site may quote to evidence/")
    sub.add_parser("forecast", help="freeze this week's lists in the public record and settle old ones")
    make = sub.add_parser("site", help="everything after the tables: vectors, cases, names, this week's forecast, the site's files")
    make.add_argument("--steps", nargs="*", default=["encode", "assign", "name", "forecast", "cars", "watchlist", "field"])
    sub.add_parser("verify", help="check that no published forecast was changed")
    sub.add_parser("check", help="run every test group at once")
    args = parser.parse_args()
    if args.command == "ingest":
        from . import ingest
        ingest.run(only=args.only)
        if not args.only or "complaints" in args.only:
            from . import snapshot
            print(snapshot.update())
    if args.command == "build":
        from . import warehouse
        warehouse.build()
    if args.command == "facts":
        from . import facts
        facts.write()
    if args.command == "forecast":
        import datetime as dt

        from . import forecast, ledger
        today, db = dt.date.today(), forecast.connect()
        print("issued:", ledger.issue(today, db=db), "| settled:", ledger.settle(today, db=db))
    if args.command == "site":
        from . import site
        site.run(args.steps)
    if args.command in ("forecast", "verify"):
        from . import ledger
        print(f"{ledger.verify()} files match the ledger")
    if args.command == "check":
        from . import check
        sys.exit(check.run())


if __name__ == "__main__":
    main()
