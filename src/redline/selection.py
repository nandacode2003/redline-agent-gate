"""Which cases a change has to run."""

from .cases import Case
from .config import Config
from .edits import Edit


def choose_cases(config: Config, edits: list[Edit], cases: list[Case]) -> tuple[list[Case], str]:
    """One policy area and the smoke cases for a local edit, otherwise everything."""
    areas = set()
    for edit in edits:
        area = config.gate.policy_areas.get(edit.heading)
        if edit.part != "prompt":
            return cases, f"the {edit.part} changed"
        if area is None or edit.old.startswith("#") or edit.new.startswith("#"):
            return cases, f'an edit under "{edit.heading or "the top of the prompt"}" affects every area'
        areas.add(area)
    if not areas:
        return cases, "only the spacing of the prompt changed"
    smoke = set(config.gate.smoke_cases)
    chosen = [c for c in cases if c.policy_area in areas or c.id in smoke]
    names = ", ".join(sorted(area.replace("_", " ") for area in areas))
    return chosen, f"every edit is about {names}, so that area and the smoke cases run"
