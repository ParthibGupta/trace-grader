"""
agent0_prepare.py — Preparation Agent (Gemini Flash 2.0)

Derives a feature checklist and error taxonomy from teacher-uploaded materials.
This is what makes TRACE assignment-agnostic: teachers provide rubric, brief,
expectations, and (optionally) lecture PDFs — the LLM structures the rest.

Results are cached by a hash of all input files so the agent only runs once
per assignment, not once per submission.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    RUBRIC_TEXT, BRIEF_TEXT, EXPECTATIONS_TEXT, LECTURE_TEXT,
    AGENT0_MODEL, ANTHROPIC_API_KEY, OUTPUTS_DIR,
)

_CACHE_FILE = OUTPUTS_DIR / ".preparation_cache.json"


# ── Prompt templates ───────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are an expert assessment designer preparing an automated grading system.
Given a marking rubric, assignment brief, tutor expectations, and optional lecture materials,
derive two structured artefacts that will drive automated grading of student submissions:

1. FEATURE CHECKLIST — specific, verifiable things a good submission should contain.
   For each graded section identified in the rubric, list what a strong submission will have.
   Items must be concrete and checkable from reading the text — no subjective judgements.

2. ERROR TAXONOMY — named, deductible errors that reflect the rubric's penalty structure.
   Each error must have a unique snake_case key, a section label, a deduction amount,
   a plain-English description, and clear guidance on how to detect it in a submission.

Base your output entirely on the materials provided. Do not invent criteria that are not
grounded in the rubric, brief, or expectations. The system using these artefacts will be
grading real student work — precision and fidelity to the source materials matter."""

_USER_PROMPT = """Here are the teacher-provided materials for this assignment:

RUBRIC:
{rubric}

ASSIGNMENT BRIEF:
{brief}

TUTOR EXPECTATIONS:
{expectations}

LECTURE MATERIALS:
{lecture}

Derive the feature checklist and error taxonomy for this assignment.

Return JSON with this exact structure:
{{
  "checklist": {{
    "sections": [
      {{
        "name": "section name matching the rubric",
        "max_marks": 0.0,
        "items": [
          "specific verifiable feature that should be present in a good submission"
        ]
      }}
    ]
  }},
  "error_taxonomy": {{
    "errors": [
      {{
        "key": "snake_case_error_key",
        "section": "short section label",
        "description": "what this error is and why it matters pedagogically",
        "deduction": 0.0,
        "how_to_detect": "what to look for when reading a student submission"
      }}
    ]
  }}
}}"""


# ── Helpers ────────────────────────────────────────────────────────────────────

def _name_to_key(name: str) -> str:
    """Convert a section name to a stable snake_case key, e.g. 'Test Cases' → 'test_cases'."""
    import re
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _format_checklist(checklist: dict) -> str:
    """Render the derived checklist as a markdown string for agent1's system prompt."""
    lines = []
    for section in checklist.get("sections", []):
        lines.append(f"## {section['name']} ({section.get('max_marks', '?')} marks)")
        for item in section.get("items", []):
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines).strip()


def _format_error_taxonomy(taxonomy: dict) -> str:
    """Render the derived error taxonomy as a markdown string for agent2's system prompt."""
    lines = []
    for err in taxonomy.get("errors", []):
        lines.append(
            f"- **{err['key']}** [{err['section']}] deduct {err['deduction']}: "
            f"{err['description']}  \n"
            f"  Detection: {err['how_to_detect']}"
        )
    return "\n".join(lines).strip()


# ── Cache helpers ──────────────────────────────────────────────────────────────

def _material_hash() -> str:
    """Short hash over all teacher-provided text — changes when any file is edited."""
    content = RUBRIC_TEXT + BRIEF_TEXT + EXPECTATIONS_TEXT + LECTURE_TEXT
    return hashlib.sha256(content.encode()).hexdigest()[:16]


# ── Core function ──────────────────────────────────────────────────────────────

def run_preparation_agent(force_refresh: bool = False) -> dict:
    """
    Derive the feature checklist and error taxonomy from teacher materials.

    Results are cached to outputs/.preparation_cache.json. The cache is
    invalidated automatically whenever any teacher file changes.

    Args:
        force_refresh: ignore the cache and re-derive regardless.

    Returns:
        dict with keys:
            checklist_text      — markdown string injected into agent1's system prompt
            error_taxonomy_text — markdown string injected into agent2's system prompt
            raw                 — the parsed JSON output from the model
    """
    current_hash = _material_hash()

    if not force_refresh and _CACHE_FILE.exists():
        cached = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
        if cached.get("hash") == current_hash:
            print("  [agent0] Using cached preparation (assignment materials unchanged).")
            return cached["result"]

    print("  [agent0] Deriving checklist and error taxonomy from assignment materials...")
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    user_prompt = _USER_PROMPT.format(
        rubric=RUBRIC_TEXT,
        brief=BRIEF_TEXT,
        expectations=EXPECTATIONS_TEXT,
        lecture=LECTURE_TEXT if LECTURE_TEXT else "(No lecture PDFs uploaded.)",
    )

    response = client.messages.create(
        model=AGENT0_MODEL,
        max_tokens=8192,
        temperature=0,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    raw = _parse_json_response(response.content[0].text)

    # Normalise section list — gives downstream agents stable snake_case keys
    sections = [
        {
            "key":       _name_to_key(s["name"]),
            "name":      s["name"],
            "max_marks": s.get("max_marks", 0.0),
        }
        for s in raw.get("checklist", {}).get("sections", [])
    ]

    result = {
        "sections":            sections,
        "checklist_text":      _format_checklist(raw.get("checklist", {})),
        "error_taxonomy_text": _format_error_taxonomy(raw.get("error_taxonomy", {})),
        "raw": raw,
    }

    _CACHE_FILE.write_text(
        json.dumps({"hash": current_hash, "result": result}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    n_checklist = sum(len(s.get("items", [])) for s in raw.get("checklist", {}).get("sections", []))
    n_errors    = len(raw.get("error_taxonomy", {}).get("errors", []))
    print(f"  [agent0] Derived {n_checklist} checklist items and {n_errors} error types. Cached.")
    return result


def _parse_json_response(text: str) -> dict:
    # 1. Direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # 2. Strip code fence header/footer lines (robust to backticks inside content)
    lines = text.strip().splitlines()
    if lines and lines[0].lstrip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    try:
        return json.loads("\n".join(lines).strip())
    except json.JSONDecodeError:
        pass

    # 3. Brace extraction last resort
    start, end = text.find("{"), text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Cannot parse agent0 JSON:\n{text[:500]}")


# ── Standalone test ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    result = run_preparation_agent(force_refresh=True)

    print("\nDERIVED FEATURE CHECKLIST:")
    print("-" * 40)
    print(result["checklist_text"])

    print("\nDERIVED ERROR TAXONOMY:")
    print("-" * 40)
    print(result["error_taxonomy_text"])
