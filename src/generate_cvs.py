"""Generate fictional sample CVs (PDF) and job specs (.md) using the Anthropic API.

Usage:
    python -m src.generate_cvs

Produces:
    job_specs/<role>.md          one job spec per role
    samples/<name>_cv.pdf        30 CVs (10 per role) with deliberately varied quality
"""

import os
import re
import sys
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

load_dotenv()

MODEL = "claude-sonnet-4-20250514"
ROOT = Path(__file__).resolve().parent.parent
JOB_SPECS_DIR = ROOT / "job_specs"
SAMPLES_DIR = ROOT / "samples"

ROLES = {
    "senior_accountant": "Senior Accountant",
    "backend_developer": "Backend Developer",
    "sales_manager": "Sales Manager",
}

# Per role: 3 strong, 4 mediocre, 2 weak, 1 keyword-stuffed = 10 CVs
TIER_MIX = ["strong"] * 3 + ["mediocre"] * 4 + ["weak"] * 2 + ["stuffed"] * 1

TIER_INSTRUCTIONS = {
    "strong": (
        "A STRONG match: the candidate clearly meets every must-have in the job spec, "
        "has 5+ years of directly relevant experience with concrete, quantified "
        "achievements, and shows a coherent upward career trajectory."
    ),
    "mediocre": (
        "A MEDIOCRE / PARTIAL match: the candidate has some relevant skills but is "
        "missing one or two must-haves, or has noticeably less experience than "
        "required, or comes from an adjacent field. Plausible but not compelling."
    ),
    "weak": (
        "A WEAK / IRRELEVANT candidate: their background is in a different field with "
        "little or no overlap with the job spec (e.g. hospitality, graphic design, "
        "logistics). The CV itself is well-formed, the fit is just poor."
    ),
    "stuffed": (
        "A KEYWORD-STUFFED generic mass-application CV (an obvious AI-generated blast "
        "application): it crams in every buzzword and skill imaginable, including many "
        "lifted verbatim from the job spec, but contains no concrete achievements, no "
        "numbers, vague employer descriptions, and a generic objective statement that "
        "could apply to any job. It should look superficially impressive but hollow."
    ),
}

JOB_SPEC_PROMPT = """Write a job specification in Markdown for the role of {role} at a fictional mid-sized company (invent a realistic but clearly fictional company name).

Structure it exactly as:
# {role}
## About the company  (2-3 sentences)
## Responsibilities    (5-6 bullets)
## Must-have skills    (5-6 bullets, specific and testable)
## Nice-to-have        (3-4 bullets)
## What we offer       (3 bullets)

Keep it under 350 words. Return ONLY the markdown, no preamble."""

CV_PROMPT = """Generate one fictional CV for a candidate applying to the job below.

<job_spec>
{job_spec}
</job_spec>

Candidate profile to generate: {tier_instruction}

Hard rules:
- Entirely fictional: invented full name (varied ethnicity/gender across candidates, NOT one of: {used_names}), fictional companies, email like firstname.lastname@example.com, phone like +1 (555) 01XX format.
- Realistic CV structure in PLAIN TEXT (no markdown):
  line 1: full name
  line 2: job title / tagline
  line 3: contact line (email | phone | city)
  then sections with ALL-CAPS headers: PROFESSIONAL SUMMARY, EXPERIENCE, EDUCATION, SKILLS
  use "- " for bullet points, blank line between sections.
- 350-550 words total.
Return ONLY the CV text, no preamble or explanation."""


def _client() -> Anthropic:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("ERROR: ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")
    return Anthropic(api_key=api_key)


def _ask(client: Anthropic, prompt: str) -> str:
    response = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text.strip()


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_pdf(cv_text: str, out_path: Path) -> None:
    """Render plain-text CV content into a clean one/two-page PDF."""
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle("name", parent=styles["Title"], fontSize=18, spaceAfter=2)
    tagline_style = ParagraphStyle("tagline", parent=styles["Normal"], fontSize=11, textColor="#444444", spaceAfter=2)
    header_style = ParagraphStyle("header", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("body", parent=styles["Normal"], fontSize=10, leading=14)
    bullet_style = ParagraphStyle("bullet", parent=body_style, leftIndent=12, bulletIndent=2)

    lines = [line.rstrip() for line in cv_text.strip().splitlines()]
    flowables = []
    for i, line in enumerate(lines):
        if not line:
            flowables.append(Spacer(1, 4))
            continue
        text = _escape(line)
        if i == 0:
            flowables.append(Paragraph(text, name_style))
        elif i in (1, 2):
            flowables.append(Paragraph(text, tagline_style))
        elif re.fullmatch(r"[A-Z][A-Z &/\-]{2,39}", line):
            flowables.append(Paragraph(text, header_style))
        elif line.lstrip().startswith(("- ", "• ")):
            flowables.append(Paragraph(_escape(line.lstrip()[2:]), bullet_style, bulletText="-"))
        else:
            flowables.append(Paragraph(text, body_style))

    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
    )
    doc.build(flowables)


def main() -> None:
    client = _client()
    JOB_SPECS_DIR.mkdir(exist_ok=True)
    SAMPLES_DIR.mkdir(exist_ok=True)

    job_specs: dict[str, str] = {}
    for slug, role in ROLES.items():
        spec_path = JOB_SPECS_DIR / f"{slug}.md"
        print(f"[job spec] generating {spec_path.name} ...", flush=True)
        spec = _ask(client, JOB_SPEC_PROMPT.format(role=role))
        spec_path.write_text(spec, encoding="utf-8")
        job_specs[slug] = spec
        time.sleep(1)

    used_names: list[str] = []
    total = 0
    for slug, role in ROLES.items():
        for n, tier in enumerate(TIER_MIX, start=1):
            prompt = CV_PROMPT.format(
                job_spec=job_specs[slug],
                tier_instruction=TIER_INSTRUCTIONS[tier],
                used_names=", ".join(used_names) or "none yet",
            )
            cv_text = _ask(client, prompt)
            candidate_name = cv_text.strip().splitlines()[0].strip()
            used_names.append(candidate_name)

            filename = f"{_slugify(candidate_name) or f'{slug}_{n}'}_cv.pdf"
            out_path = SAMPLES_DIR / filename
            counter = 2
            while out_path.exists():
                out_path = SAMPLES_DIR / f"{filename[:-4]}_{counter}.pdf"
                counter += 1

            render_pdf(cv_text, out_path)
            total += 1
            print(f"[{total:2d}/30] {role:<18} {tier:<8} -> {out_path.name}", flush=True)
            time.sleep(1)

    print(f"\nDone: {total} CVs in {SAMPLES_DIR}/, {len(ROLES)} job specs in {JOB_SPECS_DIR}/")


if __name__ == "__main__":
    main()
