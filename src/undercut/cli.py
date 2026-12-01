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
    fc = sub.add_parser("forecast", help="write a pre-registered forecast (SPEC §9.2)")
    fc.add_argument("season", type=int)
    fc.add_argument("round", type=int)
    fc.add_argument(
        "--dry-run", action="store_true", help="replay: label dry_run and never count it"
    )
    fc.add_argument("--root", type=Path, default=Path.cwd())
    fc.add_argument("--lake", type=Path, default=None, help="default ROOT/data/lake")
    sc = sub.add_parser("score", help="score a forecast against the race (SPEC §9.4)")
    sc.add_argument("season", type=int)
    sc.add_argument("round", type=int)
    sc.add_argument("--root", type=Path, default=Path.cwd())
    sc.add_argument("--lake", type=Path, default=None, help="default ROOT/data/lake")
    ex = sub.add_parser("export", help="golden parity cases or site-data/ (SPEC §10.2, §10.4)")
    ex.add_argument("what", choices=("golden", "site"))
    ex.add_argument("--root", type=Path, default=Path.cwd())
    ex.add_argument("--out", type=Path, default=None, help="default ROOT")
    ex.add_argument("--lake", type=Path, default=None, help="default ROOT/data/lake")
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
    elif args.command == "export":
        out = args.out if args.out is not None else args.root
        if args.what == "golden":
            from undercut.export import golden

            paths = golden.write(out)
        else:
            from undercut.eval.backtest import load_lake
            from undercut.export import site

            lake_dir = args.lake if args.lake is not None else args.root / "data" / "lake"
            paths = site.write(load_lake(lake_dir), args.root, out)
        sys.stdout.write("".join(f"{p}\n" for p in paths))
    elif args.command in ("forecast", "score"):
        return _forecast_or_score(args)
    return 0


def _forecast_or_score(args: argparse.Namespace) -> int:
    from undercut.eval.backtest import load_lake
    from undercut.forecast import build, io, score

    lake_dir = args.lake if args.lake is not None else args.root / "data" / "lake"
    lake = load_lake(lake_dir)
    repo = Path(__file__).resolve().parents[2]
    sha = build.git_sha(repo)
    row = build.race_row(lake, args.season, args.round)
    ck = int(row["circuit_key"])
    if args.command == "forecast":
        path = io.forecast_path(args.root, args.season, args.round, ck)
        if path.exists():
            sys.stderr.write(f"refusing to overwrite {path} (forecasts are append-only)\n")
            return 1
        obj = build.build_forecast(
            lake,
            args.season,
            args.round,
            dry_run=args.dry_run,
            code_sha=sha,
            data_release=build.data_release_id(lake_dir),
        )
        io.write_new(path, obj)
        sys.stdout.write(f"{path}\n")
        return 0
    fpath = io.forecast_path(args.root, args.season, args.round, ck)
    forecast, raw = io.read_forecast(fpath)
    spath = io.score_path(args.root, args.season, args.round, ck)
    if spath.exists():
        sys.stderr.write(f"refusing to overwrite {spath}\n")
        return 1
    io.write_new(spath, score.build_score(lake, forecast, raw, code_sha=sha))
    sys.stdout.write(f"{spath}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
