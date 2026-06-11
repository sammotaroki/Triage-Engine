"""Offline tests for src.scorer's defensive response parsing and retry logic.
The Anthropic API call is mocked so the suite runs without an API key.
"""

import json

import pytest

import src.scorer as scorer

VALID_PAYLOAD = {
    "candidate_name": "Maya Lindqvist",
    "score": 86,
    "summary": "Senior backend dev with 7 years of Python.\nStrong match for the role.",
    "red_flags": [],
    "recommend": "shortlist",
    "reply_draft": "Hi Maya, thanks for applying. Your background is a strong fit. We'd like to invite you to an interview.",
}


@pytest.fixture(autouse=True)
def isolate_error_log(tmp_path, monkeypatch):
    monkeypatch.setattr(scorer, "ERROR_LOG", tmp_path / "errors.log")


def mock_api(monkeypatch, responses):
    """Make _call_api return each response in order."""
    queue = list(responses)
    monkeypatch.setattr(scorer, "_call_api", lambda cv, spec: queue.pop(0))


def test_clean_json(monkeypatch):
    mock_api(monkeypatch, [json.dumps(VALID_PAYLOAD)])
    result = scorer.score_cv("cv", "spec")
    assert result["score"] == 86
    assert result["recommend"] == "shortlist"


def test_markdown_fenced_json(monkeypatch):
    mock_api(monkeypatch, ["```json\n" + json.dumps(VALID_PAYLOAD) + "\n```"])
    result = scorer.score_cv("cv", "spec")
    assert result["candidate_name"] == "Maya Lindqvist"


def test_json_with_surrounding_prose(monkeypatch):
    mock_api(monkeypatch, ["Here is the assessment:\n" + json.dumps(VALID_PAYLOAD) + "\nLet me know!"])
    assert scorer.score_cv("cv", "spec")["score"] == 86


def test_retry_on_invalid_json(monkeypatch):
    mock_api(monkeypatch, ["not json at all", json.dumps(VALID_PAYLOAD)])
    result = scorer.score_cv("cv", "spec")
    assert result is not None
    assert result["score"] == 86


def test_failure_logged_not_raised(monkeypatch):
    mock_api(monkeypatch, ["garbage", "{broken json"])
    assert scorer.score_cv("cv", "spec") is None
    log = scorer.ERROR_LOG.read_text()
    assert "score_cv" in log and "failed after 2 attempts" in log


def test_score_clamped_and_recommend_normalized(monkeypatch):
    payload = dict(VALID_PAYLOAD, score=140.7, recommend=" Shortlist ")
    mock_api(monkeypatch, [json.dumps(payload)])
    result = scorer.score_cv("cv", "spec")
    assert result["score"] == 100
    assert result["recommend"] == "shortlist"


def test_missing_key_triggers_retry_then_failure(monkeypatch):
    incomplete = {k: v for k, v in VALID_PAYLOAD.items() if k != "reply_draft"}
    mock_api(monkeypatch, [json.dumps(incomplete), json.dumps(incomplete)])
    assert scorer.score_cv("cv", "spec") is None
