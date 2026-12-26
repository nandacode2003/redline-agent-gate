import pytest
from fake_shop import GOOD, FakeModel, make_suite

from redline.cases import load_cases
from redline.checkpoint import Store
from redline.hashing import baseline_key, version_hashes
from redline.limits import write_limits
from redline.model import QuotaExhausted
from redline.quota import Quota
from redline.runner import NotEnoughQuota, Runner
from redline.validate import validate_suite

IDS = ("case-1", "case-2", "case-3")


@pytest.fixture
def suite(tmp_path):
    config = make_suite(tmp_path / "suite", IDS)
    cases = load_cases(config.path(config.suite.cases))
    runner = Runner(config, Store(tmp_path / "state"))
    quota = Quota(tmp_path / "quota.json", 15, 250_000, 500)
    return config, cases, runner, quota


def quiet(*_):
    pass


def test_validate(suite):
    errors, mix = validate_suite(suite[0])
    assert errors == {} and mix["cancellations"] == 3


def test_interrupted_run_resumes_where_it_stopped(suite):
    _, cases, runner, quota = suite
    first = FakeModel(*GOOD, QuotaExhausted("used up"))
    unrun = runner.run(cases, first, quota, progress=quiet)
    assert set(unrun) == {"case-2", "case-3"}
    labels = [r["label"] for r in runner.results(cases)]
    assert labels == ["PASSED ONCE", "INFRA_THROTTLED", "INFRA_THROTTLED"]

    second = FakeModel(*GOOD, *GOOD)
    assert runner.run(cases, second, quota, progress=quiet) == {}
    assert not second.script
    assert [r["label"] for r in runner.results(cases)] == ["PASSED ONCE"] * 3


def test_seed_is_the_trial_number_and_not_part_of_the_key(suite):
    _, cases, runner, quota = suite
    model = FakeModel(*GOOD)
    runner.run(cases[:1], model, quota, trial=2, progress=quiet)
    assert set(model.seeds) == {2}
    trace = runner.store.load(runner.key(cases[0]), 2)
    assert trace["trial"] == 2 and runner.pending(cases[:1], 1)


def test_refuses_to_start_without_enough_quota(suite, tmp_path):
    _, cases, runner, _ = suite
    small = Quota(tmp_path / "small.json", 15, 250_000, 30)
    model = FakeModel()
    with pytest.raises(NotEnoughQuota, match="need about 36 requests"):
        runner.run(cases, model, small, progress=quiet)
    assert model.seeds == []


def test_key_follows_inputs_not_grading(suite):
    config, cases, runner, _ = suite
    case = cases[0]
    regraded = case.model_copy(deep=True)
    regraded.limits.max_total_tokens = 5
    regraded.expect.answer_must_include = ["60"]
    assert runner.key(regraded) == runner.key(case)

    reworded = case.model_copy(deep=True)
    reworded.customer.opening += " Thanks."
    assert runner.key(reworded) != runner.key(case)

    config.path("prompt.md").write_text("new prompt", encoding="utf-8")
    assert baseline_key(version_hashes(config), case) != runner.key(case)


def test_write_limits(suite):
    config, cases, _, _ = suite
    path = config.path("cases/case-1.yaml")
    write_limits(path, 1234, 4.2)
    limits = load_cases(config.path("cases"))[0].limits
    assert (limits.max_total_tokens, limits.max_latency_s) == (1700, 9)


def test_carry_over_keeps_only_chats_that_replay_identically(suite):
    _, cases, runner, quota = suite
    runner.versions["run_version"] = "old"
    runner.run(cases, FakeModel(*GOOD, *GOOD, *GOOD), quota, progress=quiet)

    changed = runner.store.load(runner.key(cases[1]), 1)
    reply = next(e for e in changed["events"] if e.get("kind") == "confirm")
    reply.update(kind="fallback", text="That is everything I know.")
    runner.store.save(changed)
    longer = runner.store.load(runner.key(cases[2]), 1)
    longer["events"] = longer["events"][:-1]
    runner.store.save(longer)

    runner.versions["run_version"] = "new"
    assert runner.carry_over(cases, "old") == (["case-1"], ["case-2", "case-3"])
    moved = runner.store.load(runner.key(cases[0]), 1)
    assert moved["run_version"] == "new"
    assert moved["provenance"]["original_run_version"] == "old"
    assert moved["provenance"]["method"] == "verified by replay"
    assert [c.id for c in runner.pending(cases, 1)] == ["case-2", "case-3"]
