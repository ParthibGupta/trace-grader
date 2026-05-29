"""
pipeline/batch_runner.py — Run the TRACE pipeline over the 60-submission subset
and write results into outputs/results.xlsx (Subset60 sheet).

Columns in Subset60 (1-indexed):
  A student_id
  B submission_id   ← matches data/submission_subset/<id>.md
  C tutor_grade
  D tutor_comment
  E pipeline_grade        ← written here
  F pipeline_feedback     ← written here (strengths + feedback with lecture refs)
  G pipeline_decision     ← written here (AUTO_GRADE | HUMAN_REVIEW)
  H pipeline_reason       ← written here (routing reason — useful when HUMAN_REVIEW)

Resumable: rows that already have a value in column E are skipped unless --force
is passed. The workbook is saved after every submission so a crash mid-run does
not lose progress.

Usage:
    python pipeline/batch_runner.py                  # run all unfilled rows
    python pipeline/batch_runner.py --limit 5        # smoke test the first 5
    python pipeline/batch_runner.py --force          # re-run rows that already
                                                     #   have output
    python pipeline/batch_runner.py --only 268248    # run one submission_id
"""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import OUTPUTS_DIR, ROOT
from pipeline.runner import run_pipeline

SHEET_NAME = "Subset60"
RESULTS_XLSX = OUTPUTS_DIR / "results.xlsx"
SUBSET_DIR = ROOT / "data" / "submission_subset"

COL_SUBMISSION_ID = 2   # B
COL_PIPELINE_GRADE = 5  # E
COL_PIPELINE_FEEDBACK = 6  # F
COL_PIPELINE_DECISION = 7  # G
COL_PIPELINE_REASON = 8  # H

HEADER_ROW = 1


def _ensure_headers(ws) -> None:
    """Set headers for the new columns if not present (idempotent)."""
    headers = {
        COL_PIPELINE_GRADE: "Pipeline_Grade",
        COL_PIPELINE_FEEDBACK: "Pipeline_Feedback",
        COL_PIPELINE_DECISION: "Pipeline_Decision",
        COL_PIPELINE_REASON: "Pipeline_Reason",
    }
    for col, value in headers.items():
        cell = ws.cell(row=HEADER_ROW, column=col)
        if not cell.value:
            cell.value = value


def _extract_outputs(payload: dict) -> tuple[float | str, str, str, str]:
    """Pull the four cell values out of the pipeline payload."""
    result = payload.get("result", {})
    grades = result.get("grades", {})
    feedback = result.get("feedback", {})
    routing = result.get("routing", {})

    total = grades.get("total", {})
    grade_val = total.get("score", "")

    strengths = (feedback.get("strengths") or "").strip()
    # The agent3 schema emits a single "feedback" prose field with lecture
    # references inline. Older runs may emit "improvements" / "actionable_advice"
    # / "lecture_references" — fall back to those if "feedback" is empty.
    main = (feedback.get("feedback") or "").strip()
    if not main:
        parts = [
            feedback.get("improvements", ""),
            feedback.get("actionable_advice", ""),
            feedback.get("lecture_references", ""),
        ]
        main = "\n".join(p.strip() for p in parts if p and p.strip())

    feedback_text = "\n\n".join(p for p in (f"Strengths: {strengths}" if strengths else "", main) if p)

    decision = routing.get("decision", "")
    reason = routing.get("reason", "")
    return grade_val, feedback_text, decision, reason


def _row_is_filled(ws, row_idx: int) -> bool:
    return ws.cell(row=row_idx, column=COL_PIPELINE_GRADE).value not in (None, "")


def run(limit: int | None, force: bool, only: str | None) -> None:
    if not RESULTS_XLSX.exists():
        print(f"ERROR: workbook not found at {RESULTS_XLSX}")
        sys.exit(1)

    # openpyxl will fail if Excel has the file locked (lock file ~$results.xlsx
    # in the same folder). Detect early and tell the user.
    lock = RESULTS_XLSX.with_name("~$" + RESULTS_XLSX.name)
    if lock.exists():
        print(
            f"WARNING: {lock.name} exists — results.xlsx looks open in Excel.\n"
            f"Close Excel before running so the script can save."
        )
        sys.exit(1)

    wb = openpyxl.load_workbook(RESULTS_XLSX)
    if SHEET_NAME not in wb.sheetnames:
        print(f"ERROR: sheet '{SHEET_NAME}' not in workbook (have: {wb.sheetnames})")
        sys.exit(1)
    ws = wb[SHEET_NAME]
    _ensure_headers(ws)

    targets: list[tuple[int, str]] = []
    for row_idx in range(HEADER_ROW + 1, ws.max_row + 1):
        sid_cell = ws.cell(row=row_idx, column=COL_SUBMISSION_ID).value
        if sid_cell is None or str(sid_cell).strip() == "":
            continue
        sid = str(sid_cell).strip()
        if only and sid != only:
            continue
        if not force and _row_is_filled(ws, row_idx):
            continue
        targets.append((row_idx, sid))

    if limit is not None:
        targets = targets[:limit]

    if not targets:
        print("Nothing to do — all matching rows already have pipeline output (use --force to redo).")
        return

    print(f"Planning to grade {len(targets)} submission(s).")

    ok = 0
    failed: list[tuple[str, str]] = []

    for i, (row_idx, sid) in enumerate(targets, start=1):
        submission_path = SUBSET_DIR / f"{sid}.md"
        print(f"\n[{i}/{len(targets)}] row={row_idx}  id={sid}  file={submission_path.name}")

        if not submission_path.is_file():
            msg = f"submission file not found: {submission_path}"
            print(f"  SKIP — {msg}")
            failed.append((sid, msg))
            continue

        try:
            payload = run_pipeline(submission_path)
        except Exception as e:
            tb = traceback.format_exc()
            print(f"  FAILED — {e}\n{tb}")
            failed.append((sid, str(e)))
            continue

        grade_val, feedback_text, decision, reason = _extract_outputs(payload)
        ws.cell(row=row_idx, column=COL_PIPELINE_GRADE).value = grade_val
        ws.cell(row=row_idx, column=COL_PIPELINE_FEEDBACK).value = feedback_text
        ws.cell(row=row_idx, column=COL_PIPELINE_DECISION).value = decision
        ws.cell(row=row_idx, column=COL_PIPELINE_REASON).value = reason

        try:
            wb.save(RESULTS_XLSX)
        except PermissionError:
            print(
                f"  ERROR: cannot save {RESULTS_XLSX} — is it open in Excel?\n"
                f"  Close it and re-run; this row will be picked up on resume."
            )
            sys.exit(1)
        ok += 1
        print(f"  OK — grade={grade_val} decision={decision}")

    print("\n" + "=" * 60)
    print(f"DONE — {ok} succeeded, {len(failed)} failed")
    for sid, msg in failed:
        print(f"  {sid}: {msg}")


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1] if __doc__ else None)
    p.add_argument("--limit", type=int, default=None, help="Only process the first N unfilled rows.")
    p.add_argument("--force", action="store_true", help="Re-run rows that already have pipeline output.")
    p.add_argument("--only", type=str, default=None, help="Run a single submission_id (column B).")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run(limit=args.limit, force=args.force, only=args.only)
