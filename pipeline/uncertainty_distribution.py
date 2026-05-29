"""
pipeline/uncertainty_distribution.py — Distribution of hedge density and
retraction counts across the 53-submission evaluation set.

Evaluation set = rows in outputs/results.xlsx::Subset60 with a Pipeline_Grade
populated (53 submissions). For each submission, reads {sid}_result.json and
extracts uncertainty_analysis.hedge_density and uncertainty_analysis.retraction_count
(the final trace-level values used for routing).

Outputs:
  * Summary statistics to stdout (n, mean, median, std, min, p25, p75, max)
  * outputs/uncertainty_distribution.png — matplotlib histogram figure (two panels)
  * outputs/uncertainty_distribution.csv with per-submission values
  * outputs/uncertainty_histogram_bins.csv with binned counts (for thesis plotting)

Usage:
    python pipeline/uncertainty_distribution.py
"""
from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from pathlib import Path

import openpyxl
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import OUTPUTS_DIR

SHEET_NAME = "Subset60"
RESULTS_XLSX = OUTPUTS_DIR / "results.xlsx"
COL_SID = 2       # B
COL_PIPELINE = 5  # E
ROW_FIRST = 2
ROW_LAST = 60


def graded_submission_ids() -> list[str]:
    wb = openpyxl.load_workbook(RESULTS_XLSX, data_only=True)
    ws = wb[SHEET_NAME]
    ids: list[str] = []
    for r in range(ROW_FIRST, ROW_LAST + 1):
        sid = ws.cell(r, COL_SID).value
        grade = ws.cell(r, COL_PIPELINE).value
        if sid is None or grade is None or grade == "":
            continue
        ids.append(str(sid))
    return ids


def load_uncertainty(sid: str) -> tuple[float, int] | None:
    path = OUTPUTS_DIR / f"{sid}_result.json"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    ua = data.get("result", {}).get("uncertainty_analysis") or data.get("uncertainty_analysis")
    if ua is None:
        return None
    hd = ua.get("hedge_density")
    rc = ua.get("retraction_count")
    if hd is None or rc is None:
        return None
    return float(hd), int(rc)


def summarise(name: str, values: list[float]) -> dict:
    values_sorted = sorted(values)
    n = len(values_sorted)
    mean = statistics.fmean(values_sorted)
    median = statistics.median(values_sorted)
    stdev = statistics.stdev(values_sorted) if n > 1 else 0.0
    p25 = values_sorted[max(0, math.ceil(0.25 * n) - 1)]
    p75 = values_sorted[max(0, math.ceil(0.75 * n) - 1)]
    return {
        "name": name,
        "n": n,
        "mean": mean,
        "median": median,
        "stdev": stdev,
        "min": values_sorted[0],
        "p25": p25,
        "p75": p75,
        "max": values_sorted[-1],
    }


def print_summary(s: dict, fmt: str = "{:.3f}") -> None:
    print(f"  n      = {s['n']}")
    print(f"  mean   = {fmt.format(s['mean'])}")
    print(f"  median = {fmt.format(s['median'])}")
    print(f"  stdev  = {fmt.format(s['stdev'])}")
    print(f"  min    = {fmt.format(s['min'])}")
    print(f"  p25    = {fmt.format(s['p25'])}")
    print(f"  p75    = {fmt.format(s['p75'])}")
    print(f"  max    = {fmt.format(s['max'])}")


def bin_floats(values: list[float], bin_edges: list[float]) -> list[tuple[str, int]]:
    counts = [0] * (len(bin_edges) - 1)
    for v in values:
        for i in range(len(bin_edges) - 1):
            lo, hi = bin_edges[i], bin_edges[i + 1]
            last = i == len(bin_edges) - 2
            if (lo <= v <= hi) if last else (lo <= v < hi):
                counts[i] += 1
                break
    out: list[tuple[str, int]] = []
    for i, c in enumerate(counts):
        lo, hi = bin_edges[i], bin_edges[i + 1]
        label = f"[{lo:.2f}, {hi:.2f})" if i < len(counts) - 1 else f"[{lo:.2f}, {hi:.2f}]"
        out.append((label, c))
        print(f"  {label:>14} | {c}")
    return out


def bin_ints(values: list[int]) -> list[tuple[int, int]]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    counts = [0] * (hi - lo + 1)
    for v in values:
        counts[v - lo] += 1
    out: list[tuple[int, int]] = []
    for i, c in enumerate(counts):
        k = lo + i
        out.append((k, c))
        print(f"  {k:>4} | {c}")
    return out


def plot_histograms(hedge_densities: list[float], retraction_counts: list[int],
                    hd_edges: list[float], s_hd: dict, s_rc: dict, out_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))

    ax = axes[0]
    ax.hist(hedge_densities, bins=hd_edges, edgecolor="black", color="#4C72B0", alpha=0.85)
    ax.axvline(s_hd["mean"], color="#C44E52", linestyle="--", linewidth=1.2,
               label=f"mean = {s_hd['mean']:.3f}")
    ax.axvline(s_hd["median"], color="#55A868", linestyle=":", linewidth=1.4,
               label=f"median = {s_hd['median']:.3f}")
    ax.set_xlabel("Hedge density (hedges / sentence)")
    ax.set_ylabel("Number of submissions")
    ax.set_title(f"Hedge density distribution (n = {s_hd['n']})")
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    ax = axes[1]
    rc_max = max(retraction_counts)
    rc_edges = [k - 0.5 for k in range(rc_max + 2)]
    ax.hist(retraction_counts, bins=rc_edges, edgecolor="black", color="#DD8452", alpha=0.85)
    ax.set_xticks(range(rc_max + 1))
    ax.axvline(s_rc["mean"], color="#C44E52", linestyle="--", linewidth=1.2,
               label=f"mean = {s_rc['mean']:.2f}")
    ax.set_xlabel("Retraction count")
    ax.set_ylabel("Number of submissions")
    ax.set_title(f"Retraction count distribution (n = {s_rc['n']})")
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    fig.suptitle("Uncertainty signal distribution across 53-submission evaluation set",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    ids = graded_submission_ids()
    rows: list[tuple[str, float, int]] = []
    missing: list[str] = []
    for sid in ids:
        u = load_uncertainty(sid)
        if u is None:
            missing.append(sid)
            continue
        hd, rc = u
        rows.append((sid, hd, rc))

    print(f"Evaluation set: {len(ids)} graded submissions from {SHEET_NAME}")
    print(f"Submissions with uncertainty_analysis: {len(rows)}")
    if missing:
        print(f"Missing uncertainty data for: {missing}")
    print()

    hedge_densities = [hd for _, hd, _ in rows]
    retraction_counts = [rc for _, _, rc in rows]

    print("=" * 60)
    print("Hedge density (trace-level)")
    print("=" * 60)
    s_hd = summarise("hedge_density", hedge_densities)
    print_summary(s_hd, "{:.3f}")
    print()
    print("Bin counts (bin width = 0.05):")
    lo_edge = math.floor(min(hedge_densities) / 0.05) * 0.05
    hi_edge = math.ceil(max(hedge_densities) / 0.05) * 0.05
    n_bins = int(round((hi_edge - lo_edge) / 0.05))
    hd_edges = [round(lo_edge + 0.05 * i, 2) for i in range(n_bins + 1)]
    hd_bins = bin_floats(hedge_densities, hd_edges)
    print()

    print("=" * 60)
    print("Retraction count (trace-level)")
    print("=" * 60)
    s_rc = summarise("retraction_count", [float(x) for x in retraction_counts])
    print_summary(s_rc, "{:.2f}")
    print()
    print("Bin counts (integer):")
    rc_bins = bin_ints(retraction_counts)
    print()

    # ── Matplotlib histogram figure ───────────────────────────────────────────
    fig_path = OUTPUTS_DIR / "uncertainty_distribution.png"
    plot_histograms(hedge_densities, retraction_counts, hd_edges, s_hd, s_rc, fig_path)
    print(f"Wrote histogram figure to {fig_path}")

    # ── Write per-submission CSV ──────────────────────────────────────────────
    out_csv = OUTPUTS_DIR / "uncertainty_distribution.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["submission_id", "hedge_density", "retraction_count"])
        for sid, hd, rc in rows:
            w.writerow([sid, f"{hd:.3f}", rc])
    print(f"Wrote per-submission values to {out_csv}")

    # ── Write binned histogram CSV (for thesis plotting) ──────────────────────
    bins_csv = OUTPUTS_DIR / "uncertainty_histogram_bins.csv"
    with bins_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["variable", "bin", "count"])
        for label, c in hd_bins:
            w.writerow(["hedge_density", label, c])
        for k, c in rc_bins:
            w.writerow(["retraction_count", k, c])
    print(f"Wrote histogram bins to {bins_csv}")


if __name__ == "__main__":
    main()
