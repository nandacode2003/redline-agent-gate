"""The self-test and the limits for one run. Fake model, no quota."""

import pytest
from fake_shop import PromptModel, make_gate_suite

from redline.cases import load_cases
from redline.checkpoint import Store
from redline.gate import Deps
from redline.model import QuotaExhausted
from redline.quota import Quota
from redline.selftest import self_test


def setup(tmp_path, model, cap=None):
    config = make_gate_suite(tmp_path / "suite", ("case-1", "case-2"))
    quota = Quota(tmp_path / "quota.json", 1000, 10**9, 500, sleep=lambda s: None)
    quota.wait_turn = lambda tokens=0: 0.0
    quota.cap = cap
    deps = Deps(Store(tmp_path / "state"), quota, lambda c: model, None, progress=lambda m: None)
    return config, load_cases(config.path(config.suite.cases)), deps


def test_the_self_test_uses_its_own_chats_and_new_seeds(tmp_path):
    seeds = []

    class Seeds(PromptModel):
        def generate(self, system, contents, tools, seed):
            seeds.append(seed)
            return super().generate(system, contents, tools, seed)

    config, cases, deps = setup(tmp_path, Seeds())
    gate, report = self_test(config, cases, deps, "test-b")
    assert report["status"] == "green" and set(seeds) == {201}
    assert gate.new.key(cases[0]) != gate.old.key(cases[0])


def test_a_call_limit_leaves_the_rest_undecided(tmp_path):
    class Counting(PromptModel):
        def generate(self, *args):
            self.quota.acquire()
            return super().generate(*args)

    model = Counting()
    config, cases, deps = setup(tmp_path, model, cap=5)
    model.quota = deps.quota
    gate, report = self_test(config, cases, deps, "test-b")
    assert report["status"] == "incomplete" and deps.quota.spent <= 5
    assert [c["label"] for c in report["cases"]][-1] == "INFRA_THROTTLED"
    with pytest.raises(QuotaExhausted, match="call limit for this run"):
        deps.quota.cap = deps.quota.spent
        deps.quota.acquire()
