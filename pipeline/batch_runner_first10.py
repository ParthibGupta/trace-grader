"""
pipeline/batch_runner_first10.py — Run the TRACE pipeline on only the first 10
unfilled rows of the Subset60 sheet.

Thin wrapper around pipeline.batch_runner.run with limit=10. Useful for a
short pilot pass before kicking off the full subset.

Usage:
    python pipeline/batch_runner_first10.py            # first 10 unfilled rows
    python pipeline/batch_runner_first10.py --force    # first 10 rows, overwriting
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.batch_runner import run


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run the TRACE pipeline on the first 10 subset rows.")
    p.add_argument("--force", action="store_true", help="Re-run rows that already have pipeline output.")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run(limit=10, force=args.force, only=None)
