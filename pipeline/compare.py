"""
pipeline/compare.py — Compare the multi-agent pipeline vs the zero-shot Haiku
baseline against tutor grades.

Reads outputs/results.xlsx::Subset60, rows 2-44 (rows 45+ have no pipeline
grade yet). For each row that has tutor, pipeline, and baseline grades, computes
absolute error against the tutor grade and aggregates MAE, RMSE, mean signed
error (bias), and win counts.

Usage:
    python pipeline/compare.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import OUTPUTS_DIR

SHEET_NAME = "Subset60"
RESULTS_XLSX = OUTPUTS_DIR / "results.xlsx"

COL_SID = 2          # B
COL_TUTOR = 3        # C
COL_PIPELINE = 5     # E
COL_BASELINE = 10    # J

ROW_FIRST = 2
ROW_LAST = 60


def _to_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main() -> None:
    wb = openpyxl.load_workbook(RESULTS_XLSX, data_only=True)
    ws = wb[SHEET_NAME]

    rows: list[tuple[int, str, float, float, float]] = []
    skipped: list[tuple[int, str]] = []

    for r in range(ROW_FIRST, ROW_LAST + 1):
        sid = ws.cell(row=r, column=COL_SID).value
        tutor = _to_float(ws.cell(row=r, column=COL_TUTOR).value)
        pipe = _to_float(ws.cell(row=r, column=COL_PIPELINE).value)
        base = _to_float(ws.cell(row=r, column=COL_BASELINE).value)
        if tutor is None or pipe is None or base is None:
            missing = [name for name, v in (("tutor", tutor), ("pipeline", pipe), ("baseline", base)) if v is None]
            skipped.append((r, f"id={sid} missing={'+'.join(missing)}"))
            continue
        rows.append((r, str(sid), tutor, pipe, base))

    if not rows:
        print("No comparable rows found in range.")
        return

    n = len(rows)
    pipe_abs = [abs(p - t) for _, _, t, p, _ in rows]
    base_abs = [abs(b - t) for _, _, t, _, b in rows]
    pipe_sgn = [p - t for _, _, t, p, _ in rows]
    base_sgn = [b - t for _, _, t, _, b in rows]

    def mae(xs): return sum(xs) / len(xs)
    def rmse(xs): return math.sqrt(sum(x * x for x in xs) / len(xs))
    def mean(xs): return sum(xs) / len(xs)

    pipe_wins = sum(1 for pa, ba in zip(pipe_abs, base_abs) if pa < ba)
    base_wins = sum(1 for pa, ba in zip(pipe_abs, base_abs) if ba < pa)
    ties = n - pipe_wins - base_wins

    print("=" * 78)
    print(f"PIPELINE vs BASELINE — closeness to tutor grade  (rows {ROW_FIRST}-{ROW_LAST})")
    print("=" * 78)
    print(f"Comparable rows: {n}    Skipped (incomplete): {len(skipped)}")
    if skipped:
        for r, msg in skipped:
            print(f"  skip row {r}: {msg}")

    print()
    print(f"{'row':>4} {'sid':>8} {'tutor':>6} {'pipe':>6} {'base':>6} "
          f"{'|p-t|':>6} {'|b-t|':>6}  closer")
    print("-" * 78)
    for (r, sid, t, p, b), pa, ba in zip(rows, pipe_abs, base_abs):
        closer = "pipeline" if pa < ba else "baseline" if ba < pa else "tie"
        print(f"{r:>4} {sid:>8} {t:>6.2f} {p:>6.2f} {b:>6.2f} "
              f"{pa:>6.2f} {ba:>6.2f}  {closer}")

    print()
    print("AGGREGATE")
    print("-" * 78)
    print(f"{'metric':<32}{'pipeline':>14}{'baseline':>14}  winner")
    print(f"{'MAE (mean abs error)':<32}{mae(pipe_abs):>14.3f}{mae(base_abs):>14.3f}"
          f"  {'pipeline' if mae(pipe_abs) < mae(base_abs) else 'baseline'}")
    print(f"{'RMSE':<32}{rmse(pipe_abs):>14.3f}{rmse(base_abs):>14.3f}"
          f"  {'pipeline' if rmse(pipe_abs) < rmse(base_abs) else 'baseline'}")
    print(f"{'Mean signed error (bias)':<32}{mean(pipe_sgn):>+14.3f}{mean(base_sgn):>+14.3f}"
          f"  ({'+ = grades higher than tutor'})")
    print(f"{'Rows closer to tutor (wins)':<32}{pipe_wins:>14d}{base_wins:>14d}"
          f"  ({ties} tie(s))")

    print()
    overall = "PIPELINE" if mae(pipe_abs) < mae(base_abs) else "BASELINE"
    print(f"Lower MAE => closer to tutor on average. Winner: {overall}")


if __name__ == "__main__":
    main()
