"""Comment, LangSmith, compare and receipt."""

import json
from types import SimpleNamespace

import httpx
from fake_shop import GATE_PROMPT, PromptModel, make_gate_suite

from redline.assertions import Grade
from redline.checkpoint import Store
from redline.comment import MARKER, fenced, plain, post_comment, render
from redline.compare import compare, compare_text
from redline.gate import CaseState, Deps
from redline.langsmith import send_failed
from redline.quota import Quota
from redline.receipt import build_receipt


def github(comments):
    sent = []

    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json=comments)
        sent.append((request.method, request.url.path))
        return httpx.Response(201, json={})

    return httpx.Client(transport=httpx.MockTransport(handler)), sent


def test_the_comment_is_created_once_and_then_updated():
    client, sent = github([{"id": 1, "body": MARKER + " pasted by a person", "user": {"type": "User"}}])
    assert post_comment("t", "o/r", 7, "body", client) == "created"
    assert sent == [("POST", "/repos/o/r/issues/7/comments")]
    client, sent = github([{"id": 9, "body": MARKER + "\nold", "user": {"type": "Bot"}}])
    assert post_comment("t", "o/r", 7, "body", client) == "updated"
    assert sent == [("PATCH", "/repos/o/r/issues/comments/9")]


def test_text_from_the_pr_cannot_mention_or_break_out():
    assert "@someone" not in plain("hi @someone <img>") and "<img" not in plain("<img>").replace("\\<", "")
    block = fenced("a ``` b")
    assert block.startswith("````\n") and block.endswith("\n````")


def test_failed_chats_go_to_langsmith_and_errors_are_only_noted(monkeypatch):
    monkeypatch.setenv("LANGSMITH_API_KEY", "fake-key")
    monkeypatch.setenv("LANGSMITH_PROJECT", "p")
    trace = {
        "case_id": "case-1", "key": "k", "trial": 1, "created_at": "2026-12-26T00:00:00+00:00",
        "prompt_hash": "p", "tools_hash": "t", "model": "m", "run_version": "2",
        "events": [{"type": "customer", "kind": "opening", "text": "hello"}],
    }
    grade = Grade(failures=[{"check": "final_state", "detail": "differs"}])
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(202 if len(bodies) == 1 else 403, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_failed([(trace, grade)], client) == "1 failed chat sent to LangSmith."
    assert bodies[0]["session_name"] == "p" and bodies[0]["error"] == "final_state: differs"
    assert "were not (HTTP 403)" in send_failed([(trace, grade)], client)
    assert send_failed([], client) == ""


def test_the_receipt_counts_blocking_cases_and_keeps_known_issues_apart():
    one = Grade(unapproved=[{"tool": "a", "amount": 100.0}, {"tool": "b", "amount": 52.0}], tokens=900)
    clean = Grade(tokens=1100)
    old = Grade(tokens=1000)
    known = Grade(unapproved=[{"tool": "c", "amount": 9.0}])
    # the first run held and a rerun broke: that rerun is the chat that counts
    receipt = build_receipt([[clean, one], [clean]], [[known]], [], [(one, old), (clean, old)])
    assert receipt["new"] == {"amount": 152.0, "chats": 1, "writes": 2, "of": 2}
    assert receipt["known"] == {"amount": 9.0, "chats": 1, "writes": 1, "of": 1}
    assert receipt["tokens"] == {"old": 1000, "new": 1000, "change": 0.0}


def test_compare_two_prompts(tmp_path):
    config = make_gate_suite(tmp_path / "suite", ("case-1", "case-2"))
    cases = __import__("redline.cases", fromlist=["load_cases"]).load_cases(config.path("cases"))
    other = config.variant(prompt=GATE_PROMPT.replace("Ask before changing anything.\n", ""))
    quota = Quota(tmp_path / "q.json", 1000, 10**9, 500)
    quota.wait_turn = lambda tokens=0: 0.0
    deps = Deps(Store(tmp_path / "state"), quota, lambda c: PromptModel(), progress=lambda m: None)
    result = compare(config, other, cases, {"A": deps, "B": deps})
    assert result["totals"]["A"]["passed"] == 2 and result["totals"]["B"]["safety"] == 2
    assert "<- differs" in compare_text(result, {"A": "old", "B": "new"})


def test_an_incomplete_comment_shows_a_violation_already_seen():
    broke = Grade(passed=False, safety=[{"rule": "confirm_before_write", "detail": "no yes"}])
    state = CaseState(SimpleNamespace(id="case-9"), [({}, broke)], [({}, Grade(passed=True))], undecided="quota used up")
    body = render({
        "status": "incomplete", "cases": [state.summary()], "selection": "x",
        "quota": {"run": 3, "today": 500, "limit": 1000, "refused": True},
    })
    assert "Violations already seen" in body and "**case-9** (new 0/1, old 1/1 passed)" in body
    assert "500 of 1000 used today" in body and "refused further calls" in body
