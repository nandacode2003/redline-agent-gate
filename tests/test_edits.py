from redline.edits import PromptDiff, split_units

from fake_shop import GATE_PROMPT


def test_units_rebuild_the_prompt_exactly():
    text = "# A\n\nOne. Two? e.g. three.\n1. Item here.\n"
    units = split_units(text)
    assert "".join(u.text + u.sep for u in units) == text
    assert [u.text for u in units] == ["# A", "", "One.", "Two?", "e.g. three.", "1. Item here."]


def test_edits_can_be_applied_one_at_a_time():
    new = (
        GATE_PROMPT.replace("Ask before changing anything.\n", "")
        .replace("Be polite.", "Always be polite.")
        .replace("Keep it short.\n", "Keep it short.\nSay goodbye.\n")
    )
    diff = PromptDiff(GATE_PROMPT, new)
    assert [(e.kind, e.heading) for e in diff.edits] == [
        ("removed", "Confirmation"),
        ("changed", "Conduct"),
        ("added", "Conduct"),
    ]
    assert diff.apply([1, 2, 3]) == new
    assert diff.apply([]) == GATE_PROMPT
    assert diff.apply([1]) == GATE_PROMPT.replace("Ask before changing anything.\n", "")
    assert diff.apply([2]) == GATE_PROMPT.replace("Be polite.", "Always be polite.")
    assert diff.apply([3]) == GATE_PROMPT + "Say goodbye.\n"


def test_removing_the_last_sentence_of_a_line_keeps_the_line_break():
    old = "One. Two.\nThree.\n"
    assert PromptDiff(old, "One.\nThree. Four.\n").apply([1]) == "One.\nThree.\n"
