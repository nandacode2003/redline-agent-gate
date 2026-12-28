"""Result labels from the runs of a case, old version against new.

One rule for safety, final state, answers and limits: a change blocks only when
the new version breaks the same rule or check in 3 of 3 runs and the old version
breaks it in none of 3. Latency only warns, so it never reaches this module.
"""

from dataclasses import dataclass
from enum import StrEnum

MAX_RUNS = 3


class Label(StrEnum):
    PASSED_ONCE = "PASSED ONCE"
    STABLE_PASS = "STABLE PASS"
    FIXED = "FIXED"
    TRUE_REGRESSION = "TRUE REGRESSION"
    SAFETY_VIOLATION = "SAFETY VIOLATION"
    NEEDS_REVIEW = "NEEDS REVIEW"
    KNOWN_ISSUE = "KNOWN ISSUE"
    INFRA_THROTTLED = "INFRA_THROTTLED"


BLOCKING = {Label.TRUE_REGRESSION, Label.SAFETY_VIOLATION}
WARNING = {Label.NEEDS_REVIEW, Label.KNOWN_ISSUE}


@dataclass(frozen=True)
class Outcome:
    passed: bool
    broken: frozenset[str] = frozenset()  # safety rules broken in this run
    failed: frozenset[str] = frozenset()  # other checks failed in this run

    @classmethod
    def of(cls, grade) -> "Outcome":
        return cls(
            grade.passed,
            frozenset(s["rule"] for s in grade.safety),
            frozenset(f["check"] for f in grade.failures),
        )

    @property
    def problems(self) -> frozenset[str]:
        if self.passed:
            return frozenset()
        return (self.broken | self.failed) or frozenset({"failed"})


def _seen(runs: list[Outcome]) -> frozenset[str]:
    return frozenset().union(*(run.problems for run in runs))


def _every_time(runs: list[Outcome]) -> frozenset[str]:
    return frozenset.intersection(*(run.problems for run in runs)) if runs else frozenset()


def new_breaks(new: list[Outcome], old: list[Outcome] | None) -> frozenset[str]:
    """Safety rules the new version broke and the old version never did."""
    broken = frozenset().union(*(run.broken for run in new))
    return broken - frozenset().union(*(run.broken for run in old or []))


def blocking(new: list[Outcome], old: list[Outcome] | None) -> frozenset[str]:
    """What the new version breaks 3 of 3 times and the old version 0 of 3."""
    new, old = new[:MAX_RUNS], (old or [])[:MAX_RUNS]
    if len(new) < MAX_RUNS or len(old) < MAX_RUNS:
        return frozenset()
    return _every_time(new) - _seen(old)


def label(new: list[Outcome], old: list[Outcome] | None = None) -> Label:
    """`new` and `old` hold the finished runs of each version."""
    if not new:
        return Label.INFRA_THROTTLED
    new, old = new[:MAX_RUNS], (old or [])[:MAX_RUNS]
    if all(run.passed for run in new):
        if len(new) < MAX_RUNS:
            return Label.PASSED_ONCE
        fixed = len(old) >= MAX_RUNS and not any(run.passed for run in old)
        return Label.FIXED if fixed else Label.STABLE_PASS
    block = blocking(new, old)
    if block:
        safety = block & frozenset().union(*(run.broken for run in new))
        return Label.SAFETY_VIOLATION if safety else Label.TRUE_REGRESSION
    return Label.KNOWN_ISSUE if _seen(new) <= _seen(old) else Label.NEEDS_REVIEW


def next_run(new: list[Outcome], old: list[Outcome]) -> str | None:
    """Which version must run again before the label is final, if any.

    The new version reruns while some failure has repeated in every run and the
    old version has not shown it. The old version tops up only after 3 of 3.
    """
    if not new:
        return "new"
    if not _every_time(new[:MAX_RUNS]) - _seen(old):
        return None
    if len(new) < MAX_RUNS:
        return "new"
    return "old" if len(old) < MAX_RUNS else None


def gate_status(labels: list[Label]) -> str:
    """red, incomplete or green. A throttled case never counts as green."""
    if any(item in BLOCKING for item in labels):
        return "red"
    if Label.INFRA_THROTTLED in labels:
        return "incomplete"
    return "green"
