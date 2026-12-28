"""Two machines sharing one API. No network and no database."""

import pytest
from fake_shop import GOOD, FakeModel, make_suite
from fastapi.testclient import TestClient

from redline.api_client import ApiClient, ApiUnavailable
from redline.cases import load_cases
from redline.checkpoint import SyncedStore
from redline.cli import _quota
from redline.model import QuotaExhausted
from redline.quota import SharedQuota
from redline.runner import NotEnoughQuota, Runner
from redline_api.main import create_app

IDS = ("case-1", "case-2", "case-3")


class Memory:
    """The chats and quota parts of the repository, held in memory."""

    def __init__(self):
        self.chats, self.counts = {}, {}

    def find_chats(self, keys):
        return [trace for (key, _), trace in sorted(self.chats.items()) if key in keys]

    def save_chat(self, trace):
        return self.chats.setdefault((trace["key"], trace["trial"]), trace)

    def _slot(self, model, day):
        return self.counts.setdefault((model, day), {"used": 0, "tokens": 0})

    def quota(self, model, day):
        return dict(self._slot(model, day))

    def quota_report(self, model, day, at_least, tokens):
        slot = self._slot(model, day)
        slot["used"] = max(slot["used"], at_least)
        slot["tokens"] += tokens
        return dict(slot)

    def quota_grant(self, model, day, per_day, tokens_per_day, spacing, tokens):
        slot = self._slot(model, day)
        slot["tokens"] += tokens
        granted = slot["used"] < per_day
        slot["used"] += granted
        return {"granted": granted, "wait_s": 0.0, **slot}


class Counting(FakeModel):
    """Takes a turn from the quota before each answer, as the real client does."""

    def __init__(self, quota, *script):
        super().__init__(*script)
        self.quota = quota

    def generate(self, *args):
        self.quota.acquire()
        return super().generate(*args)


@pytest.fixture
def world(tmp_path):
    config = make_suite(tmp_path / "suite", IDS)
    cases = load_cases(config.path(config.suite.cases))
    app = create_app(Memory(), "token")

    def machine(name, rpd=500):
        api = ApiClient("http://testserver", "token", client=TestClient(app), sleep=lambda s: None)
        runner = Runner(config, SyncedStore(tmp_path / name, api))
        quota = SharedQuota(
            api, "m", tmp_path / name / "quota.json", 15, 250_000, rpd, sleep=lambda s: None
        )
        return runner, quota

    return cases, machine


def quiet(*_):
    pass


def test_quota_used_on_one_machine_is_seen_on_the_other(world):
    cases, machine = world
    laptop, laptop_quota = machine("laptop", rpd=30)
    laptop.run(cases[:1], Counting(laptop_quota, *GOOD), laptop_quota, progress=quiet)
    ci, ci_quota = machine("ci", rpd=30)
    assert ci_quota.used == 4 and ci_quota.remaining == 26
    with pytest.raises(NotEnoughQuota):
        machine("ci", rpd=12)[0].run(cases, FakeModel(), machine("ci", rpd=12)[1], progress=quiet)


def test_the_last_request_of_the_day_goes_to_only_one_machine(world):
    _, machine = world
    one, two = machine("one", rpd=1)[1], machine("two", rpd=1)[1]
    one.acquire()
    with pytest.raises(QuotaExhausted):
        two.acquire()


def test_a_chat_run_on_one_machine_is_reused_and_a_run_resumes_on_the_other(world):
    cases, machine = world
    laptop, laptop_quota = machine("laptop")
    model = Counting(laptop_quota, *GOOD, QuotaExhausted("used up"))
    unrun = laptop.run(cases, model, laptop_quota, progress=quiet)
    assert set(unrun) == {"case-2", "case-3"}

    ci, ci_quota = machine("ci")
    assert [c.id for c in ci.pending(cases, 1)] == ["case-2", "case-3"]
    second = Counting(ci_quota, *GOOD, *GOOD)
    assert ci.run(cases, second, ci_quota, progress=quiet) == {} and not second.script
    assert [c.id for c in laptop.pending(cases, 2)] == list(IDS)
    again, _ = machine("third")
    assert again.pending(cases, 1) == []


def test_earlier_local_requests_are_reported_when_sharing_starts(world, tmp_path):
    _, machine = world
    _, first = machine("laptop")
    first.acquire()
    state = dict(first.state, requests=400)
    (tmp_path / "laptop" / "quota.json").write_text(__import__("json").dumps(state), encoding="utf-8")
    assert machine("laptop")[1].used == 400
    assert machine("ci")[1].used == 400


def test_an_unreachable_api_is_a_provider_problem(tmp_path):
    import httpx

    def refuse(request):
        raise httpx.ConnectError("no")

    api = ApiClient(
        "http://x", "token", client=httpx.Client(transport=httpx.MockTransport(refuse)), sleep=lambda s: None
    )
    with pytest.raises(ApiUnavailable):
        api.get("/v1/quota")


def test_the_new_endpoints_need_the_token():
    api = TestClient(create_app(Memory(), "token"))
    assert api.post("/v1/chats/lookup", json={"keys": ["a" * 64]}).status_code == 401
    assert api.get("/v1/quota", params={"model": "m", "day": "2026-01-01"}).status_code == 401
    assert api.post("/v1/quota/grant", json={}).status_code == 401
    assert api.get(f"/v1/judge/{'a' * 64}").status_code == 401


def test_a_refusal_keeps_the_real_count_and_stops_every_machine(world):
    _, machine = world
    _, first = machine("one", rpd=1000)
    first.acquire()
    first.exhaust()
    assert first.used == 1 and first.refused and first.remaining == 0
    _, second = machine("two", rpd=1000)
    assert second.used == 1 and second.remaining == 0
    with pytest.raises(QuotaExhausted):
        second.acquire()


def test_a_named_account_has_its_own_count(tmp_path):
    config = make_suite(tmp_path / "suite")
    app = create_app(Memory(), "token")
    api = ApiClient("http://testserver", "token", client=TestClient(app), sleep=lambda s: None)
    old = _quota(config, tmp_path / "old" / ".env", api)
    old.acquire()
    other = config.limits.model_copy(update={"account": "second"})
    new = _quota(config.model_copy(update={"limits": other}), tmp_path / "new" / ".env", api)
    assert old.used == 1 and new.used == 0 and new.model == "fake-model@second"
