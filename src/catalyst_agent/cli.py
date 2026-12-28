"""Command line: `catalyst-agent run | bootstrap | format | page | mcp`."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date

from dotenv import load_dotenv


def _run(args) -> int:
    from .pipeline import RunOptions, run

    snap, changes, stats = run(RunOptions(
        tickers=args.tickers.split(",") if args.tickers else None, use_llm=not args.no_llm,
        today=date.fromisoformat(args.today) if args.today else None,
        write_outputs=not args.no_write, save_snapshot=not args.no_save))
    for k, v in stats.items():
        print(f"{k}: {v}")
    return 0


def _bootstrap(args) -> int:
    from .config import load_watchlist
    from .pipeline import make_http
    from .config import load_config
    from .resolve import bootstrap_sponsors, resolve, sec_map, write_sponsors

    companies = load_watchlist()
    if args.tickers:
        want = {t.upper() for t in args.tickers.split(",")}
        companies = [c for c in companies if c.ticker.upper() in want]
    http = make_http(load_config())
    for note in resolve(companies, sec_map(http)):
        print(note)
    data = bootstrap_sponsors(http, companies)
    p = write_sponsors(data)
    empty = sorted(t for t, v in data.items() if not v["accepted"])
    print(f"Wrote {p} ({len(data)} companies, {len(empty)} with no accepted sponsor: {', '.join(empty)})")
    return 0


def _mcp(args) -> int:
    from .mcp_server import main as serve

    serve()
    return 0


def _format(args) -> int:
    from pathlib import Path
    from .grouping import write_from_json
    counts = write_from_json(Path(args.calendar), Path(args.out))
    print(f"wrote {args.out}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


def _page(args) -> int:
    from pathlib import Path
    from .page import build

    stats = build(Path(args.calendar), Path(args.out), Path(args.updates) if args.updates else None)
    print(f"wrote {args.out}: " + ", ".join(f"{k} {v}" for k, v in stats.items()))
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(prog="catalyst-agent", description="Healthcare catalyst tracker")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="Fetch, extract, diff and write outputs")
    r.add_argument("--tickers", help="Comma-separated subset of the watchlist")
    r.add_argument("--no-llm", action="store_true", help="Skip extraction and summaries")
    r.add_argument("--today", help="Override the as-of date (YYYY-MM-DD)")
    r.add_argument("--no-write", action="store_true", help="Do not write outputs/")
    r.add_argument("--no-save", action="store_true", help="Do not save a snapshot")
    r.set_defaults(fn=_run)
    b = sub.add_parser("bootstrap", help="Resolve tickers and propose ClinicalTrials.gov sponsor names (sponsors.yaml)")
    b.add_argument("--tickers")
    b.set_defaults(fn=_bootstrap)
    f = sub.add_parser("format", help="Regroup an existing calendar.json by catalyst type (no fetching, no model calls)")
    f.add_argument("--calendar", default="outputs/calendar.json")
    f.add_argument("--out", default="outputs/catalysts_by_type.md")
    f.set_defaults(fn=_format)
    g = sub.add_parser("page", help="Build the web page with stock charts on ticker hover (fetches prices, no model calls)")
    g.add_argument("--calendar", default="outputs/calendar.json")
    g.add_argument("--updates", help="YAML list of later news to flag on the page (see updates.yaml)")
    g.add_argument("--out", default="outputs/page", help="Folder for index.html, catalysts.json and prices.json")
    g.set_defaults(fn=_page)
    m = sub.add_parser("mcp", help="Serve get_catalysts, get_changes and get_trial over stdio")
    m.set_defaults(fn=_mcp)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
