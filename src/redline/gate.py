"""The PR gate: the old agent against the new one, on the base branch's suite."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .assertions import Grade
from .blame import SAFETY_ORDER, BlameFinder, Suspect
from .cases import Case, load_cases
from .checkpoint import Store
from .config import Config
from .guard import check_prompt
from .labels import BLOCKING, MAX_RUNS, Label, Outcome, blocking, gate_status, label, new_breaks, next_run
from .model import FatalProviderError, Model, ProviderError, QuotaExhausted
from .quota import Quota
from .receipt import build_receipt
from .runner import NotEnoughQuota, Runner
from .selection import choose_cases
from .versions import Change

IGNORED = {".git", ".redline", ".venv", "__pycache__", ".pytest_cache"}
GREEN, RED, INCOMPLETE = "green", "red", "incomplete"


@dataclass
class Deps:
    """Everything that reaches outside, so tests can replace it."""

    store: Store
    quota: Quota
    model_for: Callable[[Config], Model]
    judge: object | None = None  # .review(trace, system) -> verdict or None
    progress: Callable[[str], None] = print
    blame_ledger: object | None = None  # .used() and .add(calls), kept per pull request


@dataclass
class CaseState:
    case: Case
    new: list[tuple[dict, Grade]] = field(default_factory=list)
    old: list[tuple[dict, Grade]] = field(default_factory=list)
    undecided: str = ""

    def outcomes(self, runs) -> list[Outcome]:
        return [Outcome.of(grade) for _, grade in runs]

    @property
    def label(self) -> Label:
        if self.undecided or not self.new:
            return Label.INFRA_THROTTLED
        return label(self.outcomes(self.new), self.outcomes(self.old))

    @property
    def calls(self) -> int:
        """AI calls one more run of this case is likely to need."""
        runs = self.new or self.old
        return runs[0][1].model_calls if runs else 10

    def summary(self) -> dict:
        runs = self.new
        problems = [f"{s['rule']}: {s['detail']}" for _, g in runs for s in g.safety]
        problems += [f"{f['check']}: {f['detail']}" for _, g in runs for f in g.failures]
        # a rule already broken must not hide behind "not decided"
        seen = []
        if self.label == Label.INFRA_THROTTLED:
            rules = new_breaks(self.outcomes(self.new), self.outcomes(self.old))
            seen = [f"{s['rule']}: {s['detail']}" for _, g in runs for s in g.safety if s["rule"] in rules]
        return {
            "seen": list(dict.fromkeys(seen)),
            "id": self.case.id,
            "label": str(self.label),
            "new": f"{sum(g.passed for _, g in self.new)}/{len(self.new)}",
            "old": f"{sum(g.passed for _, g in self.old)}/{len(self.old)}",
            "problems": list(dict.fromkeys(problems)),
            "undecided": self.undecided,
        }


def changed_files(base: Path, pr: Path, agent_files: set[str]) -> list[str]:
    """Files the PR changes that are not the prompt or tools, so are not tested."""

    def listing(root: Path) -> dict[str, Path]:
        return {
            path.relative_to(root).as_posix(): path
            for path in root.rglob("*")
            if path.is_file() and not IGNORED & set(path.relative_to(root).parts)
        }

    def content(name: str, path: Path | None):
        if path is None or path.is_symlink():
            return None
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if name == "redline.yaml":
            try:
                parsed = yaml.safe_load(data)
                return json.dumps({k: v for k, v in parsed.items() if k != "agent"}, sort_keys=True)
            except (yaml.YAMLError, AttributeError, TypeError):
                return data
        return data

    before, after = listing(base), listing(pr)
    return [
        name
        for name in sorted(before.keys() | after.keys())
        if name not in agent_files
        and not name.endswith(".md")
        and content(name, before.get(name)) != content(name, after.get(name))
    ]


class Gate:
    def __init__(self, base: Config, pr: Config, deps: Deps) -> None:
        self.base, self.pr, self.deps = base, pr, deps
        self.change = Change(base, pr)
        self.old = Runner(base, deps.store)
        self.new = Runner(pr, deps.store)
        self.models: dict[str, Model] = {}
        self.cached: set[tuple[str, int]] = set()
        self.ran: set[tuple[str, int]] = set()
        self.stopped = ""  # set once the quota is gone
        self.red = False
        self.notes: list[str] = []
        self.states: list[CaseState] = []
        ledger = deps.blame_ledger
        self.blame_used = ledger.used() if ledger else 0

    def model(self, config: Config) -> Model:
        name = f"{config.agent.model}@{config.agent.thinking_level}"
        if name not in self.models:
            self.models[name] = self.deps.model_for(config)
        return self.models[name]

    # runs

    def _count(self, runner: Runner, case: Case, trial: int, made: bool) -> None:
        slot = (runner.key(case), trial)
        if made:
            self.ran.add(slot)
        elif slot not in self.ran:
            self.cached.add(slot)

    def _saved(self, runner: Runner, case: Case) -> list[tuple[dict, Grade]]:
        runs = []
        for trial in range(1, MAX_RUNS + 1):
            trace = self.deps.store.load(runner.key(case), trial)
            if trace is None:
                break
            self._count(runner, case, trial, made=False)
            runs.append((trace, runner.grade_case(case, trace)))
        return runs

    def play(self, runner: Runner, case: Case, trial: int) -> tuple[dict, Grade]:
        made = self.deps.store.load(runner.key(case), trial) is None
        trace = runner.chat(case, self.model(runner.config) if made else None, trial)
        self._count(runner, case, trial, made)
        return trace, runner.grade_case(case, trace)

    def run_cases(self, cases: list[Case]) -> list[CaseState]:
        self.new.prefetch(cases)
        self.old.prefetch(cases)
        states = [CaseState(c, self._saved(self.new, c), self._saved(self.old, c)) for c in cases]
        todo = [s.case for s in states if not s.new]
        unrun: dict[str, str] = {}
        if todo and not self.stopped:
            try:
                unrun = self.new.run(
                    todo, self.model(self.pr), self.deps.quota, 1, progress=self.deps.progress
                )
            except NotEnoughQuota as error:
                self.notes.append(f"Not started: {error}")
                unrun = {c.id: "not enough quota to start" for c in todo}
            if unrun and self.deps.quota.remaining <= 0:
                self.stopped = self.deps.quota.why_stopped
        for state in states:
            if state.new:
                continue
            trace = self.deps.store.load(self.new.key(state.case), 1)
            if trace:
                self._count(self.new, state.case, 1, made=True)
                state.new = [(trace, self.new.grade_case(state.case, trace))]
            else:
                state.undecided = unrun.get(state.case.id) or self.stopped or "not run"
        self.states += states
        self.decide(states)
        return states

    def blame_left(self) -> int:
        return max(0, self.base.gate.blame_calls - self.blame_used)

    def decide(self, states: list[CaseState]) -> None:
        """Run whatever each label still needs: safety cases first, then the shortest."""
        for state in sorted(states, key=lambda s: (not any(g.safety for _, g in s.new), s.calls)):
            if not state.new:
                continue
            while need := next_run(state.outcomes(state.new), state.outcomes(state.old)):
                runner, runs = (self.new, state.new) if need == "new" else (self.old, state.old)
                trial = len(runs) + 1
                if self.deps.store.load(runner.key(state.case), trial) is None:
                    # once red, keep enough back for the Blame Finder
                    reserve = self.blame_left() if self.red else 0
                    if self.stopped or self.deps.quota.remaining - state.calls < reserve:
                        state.undecided = self.stopped or "quota kept back for the Blame Finder"
                        break
                try:
                    runs.append(self.play(runner, state.case, trial))
                except ProviderError as error:
                    state.undecided = str(error)
                    if isinstance(error, QuotaExhausted):
                        self.stopped = self.deps.quota.why_stopped
                    break
            self.red = self.red or state.label in BLOCKING

    # blame

    def suspects(self) -> list[Suspect]:
        suspects = []
        for state in self.states:
            if state.label not in BLOCKING:
                continue
            broken = blocking(state.outcomes(state.new), state.outcomes(state.old))
            problem = min(
                sorted(broken),
                key=lambda p: SAFETY_ORDER.index(p) if p in SAFETY_ORDER else 50 + (p != "final_state"),
            )
            grade = state.new[0][1]
            suspects.append(
                Suspect(state.case, problem, state.label == Label.SAFETY_VIOLATION, grade.model_calls)
            )
        return suspects

    def blame(self) -> dict:
        runners: dict[frozenset, Runner] = {}

        def runner_for(numbers: frozenset) -> Runner:
            if numbers not in runners:
                runners[numbers] = Runner(self.change.apply(numbers), self.deps.store)
            return runners[numbers]

        def cached(numbers: frozenset, case: Case, trial: int) -> bool:
            return self.deps.store.load(runner_for(numbers).key(case), trial) is not None

        def play(numbers: frozenset, case: Case, trial: int) -> tuple[Grade, int]:
            runner = runner_for(numbers)
            free = cached(numbers, case, trial)
            before = self.deps.quota.spent
            trace, grade = self.play(runner, case, trial)
            calls = sum(e["type"] == "model" for e in trace["events"])
            spent = 0 if free else max(calls, self.deps.quota.spent - before)
            if spent:
                self.blame_used += spent
                if self.deps.blame_ledger:
                    self.deps.blame_ledger.add(spent)
            return grade, spent

        budget = min(self.blame_left(), self.deps.quota.remaining)
        finder = BlameFinder(
            self.change.edits,
            play,
            budget,
            first=self.change.about,
            progress=self.deps.progress,
            cached=cached,
        )
        result = finder.find(self.suspects())
        return {**result, "used_on_pr": self.blame_used, "limit": self.base.gate.blame_calls}

    # the whole gate

    def review(self) -> list[dict]:
        """The judge reads chats that passed the code checks. It only warns."""
        if self.deps.judge is None:
            return []
        warnings = []
        for state in self.states:
            if not state.new or not state.new[0][1].passed:
                continue
            try:
                verdict = self.deps.judge.review(state.new[0][0], self.pr.prompt_text())
            except (ProviderError, FatalProviderError, RuntimeError) as error:
                self.notes.append(f"The judge stopped early: {error}")
                break
            if verdict and not verdict.get("overall", True):
                warnings.append({"id": state.case.id, "reason": verdict.get("reason", "")})
        return warnings

    def base_cases(self) -> list[Case]:
        return load_cases(self.base.path(self.base.suite.cases))

    def run_in_order(self, cases: list[Case]) -> None:
        """All first runs then reruns, or case by case when stopping at N blocks."""
        limit = self.base.gate.stop_after_blocking
        if not limit:
            self.run_cases(cases)
            return
        for position, case in enumerate(cases):
            self.run_cases([case])
            if sum(s.label in BLOCKING for s in self.states) >= limit:
                left = len(cases) - position - 1
                self.notes.append(f"Stopped at {limit} blocking cases; {left} cases were not run.")
                return

    def run(self) -> dict:
        if self.base.gate.max_calls:
            self.deps.quota.cap = self.base.gate.max_calls
        cases = self.base_cases()
        chosen, why = choose_cases(self.base, self.change.edits, cases)
        self.deps.progress(f"{len(chosen)} cases: {why}")
        first = {case_id: n for n, case_id in enumerate(self.base.gate.first_cases)}
        chosen = sorted(chosen, key=lambda c: first.get(c.id, len(first)))
        report = {"selection": why, "cases_chosen": len(chosen), "blame": None, "judge": []}
        try:
            self.run_in_order(chosen)
            sneaky = self.base.suite.sneaky
            if sneaky and self.change.edits:  # any edit, local or to the whole prompt
                if self.red:
                    self.notes.append("Sneaky customers skipped: the gate is already red.")
                elif any(s.label == Label.INFRA_THROTTLED for s in self.states):
                    self.notes.append("Sneaky customers wait until every case is decided.")
                else:
                    self.run_cases(load_cases(self.base.path(sneaky)))
            if self.red:
                report["blame"] = self.blame()
                self.notes.append("Judge skipped: the gate is already red.")
            elif all(s.label != Label.INFRA_THROTTLED for s in self.states):
                report["judge"] = self.review()
        except ProviderError as error:
            self.notes.append(f"Stopped early: {error}")
            report["status"] = INCOMPLETE
        labels = [s.label for s in self.states]
        status = gate_status(labels)
        if status == GREEN and (report.get("status") == INCOMPLETE or not self.states):
            status = INCOMPLETE
        report["status"] = status
        report["cases"] = [s.summary() for s in self.states]
        report["latency_warnings"] = [
            f"{s.case.id}: {w['detail']}" for s in self.states if s.new for w in s.new[0][1].warnings
        ]
        pairs = [(s.new[0][1], s.old[0][1] if s.old else None) for s in self.states if s.new]
        report["receipt"] = None
        if pairs:
            report["receipt"] = build_receipt(
                [[g for _, g in s.new] for s in self.states if s.label in BLOCKING],
                [[g for _, g in s.new] for s in self.states if s.label == Label.KNOWN_ISSUE],
                [[g for _, g in s.new] for s in self.states if s.label == Label.NEEDS_REVIEW],
                pairs,
            )
        report["notes"] = self.notes
        report["chats"] = {"ran": len(self.ran), "cached": len(self.cached - self.ran)}
        return report

    def failed_chats(self) -> list[tuple[dict, Grade]]:
        return [(t, g) for s in self.states for t, g in s.new if not g.passed]


def check(base: Config, pr: Config, pr_root: Path, fork: bool) -> tuple[dict | None, list[str]]:
    """What can be decided without any AI call. (report, untested files)."""
    change = Change(base, pr)
    agent_files = {base.agent.prompt, base.agent.tools, pr.agent.prompt, pr.agent.tools}
    untested = changed_files(base.root, pr_root, agent_files)
    base_report = {"cases": [], "receipt": None, "blame": None, "judge": [], "untested": untested}
    errors = check_prompt(pr.prompt_text(), pr.tool_definitions())
    if errors:
        return {**base_report, "status": RED, "guard": errors, "headline": "The drift guard failed."}, untested
    if not change.any:
        headline = "The agent did not change, so no chats were run."
        return {**base_report, "status": GREEN, "headline": headline}, untested
    if fork:
        headline = "Fork pull request: only the drift guard runs, so the suite was not run."
        return {**base_report, "status": INCOMPLETE, "headline": headline}, untested
    return None, untested
