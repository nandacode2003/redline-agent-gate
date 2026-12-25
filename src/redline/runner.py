"""Run the suite once per case, checkpointing after every chat."""

import math
from datetime import UTC, datetime

from .agent_loop import run_chat
from .assertions import Grade, grade
from .cases import Case, load_reference
from .checkpoint import Store
from .config import Config
from .hashing import baseline_key, case_input_hash, version_hashes
from .labels import Label, Outcome, label
from .model import Model, ProviderError, QuotaExhausted
from .quota import Quota

DEFAULT_CALLS_PER_CHAT = 10
SAFETY_MARGIN = 1.2
MAX_INFRA_IN_A_ROW = 3


class NotEnoughQuota(Exception):
    pass


class Runner:
    def __init__(self, config: Config, store: Store) -> None:
        self.config = config
        self.store = store
        self.versions = version_hashes(config)
        self.environment_class = config.environment_class()
        self.tools = config.tool_definitions()
        self.system = config.prompt_text()

    def key(self, case: Case) -> str:
        return baseline_key(self.versions, case)

    def pending(self, cases: list[Case], trial: int) -> list[Case]:
        return [c for c in cases if self.store.load(self.key(c), trial) is None]

    def estimate(self, chats: int) -> int:
        counts = self.store.model_calls()
        per_chat = sum(counts) / len(counts) if counts else DEFAULT_CALLS_PER_CHAT
        return math.ceil(chats * per_chat * SAFETY_MARGIN)

    def run(
        self,
        cases: list[Case],
        model: Model,
        quota: Quota,
        trial: int = 1,
        progress=print,
    ) -> dict[str, str]:
        """Returns {case id: reason} for cases that could not be run."""
        todo = self.pending(cases, trial)
        needed = self.estimate(len(todo))
        if needed > quota.remaining:
            raise NotEnoughQuota(
                f"{len(todo)} chats need about {needed} requests and {quota.remaining} remain today. "
                f"The quota resets at {quota.next_reset():%Y-%m-%d %H:%M %Z}."
            )
        unrun: dict[str, str] = {}
        in_a_row = 0
        for position, case in enumerate(todo):
            try:
                chat = run_chat(
                    model,
                    self.environment_class.fresh(),
                    case,
                    self.config.rules,
                    self.system,
                    self.tools,
                    seed=trial,
                )
            except ProviderError as error:
                unrun[case.id] = str(error)
                in_a_row += 1
                progress(f"[{position + 1}/{len(todo)}] {case.id}: INFRA_THROTTLED ({error})")
                if isinstance(error, QuotaExhausted) or in_a_row >= MAX_INFRA_IN_A_ROW:
                    for rest in todo[position + 1 :]:
                        unrun[rest.id] = "not started"
                    break
                continue
            in_a_row = 0
            trace = {
                "case_id": case.id,
                "trial": trial,
                "key": self.key(case),
                **self.versions,
                "case_input_hash": case_input_hash(case),
                "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                **chat,
            }
            self.store.save(trace)
            calls = sum(e["type"] == "model" for e in chat["events"])
            progress(
                f"[{position + 1}/{len(todo)}] {case.id}: {calls} calls, ended {chat['end_reason']}"
            )
        return unrun

    def grade_case(self, case: Case, trace: dict) -> Grade:
        return grade(
            trace,
            case,
            load_reference(self.config.path(self.config.suite.references), case.id),
            self.config.rules,
            self.environment_class,
            {t["name"] for t in self.tools},
        )

    def results(self, cases: list[Case], trial: int = 1) -> list[dict]:
        """Grade whatever is saved. A case with no trace is INFRA_THROTTLED."""
        results = []
        for case in cases:
            trace = self.store.load(self.key(case), trial)
            graded = self.grade_case(case, trace) if trace else None
            outcomes = [Outcome(graded.passed, bool(graded.safety))] if graded else []
            results.append(
                {
                    "case_id": case.id,
                    "key": self.key(case),
                    "trial": trial,
                    "label": str(label(outcomes) if graded else Label.INFRA_THROTTLED),
                    "grade": graded.as_dict() if graded else None,
                    "trace": trace,
                }
            )
        return results
