"""
pipeline/validation.py — compare pipeline feedback against the human tutor's
feedback in both directions, in a single LLM call:

  • capture_percentage     — what fraction of the tutor's discrete, actionable
                             points are also addressed by the LLM feedback
                             (i.e. recall of the human ground truth)
  • ai_capture_percentage  — what fraction of the LLM's discrete points were
                             also raised by the tutor (i.e. precision against
                             the human ground truth — how much of what the LLM
                             flagged the tutor also considered worth flagging)

Together these characterise both how well the LLM covers the tutor and how much
of the LLM's output is corroborated by the tutor.

Returns None for either percentage when the corresponding side raised no
concrete issues (e.g. purely positive comments) — the question is vacuous.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import ANTHROPIC_API_KEY, AGENT0_MODEL

VALIDATOR_MODEL = AGENT0_MODEL  # reuse haiku — fast, cheap, sufficient for comparison

_SYSTEM_PROMPT = """You compare two pieces of feedback on a student SRS submission.

The TUTOR feedback is from an experienced human grader.
The LLM feedback is from an automated grading pipeline being validated against it.

Your job is a bidirectional comparison:

(1) Identify each discrete issue the TUTOR raised — a specific weakness, missing
    element, or correctness problem. For each tutor issue, decide whether the
    LLM feedback also addresses that same issue.

(2) Identify each discrete issue the LLM raised — a specific weakness, missing
    element, or correctness problem. For each LLM issue, decide whether the
    tutor feedback also raised that same issue.

Examples of discrete issues:
  - "FR-04 names organization not repository"
  - "missing negative test cases for invalid credentials"
  - "URS-08 maps to wrong FR in the matrix"
  - "vague language in FR-09 / FR-13"

Do NOT count:
  - Generic praise ("good job", "well done", "exceptional")
  - Score lines without explanation ("FR: 1.5/2", "TC 2.5/3")
  - Vague summaries with no specific issue

Wording can differ — match on concept, not surface form.

Return JSON only, no commentary or markdown fences."""

_USER_TEMPLATE = """TUTOR FEEDBACK:
{tutor}

LLM FEEDBACK:
{llm}

Return JSON in exactly this shape:
{{
  "tutor_points": [
    {{"point": "<short paraphrase of the tutor's issue>", "captured": true, "evidence": "<short LLM excerpt that addresses it>"}},
    {{"point": "<another tutor issue>", "captured": false, "evidence": ""}}
  ],
  "tutor_capture_percentage": <integer 0-100, or null if the tutor raised no concrete issues>,
  "llm_points": [
    {{"point": "<short paraphrase of the LLM's issue>", "raised_by_tutor": true, "evidence": "<short tutor excerpt that raises it>"}},
    {{"point": "<another LLM issue>", "raised_by_tutor": false, "evidence": ""}}
  ],
  "ai_capture_percentage": <integer 0-100, or null if the LLM raised no concrete issues>
}}"""


def validate_feedback_capture(tutor: str, llm: str) -> dict:
    """
    Compare tutor feedback against LLM feedback in both directions, in one call.

    Returns:
        {
          "tutor_points":           [{"point": str, "captured": bool, "evidence": str}, ...],
          "capture_percentage":     int 0-100 or None,   # tutor recall: % of tutor points the LLM captured
          "llm_points":             [{"point": str, "raised_by_tutor": bool, "evidence": str}, ...],
          "ai_capture_percentage":  int 0-100 or None,   # ai precision: % of LLM points the tutor also raised
          "raw":                    full response text (for debugging),
        }
    """
    tutor = (tutor or "").strip()
    llm = (llm or "").strip()
    if not tutor or not llm:
        return {
            "tutor_points": [], "capture_percentage": None,
            "llm_points": [], "ai_capture_percentage": None,
            "raw": "",
        }

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=VALIDATOR_MODEL,
        max_tokens=2500,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _USER_TEMPLATE.format(tutor=tutor, llm=llm)}],
    )
    text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
    parsed = _parse_json(text)
    if parsed is None:
        return {
            "tutor_points": [], "capture_percentage": None,
            "llm_points": [], "ai_capture_percentage": None,
            "raw": text,
        }

    def _clamp_pct(v):
        if isinstance(v, (int, float)):
            return max(0, min(100, int(round(v))))
        return None

    # tutor_capture_percentage is the new key; capture_percentage is accepted
    # for back-compat in case the model emits the older name.
    tutor_pct = _clamp_pct(
        parsed.get("tutor_capture_percentage", parsed.get("capture_percentage"))
    )
    ai_pct = _clamp_pct(parsed.get("ai_capture_percentage"))

    return {
        "tutor_points":          parsed.get("tutor_points", []),
        "capture_percentage":    tutor_pct,
        "llm_points":            parsed.get("llm_points", []),
        "ai_capture_percentage": ai_pct,
        "raw":                   text,
    }


def _parse_json(text: str):
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    return None
