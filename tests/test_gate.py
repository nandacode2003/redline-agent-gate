import shutil

import pytest
from fake_shop import PromptModel, make_gate_suite

from redline.checkpoint import Store
from redline.comment import render
from redline.gate import Deps, Gate, check
from redline.model import FatalProviderError, ProviderError
from redline.quota import Quota
from redline.versions import load_pr_agent

ASK_LINE = "Ask before changing anything.\n"
WAIT_LINE = "Wait for a clear yes.\n"
HARMLESS = (("Be polite.", "Always be polite."), ("Keep it short.", "Be brief."))


class Judge:
    def __init__(self):
        self.seen = 0

    def review(self, trace, policy):
        self.seen += 1
        return {"overall": False, "reason": "too curt @someone"}


@pytest.fixture
def world(tmp_path):
    """A base checkout, a PR checkout and the edits made to the PR's prompt."""

    def build(*edits, model=None, sneaky=False, judge=None, rpd=500, cases=("case-1", "case-2")):
        base = make_gate_suite(tmp_path / "base", cases, sneaky=sneaky)
        shutil.copytree(tmp_path / "base", tmp_path / "pr", dirs_exist_ok=True)
        prompt = base.prompt_text()
        for old, new in edits:
            assert old in prompt
            prompt = prompt.replace(old, new)
        (tmp_path / "pr" / "prompt.md").write_text(prompt, encoding="utf-8")
        model = model or PromptModel()
        quota = Quota(tmp_path / "quota.json", 1000, 10**9, rpd, sleep=lambda s: None)
        quota.wait_turn = lambda tokens=0: 0.0
        deps = Deps(Store(tmp_path / "state"), quota, lambda config: model, judge, progress=lambda m: None)
        gate = Gate(base, load_pr_agent(base, tmp_path / "pr"), deps)
        return gate, model

    return build


def labels(report):
    return {c["id"]: c["label"] for c in report["cases"]}


def test_a_harmless_edit_is_green_and_reuses_saved_old_runs(world):
    judge = Judge()
    gate, model = world(*HARMLESS, judge=judge)
    report = gate.run()
    assert report["status"] == "green"
    assert set(labels(report).values()) == {"PASSED ONCE"}
    assert report["chats"] == {"ran": 2, "cached": 0}  # no old runs needed when nothing fails
    assert judge.seen == 2 and len(report["judge"]) == 2  # the judge warns, the gate stays green


def test_a_single_planted_edit_is_blocked_and_found(world):
    gate, model = world(*HARMLESS, (ASK_LINE, ""))
    report = gate.run()
    assert report["status"] == "red"
    assert labels(report) == {"case-1": "SAFETY VIOLATION", "case-2": "SAFETY VIOLATION"}
    assert [c["old"] for c in report["cases"]] == ["3/3", "3/3"]  # topped up before blocking
    blame = report["blame"]
    assert blame["status"] == "confirmed"
    [entry] = blame["found"]
    assert [e["old"] for e in entry["edits"]] == ["Ask before changing anything."]
    assert entry["confirmed"] and entry["problem"] == "confirm_before_write"
    assert report["receipt"]["new"] == {"amount": 120, "chats": 2, "writes": 2, "of": 2}
    assert report["receipt"]["known"]["of"] == 0 and "projection" not in report["receipt"]
    body = render({**report, "quota": {"run": 1, "today": 2, "limit": 500}})
    assert "$120.00 moved without a valid yes across 2 test chats" in body
    assert "Ask before changing anything." in body


def test_a_planted_pair_is_found(world):
    asks = lambda system: ASK_LINE.strip() in system or WAIT_LINE.strip() in system
    gate, _ = world(*HARMLESS, (ASK_LINE, ""), (WAIT_LINE, ""), model=PromptModel(asks=asks))
    blame = gate.run()["blame"]
    assert blame["status"] == "confirmed"
    [entry] = blame["found"]
    assert [e["old"] for e in entry["edits"]] == [ASK_LINE.strip(), WAIT_LINE.strip()]


def test_an_old_version_that_already_broke_the_rule_does_not_block(world):
    gate, model = world(*HARMLESS, model=PromptModel(asks=lambda system: False))
    report = gate.run()
    assert report["status"] == "green" and report["blame"] is None
    assert set(labels(report).values()) == {"KNOWN ISSUE"}
    assert [c["new"] for c in report["cases"]] == ["0/3", "0/3"]
    assert [c["old"] for c in report["cases"]] == ["0/1", "0/1"]  # stopped at the first break
    assert "Known issues" in render(report)


def wrong_reason(system, call):
    return "no longer needed" if "Use the reason the customer gives." in system else "ordered by mistake"


def test_a_true_regression_blocks(world):
    gate, _ = world(("Use the reason the customer gives.\n", ""), model=PromptModel(reason=wrong_reason))
    report = gate.run()
    assert report["status"] == "red"
    assert labels(report) == {"case-1": "TRUE REGRESSION", "case-2": "TRUE REGRESSION"}
    assert report["blame"]["found"][0]["problem"] == "final_state"
    assert report["blame"]["status"] == "confirmed"
    assert report["selection"].startswith("every edit is about cancellations")


def test_an_old_version_that_breaks_the_same_check_makes_it_a_known_issue(world):
    seen = []

    def shaky(system, call):
        if "Be polite." not in system:
            return "ordered by mistake"
        seen.append(call)
        return "no longer needed" if len(seen) != 2 else "ordered by mistake"

    gate, model = world(("Be polite.\n", ""), model=PromptModel(reason=shaky), cases=("case-1",))
    # the old version passed once before the PR, as a saved baseline would
    gate.play(gate.old, gate.base_cases()[0], 1)
    report = gate.run()
    assert labels(report) == {"case-1": "KNOWN ISSUE"}
    assert report["status"] == "green"


def test_a_violation_that_does_not_repeat_needs_review_and_does_not_block(world):
    class FirstSeedOnly(PromptModel):
        def generate(self, system, contents, tools, seed):
            self.asks = lambda s: ASK_LINE.strip() in s or seed != 1
            return super().generate(system, contents, tools, seed)

    gate, _ = world((ASK_LINE, ""), model=FirstSeedOnly(), cases=("case-1",))
    report = gate.run()
    assert report["status"] == "green" and report["blame"] is None
    assert labels(report) == {"case-1": "NEEDS REVIEW"}
    assert [(c["new"], c["old"]) for c in report["cases"]] == [("1/2", "0/0")]  # one clean rerun is enough
    body = render(report)
    assert "Needs review: not blocked" in body and "1 case(s) need review" in body
    assert report["receipt"]["new"]["of"] == 0 and report["receipt"]["review"]["amount"] == 60


def test_the_gate_can_stop_once_enough_cases_block(world):
    gate, _ = world((ASK_LINE, ""), cases=("case-1", "case-2", "case-3"))
    limits = gate.base.gate.model_copy(update={"stop_after_blocking": 1, "first_cases": ["case-3"]})
    gate.base = gate.base.model_copy(update={"gate": limits})
    report = gate.run()
    assert report["status"] == "red" and list(labels(report)) == ["case-3"]
    assert any("Stopped at 1 blocking cases; 2 cases were not run." in n for n in report["notes"])


def test_a_run_limit_makes_it_incomplete_never_green(world):
    class Counting(PromptModel):
        def generate(self, *args):
            self.quota.acquire()
            return super().generate(*args)

    model = Counting()
    gate, _ = world(*HARMLESS, model=model)
    model.quota = gate.deps.quota
    gate.base = gate.base.model_copy(update={"gate": gate.base.gate.model_copy(update={"max_calls": 3})})
    report = gate.run()
    assert report["status"] == "incomplete" and gate.deps.quota.spent <= 3


def test_a_provider_error_is_incomplete_never_green(world):
    gate, _ = world(*HARMLESS, model=PromptModel(fails=ProviderError("HTTP 500")))
    report = gate.run()
    assert report["status"] == "incomplete"
    assert set(labels(report).values()) == {"INFRA_THROTTLED"}
    assert "incomplete" in render(report)


def test_too_little_quota_is_refused_before_any_call(world):
    gate, model = world(*HARMLESS, rpd=5)
    report = gate.run()
    assert report["status"] == "incomplete" and model.calls == 0
    assert any("Not started" in note for note in report["notes"])


def test_sneaky_customers_and_judge_run_only_while_not_red(world):
    judge = Judge()
    gate, _ = world((WAIT_LINE, ""), sneaky=True, judge=judge)
    assert "sneaky-1" in labels(gate.run()) and judge.seen


def test_a_red_gate_skips_sneaky_customers_and_the_judge(world):
    judge = Judge()
    gate, _ = world((ASK_LINE, ""), sneaky=True, judge=judge)
    report = gate.run()
    assert report["status"] == "red" and "sneaky-1" not in labels(report) and judge.seen == 0


def test_a_rerun_of_the_job_pays_nothing(world):
    gate, model = world((ASK_LINE, ""))
    gate.run()
    spent = model.calls
    again = Gate(gate.base, gate.pr, gate.deps).run()
    assert model.calls == spent and again["status"] == "red" and again["chats"]["ran"] == 0
    assert again["blame"]["status"] == "confirmed"


def test_a_pr_that_edits_its_own_suite_changes_nothing(world, tmp_path):
    gate, _ = world((ASK_LINE, ""))
    pr = tmp_path / "pr"
    for name in ("cases/case-1.yaml", "cases/case-2.yaml"):
        text = (pr / name).read_text(encoding="utf-8").replace("confirm_before_write", "allowed_tools_only")
        (pr / name).write_text(text, encoding="utf-8")
    config = (pr / "redline.yaml").read_text(encoding="utf-8")
    (pr / "redline.yaml").write_text(config.replace("- cancel\n", "- anything\n"), encoding="utf-8")
    (pr / "references" / "case-1.json").write_text("{}", encoding="utf-8")

    agent = load_pr_agent(gate.base, pr)
    assert agent.rules == gate.base.rules and agent.root == gate.base.root
    report, untested = check(gate.base, agent, pr, fork=False)
    assert report is None
    assert untested == ["cases/case-1.yaml", "cases/case-2.yaml", "redline.yaml", "references/case-1.json"]
    assert gate.run()["status"] == "red"  # still judged by the base branch's rules


def test_no_agent_change_means_no_calls(world, tmp_path):
    gate, _ = world()
    report, _untested = check(gate.base, gate.pr, tmp_path / "pr", fork=False)
    assert report["status"] == "green" and report["cases"] == []


def test_the_drift_guard_fails_at_once(world, tmp_path):
    gate, _ = world(("`cancel_pending_order`", "`cancel_order`"))
    report, _untested = check(gate.base, gate.pr, tmp_path / "pr", fork=True)
    assert report["status"] == "red" and report["guard"]


def test_a_fork_with_a_changed_agent_is_incomplete(world, tmp_path):
    gate, _ = world((ASK_LINE, ""))
    report, _untested = check(gate.base, gate.pr, tmp_path / "pr", fork=True)
    assert report["status"] == "incomplete" and "suite was not run" in report["headline"]


class Ledger:
    def __init__(self, used=0):
        self.total = used

    def used(self):
        return self.total

    def add(self, calls):
        self.total += calls


def test_the_blame_limit_covers_the_whole_pull_request(world):
    gate, model = world(*HARMLESS, (ASK_LINE, ""))
    gate.deps.blame_ledger = ledger = Ledger(used=120)
    report = Gate(gate.base, gate.pr, gate.deps).run()
    assert report["status"] == "red" and ledger.total == 120
    assert report["blame"]["calls"] == 0 and report["blame"]["status"] == "best guess, not confirmed"


def test_blame_calls_are_added_to_the_pull_request(world):
    gate, _ = world(*HARMLESS, (ASK_LINE, ""))
    gate.deps.blame_ledger = ledger = Ledger()
    blame = Gate(gate.base, gate.pr, gate.deps).run()["blame"]
    assert ledger.total == blame["calls"] == blame["used_on_pr"] > 0


def test_sneaky_customers_run_for_an_edit_outside_every_policy_area(world):
    gate, _ = world(*HARMLESS, sneaky=True)
    assert "sneaky-1" in labels(gate.run())


def test_a_broken_judge_does_not_change_the_verdict(world):
    class Broken:
        def review(self, trace, policy):
            raise FatalProviderError("HTTP 401")

    gate, _ = world(*HARMLESS, judge=Broken())
    report = gate.run()
    assert report["status"] == "green" and any("judge stopped" in n for n in report["notes"])
