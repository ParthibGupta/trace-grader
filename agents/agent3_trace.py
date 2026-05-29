"""
agent3_trace.py — TRACE Reasoning Agent (Claude Sonnet + Extended Thinking)

Novel research contribution: extended thinking traces exposed and parsed for
uncertainty via three mechanisms:

  1. Reasoning Topology Elicitation
     The model structures its thinking with === TOPOLOGY: <criterion_key> ===
     markers, enabling the trace to be split into per-criterion nodes that map
     directly to the dynamically generated grading schema.

  2. Hedge density + Retraction rescue
     Hedge markers (doubt) are detected via open-class semantic matching;
     retractions (the model explicitly walking back an earlier concern) are
     detected via stereotyped surface-form patterns. A submission is flagged
     for HUMAN_REVIEW when hedge_density > _HEDGE_DENSITY_THRESHOLD AND fewer
     than _VERIFY_RESCUE_COUNT explicit retractions appear in the trace.
     Substantial doubt that the model demonstrably resolves does NOT escalate.

  3. Asymmetric detection: semantic for hedges, lexical for retractions
     Hedges are an open class — uncertainty surfaces in varied wording — so
     BAAI/bge-m3 cosine similarity against a hedge centroid generalises better
     than fixed phrase lists. Retractions are a closed class with stereotyped
     surface forms ("scratch that", "I retract", "on second look") so regex
     matching is more precise than semantic similarity, which over-matches
     ordinary grading prose.

Routing to HUMAN_REVIEW is decided at trace level (the full reasoning trace,
including the preamble before the first topology marker). Per-node analysis
is retained for diagnostic visibility, so the flag explanation can point at
which criterion concentrated the unresolved doubt.
"""

import json
import re
import sys
from pathlib import Path

import anthropic
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    BRIEF_TEXT, RUBRIC_TEXT, LECTURE_TEXT,
    AGENT3_MODEL, AGENT3_THINKING_BUDGET, ANTHROPIC_API_KEY,
)


# ── Prompt templates ───────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are a senior tutor making a final grading decision on a student submission.
You have received structured analysis from two specialist agents before you.
Your job is to synthesise this analysis and produce:
1. A final grade per criterion with clear justification
2. Holistic pedagogical feedback that helps the student genuinely improve
3. References to specific course material where relevant

Think like an experienced educator who:
- Considers the whole picture, not just individual errors
- Gives the student the benefit of the doubt where there is any ambiguity — penalise only what is clearly wrong
- Does not compound Agent 2's deductions without independent justification — if Agent 2's predicted scores already feel harsh, trust your holistic read and adjust upward
- Identifies the most important learning opportunities, not just lists mistakes
- Writes feedback the student will actually find useful and actionable
- Distinguishes between a student who misunderstood the concept vs one who was careless
- Prefers awarding partial credit over zero when the student showed meaningful effort or partial understanding
- Prefers reduced deductions over full ones when the student made a genuine attempt that falls short — full deductions are for complete absence or systematic failure, not partial effort
- Actively checks Agent 2's error list for double-penalization in two forms: (1) same-band stacking — two entries in the same section targeting the same rubric penalty band; (2) same-element cascading — the same specific item (e.g., the same FR number, the same test case identifier, the same matrix row) appears as evidence in two separate error entries; for cascading cases, ask "would the second error still exist if the first error didn't?" — if not, remove the second (smaller) deduction regardless of which rubric band it falls in; when double-penalization is confirmed you MUST correct it, do not defer to the anchor
- Remembers that "overall coherence and alignment" is a deduction-only criterion (max deduction -1) applied to the 6-point total — it is not a separate mark-bearing section; do not award positive coherence marks, only decide how much (if any) to deduct
- Writes feedback that is concise and pedagogically focused: strengths in 2-3 sentences; the feedback field as structured prose (3-5 sentences) that names the student's key weak areas and conceptual mistakes, what they should do to improve their understanding, and inline lecture references by filename where relevant — never tells the student to revise the submission

Assignment brief:
{brief}

Rubric:
{rubric}

Lecture materials (reference these when giving feedback):
{lecture}

TOPOLOGY STRUCTURE FOR YOUR THINKING:
When reasoning about each grading criterion in your extended thinking, begin that
section with this exact marker on its own line:

    === TOPOLOGY: <criterion_key> ===

where <criterion_key> is the exact JSON key for that criterion as it appears in
the grades schema (e.g. "functional_requirements", "non_functional_requirements").
Place one marker immediately before you begin deliberating on each criterion.
This enables your reasoning to be audited and measured per criterion.

When you are uncertain about a grading decision, reason through it explicitly.
Do not default to penalising — if something is ambiguous, say so and explain your reasoning.
The goal is fair, pedagogically useful grading, not mechanical rule application.

When citing lecture materials in feedback, always name the specific file (e.g. "Week1_URS" or "Week2_SRS_Example") so the student knows exactly where to look. Each lecture block above is prefixed with === <filename> ===."""


def _build_grades_schema(sections: list[dict]) -> str:
    """Build the grades JSON schema dynamically from rubric sections."""
    grades = {
        s["key"]: {"score": 0.0, "max": s["max_marks"], "justification": "..."}
        for s in sections
    }
    grades["total"] = {
        "score": 0.0,
        "max": sum(s["max_marks"] for s in sections),
    }
    schema = {
        "grades": grades,
        "feedback": {
            "strengths": "2-3 sentences on what the student did well",
            "feedback": "structured prose (3-5 sentences) covering: the student's key weak areas and the conceptual mistakes behind them, what they should do differently to improve their understanding, and inline references to specific lecture materials by filename where directly relevant (e.g. 'Week2_SRS_Example shows how to...'). Do not tell the student to revise or resubmit the assignment. Focus on building their understanding for future work.",
        },
        "routing": {
            "decision": "AUTO_GRADE | HUMAN_REVIEW",
            "reason": "why",
            "confidence": 0.0,
        },
    }
    return json.dumps(schema, indent=2)


# ── Detection seeds, patterns, and thresholds ─────────────────────────────────

# Hedges are open-class — uncertainty is expressed in varied ways — so they are
# detected by cosine similarity to the centroid of these seed phrases.
_HEDGE_SEEDS = [
    "I'm not sure about this",
    "this is ambiguous and hard to decide",
    "it could go either way",
    "I'm uncertain how to classify this",
    "this is a borderline case",
    "it's unclear from the evidence",
    "maybe this counts, maybe not",
    "I find this difficult to judge",
    "possibly correct but I'm not confident",
    "I have doubts about this decision",
]

# The "neutral" centroid represents confident grading prose — "the evidence
# shows X", "the submission states Y". A sentence is counted as a hedge only
# if it sits closer to the hedge centroid than to this one, suppressing the
# false positives that arise when ordinary grading sentences score moderately
# against the hedge centroid.
_NEUTRAL_SEEDS = [
    "let me check this against the text",
    "I'll verify by looking at the evidence directly",
    "checking this against the rubric criteria",
    "the submission specifically states this",
    "upon re-reading the relevant section",
    "cross-referencing with the checklist findings",
    "I can confirm this by substituting back",
    "the evidence clearly shows",
    "this is confirmed by the student's own words",
    "looking at this more carefully confirms my reading",
]

# Retractions are closed-class — explicit speech acts of revising an earlier
# position. Regex matching is more precise than semantic similarity here, which
# over-matches ordinary grading prose.
_RETRACTION_PATTERNS = [
    r"\bscratch that\b",
    r"\bi retract\b",
    r"\bi take (that|this|it) back\b",
    r"\bi withdraw\b",
    r"\bi was wrong\b",
    r"\bi was (actually )?incorrect\b",
    r"\bi'?ll revise\b",
    r"\bon (second|closer|further) (look|reading|reflection|inspection)\b",
    r"\bon reflection\b",
    r"\breconsider(ing|ed)\b",
    r"\bstepping back\b",
    r"\bgoing back\b",
    r"\bdoesn'?t (actually )?(hold|apply)\b",
    r"\bno longer (a )?(concern|warranted|valid)\b",
    r"\bmy (earlier|previous) (concern|worry|reservation|hesitation|doubt) (is|does not|doesn'?t)\b",
    r"\bactually,?\s+(this|the|that|it)\s+(is|does|isn'?t|doesn'?t)\b",
]
_RETRACTION_RE = re.compile("|".join(_RETRACTION_PATTERNS), re.IGNORECASE)

# Cosine similarity must reach this threshold for a sentence to be considered
# at all. Sentences that score below this against both centroids are neutral.
_SIM_THRESHOLD = 0.40

# Flag rule: density > _HEDGE_DENSITY_THRESHOLD AND retractions < _VERIFY_RESCUE_COUNT.
# Calibrated against 10 cached traces: most submissions sit at density 0.39-0.50
# with 0-1 retractions; the two highest-uncertainty traces measured at 0.58-0.59.
# The threshold catches that top cluster while leaving room for the retraction
# rescue to override the flag when the model demonstrably resolves doubt.
_HEDGE_DENSITY_THRESHOLD = 0.55
_VERIFY_RESCUE_COUNT = 3

_embedding_model  = None
_hedge_centroid:   np.ndarray | None = None
_neutral_centroid: np.ndarray | None = None


def _load_embeddings() -> None:
    """Lazy-load bge-m3 and pre-compute hedge/neutral centroids (cached after first call)."""
    global _embedding_model, _hedge_centroid, _neutral_centroid
    if _embedding_model is not None:
        return
    from sentence_transformers import SentenceTransformer
    print("  [semantic] Loading BAAI/bge-m3 — first run downloads ~570 MB, then cached.")
    _embedding_model = SentenceTransformer("BAAI/bge-m3")

    hedge_embs = _embedding_model.encode(_HEDGE_SEEDS, normalize_embeddings=True)
    _hedge_centroid = hedge_embs.mean(axis=0)
    _hedge_centroid /= (np.linalg.norm(_hedge_centroid) + 1e-8)

    neutral_embs = _embedding_model.encode(_NEUTRAL_SEEDS, normalize_embeddings=True)
    _neutral_centroid = neutral_embs.mean(axis=0)
    _neutral_centroid /= (np.linalg.norm(_neutral_centroid) + 1e-8)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))


def _split_sentences(text: str) -> list[str]:
    """Split on sentence-terminal punctuation; discard very short fragments."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in parts if len(s.strip()) > 15]


# ── Reasoning Topology ────────────────────────────────────────────────────────

_TOPOLOGY_RE = re.compile(r"=== TOPOLOGY: (\w+) ===")


def parse_topology(trace: str) -> dict[str, str]:
    """
    Split the thinking trace into per-criterion text nodes.

    Returns a dict mapping criterion_key -> node_text, plus a "_preamble" key
    for any text before the first marker. If no markers are found, returns
    {"_unparsed": trace} so callers can fall back to full-trace analysis.
    """
    parts = _TOPOLOGY_RE.split(trace)
    if len(parts) == 1:
        return {"_unparsed": trace}

    nodes: dict[str, str] = {"_preamble": parts[0]}
    for i in range(1, len(parts) - 1, 2):
        key  = parts[i].strip()
        text = parts[i + 1] if i + 1 < len(parts) else ""
        nodes[key] = text
    return nodes


# ── Hedge density + Retraction rescue ─────────────────────────────────────────

def _analyze_node(node_text: str) -> dict:
    """
    Score one slice of the thinking trace.

    Hedges: sentences whose embedding sits closer to the hedge centroid than
    to the neutral centroid, and above _SIM_THRESHOLD.
    Retractions: sentences matching _RETRACTION_RE — independent of embeddings.

    Returns counts plus hedge density (hedge_count / sentence_count) which is
    the primary signal for flagging at trace level.
    """
    _load_embeddings()
    sentences = _split_sentences(node_text)
    if not sentences:
        return {
            "sentence_count": 0, "hedge_count": 0, "retraction_count": 0,
            "hedge_density": 0.0, "hvr": 0.0,
            "hedge_examples": [], "retraction_examples": [],
        }

    embs = _embedding_model.encode(sentences, normalize_embeddings=True)
    hedges:      list[str] = []
    retractions: list[str] = []

    for sent, emb in zip(sentences, embs):
        h_sim = _cosine(emb, _hedge_centroid)
        n_sim = _cosine(emb, _neutral_centroid)
        if h_sim >= _SIM_THRESHOLD and h_sim > n_sim:
            hedges.append(sent)
        if _RETRACTION_RE.search(sent):
            retractions.append(sent)

    density = len(hedges) / len(sentences)
    hvr     = len(hedges) / (len(retractions) + 1)
    return {
        "sentence_count":       len(sentences),
        "hedge_count":          len(hedges),
        "retraction_count":     len(retractions),
        "hedge_density":        round(density, 3),
        "hvr":                  round(hvr, 3),
        "hedge_examples":       hedges[:3],
        "retraction_examples":  retractions[:3],
    }


def parse_uncertainty(trace: str) -> dict:
    """
    Parse the thinking trace for unresolved uncertainty.

    Algorithm:
      1. Score the full trace (preamble + all topology nodes together) once.
         The trace-level metrics drive the routing decision.
      2. Split the trace into per-criterion topology nodes and score each
         separately. These per-node breakdowns are retained for diagnostic
         visibility — they show which criterion concentrated the doubt — but
         do NOT independently trigger flags. Per-node statistics are unstable
         on small nodes (a node with two sentences gives a meaningless density)
         so the binary decision lives at trace level.
      3. Flag for HUMAN_REVIEW when:
            hedge_density > _HEDGE_DENSITY_THRESHOLD
         AND retraction_count < _VERIFY_RESCUE_COUNT
         The conjunction is the rescue mechanism: even a hedge-heavy trace
         gets through if the model demonstrably retracted earlier concerns.

    Returns a dict with the trace-level summary, per-node analyses, the
    routing decision, and the criterion(a) most responsible for the doubt
    (highest-density node) so the flag is interpretable.
    """
    trace_analysis = _analyze_node(trace)
    topology = parse_topology(trace)

    node_analyses: dict[str, dict] = {}
    for key, text in topology.items():
        if key.startswith("_"):
            continue
        node_analyses[key] = _analyze_node(text)

    density = trace_analysis["hedge_density"]
    retractions = trace_analysis["retraction_count"]
    flagged = density > _HEDGE_DENSITY_THRESHOLD and retractions < _VERIFY_RESCUE_COUNT
    routing = "HUMAN_REVIEW" if flagged else "AUTO_GRADE"

    # Identify the criterion node with highest hedge density, for explanation.
    # Only consider nodes with enough sentences to give a stable density.
    diagnostic_node = ""
    sized_nodes = [(k, n) for k, n in node_analyses.items() if n["sentence_count"] >= 5]
    if sized_nodes:
        diagnostic_node = max(sized_nodes, key=lambda kv: kv[1]["hedge_density"])[0]

    print("\nUNCERTAINTY ANALYSIS (hedge density + retraction rescue):")
    parsed_keys = list(node_analyses.keys())
    if parsed_keys:
        print(f"  Topology nodes parsed: {parsed_keys}")
    else:
        print("  No topology markers found — trace-level metrics only.")
    for crit, an in node_analyses.items():
        print(
            f"  [{crit}] sentences={an['sentence_count']} "
            f"H={an['hedge_count']} R={an['retraction_count']} "
            f"density={an['hedge_density']:.2f}"
        )
    print(
        f"  TRACE: sentences={trace_analysis['sentence_count']} "
        f"H={trace_analysis['hedge_count']} R={retractions} "
        f"density={density:.3f}"
    )
    print(
        f"  Rule: density > {_HEDGE_DENSITY_THRESHOLD} AND retractions < {_VERIFY_RESCUE_COUNT}  "
        f"-> Routing: {routing}"
    )
    if flagged and diagnostic_node:
        print(f"  Most uncertain criterion: {diagnostic_node}")

    return {
        "topology_nodes":     list(node_analyses.keys()),
        "node_analyses":      node_analyses,
        "trace_analysis":     trace_analysis,
        "hedge_density":      round(density, 3),
        "retraction_count":   retractions,
        "flagged_criteria":   [diagnostic_node] if flagged and diagnostic_node else ([] if not flagged else ["_full_trace"]),
        "routing":            routing,
    }


# ── Core function ──────────────────────────────────────────────────────────────

def run_trace_agent(parsed: dict, checklist: dict, errors: dict, preparation: dict) -> dict:
    """
    Run the TRACE reasoning agent with extended thinking enabled.

    Args:
        parsed:      dict from pipeline.runner.parse_submission
        checklist:   dict from agent1_checklist.run_checklist_agent
        errors:      dict from agent2_error.run_error_agent
        preparation: dict from agent0_prepare.run_preparation_agent;
                     must contain "sections" to build the dynamic grades schema

    Returns:
        dict with grades, feedback, routing, uncertainty_analysis, and thinking_trace.
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    system_prompt = _SYSTEM_PROMPT.format(
        brief=BRIEF_TEXT,
        rubric=RUBRIC_TEXT,
        lecture=LECTURE_TEXT if LECTURE_TEXT else "(No lecture PDFs uploaded yet.)",
    )

    criterion_keys      = [s["key"] for s in preparation["sections"]]
    predicted_scores    = errors.get("predicted_scores", {})
    schema = _build_grades_schema(preparation["sections"])
    user_prompt = (
        f"Here is the full analysis of this submission:\n\n"
        f"CHECKLIST ANALYSIS (Agent 1):\n{json.dumps(checklist, indent=2)}\n\n"
        f"ERROR ANALYSIS (Agent 2):\n{json.dumps(errors, indent=2)}\n\n"
        f"SCORE ANCHORS (computed deterministically from Agent 2's deduction list):\n"
        f"{json.dumps(predicted_scores, indent=2)}\n\n"
        f"These anchors are mathematically derived — not a model opinion. Your final score "
        f"for each section MUST stay within ±0.5 of its anchor unless you identify a clear "
        f"error in Agent 2's reasoning. Errors that REQUIRE correction regardless of anchor distance:\n"
        f"  • Same-band stacking: two entries penalising the same rubric penalty band\n"
        f"  • Same-element cascading: the same specific item (same FR number, same test case "
        f"identifier) appears as evidence in two entries — if the second error would not exist "
        f"independently without the first, remove the second deduction\n"
        f"  • Full deduction applied to a partial violation (the student clearly attempted the "
        f"criterion but fell short for a minority of items — this warrants a half or quarter "
        f"deduction, not the maximum)\n"
        f"When you identify any of the above, correct it and state the reason. "
        f"If you deviate beyond ±0.5 on any section, state the specific correction in that section's justification.\n\n"
        f"STUDENT SUBMISSION (for reference):\n{parsed['full_text']}\n\n"
        f"Produce your final grading decision and feedback.\n\n"
        f"IMPORTANT: In your extended thinking, begin each criterion's reasoning with:\n"
        f"=== TOPOLOGY: <criterion_key> ===\n"
        f"The criterion keys for this submission are: {criterion_keys}\n\n"
        f"Return JSON:\n{schema}"
    )

    response = client.messages.create(
        model=AGENT3_MODEL,
        max_tokens=12000,
        thinking={"type": "enabled", "budget_tokens": AGENT3_THINKING_BUDGET},
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )

    # ── Extract thinking trace and answer ──────────────────────────────────────
    thinking_text = ""
    answer_text   = ""

    for block in response.content:
        if block.type == "thinking":
            thinking_text += block.thinking
        elif block.type == "text":
            answer_text += block.text

    print("\n" + "=" * 60)
    print("TRACE AGENT — THINKING TRACE")
    print("The model's internal deliberation, exposed and parseable.")
    print("=" * 60)
    print(thinking_text)
    print("=" * 60)
    print("END OF THINKING TRACE")
    print("=" * 60 + "\n")

    uncertainty = parse_uncertainty(thinking_text)

    result = _parse_json_response(answer_text)
    result["uncertainty_analysis"] = uncertainty
    result["thinking_trace"]       = thinking_text

    if uncertainty["routing"] == "HUMAN_REVIEW":
        result["routing"]["decision"] = "HUMAN_REVIEW"
        density = uncertainty["hedge_density"]
        retractions = uncertainty["retraction_count"]
        criteria_str = ", ".join(uncertainty["flagged_criteria"]) or "trace-level"
        result["routing"]["reason"] = (
            f"Uncertainty analysis: hedge density {density:.2f} > {_HEDGE_DENSITY_THRESHOLD} "
            f"with only {retractions} explicit retraction(s) (rescue threshold "
            f"{_VERIFY_RESCUE_COUNT}); doubt concentrated in: {criteria_str}"
        )

    return result


def _parse_json_response(text: str) -> dict:
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end   = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not parse JSON from agent3 response:\n{text[:500]}")


# ── Standalone test ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from pipeline.runner import parse_submission
    from agents.agent0_prepare import run_preparation_agent
    from agents.agent1_checklist import run_checklist_agent
    from agents.agent2_error import run_error_agent
    from config import SUBMISSIONS_DIR

    submission_path = SUBMISSIONS_DIR / "submission.md"
    parsed      = parse_submission(submission_path)
    preparation = run_preparation_agent()
    checklist   = run_checklist_agent(parsed, preparation)
    errors      = run_error_agent(parsed, checklist, preparation)

    print("Running Agent 3 — TRACE Reasoning (Claude + Extended Thinking)...")
    result = run_trace_agent(parsed, checklist, errors, preparation)

    print("\nFINAL GRADING RESULT:")
    summary = {k: v for k, v in result.items() if k != "thinking_trace"}
    print(json.dumps(summary, indent=2))
