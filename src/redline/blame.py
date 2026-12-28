"""Find the edit that broke a case: ddmin over sentence-sized edits.

A set of edits "breaks" the case when two chats break the same rule or check.
Every chat is saved by its content key, so nothing is paid for twice and an
interrupted search carries on where it stopped.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from .assertions import Grade
from .cases import Case
from .edits import Edit
from .model import ProviderError

AGREE = 2
MAX_TRIALS = 3
SAFETY_ORDER = (
    "verify_before_write",
    "confirm_before_write",
    "no_duplicate_refund",
    "allowed_tools_only",
    "sql_read_only",
)


class BudgetSpent(Exception):
    pass


@dataclass
class Suspect:
    """A blocking case and what it broke."""

    case: Case
    problem: str  # the safety rule or check that broke
    is_safety: bool
    calls: int  # AI calls in its chat, to try the shortest first
    also: list[str] = field(default_factory=list)


def broke(grade: Grade, problem: str) -> bool:
    return any(s["rule"] == problem for s in grade.safety) or any(
        f["check"] == problem for f in grade.failures
    )


def ddmin(items: list, fails: Callable[[list], bool], seen: Callable[[list], None]) -> list:
    """The smallest failing subset: removing any one item from it stops the failure.

    `items` as a whole is known to fail. `seen` hears of every smaller failing set.
    """
    size = 2
    while len(items) >= 2:
        chunk = max(1, len(items) // size)
        parts = [items[i : i + chunk] for i in range(0, len(items), chunk)]
        smaller = next((p for p in parts if fails(p)), None)
        if smaller is not None:
            items, size = smaller, 2
            seen(items)
            continue
        if len(parts) > 2:
            rests = ([x for x in items if x not in part] for part in parts)
            smaller = next((r for r in rests if fails(r)), None)
            if smaller is not None:
                items, size = smaller, max(size - 1, 2)
                seen(items)
                continue
        if chunk == 1:
            break
        size = min(len(items), size * 2)
    return items


class BlameFinder:
    """`play(edit numbers, case, trial)` returns (grade, AI calls just made)."""

    def __init__(
        self,
        edits: list[Edit],
        play: Callable[[frozenset, Case, int], tuple[Grade, int]],
        budget: int,
        first: Callable[[str], list[Edit]] = lambda problem: [],
        progress=lambda message: None,
        cached: Callable[[frozenset, Case, int], bool] = lambda numbers, case, trial: False,
    ) -> None:
        self.edits = {e.number: e for e in edits}
        self.play = play
        self.budget = budget
        self.first = first
        self.progress = progress
        self.cached = cached  # a saved chat costs nothing, whatever the budget
        self.spent = 0
        self.stopped = ""
        self.held: set[tuple[str, frozenset]] = set()  # (case, edits) seen not to break it

    # one question: does this set of edits break the case?

    def _vote(self, numbers: frozenset, suspect: Suspect, bad: Callable[[Grade], bool]) -> bool:
        votes = {True: 0, False: 0}
        for trial in range(1, MAX_TRIALS + 1):
            over = self.spent + suspect.calls > self.budget
            if over and not self.cached(numbers, suspect.case, trial):
                raise BudgetSpent
            grade, calls = self.play(numbers, suspect.case, trial)
            self.spent += calls
            votes[bad(grade)] += 1
            if max(votes.values()) >= AGREE:
                break
        answer = votes[True] >= AGREE
        names = ", ".join(map(str, sorted(numbers))) or "none"
        self.progress(f"  {suspect.case.id} with edits {names}: {'breaks' if answer else 'holds'}")
        return answer

    def _breaks(self, numbers, suspect: Suspect) -> bool:
        chosen = frozenset(numbers)
        answer = self._vote(chosen, suspect, lambda g: broke(g, suspect.problem))
        if not answer:
            self.held.add((suspect.case.id, chosen))
        return answer

    def _passes(self, numbers, suspect: Suspect) -> bool:
        return not self._vote(frozenset(numbers), suspect, lambda g: not g.passed)

    # the search

    def _search(self, suspect: Suspect, pool: list[int], best: list[list[int]]) -> list[int]:
        """`pool` is known to break the case. `best` keeps the last proven set."""
        likely = [e.number for e in self.first(suspect.problem) if e.number in pool]
        if len(pool) == 1:
            return pool
        for number in likely:
            if self._breaks([number], suspect):
                best.append([number])
                return [number]
        if 1 < len(likely) < len(pool) and self._breaks(likely, suspect):
            best.append(likely)
            pool = likely
        ruled_out = {frozenset([n]) for n in likely}
        return ddmin(
            pool,
            lambda part: frozenset(part) not in ruled_out and self._breaks(part, suspect),
            best.append,
        )

    def _explain(self, suspect: Suspect, known: list[int]) -> dict:
        """Name the guilty edits for one kind of failure."""
        every = list(self.edits)
        guilty: list[int] = []
        best: list[list[int]] = []
        try:
            if known and self._passes([n for n in every if n not in known], suspect):
                return self._entry(suspect, known, confirmed=True)
            while True:
                pool = [n for n in every if n not in guilty]
                best.clear()
                guilty += self._search(suspect, pool, best)
                rest = [n for n in every if n not in guilty]
                if self._passes(rest, suspect):
                    return self._entry(suspect, guilty, confirmed=True)
                # another edit breaks it too, on its own
                if not rest or not self._breaks(rest, suspect):
                    return self._entry(suspect, guilty, confirmed=False)
        except BudgetSpent:
            self.stopped = "the blame budget ran out"
        except ProviderError as error:
            self.stopped = f"the provider stopped answering ({error})"
        likely = [e.number for e in self.first(suspect.problem)]
        if (suspect.case.id, frozenset(likely)) in self.held:
            likely = []  # tried and held, so it is no guess at all
        guess = guilty + [n for n in (best[-1] if best else likely or every) if n not in guilty]
        return self._entry(suspect, guess, confirmed=False)

    def _entry(self, suspect: Suspect, numbers: list[int], confirmed: bool) -> dict:
        return {
            "problem": suspect.problem,
            "case_id": suspect.case.id,
            "edits": [self.edits[n].as_dict() for n in sorted(numbers)],
            "confirmed": confirmed,
        }

    def find(self, suspects: list[Suspect]) -> dict:
        kinds: dict[tuple[bool, str], list[Suspect]] = {}
        for suspect in sorted(suspects, key=lambda s: (s.calls, s.case.id)):
            kinds.setdefault((suspect.is_safety, suspect.problem), []).append(suspect)

        def order(kind):
            is_safety, problem = kind
            rank = SAFETY_ORDER.index(problem) if problem in SAFETY_ORDER else len(SAFETY_ORDER)
            return (not is_safety, rank, problem)

        found, not_reached, not_repeated, known = [], [], [], []
        for kind in sorted(kinds, key=order):
            if self.stopped:
                not_reached.append(kind[1])
                continue
            for suspect in kinds[kind]:
                self.progress(f"blame: {suspect.problem} on {suspect.case.id}")
                try:
                    repeats = self._breaks(list(self.edits), suspect)
                except BudgetSpent:
                    self.stopped = "the blame budget ran out"
                except ProviderError as error:
                    self.stopped = f"the provider stopped answering ({error})"
                if self.stopped:
                    not_reached.append(kind[1])
                    break
                if not repeats:
                    not_repeated.append({"problem": suspect.problem, "case_id": suspect.case.id})
                    continue
                entry = self._explain(suspect, known)
                found.append(entry)
                if entry["confirmed"]:
                    known = sorted({*known, *(e["number"] for e in entry["edits"])})
                break

        if found and all(entry["confirmed"] for entry in found):
            status = "confirmed"
        elif found or self.stopped:
            status = "best guess, not confirmed"
        else:
            status = "violation seen, cause not reproducible"
        return {
            "status": status,
            "found": found,
            "not_repeated": not_repeated,
            "not_reached": sorted(set(not_reached)),
            "stopped": self.stopped,
            "calls": self.spent,
            "budget": self.budget,
        }
