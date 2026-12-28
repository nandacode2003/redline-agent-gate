"""The configured agent against itself, with fresh chats. Any block is a false alarm.

The new side has its own chat keys and seeds, so it never reads a saved chat and
cannot mix with the baseline. Blame, sneaky customers and the judge are off.
"""

from .cases import Case
from .config import Config
from .gate import Deps, Gate
from .hashing import digest
from .labels import gate_status
from .runner import Runner

SEED_OFFSET = 200


class SelfTestRunner(Runner):
    def __init__(self, config: Config, deps: Deps, name: str) -> None:
        super().__init__(config, deps.store)
        self.name = name
        self.seed_offset = SEED_OFFSET

    def key(self, case: Case) -> str:
        return digest(f"{self.name}:{super().key(case)}")


def self_test(config: Config, cases: list[Case], deps: Deps, name: str) -> tuple[Gate, dict]:
    """Case by case, in the order given, so a call limit cuts off the last ones."""
    gate = Gate(config, config, deps)
    gate.new = SelfTestRunner(config, deps, name)
    gate.blame_used = config.gate.blame_calls  # blame is off: keep nothing back for it
    for case in cases:
        gate.run_cases([case])
    report = {
        "self_test": name,
        "status": gate_status([s.label for s in gate.states]),
        "cases": [s.summary() for s in gate.states],
        "selection": "a self-test of the unchanged agent",
    }
    return gate, report
