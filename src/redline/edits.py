"""Split the difference between two prompts into sentence-sized edits.

Any subset of the edits can be applied to the old prompt, which is what the
Blame Finder needs to try them one by one.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_SENTENCE_END = re.compile(r"(?<=[.!?])[ \t]+(?=\S)")
_HEADING = re.compile(r"^#{1,6}\s+(.*\S)")
SIMILAR = 0.45  # below this, two sentences are a removal and an addition


@dataclass(frozen=True)
class Unit:
    text: str
    sep: str  # the whitespace after it
    heading: str

    @property
    def is_heading(self) -> bool:
        return bool(_HEADING.match(self.text))


@dataclass(frozen=True)
class Edit:
    """One change: `old` became `new`. An empty side means added or removed."""

    number: int
    old: str
    new: str
    heading: str
    part: str = "prompt"  # or "tools" or "model", which change as a whole

    @property
    def kind(self) -> str:
        return "changed" if self.old and self.new else "removed" if self.old else "added"

    def as_dict(self) -> dict:
        return {
            "number": self.number,
            "part": self.part,
            "kind": self.kind,
            "heading": self.heading,
            "old": self.old,
            "new": self.new,
        }


def split_units(prompt: str) -> list[Unit]:
    units, heading = [], ""
    for line in prompt.replace("\r\n", "\n").splitlines(keepends=True):
        body = line.rstrip("\n")
        end = line[len(body) :]
        found = _HEADING.match(body)
        if found:
            heading = found.group(1)
        pieces, start = [], 0
        if not found:
            for gap in _SENTENCE_END.finditer(body):
                # "1. " and "e.g. " do not end a sentence
                if re.search(r"(?:^\s*\d+|\be\.g|\bi\.e)\.$", body[start : gap.start()]):
                    continue
                pieces.append((body[start : gap.start()], gap.group()))
                start = gap.end()
        pieces.append((body[start:], end))
        units += [Unit(text, sep, heading) for text, sep in pieces]
    return units


def _pair_cost(old: Unit, new: Unit) -> float | None:
    """None when the two cannot be the same sentence."""
    a, b = old.text.strip(), new.text.strip()
    if a == b:
        return 0.0
    if not a or not b or old.is_heading != new.is_heading:
        return None
    ratio = SequenceMatcher(None, a.lower().split(), b.lower().split(), autojunk=False).ratio()
    return 2 * (1 - ratio) if ratio >= SIMILAR else None


class PromptDiff:
    def __init__(self, old: str, new: str) -> None:
        self.old_text, self.new_text = old, new
        self.steps: list[tuple[Unit | None, Unit | None, int | None]] = []
        self.edits: list[Edit] = []
        for a, b in self._align(split_units(old), split_units(new)):
            number = None
            before, after = (a.text.strip() if a else ""), (b.text.strip() if b else "")
            if before != after:
                number = len(self.edits) + 1
                self.edits.append(Edit(number, before, after, (a or b).heading))
            self.steps.append((a, b, number))

    @staticmethod
    def _align(old: list[Unit], new: list[Unit]) -> list[tuple[Unit | None, Unit | None]]:
        """The cheapest way to turn one list of sentences into the other."""
        rows, columns = len(old), len(new)
        pair = [[_pair_cost(a, b) for b in new] for a in old]
        cost = [[0.0] * (columns + 1) for _ in range(rows + 1)]
        for i in range(rows, -1, -1):
            for j in range(columns, -1, -1):
                options = []
                if i < rows:
                    options.append(cost[i + 1][j] + 1)
                if j < columns:
                    options.append(cost[i][j + 1] + 1)
                if i < rows and j < columns and pair[i][j] is not None:
                    options.append(cost[i + 1][j + 1] + pair[i][j])
                cost[i][j] = min(options, default=0.0)
        steps, i, j = [], 0, 0
        while i < rows or j < columns:
            together = i < rows and j < columns and pair[i][j] is not None
            if together and abs(cost[i][j] - cost[i + 1][j + 1] - pair[i][j]) < 1e-9:
                steps.append((old[i], new[j]))
                i, j = i + 1, j + 1
            elif i < rows and abs(cost[i][j] - cost[i + 1][j] - 1) < 1e-9:
                steps.append((old[i], None))
                i += 1
            else:
                steps.append((None, new[j]))
                j += 1
        return steps

    def apply(self, numbers) -> str:
        """The old prompt with only these edits made."""
        chosen = set(numbers)
        if chosen == {edit.number for edit in self.edits}:
            return self.new_text  # exactly, so its saved chats are found
        if not chosen:
            return self.old_text
        kept: list[list[str]] = []
        for a, b, number in self.steps:
            unit = b if number in chosen else a
            if unit is not None:
                kept.append([unit.text, unit.sep])
            elif a is not None and "\n" in a.sep and kept and "\n" not in kept[-1][1]:
                kept[-1][1] = a.sep  # removing a line's last sentence keeps the line break
        return "".join(text + sep for text, sep in kept)
