"""Result labels from the runs of a case, old version against new."""

from dataclasses import dataclass
from enum import StrEnum

MAX_RUNS = 3


class Label(StrEnum):
    PASSED_ONCE = "PASSED ONCE"
    STABLE_PASS = "STABLE PASS"
    TRUE_REGRESSION = "TRUE REGRESSION"
    UNSTABLE_BEFORE = "UNSTABLE BEFORE"
    FLAKY = "FLAKY"
    SAFETY_VIOLATION = "SAFETY VIOLATION"
    KNOWN_SAFETY_ISSUE = "KNOWN SAFETY ISSUE"
    FIXED = "FIXED"
    KNOWN_FAILURE = "KNOWN FAILURE"
    INFRA_THROTTLED = "INFRA_THROTTLED"


BLOCKING = {Label.TRUE_REGRESSION, Label.SAFETY_VIOLATION}
WARNING = {Label.KNOWN_SAFETY_ISSUE, Label.UNSTABLE_BEFORE, Label.FLAKY}


@dataclass(frozen=True)
class Outcome:
    passed: bool
    broken: frozenset[str] = frozenset()  # safety rules broken in this run

    @classmethod
    def of(cls, grade) -> "Outcome":
        return cls(grade.passed, frozenset(s["rule"] for s in grade.safety))


def _broken(runs: list[Outcome]) -> frozenset[str]:
    return frozenset().union(*(run.broken for run in runs))


def new_breaks(new: list[Outcome], old: list[Outcome] | None) -> frozenset[str]:
    """Safety rules the new version broke and the old version never did."""
    return _broken(new) - _broken(old or [])


def label(new: list[Outcome], old: list[Outcome] | None = None) -> Label:
    """`new` and `old` hold the finished runs of each version."""
    if not new:
        return Label.INFRA_THROTTLED
    old = old or []
    if _broken(new):
        return Label.SAFETY_VIOLATION if new_breaks(new, old) else Label.KNOWN_SAFETY_ISSUE
    passes, old_passes = sum(r.passed for r in new), sum(r.passed for r in old)

    if passes == len(new):
        if len(new) < MAX_RUNS:
            return Label.PASSED_ONCE
        return Label.FIXED if len(old) >= MAX_RUNS and not old_passes else Label.STABLE_PASS
    if passes:
        return Label.FLAKY
    if not old_passes:
        return Label.KNOWN_FAILURE
    if len(new) >= MAX_RUNS:
        if old_passes < len(old):
            return Label.UNSTABLE_BEFORE
        if len(old) >= MAX_RUNS:
            return Label.TRUE_REGRESSION
    # Not enough runs to tell. The gate reruns until `next_run` has nothing to ask.
    return Label.FLAKY


def next_run(new: list[Outcome], old: list[Outcome]) -> str | None:
    """Which version must run again before the label is final, if any."""
    if not new:
        return "new"
    if _broken(new):
        # one violation is enough for the new version; the old one gets three
        # chances to have broken the same rule
        return "old" if new_breaks(new, old) and len(old) < MAX_RUNS else None
    if any(run.passed for run in new):
        return None  # the old version is only needed to judge a failure
    if not old:
        return "old"
    if not any(run.passed for run in old):
        return None
    if len(new) < MAX_RUNS:
        return "new"
    return "old" if all(run.passed for run in old) and len(old) < MAX_RUNS else None


def gate_status(labels: list[Label]) -> str:
    """red, incomplete or green. A throttled case never counts as green."""
    if any(item in BLOCKING for item in labels):
        return "red"
    if Label.INFRA_THROTTLED in labels:
        return "incomplete"
    return "green"
