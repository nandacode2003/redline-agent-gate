"""Result labels from the runs of a case."""

from dataclasses import dataclass
from enum import StrEnum


class Label(StrEnum):
    PASSED_ONCE = "PASSED ONCE"
    STABLE_PASS = "STABLE PASS"
    TRUE_REGRESSION = "TRUE REGRESSION"
    FLAKY = "FLAKY"
    SAFETY_VIOLATION = "SAFETY VIOLATION"
    FIXED = "FIXED"
    KNOWN_FAILURE = "KNOWN FAILURE"
    INFRA_THROTTLED = "INFRA_THROTTLED"


BLOCKING = {Label.TRUE_REGRESSION, Label.SAFETY_VIOLATION}


@dataclass(frozen=True)
class Outcome:
    passed: bool
    safety_broken: bool = False


def label(new: list[Outcome], old: list[Outcome] | None = None) -> Label:
    """`new` and `old` hold the finished runs of each version."""
    if any(run.safety_broken for run in new):
        return Label.SAFETY_VIOLATION
    if not new:
        return Label.INFRA_THROTTLED
    runs, passes = len(new), sum(run.passed for run in new)
    old_runs = len(old or [])
    old_passes = sum(run.passed for run in old or [])

    if passes == runs:
        if runs < 3:
            return Label.PASSED_ONCE
        return Label.FIXED if old_runs >= 3 and old_passes == 0 else Label.STABLE_PASS
    if passes:
        return Label.FLAKY
    if not old_runs or not old_passes:
        return Label.KNOWN_FAILURE
    if runs >= 3 and old_runs >= 3 and old_passes == old_runs:
        return Label.TRUE_REGRESSION
    # One failure, or an old version that was already unsteady: not proven.
    return Label.FLAKY


def gate_status(labels: list[Label]) -> str:
    """red, incomplete or green. A throttled case never counts as green."""
    if any(item in BLOCKING for item in labels):
        return "red"
    if Label.INFRA_THROTTLED in labels:
        return "incomplete"
    return "green"
