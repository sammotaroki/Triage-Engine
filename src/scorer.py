"""Score a CV against a job spec using the Anthropic API.

score_cv(cv_text, job_spec) -> dict | None
Returns the parsed scoring dict, or None after logging to data/errors.log
if the model response cannot be parsed (after one retry).
"""

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-4-20250514"
ROOT = Path(__file__).resolve().parent.parent
ERROR_LOG = ROOT / "data" / "errors.log"

SYSTEM_PROMPT = (
    "You are screening applicants for a recruitment agency. "
    "Be conservative with scores above 80. "
    "A generic keyword-stuffed CV is a red flag, not a match. "
    "Return ONLY valid JSON."
)

USER_PROMPT_TEMPLATE = """<job_spec>
{JOB_SPEC}
</job_spec>

<cv>
{CV_TEXT}
</cv>

Score this CV against the job spec. Respond with ONLY this JSON schema:
{{
  "candidate_name": "<extracted from CV>",
  "score": <0-100, weighted: must-have skills 50%, relevant experience 30%, trajectory 20%>,
  "summary": "<two lines max: who they are, why they fit or don't>",
  "red_flags": ["<gaps, inconsistencies, mismatches — empty if none>"],
  "recommend": "<shortlist | maybe | decline>",
  "reply_draft": "<3-sentence personalized response matching the recommendation>"
}}"""

REQUIRED_KEYS = {"candidate_name", "score", "summary", "red_flags", "recommend", "reply_draft"}
VALID_RECOMMENDATIONS = {"shortlist", "maybe", "decline"}

_client: Anthropic | None = None


def _get_client() -> Anthropic:
    global _client
    if _client is None:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")
        _client = Anthropic(api_key=api_key)
    return _client


def log_error(context: str, detail: str) -> None:
    ERROR_LOG.parent.mkdir(exist_ok=True)
    with ERROR_LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {context}: {detail}\n")


def _strip_fences(raw: str) -> str:
    """Remove markdown code fences and any text around the outermost JSON object."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    if not text.startswith("{"):
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            text = match.group(0)
    return text


def _parse_response(raw: str) -> dict:
    """Parse and normalize the model response. Raises ValueError if invalid."""
    try:
        data = json.loads(_strip_fences(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object, got {type(data).__name__}")

    missing = REQUIRED_KEYS - data.keys()
    if missing:
        raise ValueError(f"missing keys: {sorted(missing)}")

    try:
        data["score"] = max(0, min(100, int(round(float(data["score"])))))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"non-numeric score: {data['score']!r}") from exc

    recommend = str(data["recommend"]).strip().lower()
    if recommend not in VALID_RECOMMENDATIONS:
        raise ValueError(f"invalid recommend value: {data['recommend']!r}")
    data["recommend"] = recommend

    if not isinstance(data["red_flags"], list):
        data["red_flags"] = [str(data["red_flags"])] if data["red_flags"] else []
    data["red_flags"] = [str(flag) for flag in data["red_flags"]]

    for key in ("candidate_name", "summary", "reply_draft"):
        data[key] = str(data[key]).strip()

    return data


def _call_api(cv_text: str, job_spec: str) -> str:
    response = _get_client().messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": USER_PROMPT_TEMPLATE.format(JOB_SPEC=job_spec, CV_TEXT=cv_text),
            }
        ],
    )
    time.sleep(1)  # be gentle with the API between calls
    return response.content[0].text


def score_cv(cv_text: str, job_spec: str) -> dict | None:
    """Score a CV against a job spec. Returns None (and logs) on failure."""
    last_error = "unknown"
    for attempt in (1, 2):  # retry once on invalid JSON
        try:
            raw = _call_api(cv_text, job_spec)
        except Exception as exc:  # API/network errors should not crash the pipeline
            last_error = f"API call failed: {exc}"
            continue
        try:
            return _parse_response(raw)
        except ValueError as exc:
            last_error = f"{exc} | raw response: {raw[:500]!r}"

    log_error("score_cv", f"failed after 2 attempts: {last_error}")
    return None
