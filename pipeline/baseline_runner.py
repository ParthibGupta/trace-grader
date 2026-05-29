"""
pipeline/baseline_runner.py — Zero-shot Haiku baseline for the TRACE pipeline.

Grades each submission with a single Claude Haiku call given only the rubric,
the assignment brief, and the submission text — no agent chain, no extended
thinking, no checklist/error scaffolding. Provides the baseline against which
the multi-agent pipeline's performance is compared.

Columns in Subset60:
  A student_id
  B submission_id          ← matches data/submission_subset/<id>.md
  C tutor_grade
  D tutor_comment
  E pipeline_grade
  F pipeline_feedback
  G pipeline_decision
  H pipeline_reason
  I tutor_capture_%
  J baseline_grade         ← written here
  K baseline_feedback      ← written here

Resumable: rows that already have a value in column J are skipped unless --force
is passed. The workbook is saved after every submission.

Usage:
    python pipeline/baseline_runner.py                  # run all unfilled rows
    python pipeline/baseline_runner.py --limit 1        # smoke test the first 1
    python pipeline/baseline_runner.py --force          # re-run filled rows
    python pipeline/baseline_runner.py --only 268248    # run one submission_id
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from pathlib import Path

import anthropic
import openpyxl

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import ANTHROPIC_API_KEY, BRIEF_TEXT, OUTPUTS_DIR, ROOT, RUBRIC_TEXT

SHEET_NAME = "Subset60"
RESULTS_XLSX = OUTPUTS_DIR / "results.xlsx"
SUBSET_DIR = ROOT / "data" / "submission_subset"

COL_SUBMISSION_ID = 2       # B
COL_BASELINE_GRADE = 10     # J
COL_BASELINE_FEEDBACK = 11  # K

HEADER_ROW = 1

BASELINE_MODEL = "claude-haiku-4-5-20251001"
MAX_TOKENS = 1024

_SYSTEM_PROMPT = """You are a tutor grading a student's Software Requirements Specification (SRS) submission.
Read the rubric and assignment brief, then assign a single overall grade out of 6 and write short feedback.

Rubric:
{rubric}

Assignment brief:
{brief}

Return ONLY a JSON object with this exact shape:
{{
  "grade": <float between 0 and 6>,
  "feedback": "<2-4 sentences of feedback for the student>"
}}
"""

_USER_PROMPT = "Student submission:\n\n{submission}\n\nGrade this submission and return the JSON object."


def _parse_json_response(text: str) -> dict:
    """Robust JSON extraction — direct parse, fenced block, then first {..} span."""
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass
    start, end = text.find("{"), text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    raise ValueError(f"Could not parse JSON from baseline response:\n{text[:500]}")


def grade_submission(client: anthropic.Anthropic, submission_text: str) -> tuple[float, str]:
    """Single Haiku call. Returns (grade, feedback)."""
    response = client.messages.create(
        model=BASELINE_MODEL,
        max_tokens=MAX_TOKENS,
        system=_SYSTEM_PROMPT.format(rubric=RUBRIC_TEXT, brief=BRIEF_TEXT),
        messages=[{"role": "user", "content": _USER_PROMPT.format(submission=submission_text)}],
    )
    text = "".join(b.text for b in response.content if b.type == "text")
    parsed = _parse_json_response(text)
    grade = float(parsed["grade"])
    feedback = str(parsed.get("feedback", "")).strip()
    return grade, feedback


def _ensure_headers(ws) -> None:
    headers = {
        COL_BASELINE_GRADE: "Baseline_Grade",
        COL_BASELINE_FEEDBACK: "Baseline_Feedback",
    }
    for col, value in headers.items():
        cell = ws.cell(row=HEADER_ROW, column=col)
        if not cell.value:
            cell.value = value


def _row_is_filled(ws, row_idx: int) -> bool:
    return ws.cell(row=row_idx, column=COL_BASELINE_GRADE).value not in (None, "")


def run(limit: int | None, force: bool, only: str | None) -> None:
    if not RESULTS_XLSX.exists():
        print(f"ERROR: workbook not found at {RESULTS_XLSX}")
        sys.exit(1)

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
        print("Nothing to do — all matching rows already have baseline output (use --force to redo).")
        return

    print(f"Planning to grade {len(targets)} submission(s) with baseline ({BASELINE_MODEL}).")

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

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

        submission_text = submission_path.read_text(encoding="utf-8")

        try:
            grade, feedback = grade_submission(client, submission_text)
        except Exception as e:
            tb = traceback.format_exc()
            print(f"  FAILED — {e}\n{tb}")
            failed.append((sid, str(e)))
            continue

        ws.cell(row=row_idx, column=COL_BASELINE_GRADE).value = grade
        ws.cell(row=row_idx, column=COL_BASELINE_FEEDBACK).value = feedback

        try:
            wb.save(RESULTS_XLSX)
        except PermissionError:
            print(
                f"  ERROR: cannot save {RESULTS_XLSX} — is it open in Excel?\n"
                f"  Close it and re-run; this row will be picked up on resume."
            )
            sys.exit(1)
        ok += 1
        print(f"  OK — grade={grade}")

    print("\n" + "=" * 60)
    print(f"DONE — {ok} succeeded, {len(failed)} failed")
    for sid, msg in failed:
        print(f"  {sid}: {msg}")


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Zero-shot Haiku baseline grader.")
    p.add_argument("--limit", type=int, default=None, help="Only process the first N unfilled rows.")
    p.add_argument("--force", action="store_true", help="Re-run rows that already have baseline output.")
    p.add_argument("--only", type=str, default=None, help="Run a single submission_id (column B).")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run(limit=args.limit, force=args.force, only=args.only)
