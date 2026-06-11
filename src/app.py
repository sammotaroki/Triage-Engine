"""Triage Engine dashboard — a read-only FastAPI app rendering data/results.csv.

Run:
    uvicorn src.app:app --reload
    open http://localhost:8000
"""

import csv
import html
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
RESULTS_CSV = ROOT / "data" / "results.csv"
META_FILE = ROOT / "data" / "last_run.json"

app = FastAPI(title="Triage Engine")


def load_rows() -> list[dict]:
    if not RESULTS_CSV.exists():
        return []
    with RESULTS_CSV.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        try:
            row["_score"] = int(row.get("score") or -1)
        except ValueError:
            row["_score"] = -1
    rows.sort(key=lambda r: r["_score"], reverse=True)
    return rows


def load_job_title() -> str:
    if META_FILE.exists():
        try:
            return json.loads(META_FILE.read_text(encoding="utf-8")).get("job_title", "—")
        except (json.JSONDecodeError, OSError):
            pass
    return "—"


def score_class(score: int) -> str:
    if score >= 75:
        return "green"
    if score >= 50:
        return "amber"
    return "red"


def render_row(idx: int, row: dict) -> str:
    status = row.get("status", "")
    name = row.get("candidate_name") or "(unknown)"
    recommend = row.get("recommend") or "—"
    summary = row.get("summary", "")
    red_flags = row.get("red_flags", "")
    reply = row.get("reply_draft", "")
    score = row["_score"]

    if status == "scored":
        badge = f'<span class="badge {score_class(score)}">{score}</span>'
    else:
        badge = '<span class="badge gray">n/a</span>'
        name = row.get("filename", name)
        recommend = status.replace("_", " ")

    flags_html = (
        "".join(f'<span class="flag">{html.escape(f.strip())}</span>' for f in red_flags.split(";") if f.strip())
        or '<span class="noflags">none</span>'
    )

    detail = (
        f'<div class="reply-box"><div class="reply-head">Drafted reply'
        f'<button class="copy-btn" data-reply-for="reply-{idx}">Copy</button></div>'
        f'<p id="reply-{idx}" class="reply-text">{html.escape(reply) or "—"}</p>'
        f'<div class="meta">file: {html.escape(row.get("filename", ""))} · scored: {html.escape(row.get("timestamp", ""))}</div></div>'
    )

    return f"""
    <tr class="row" data-target="detail-{idx}">
      <td class="name">{html.escape(name)}</td>
      <td>{badge}</td>
      <td><span class="rec rec-{html.escape(recommend.split()[0] if recommend != '—' else 'none')}">{html.escape(recommend)}</span></td>
      <td class="summary"><div class="clamp">{html.escape(summary)}</div></td>
      <td class="flags">{flags_html}</td>
    </tr>
    <tr class="detail" id="detail-{idx}"><td colspan="5">{detail}</td></tr>"""


CSS = """
:root { --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f8fafc; --card:#ffffff; --accent:#1d4ed8; }
* { box-sizing:border-box; margin:0; }
body { font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif; background:var(--bg); color:var(--ink); }
.wrap { max-width:1100px; margin:0 auto; padding:32px 20px 64px; }
header h1 { font-size:22px; letter-spacing:-.02em; }
header .sub { color:var(--muted); margin-top:4px; font-size:14px; }
.stats { display:flex; gap:12px; margin:20px 0 24px; flex-wrap:wrap; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 18px; min-width:130px; }
.stat .num { font-size:22px; font-weight:700; }
.stat .lbl { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.05em; margin-top:2px; }
.stat.shortlist .num { color:#15803d; } .stat.maybe .num { color:#b45309; } .stat.decline .num { color:#b91c1c; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; }
thead th { text-align:left; font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); padding:10px 14px; border-bottom:1px solid var(--line); background:#f1f5f9; }
tbody td { padding:12px 14px; border-bottom:1px solid var(--line); vertical-align:top; font-size:14px; }
tr.row { cursor:pointer; }
tr.row:hover { background:#f1f5f9; }
.name { font-weight:600; white-space:nowrap; }
.badge { display:inline-block; min-width:42px; text-align:center; padding:4px 10px; border-radius:999px; font-weight:700; font-size:13px; color:#fff; }
.badge.green { background:#16a34a; } .badge.amber { background:#d97706; } .badge.red { background:#dc2626; } .badge.gray { background:#9ca3af; }
.rec { font-size:13px; font-weight:600; text-transform:capitalize; }
.rec-shortlist { color:#15803d; } .rec-maybe { color:#b45309; } .rec-decline { color:#b91c1c; } .rec-needs, .rec-error, .rec-none { color:var(--muted); }
.summary { max-width:380px; }
.summary .clamp { color:var(--ink); line-height:1.45; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.flags { max-width:240px; }
.flag { display:inline-block; background:#fef2f2; color:#b91c1c; border:1px solid #fecaca; border-radius:6px; padding:2px 8px; font-size:12px; margin:0 4px 4px 0; }
.noflags { color:var(--muted); font-size:13px; }
tr.detail { display:none; background:#f8fafc; }
tr.detail.open { display:table-row; }
.reply-box { padding:6px 4px; }
.reply-head { font-size:12px; font-weight:700; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); display:flex; align-items:center; gap:10px; }
.reply-text { margin-top:8px; font-size:14px; line-height:1.55; background:#fff; border:1px solid var(--line); border-radius:8px; padding:12px 14px; white-space:pre-wrap; }
.copy-btn { font-size:12px; border:1px solid var(--line); background:#fff; border-radius:6px; padding:3px 10px; cursor:pointer; color:var(--accent); font-weight:600; }
.copy-btn:hover { background:#eff6ff; }
.meta { margin-top:8px; font-size:12px; color:var(--muted); }
.empty { background:var(--card); border:1px dashed var(--line); border-radius:10px; padding:40px; text-align:center; color:var(--muted); }
"""

JS = """
document.querySelectorAll('tr.row').forEach(function (row) {
  row.addEventListener('click', function () {
    document.getElementById(row.dataset.target).classList.toggle('open');
  });
});
document.querySelectorAll('.copy-btn').forEach(function (btn) {
  btn.addEventListener('click', function (event) {
    event.stopPropagation();
    var text = document.getElementById(btn.dataset.replyFor).innerText;
    navigator.clipboard.writeText(text).then(function () {
      var old = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(function () { btn.textContent = old; }, 1200);
    });
  });
});
"""


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    rows = load_rows()
    job_title = load_job_title()

    counts = {"shortlist": 0, "maybe": 0, "decline": 0, "other": 0}
    for row in rows:
        counts[row.get("recommend") if row.get("recommend") in counts else "other"] += 1

    if rows:
        table = f"""
        <table>
          <thead><tr><th>Candidate</th><th>Score</th><th>Recommendation</th><th>Summary</th><th>Red flags</th></tr></thead>
          <tbody>{''.join(render_row(i, r) for i, r in enumerate(rows))}</tbody>
        </table>"""
    else:
        table = '<div class="empty">No results yet. Run the pipeline first:<br><code>python -m src.pipeline --job job_specs/backend_developer.md --input samples/</code></div>'

    stats = f"""
    <div class="stats">
      <div class="stat"><div class="num">{len(rows)}</div><div class="lbl">Candidates</div></div>
      <div class="stat shortlist"><div class="num">{counts['shortlist']}</div><div class="lbl">Shortlist</div></div>
      <div class="stat maybe"><div class="num">{counts['maybe']}</div><div class="lbl">Maybe</div></div>
      <div class="stat decline"><div class="num">{counts['decline']}</div><div class="lbl">Decline</div></div>
      <div class="stat"><div class="num">{counts['other']}</div><div class="lbl">Needs review</div></div>
    </div>"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Triage Engine — {html.escape(job_title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Triage Engine</h1>
    <div class="sub">Screening results for <strong>{html.escape(job_title)}</strong> · sorted by score · click a row for the drafted reply</div>
  </header>
  {stats}
  {table}
</div>
<script>{JS}</script>
</body>
</html>"""
