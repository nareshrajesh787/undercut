"""Command line entry point. I/O orchestration lives here (CLAUDE.md conventions)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="undercut")
    sub = parser.add_subparsers(dest="command", required=True)
    data = sub.add_parser("data", help="build the Parquet lake from the pinned sources")
    data.add_argument("--root", type=Path, default=Path.cwd())
    ev = sub.add_parser("eval", help="run the backtest and write reports/ (SPEC §8)")
    ev.add_argument("--root", type=Path, default=Path.cwd())
    ev.add_argument(
        "--models",
        nargs="+",
        default=None,
        help="restrict lap models (dev only; skips hazard, era shift and summary)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if args.command == "data":
        from undercut.ingest.build import run

        tables = run(args.root)
        sys.stdout.write("".join(f"{n}: {len(t):,} rows\n" for n, t in tables.items()))
    elif args.command == "eval":
        from undercut.eval.run import run as run_eval
        from undercut.types import LAP_MODELS

        run_eval(args.root, models=tuple(args.models) if args.models else LAP_MODELS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
