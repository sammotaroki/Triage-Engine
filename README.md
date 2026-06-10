# Triage Engine

Applicant screening automation demo for recruitment agencies. Drop CVs in a
folder, score every candidate against a job spec with Claude, and review the
ranked results in a clean local dashboard.

Local-first by design: no Docker, no auth, no database. The data store is a
CSV file.

## How it works

```
samples/ or intake/          job_specs/<role>.md
   (.pdf / .docx)                   |
        |                           |
        v                           v
   src/parser.py  ─────────►  src/scorer.py  ─────►  data/results.csv
   (text extraction)          (Anthropic API)              |
                                                           v
                                                      src/app.py
                                                  (FastAPI dashboard)
```

- **Parser** (`src/parser.py`) — extracts text from `.pdf` (pdfplumber) and
  `.docx` (python-docx). Image-based PDFs with almost no extractable text are
  flagged `needs_manual_review` instead of crashing the run.
- **Scorer** (`src/scorer.py`) — sends the CV and the job spec to Claude
  (`claude-sonnet-4-20250514`) and gets back a structured assessment: score
  (0–100, weighted: must-have skills 50%, relevant experience 30%, trajectory
  20%), summary, red flags, recommendation, and a drafted reply. Responses are
  parsed defensively (markdown fences stripped, one retry on invalid JSON) and
  failures are logged to `data/errors.log` instead of raising.
- **Pipeline** (`src/pipeline.py`) — runs parse → score for every CV in a
  folder and appends one row per CV to `data/results.csv`.
- **Dashboard** (`src/app.py`) — read-only FastAPI page that renders the CSV:
  ranked table, colored score badges, red flags, and an expandable drafted
  reply with a copy button per candidate.

## Setup

Requires Python 3.11+ and an Anthropic API key.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then put your key in .env
```

`.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
```

## Demo (three commands)

```bash
# 1. Generate 30 fictional sample CVs (PDF) + 3 job specs.
#    10 per role (Senior Accountant, Backend Developer, Sales Manager),
#    with deliberately varied quality: 3 strong, 4 mediocre, 2 weak,
#    1 keyword-stuffed mass application per role.
python -m src.generate_cvs

# 2. Score every sample CV against the Backend Developer spec.
#    Appends rows to data/results.csv with a live progress line per CV.
python -m src.pipeline --job job_specs/backend_developer.md --input samples/

# 3. Serve the dashboard, then open http://localhost:8000
uvicorn src.app:app --reload
```

To screen real applicants, drop their `.pdf`/`.docx` files into `intake/` and
run the pipeline with `--input intake/`.

## Project structure

```
triage-engine/
├── intake/              # drop real CVs here (.pdf / .docx)
├── data/
│   ├── results.csv      # scored output (created by the pipeline)
│   └── errors.log       # scoring/parsing failures (created on demand)
├── samples/             # generated fictional CVs
├── job_specs/           # one .md job spec per role
├── src/
│   ├── generate_cvs.py  # sample data generator (Anthropic + reportlab)
│   ├── parser.py        # PDF/DOCX text extraction
│   ├── scorer.py        # Claude scoring with defensive JSON parsing
│   ├── pipeline.py      # CLI: parse → score → append to CSV
│   └── app.py           # FastAPI dashboard (read-only)
├── tests/               # offline unit tests (no API key needed)
├── .env.example
├── requirements.txt
└── README.md
```

## results.csv columns

`timestamp, filename, candidate_name, score, recommend, summary, red_flags, reply_draft, status`

`status` is one of `scored`, `needs_manual_review` (image-based/unreadable
PDF), or `error` (parse or scoring failure — details in `data/errors.log`).

## Tests

The parser and scorer test suites run offline (the Anthropic call is mocked):

```bash
python -m pytest tests/
```

## Notes

- All generated candidates, companies, and contact details are fictional.
- The pipeline only ever appends to `data/results.csv`; delete the file for a
  fresh run.
- The scorer sleeps 1 second between API calls and the system prompt treats
  keyword-stuffed generic CVs as a red flag, so blast applications rank below
  genuine strong matches.
