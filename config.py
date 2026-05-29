"""
config.py — Central configuration and material loader for TRACE.

Teachers provide four inputs: rubric, assignment brief, tutor expectations,
and (optionally) lecture PDFs. Agent 0 derives structured checklist and error
taxonomy from these at runtime — nothing assignment-specific is hardcoded.
"""

import os
from pathlib import Path

import fitz  # pymupdf
from dotenv import load_dotenv

load_dotenv()

# ── Paths ─────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).parent
ASSIGNMENT_DIR = ROOT / "assignment"
SUBMISSIONS_DIR = ROOT / "data" / "submissions"
OUTPUTS_DIR = ROOT / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)

# ── Assignment materials (teacher-provided) ────────────────────────────────────
# Agent 0 derives the feature checklist and error taxonomy from these at runtime.

RUBRIC_TEXT        = (ASSIGNMENT_DIR / "rubric.md").read_text(encoding="utf-8")
BRIEF_TEXT         = (ASSIGNMENT_DIR / "assignment_brief.md").read_text(encoding="utf-8")
EXPECTATIONS_TEXT  = (ASSIGNMENT_DIR / "tutor_expectations.md").read_text(encoding="utf-8")


def load_lecture_materials(folder: Path) -> str:
    """Extract text from every PDF and Markdown file in *folder* and concatenate."""
    texts = []
    for pdf in sorted(folder.glob("*.pdf")):
        doc = fitz.open(pdf)
        texts.append(f"=== {pdf.stem} ===\n" + "\n".join(p.get_text() for p in doc))
    for md in sorted(folder.glob("*.md")):
        texts.append(f"=== {md.stem} ===\n" + md.read_text(encoding="utf-8"))
    return "\n\n".join(texts) if texts else ""


LECTURE_TEXT = load_lecture_materials(ASSIGNMENT_DIR / "lecture_materials")

# ── Model config ───────────────────────────────────────────────────────────────

AGENT0_MODEL = "claude-haiku-4-5-20251001"   # preparation: derives checklist + error taxonomy
AGENT1_MODEL = "claude-haiku-4-5-20251001"   # feature checklist evaluation
AGENT2_MODEL = "claude-haiku-4-5-20251001"   # error detection + predicted scores
AGENT3_MODEL = "claude-sonnet-4-6"
AGENT3_THINKING_BUDGET = 8000

# ── API keys ───────────────────────────────────────────────────────────────────

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")  # no longer required

if not ANTHROPIC_API_KEY:
    raise EnvironmentError("ANTHROPIC_API_KEY not set — copy .env.example to .env and fill it in.")
