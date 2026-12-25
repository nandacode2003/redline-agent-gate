import httpx
import pytest

from redline.env import redact
from redline.gemini import GeminiModel
from redline.model import FatalProviderError, ProviderError, QuotaExhausted
from redline.quota import Quota


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


ANSWER = {
    "candidates": [{"content": {"parts": [{"text": "hi"}]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2, "totalTokenCount": 12},
}


@pytest.fixture(autouse=True)
def fake_secrets(monkeypatch):
    for name in ("GEMINI_API_KEY", "CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_AIG_TOKEN"):
        monkeypatch.setenv(name, f"fake-{name.lower()}")


def client(tmp_path, *responses, clock=None):
    clock = clock or Clock()
    seen, queue, sleeps = [], list(responses), []

    def handler(request):
        seen.append(request)
        return queue.pop(0)

    def sleep(seconds):
        sleeps.append(seconds)
        clock.sleep(seconds)

    quota = Quota(tmp_path / "q.json", 15, 250_000, 500, clock=clock, sleep=clock.sleep)
    model = GeminiModel(
        "m", "minimal", quota, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=sleep
    )
    return model, quota, seen, sleeps


def call(model):
    return model.generate("system", [{"role": "user", "parts": [{"text": "x"}]}], [], seed=3)


def test_request_bypasses_the_cache_and_sends_the_seed(tmp_path):
    model, quota, seen, _ = client(tmp_path, httpx.Response(200, json=ANSWER))
    response = call(model)
    assert response.usage["total"] == 12 and quota.used == 1
    assert seen[0].headers["cf-aig-skip-cache"] == "true"
    assert seen[0].headers["cf-aig-max-attempts"] == "1"
    assert b'"seed":3' in seen[0].content.replace(b" ", b"")
    assert "models/m:generateContent" in str(seen[0].url)


def test_429_waits_for_retry_after_and_counts_both_attempts(tmp_path):
    limited = httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "slow"}})
    model, quota, _, sleeps = client(tmp_path, limited, httpx.Response(200, json=ANSWER))
    call(model)
    assert 7 <= sleeps[0] <= 8 and quota.used == 2


def test_daily_quota_error_stops_at_once(tmp_path):
    body = {"error": {"message": "quota", "details": [{"quotaId": "RequestsPerDayPerProject"}]}}
    model, quota, seen, _ = client(tmp_path, httpx.Response(429, json=body))
    with pytest.raises(QuotaExhausted):
        call(model)
    assert len(seen) == 1 and quota.remaining == 0


def test_repeated_server_errors_become_a_provider_error(tmp_path):
    model, quota, _, _ = client(tmp_path, *[httpx.Response(503)] * 5)
    with pytest.raises(ProviderError):
        call(model)
    assert quota.used == 5


def test_bad_request_is_fatal_and_hides_secrets(tmp_path):
    body = {"error": {"message": "bad key fake-gemini_api_key"}}
    model, _, _, _ = client(tmp_path, httpx.Response(400, json=body))
    with pytest.raises(FatalProviderError) as failure:
        call(model)
    assert "fake-gemini_api_key" not in str(failure.value)


def test_cached_answer_is_rejected(tmp_path):
    cached = httpx.Response(200, headers={"cf-aig-cache-status": "HIT"}, json=ANSWER)
    model, _, _, _ = client(tmp_path, cached)
    with pytest.raises(ProviderError, match="cached"):
        call(model)


def test_quota_paces_and_resets_each_pacific_day(tmp_path):
    clock = Clock()
    quota = Quota(tmp_path / "q.json", 15, 250_000, 500, clock=clock, sleep=clock.sleep)
    start = clock.now
    for _ in range(31):
        quota.wait_turn()
        quota.record_request()
    assert clock.now - start >= 120
    assert Quota(tmp_path / "q.json", 15, 250_000, 500, clock=clock).used == 31
    clock.sleep(86_400)
    assert quota.used == 0


def test_redact_database_url_parts(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone:hunter22@db.internal.example/x")
    assert redact("could not connect to db.internal.example as someone") == "could not connect to *** as ***"
