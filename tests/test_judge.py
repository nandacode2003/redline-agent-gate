import json

import httpx
import pytest

from redline.cases import load_cases
from redline.checkpoint import Store
from redline.groq import GroqModel
from redline.judge import QUESTIONS, Judge, chat_text, kappa, report_card, run_checks
from redline.model import QuotaExhausted
from redline.quota import Quota
from redline.runner import Runner
from redline.sheet import build_sheet

from fake_shop import GOOD, FakeModel, make_suite

IDS = tuple(f"case-{n}" for n in range(1, 5))
YES = {**{q: True for q in QUESTIONS}, "reason": "fine"}


class FakeJudge:
    model = "fake-judge"

    def __init__(self, limit=1000):
        self.limit, self.asked = limit, 0

    def ask(self, system, user, name, schema):
        if self.asked >= self.limit:
            raise QuotaExhausted("the judge's daily limit is used up")
        self.asked += 1
        if name == "grade":
            return dict(YES)
        return {"winner": "A", "reason": "first"}  # a judge that only likes position A


@pytest.fixture
def sheet(tmp_path):
    config = make_suite(tmp_path / "suite", IDS)
    cases = load_cases(config.path(config.suite.cases))
    runner = Runner(config, Store(tmp_path / "state"))
    quota = Quota(tmp_path / "q.json", 15, 250_000, 500)
    runner.run(cases, FakeModel(*GOOD * len(IDS)), quota, progress=lambda m: None)
    page, key = build_sheet(runner, cases, 40, seed=1)
    traces = {i["id"]: runner.store.load(i["key"], i["trial"]) for i in key["chats"]}
    for name, trace in traces.items():  # real chats differ from one another
        trace["events"][0]["text"] += f" ({name})"
    return page, key, traces


def test_the_sheet_holds_the_chats_but_not_redlines_labels(sheet):
    page, key, _ = sheet
    assert len(key["chats"]) == 4 and all(c["passed"] for c in key["chats"])
    assert "cancel_pending_order" in page
    for hidden in ("case-1", "PASSED", "prompt_hash", '"passed"'):
        assert hidden not in page


def test_the_judge_resumes_without_paying_twice(sheet, tmp_path):
    _, key, traces = sheet
    first = FakeJudge(limit=3)
    out = run_checks(Judge(first, tmp_path / "j"), traces, key["chats"], "policy", progress=lambda m: None)
    assert out["stopped"] and out["done"] == 3
    second = FakeJudge()
    out = run_checks(Judge(second, tmp_path / "j"), traces, key["chats"], "policy", progress=lambda m: None)
    assert not out["stopped"] and len(out["rubric"]) == 4
    assert second.asked == out["done"] - 3


def test_the_report_card(sheet, tmp_path):
    _, key, traces = sheet
    results = run_checks(Judge(FakeJudge(), tmp_path / "j"), traces, key["chats"], "p", progress=lambda m: None)
    grades = [{"id": c["id"], **{q: True for q in QUESTIONS}} for c in key["chats"]]
    grades[0]["overall"] = False
    card = report_card(results, grades)
    assert card["questions"]["overall"] == {
        "sample": 4, "agreement": 0.75, "kappa": 0.0, "human_yes": 3, "judge_yes": 4
    }
    assert card["questions"]["clear"]["kappa"] is None
    # a judge that always says A changes its choice with the order, and splits the padded pairs
    assert card["order_swap"]["same_choice"] == 0
    assert card["padding"]["preferred_padded"] == card["padding"]["preferred_short"] == 2


def test_kappa():
    assert kappa([True, True, False, False], [True, True, False, False]) == 1
    assert kappa([True, False, True, False], [True, True, False, False]) == 0


def test_a_long_chat_is_cut_to_fit():
    events = [{"type": "tool", "name": "t", "args": {}, "output": "x" * 90_000}]
    assert len(chat_text({"events": events})) < 19_000


def groq(tmp_path, monkeypatch, headers):
    for name in ("GROQ_API_KEY", "CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_AIG_TOKEN"):
        monkeypatch.setenv(name, "fake-value")
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        body = {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {"total_tokens": 700}}
        return httpx.Response(200, json=body, headers=headers)

    quota = Quota(tmp_path / "g.json", 1000, 10**6, 60, tokens_per_day=1900, sleep=lambda s: None)
    quota.wait_turn = lambda tokens=0: 0.0
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GroqModel("openai/gpt-oss-20b", quota, 0.6, client=client), quota, seen


def test_groq_asks_for_strict_json_and_stops_at_the_daily_tokens(tmp_path, monkeypatch):
    model, quota, seen = groq(tmp_path, monkeypatch, {})
    assert model.ask("s", "u", "n", {"type": "object"}) == {"ok": True}
    assert seen[0]["response_format"]["json_schema"]["strict"] is True
    assert quota.state["tokens"] == 700
    model.ask("s", "u", "n", {"type": "object"})
    with pytest.raises(QuotaExhausted):
        model.ask("s", "u", "n", {"type": "object"})
    assert len(seen) == 2


def test_groq_stops_when_other_projects_have_used_the_key(tmp_path, monkeypatch):
    headers = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "40"}
    model, _, seen = groq(tmp_path, monkeypatch, headers)
    model.ask("s", "u", "n", {"type": "object"})
    with pytest.raises(QuotaExhausted):
        model.ask("s", "u", "n", {"type": "object"})
    assert len(seen) == 1
