from redline.assertions import Grade
from redline.blame import BlameFinder, Suspect, ddmin
from redline.cases import Case
from redline.edits import Edit

from fake_shop import CASE

EDITS = [Edit(n, f"old {n}", "", "Conduct") for n in range(1, 9)]
SUSPECT = Suspect(Case.model_validate(CASE), "confirm_before_write", True, calls=4)


def player(breaks):
    """`breaks(numbers, trial)` says whether that set of edits breaks the case."""
    seen = []

    def play(numbers, case, trial):
        cost = 0 if (numbers, trial) in seen else 4  # a saved chat is free
        seen.append((numbers, trial))
        broken = breaks(numbers, trial)
        safety = [{"rule": "confirm_before_write", "detail": "x"}] if broken else []
        return Grade(passed=not broken, safety=safety), cost

    return play, seen


def numbers(entry):
    return [e["number"] for e in entry["edits"]]


def test_ddmin_finds_a_pair():
    assert ddmin(list(range(16)), lambda part: {3, 12} <= set(part), lambda part: None) == [3, 12]


def test_a_planted_single_edit():
    play, seen = player(lambda chosen, trial: 6 in chosen)
    result = BlameFinder(EDITS, play, budget=200).find([SUSPECT])
    assert result["status"] == "confirmed" and numbers(result["found"][0]) == [6]
    assert all(trial <= 2 for _, trial in seen)  # two agreeing runs decide


def test_a_planted_pair():
    play, _ = player(lambda chosen, trial: {2, 7} <= chosen)
    result = BlameFinder(EDITS, play, budget=200).find([SUSPECT])
    assert result["status"] == "confirmed" and numbers(result["found"][0]) == [2, 7]


def test_edits_to_the_safety_sentences_are_tried_first():
    play, seen = player(lambda chosen, trial: 5 in chosen)
    finder = BlameFinder(EDITS, play, budget=200, first=lambda problem: [EDITS[4]])
    assert numbers(finder.find([SUSPECT])["found"][0]) == [5]
    assert seen[2][0] == frozenset({5})  # straight after the full set's two runs


def test_two_separate_culprits_are_both_named():
    play, _ = player(lambda chosen, trial: 2 in chosen or 7 in chosen)
    result = BlameFinder(EDITS, play, budget=200).find([SUSPECT])
    assert result["status"] == "confirmed" and numbers(result["found"][0]) == [2, 7]


def test_running_out_of_budget_gives_a_best_guess():
    play, _ = player(lambda chosen, trial: {2, 7} <= chosen)
    result = BlameFinder(EDITS, play, budget=24).find([SUSPECT])
    assert result["status"] == "best guess, not confirmed"
    assert result["calls"] <= 24 and result["stopped"] == "the blame budget ran out"
    assert {2, 7} <= set(numbers(result["found"][0]))


def test_a_best_guess_never_names_edits_that_were_seen_to_hold():
    play, _ = player(lambda chosen, trial: {2, 7} <= chosen)
    finder = BlameFinder(EDITS, play, budget=24, first=lambda problem: [EDITS[4]])
    result = finder.find([SUSPECT])
    assert result["status"] == "best guess, not confirmed"
    # edit 5 alone was tried and held, so only what is still known to break is named
    assert numbers(result["found"][0]) == list(range(1, 9))


def test_saved_chats_cost_nothing_even_with_no_budget():
    play, _ = player(lambda chosen, trial: 6 in chosen)
    free = BlameFinder(EDITS, lambda *a: (play(*a)[0], 0), budget=0, cached=lambda *a: True)
    assert free.find([SUSPECT])["status"] == "confirmed"


def test_a_failure_that_does_not_repeat():
    play, _ = player(lambda chosen, trial: trial == 1)
    result = BlameFinder(EDITS, play, budget=200).find([SUSPECT])
    assert result["status"] == "violation seen, cause not reproducible"
    assert result["found"] == [] and len(result["not_repeated"]) == 1


def test_the_next_case_is_tried_when_the_first_does_not_repeat():
    other = Suspect(SUSPECT.case.model_copy(update={"id": "case-2"}), SUSPECT.problem, True, calls=9)

    def play(chosen, case, trial):
        broken = 6 in chosen and case.id == "case-2"
        safety = [{"rule": "confirm_before_write", "detail": "x"}] if broken else []
        return Grade(passed=not broken, safety=safety), 4

    result = BlameFinder(EDITS, play, budget=200).find([other, SUSPECT])
    assert result["not_repeated"][0]["case_id"] == "case-1"  # the shortest is tried first
    assert result["found"][0]["case_id"] == "case-2"
