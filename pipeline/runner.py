"""
pipeline/runner.py — TRACE Pipeline Orchestrator

Runs the four-agent grading pipeline end-to-end:
  Agent 0 (Gemini Flash) → Preparation: derives checklist + error taxonomy + section schema
  Agent 1 (Gemini Flash) → Feature Checklist evaluation
  Agent 2 (Gemini Flash) → Error Detection + predicted scores
  Agent 3 (Claude + Extended Thinking) → TRACE Reasoning + Final Grade

Everything assignment-specific (section names, marks, grading criteria) comes
from Agent 0's preparation output — nothing is hardcoded in this file.

Agent 0 results are cached — re-runs only when teacher files change.

Usage:
    python pipeline/runner.py
    python pipeline/runner.py path/to/submission.md
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import SUBMISSIONS_DIR, OUTPUTS_DIR
from agents.agent0_prepare import run_preparation_agent
from agents.agent1_checklist import run_checklist_agent
from agents.agent2_error import run_error_agent
from agents.agent3_trace import run_trace_agent


# ── Submission parser ──────────────────────────────────────────────────────────

_SEVERITY_MULTIPLIERS = {"full": 1.0, "partial": 0.5, "minor": 0.25}


def _enforce_severity_caps(errors_list: list, preparation: dict) -> list:
    """
    Cap each error's deduction to severity × taxonomy_cap.

    severity mapping:
      "full"    → 100% of taxonomy cap  (systematic or wholly absent)
      "partial" → 50%  of taxonomy cap  (30–60% of items affected)
      "minor"   → 25%  of taxonomy cap  (<30% of items affected)

    If severity is absent or unrecognised the deduction is still bounded by
    the taxonomy cap, preserving the agent's judgment.
    """
    cap_by_key = {
        e["key"]: float(e["deduction"])
        for e in preparation.get("raw", {}).get("error_taxonomy", {}).get("errors", [])
    }
    for err in errors_list:
        key  = err.get("error_key", "")
        cap  = cap_by_key.get(key)
        if cap is None:
            continue
        mult     = _SEVERITY_MULTIPLIERS.get(err.get("severity", "").lower())
        ceiling  = round(cap * mult, 4) if mult is not None else cap
        err["deduction"] = min(float(err.get("deduction", cap)), ceiling)
    return errors_list


def _compute_predicted_scores(errors_list: list, sections: list) -> dict:
    """
    Derive predicted scores arithmetically from Agent 2's deduction list.

    This replaces the LLM-generated predicted_scores field, removing one source
    of non-determinism. Score = max_marks − sum(deductions for section), floored at 0.
    """
    scores = {s["key"]: float(s["max_marks"]) for s in sections}
    for err in errors_list:
        sec = err.get("section")
        ded = float(err.get("deduction", 0))
        if sec in scores:
            scores[sec] = max(0.0, scores[sec] - ded)
    scores["total"] = round(sum(v for k, v in scores.items() if k != "total"), 4)
    return scores


def parse_submission(md_path: Path) -> dict:
    """
    Load a student submission file.

    Returns:
        full_text  — complete file content passed to agents
        filename   — stem used for output naming
        word_count — informational only
    """
    full_text = md_path.read_text(encoding="utf-8")
    return {
        "full_text":  full_text,
        "filename":   md_path.stem,
        "word_count": len(full_text.split()),
    }


# ── Pipeline ───────────────────────────────────────────────────────────────────

def run_pipeline(submission_path: Path, force_preparation: bool = False) -> dict:
    """
    Run the full TRACE pipeline on a single submission.

    Args:
        submission_path:   path to the student's submission file
        force_preparation: if True, re-derive checklist/errors even if cached

    Returns the complete result dict. Also writes JSON to outputs/.
    """
    print("\n" + "=" * 60)
    print("TRACE GRADING PIPELINE")
    print(f"Submission: {submission_path.name}")
    print("=" * 60)

    # ── Step 0: Agent 0 — Preparation ─────────────────────────────────────────
    print("\nSTEP 0: Agent 0 — Preparation (Claude Haiku)...")
    preparation = run_preparation_agent(force_refresh=force_preparation)
    sections    = preparation["sections"]
    raw         = preparation.get("raw", {})
    n_checklist = sum(
        len(s.get("items", []))
        for s in raw.get("checklist", {}).get("sections", [])
    )
    n_errors_derived = len(raw.get("error_taxonomy", {}).get("errors", []))
    print(f"  Sections: {[s['name'] for s in sections]}")
    print(f"  Checklist items: {n_checklist}  |  Error types: {n_errors_derived}")

    # ── Step 1: Parse ──────────────────────────────────────────────────────────
    print("\nSTEP 1: Parsing submission...")
    parsed = parse_submission(submission_path)
    print(f"  Loaded {parsed['word_count']} words")

    # ── Step 2: Agent 1 — Feature Checklist ───────────────────────────────────
    print("\nSTEP 2: Agent 1 — Feature Checklist (Claude Haiku)...")
    checklist = run_checklist_agent(parsed, preparation)
    for s in sections:
        count = len(checklist.get(s["key"], {}).get("items", []))
        print(f"  {s['name']}: {count} items evaluated")

    # ── Step 3: Agent 2 — Error Detection ─────────────────────────────────────
    print("\nSTEP 3: Agent 2 — Error Detection (Claude Haiku)...")
    errors   = run_error_agent(parsed, checklist, preparation)
    n_errors = len(errors.get("errors", []))
    # Enforce severity × taxonomy-cap ceiling on every deduction before computing
    # the score anchor, making proportionality deterministic rather than relying
    # on the LLM to self-calibrate deduction magnitudes.
    errors["errors"] = _enforce_severity_caps(errors.get("errors", []), preparation)
    errors["predicted_scores"] = _compute_predicted_scores(errors.get("errors", []), sections)
    ps = errors["predicted_scores"]
    print(f"  Errors identified: {n_errors}")
    for s in sections:
        print(f"  {s['name']}: {ps.get(s['key'], '?')}/{s['max_marks']}")
    print(f"  Total: {ps.get('total', '?')}/{sum(s['max_marks'] for s in sections)}")

    # ── Step 4: Agent 3 — TRACE Reasoning ─────────────────────────────────────
    print("\nSTEP 4: Agent 3 — TRACE Reasoning (Claude + Extended Thinking)...")
    result = run_trace_agent(parsed, checklist, errors, preparation)

    # ── Final summary ──────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("FINAL RESULT")
    print("=" * 60)

    grades = result.get("grades", {})
    for s in sections:
        g = grades.get(s["key"], {})
        print(f"{s['name']:30s} {g.get('score', '?')}/{g.get('max', s['max_marks'])}")
    total = grades.get("total", {})
    print(f"{'TOTAL':30s} {total.get('score', '?')}/{total.get('max', sum(s['max_marks'] for s in sections))}")

    routing = result.get("routing", {})
    print(f"\nRouting:  {routing.get('decision', '?')} (confidence: {routing.get('confidence', '?')})")
    print(f"Reason:   {routing.get('reason', '?')}")

    feedback = result.get("feedback", {})
    print(f"\nFEEDBACK FOR STUDENT:")
    print(f"Strengths:    {feedback.get('strengths', '')}")
    print(f"Improvements: {feedback.get('improvements', '')}")
    print(f"Next steps:   {feedback.get('actionable_advice', '')}")
    if feedback.get("lecture_references"):
        print(f"Review:       {feedback['lecture_references']}")

    print("=" * 60)

    # ── Persist ────────────────────────────────────────────────────────────────
    out_path = OUTPUTS_DIR / f"{parsed['filename']}_result.json"
    payload  = {
        "preparation": preparation["raw"],
        "checklist":   checklist,
        "errors":      errors,
        "result":      result,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"\nFull result saved to {out_path}")

    return payload


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) > 1:
        submission = Path(sys.argv[1])
    else:
        submission = SUBMISSIONS_DIR / "submission.md"

    if not submission.exists():
        print(f"ERROR: Submission not found: {submission}")
        sys.exit(1)

    run_pipeline(submission)
