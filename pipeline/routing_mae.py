"""
pipeline/routing_mae.py — MAE breakdown by routing bucket.

For the 53-submission evaluation set (Subset60 rows with Pipeline_Grade), splits
submissions by the final routing decision (result.routing.decision) and computes
mean and standard deviation of absolute error against the tutor grade in each
bucket. Reports the MAE gap (HUMAN_REVIEW MAE − AUTO_GRADE MAE) as the principal
measure of routing informativeness.

Tutor grade source: Subset60 column C (A1_2_Score).
Pipeline grade source: Subset60 column E (Pipeline_Grade), confirmed against
result.grades total in the per-submission JSON.

Outputs:
  * Per-bucket summary to stdout
  * outputs/routing_mae.csv with per-submission rows (sid, bucket, tutor,
    pipeline, abs_error)

Usage:
    python pipeline/routing_mae.py
"""
from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import OUTPUTS_DIR

SHEET_NAME = "Subset60"
RESULTS_XLSX = OUTPUTS_DIR / "results.xlsx"
COL_SID = 2
COL_TUTOR = 3
COL_PIPELINE = 5
ROW_FIRST = 2
ROW_LAST = 60


def load_rows() -> list[dict]:
    wb = openpyxl.load_workbook(RESULTS_XLSX, data_only=True)
    ws = wb[SHEET_NAME]
    out: list[dict] = []
    for r in range(ROW_FIRST, ROW_LAST + 1):
        sid = ws.cell(r, COL_SID).value
        tutor = ws.cell(r, COL_TUTOR).value
        pipeline = ws.cell(r, COL_PIPELINE).value
        if sid is None or pipeline is None or tutor is None:
            continue
        try:
            tutor_f = float(tutor)
            pipeline_f = float(pipeline)
        except (TypeError, ValueError):
            continue
        result_path = OUTPUTS_DIR / f"{sid}_result.json"
        if not result_path.exists():
            continue
        with result_path.open(encoding="utf-8") as f:
            data = json.load(f)
        routing = data["result"]["routing"]["decision"]
        unc_routing = data["result"]["uncertainty_analysis"]["routing"]
        out.append({
            "sid": str(sid),
            "tutor": tutor_f,
            "pipeline": pipeline_f,
            "abs_error": abs(pipeline_f - tutor_f),
            "signed_error": pipeline_f - tutor_f,
            "routing": routing,
            "uncertainty_routing": unc_routing,
        })
    return out


def bucket_stats(name: str, errors: list[float]) -> dict:
    n = len(errors)
    if n == 0:
        return {"name": name, "n": 0}
    mean = statistics.fmean(errors)
    stdev = statistics.stdev(errors) if n > 1 else 0.0
    median = statistics.median(errors)
    return {
        "name": name,
        "n": n,
        "mae": mean,
        "stdev": stdev,
        "median": median,
        "min": min(errors),
        "max": max(errors),
        "se_mean": stdev / math.sqrt(n) if n > 1 else 0.0,
    }


def print_bucket(s: dict) -> None:
    if s["n"] == 0:
        print(f"  {s['name']}: (empty)")
        return
    print(f"  {s['name']}: n={s['n']}")
    print(f"    MAE          = {s['mae']:.4f}")
    print(f"    stdev|err|   = {s['stdev']:.4f}")
    print(f"    SE of MAE    = {s['se_mean']:.4f}")
    print(f"    median |err| = {s['median']:.4f}")
    print(f"    min          = {s['min']:.4f}")
    print(f"    max          = {s['max']:.4f}")


def report(rows: list[dict], key: str, title: str) -> None:
    print("=" * 60)
    print(title)
    print("=" * 60)
    by_bucket: dict[str, list[float]] = {}
    for r in rows:
        by_bucket.setdefault(r[key], []).append(r["abs_error"])

    overall = bucket_stats("OVERALL", [r["abs_error"] for r in rows])
    print_bucket(overall)
    print()
    stats = {}
    for bucket, errs in sorted(by_bucket.items()):
        s = bucket_stats(bucket, errs)
        stats[bucket] = s
        print_bucket(s)
        print()
    if "AUTO_GRADE" in stats and "HUMAN_REVIEW" in stats:
        gap = stats["HUMAN_REVIEW"]["mae"] - stats["AUTO_GRADE"]["mae"]
        ratio = stats["HUMAN_REVIEW"]["mae"] / stats["AUTO_GRADE"]["mae"] if stats["AUTO_GRADE"]["mae"] > 0 else float("inf")
        # Welch SE for the gap
        se_gap = math.sqrt(stats["HUMAN_REVIEW"]["se_mean"] ** 2 + stats["AUTO_GRADE"]["se_mean"] ** 2)
        print(f"  MAE GAP (HUMAN_REVIEW - AUTO_GRADE) = {gap:+.4f}")
        print(f"  MAE ratio (HUMAN_REVIEW / AUTO_GRADE) = {ratio:.2f}x")
        print(f"  Approx SE of gap (Welch) = {se_gap:.4f}")
        print(f"  Approx 95% CI of gap = [{gap - 1.96 * se_gap:+.4f}, {gap + 1.96 * se_gap:+.4f}]")
    print()


def main() -> None:
    rows = load_rows()
    print(f"Loaded {len(rows)} graded submissions with routing data\n")

    report(rows, "routing", "Final routing decision (result.routing.decision)")
    report(rows, "uncertainty_routing", "Uncertainty-only routing (uncertainty_analysis.routing)")

    out_csv = OUTPUTS_DIR / "routing_mae.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["submission_id", "tutor", "pipeline", "abs_error",
                    "signed_error", "final_routing", "uncertainty_routing"])
        for r in rows:
            w.writerow([r["sid"], f"{r['tutor']:.3f}", f"{r['pipeline']:.3f}",
                        f"{r['abs_error']:.4f}", f"{r['signed_error']:+.4f}",
                        r["routing"], r["uncertainty_routing"]])
    print(f"Wrote per-submission MAE table to {out_csv}")


if __name__ == "__main__":
    main()
