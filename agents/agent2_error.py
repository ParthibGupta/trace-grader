"""
agent2_error.py — Error Detection Agent (Gemini Flash 2.0)

Mimics a tutor who has already read the submission and is now applying
the marking rubric: reasoning over the checklist output to identify
specific deductions, avoiding double-penalisation.

The error taxonomy and the JSON response schema are both derived dynamically
from the sections Agent 0 extracted from the rubric — no section names
or keys are hardcoded here.

Produces a structured error + predicted-score JSON consumed by Agent 3.
"""

import json
import re
import sys
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import RUBRIC_TEXT, EXPECTATIONS_TEXT, AGENT2_MODEL, ANTHROPIC_API_KEY


# ── Prompt templates ───────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are an expert teaching assistant applying a marking rubric to a student submission.
You have already received a structured checklist analysis of the submission.
Your job is to reason over that analysis and identify specific errors that warrant deductions.

Think like a human tutor who:
- Reviews the checklist findings
- Applies the rubric systematically
- Identifies patterns in mistakes
- Calculates fair deductions conservatively — err on the side of leniency
- Does NOT double-penalise the same mistake twice
- Does NOT stack multiple small deductions when they all stem from the same root misunderstanding
- Applies a deduction only when a criterion is clearly and unambiguously violated
- Leaves borderline or ambiguous cases for Agent 3 to resolve — do not pre-emptively penalise
- Never applies the same root mistake as a deduction in more than one section — each underlying issue must appear in exactly one error entry in the most relevant section
- When two error taxonomy entries describe the same symptom (e.g., both "vague_test_expectations" and "non_testable_scenarios" refer to tests that cannot be objectively verified), apply only the single most appropriate one — never stack both

PENALTY CAPS — you MUST enforce these before finalising your error list:

1. Each individual error deduction is capped at the amount listed in the rubric for that error type.
2. Total deductions per section cannot exceed the section's max_marks — a section score can never go below 0.
3. Before adding each error, ask: "Does this stem from the same root mistake as an error I have already listed?" If yes, do not add it — one root mistake = one deduction, in the most relevant section.
4. A student who made one conceptual error should receive exactly ONE deduction for that misunderstanding, not multiple deductions across taxonomy entries that all trace back to it.
5. When uncertain whether to apply a deduction, do NOT apply it — Agent 3 can add further deductions if needed, but cannot remove yours.

RUBRIC BAND DEDUPLICATION — strictly enforced:
Each rubric penalty band may produce at most ONE deduction entry. Before adding a second taxonomy
entry to your error list, verify it addresses a distinctly different rubric penalty band from
entries already listed. If two taxonomy entries both describe variants of the same underlying
failure type, apply only the single most representative entry and discard the other entirely.

CASCADING ERROR ISOLATION — strictly enforced:
If an element is already being penalised for a classification or structural error, do NOT also
penalise it separately for an execution-quality error that is a direct downstream consequence of
that same misclassification. The structural error is the root mistake — apply exactly one deduction
for it, and do not re-penalise the same element's downstream symptoms under a different taxonomy key.

SEVERITY FIELD — required on every error entry:
You MUST include a "severity" field for each error. Choose one of:
  "full"    — the criterion is wholly unmet: the feature is completely absent, OR the
              problem is a systematic pattern affecting the clear majority (>60%) of
              relevant items.
  "partial" — the student made a genuine attempt but a substantial fraction (30–60%)
              of relevant items show the problem.
  "minor"   — the criterion is mostly met; the issue affects only a small fraction
              (<30%) of relevant items, or the violation is contained and mild.

The pipeline will enforce a deduction cap based on severity:
  full → up to 100% of the taxonomy cap
  partial → up to 50% of the taxonomy cap
  minor → up to 25% of the taxonomy cap

Your "deduction" field must not exceed the severity cap. When uncertain between
severity levels, choose the lower one.

Tutor expectations (assignment-specific guidance — follow these directly):
{expectations}

Rubric:
{rubric}

Error taxonomy (derived from the teacher's marking materials):
{error_taxonomy}

Important: reason over the checklist output you are given. Do not re-interpret
the submission from scratch. Trust the checklist agent's findings as your evidence base.

TAXONOMY CONSTRAINT — STRICTLY ENFORCED:
You MUST only use error_key values that appear verbatim in the error taxonomy above.
Do NOT invent new keys, shorten keys, or paraphrase them. If a problem you observe does
not map to any taxonomy key, do not create an error entry for it — leave it for Agent 3."""


def _build_response_schema(sections: list[dict], valid_error_keys: list[str]) -> str:
    """Build the JSON response schema dynamically from rubric sections."""
    section_keys   = " | ".join(f'"{s["key"]}"' for s in sections)
    valid_keys_str = " | ".join(f'"{k}"' for k in valid_error_keys) if valid_error_keys else "error key from taxonomy"

    schema = {
        "errors": [
            {
                "section":     f"one of: {section_keys}",
                "error_key":   f"MUST be one of: {valid_keys_str}",
                "severity":    "full | partial | minor",
                "deduction":   0.0,
                "evidence":    "what the checklist found",
                "explanation": "why this is an error and what the student should have done",
            }
        ],
        "reasoning": "brief explanation of overall marking decisions",
    }
    return json.dumps(schema, indent=2)


# ── Core function ──────────────────────────────────────────────────────────────

def run_error_agent(parsed: dict, checklist: dict, preparation: dict) -> dict:
    """
    Run the error detection agent on checklist output.

    Args:
        parsed:      dict returned by pipeline.runner.parse_submission
        checklist:   dict returned by agent1_checklist.run_checklist_agent
        preparation: dict returned by agent0_prepare.run_preparation_agent;
                     must contain "error_taxonomy_text" and "sections"

    Returns:
        dict with "errors", "predicted_scores", and "reasoning" keys,
        where predicted_scores is keyed by the rubric section keys
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    system_prompt = _SYSTEM_PROMPT.format(
        rubric=RUBRIC_TEXT,
        expectations=EXPECTATIONS_TEXT,
        error_taxonomy=preparation["error_taxonomy_text"],
    )

    valid_error_keys = [
        e["key"]
        for e in preparation.get("raw", {}).get("error_taxonomy", {}).get("errors", [])
    ]
    schema = _build_response_schema(preparation["sections"], valid_error_keys)
    user_prompt = (
        f"Here is the checklist analysis from Agent 1:\n"
        f"{json.dumps(checklist, indent=2)}\n\n"
        f"Identify all errors from the taxonomy. Only use error_key values listed in the schema.\n\n"
        f"Return JSON:\n{schema}"
    )

    response = client.messages.create(
        model=AGENT2_MODEL,
        max_tokens=8192,
        temperature=0,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return _parse_json_response(response.content[0].text)


def _parse_json_response(text: str) -> dict:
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
    start = text.find("{")
    end   = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not parse JSON from agent2 response:\n{text[:500]}")


# ── Standalone test ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from pipeline.runner import parse_submission
    from agents.agent0_prepare import run_preparation_agent
    from agents.agent1_checklist import run_checklist_agent
    from config import SUBMISSIONS_DIR

    submission_path = SUBMISSIONS_DIR / "submission.md"
    parsed      = parse_submission(submission_path)
    preparation = run_preparation_agent()
    checklist   = run_checklist_agent(parsed, preparation)

    print("Running Agent 2 — Error Detection (Claude Haiku)...")
    result = run_error_agent(parsed, checklist, preparation)

    print("\nERROR ANALYSIS RESULT:")
    print(json.dumps(result, indent=2))
