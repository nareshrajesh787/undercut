#!/usr/bin/env python3
"""Fail if a change modifies, deletes or renames an existing forecast file (SPEC §9.3).

Usage: forecast_append_only.py --base <rev> --head <rev>. Only added files under
`forecasts/` are allowed. Exit 0 when the change is append-only, 1 otherwise.
"""

from __future__ import annotations

import argparse
import subprocess
import sys


def violations(base: str, head: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-status", "-M", "--no-ext-diff", base, head, "--", "forecasts"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    bad = []
    for line in out.splitlines():
        status = line.split("\t", 1)[0]
        if not status.startswith("A"):
            bad.append(line)
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", required=True)
    args = ap.parse_args()
    bad = violations(args.base, args.head)
    for line in bad:
        sys.stderr.write(f"forecast files are append-only; not allowed: {line}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
