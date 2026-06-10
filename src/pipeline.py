"""Triage pipeline: parse every CV in a folder, score it against a job spec,
and append one row per CV to data/results.csv.

Usage:
    python -m src.pipeline --job job_specs/backend_developer.md --input samples/
"""

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from src.parser import NEEDS_MANUAL_REVIEW, extract_text
from src.scorer import log_error, score_cv

ROOT = Path(__file__).resolve().parent.parent
RESULTS_CSV = ROOT / "data" / "results.csv"
META_FILE = ROOT / "data" / "last_run.json"

COLUMNS = [
    "timestamp", "filename", "candidate_name", "score", "recommend",
    "summary", "red_flags", "reply_draft", "status",
]

SUPPORTED_SUFFIXES = {".pdf", ".docx"}


def job_title_from_spec(spec_path: Path, spec_text: str) -> str:
    for line in spec_text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return spec_path.stem.replace("_", " ").title()


def append_row(row: dict) -> None:
    RESULTS_CSV.parent.mkdir(exist_ok=True)
    write_header = not RESULTS_CSV.exists() or RESULTS_CSV.stat().st_size == 0
    with RESULTS_CSV.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def process_file(path: Path, job_spec: str) -> dict:
    base = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "filename": path.name,
        "candidate_name": "", "score": "", "recommend": "",
        "summary": "", "red_flags": "", "reply_draft": "",
    }

    try:
        text = extract_text(path)
    except Exception as exc:
        log_error("pipeline", f"{path.name}: parse failed: {exc}")
        return {**base, "status": "error", "summary": f"Could not parse file: {exc}"}

    if text == NEEDS_MANUAL_REVIEW:
        return {
            **base, "status": "needs_manual_review",
            "summary": "PDF yielded almost no text (likely image-based scan).",
        }

    result = score_cv(text, job_spec)
    if result is None:
        return {**base, "status": "error", "summary": "Scoring failed — see data/errors.log."}

    return {
        **base,
        "candidate_name": result["candidate_name"],
        "score": result["score"],
        "recommend": result["recommend"],
        "summary": re.sub(r"\s+", " ", result["summary"]).strip(),
        "red_flags": "; ".join(result["red_flags"]),
        "reply_draft": result["reply_draft"],
        "status": "scored",
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Score every CV in a folder against a job spec.")
    ap.add_argument("--job", required=True, help="Path to a job spec .md file")
    ap.add_argument("--input", required=True, help="Folder containing .pdf/.docx CVs")
    args = ap.parse_args()

    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ERROR: ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")

    spec_path = Path(args.job)
    input_dir = Path(args.input)
    if not spec_path.is_file():
        sys.exit(f"ERROR: job spec not found: {spec_path}")
    if not input_dir.is_dir():
        sys.exit(f"ERROR: input folder not found: {input_dir}")

    job_spec = spec_path.read_text(encoding="utf-8")
    job_title = job_title_from_spec(spec_path, job_spec)

    files = sorted(p for p in input_dir.iterdir() if p.suffix.lower() in SUPPORTED_SUFFIXES)
    if not files:
        sys.exit(f"ERROR: no .pdf/.docx files in {input_dir}")

    META_FILE.parent.mkdir(exist_ok=True)
    META_FILE.write_text(json.dumps({
        "job_title": job_title,
        "job_spec": str(spec_path),
        "started": datetime.now().isoformat(timespec="seconds"),
    }, indent=2), encoding="utf-8")

    print(f"Triage Engine — scoring {len(files)} CVs against: {job_title}\n")

    for i, path in enumerate(files, start=1):
        row = process_file(path, job_spec)
        append_row(row)

        if row["status"] == "scored":
            detail = f"{row['candidate_name']:<28} score {row['score']:>3}  {row['recommend']}"
        else:
            detail = f"{'—':<28} {row['status'].replace('_', ' ')}"
        print(f"[{i:>2}/{len(files)}] {path.name:<40} {detail}", flush=True)

    print(f"\nDone. Results appended to {RESULTS_CSV}")


if __name__ == "__main__":
    main()
