"""
agent1_checklist.py — Feature Checklist Agent (Gemini Flash 2.0)

Mimics a tutor reading a submission with the marking guide in hand:
systematically checking off each expected feature, quoting evidence,
and noting what is present, absent, or only partially addressed.

The checklist and the JSON response schema are both derived dynamically
from the sections Agent 0 extracted from the rubric — no section names
or keys are hardcoded here.

Produces a structured JSON report consumed by Agent 2.
"""

import json
import re
import sys
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import BRIEF_TEXT, AGENT1_MODEL, ANTHROPIC_API_KEY


# ── Prompt templates ───────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are an expert teaching assistant grading a student submission.
Your job is NOT to give a grade yet. Your job is to carefully read the submission
and check what is present, absent, or partially present against the feature checklist.

Think like an experienced human tutor who reads a submission systematically:
- Read each checklist item
- Search the submission carefully for evidence
- Make a precise present/absent/partial judgement
- Quote the specific evidence from the submission

Assignment brief:
{brief}

Feature checklist (derived from the teacher's marking materials):
{checklist}

Be thorough and precise. Quote exact text from the submission as evidence.
Do not penalise or calculate scores — that is the next agent's job."""


def _build_response_schema(sections: list[dict]) -> str:
    """Build the JSON response schema dynamically from rubric sections."""
    schema = {
        s["key"]: {
            "items": [
                {
                    "criterion": "exact checklist item text",
                    "status": "present | absent | partial",
                    "evidence": "direct quote or observation from submission",
                    "notes": "any nuance worth flagging for the next agent",
                }
            ]
        }
        for s in sections
    }
    return json.dumps(schema, indent=2)


# ── Core function ──────────────────────────────────────────────────────────────

def run_checklist_agent(parsed: dict, preparation: dict) -> dict:
    """
    Run the checklist agent on a parsed submission.

    Args:
        parsed:      dict returned by pipeline.runner.parse_submission
        preparation: dict returned by agent0_prepare.run_preparation_agent;
                     must contain "checklist_text" and "sections"

    Returns:
        dict keyed by section keys from preparation["sections"],
        each containing an "items" list of checklist verdicts
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    system_prompt = _SYSTEM_PROMPT.format(
        brief=BRIEF_TEXT,
        checklist=preparation["checklist_text"],
    )

    schema = _build_response_schema(preparation["sections"])
    user_prompt = (
        f"Here is the student's submission. Evaluate it against every checklist item.\n\n"
        f"STUDENT SUBMISSION:\n{parsed['full_text']}\n\n"
        f"Return a JSON object with this exact structure:\n{schema}"
    )

    response = client.messages.create(
        model=AGENT1_MODEL,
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
    raise ValueError(f"Could not parse JSON from agent1 response:\n{text[:500]}")


# ── Standalone test ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from pipeline.runner import parse_submission
    from agents.agent0_prepare import run_preparation_agent
    from config import SUBMISSIONS_DIR

    submission_path = SUBMISSIONS_DIR / "submission.md"
    parsed      = parse_submission(submission_path)
    preparation = run_preparation_agent()

    print("Running Agent 1 — Feature Checklist (Claude Haiku)...")
    result = run_checklist_agent(parsed, preparation)

    print("\nCHECKLIST RESULT:")
    print(json.dumps(result, indent=2))
