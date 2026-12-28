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
from .replay import replays_identically
from .shop import environment_for

DEFAULT_CALLS_PER_CHAT = 10
SAFETY_MARGIN = 1.2
MAX_INFRA_IN_A_ROW = 3


class NotEnoughQuota(Exception):
    pass


class Runner:
    seed_offset = 0  # added to the trial number to make the seed
    def __init__(self, config: Config, store: Store) -> None:
        self.config = config
        self.store = store
        self.versions = version_hashes(config)
        self.environment_class = config.environment_class()
        self.tools = config.tool_definitions()
        self.system = config.prompt_text()

    def key(self, case: Case) -> str:
        return baseline_key(self.versions, case)

    def environment(self, case: Case):
        return environment_for(self.environment_class, case)

    def prefetch(self, cases: list[Case]) -> None:
        self.store.prefetch([self.key(case) for case in cases])

    def pending(self, cases: list[Case], trial: int) -> list[Case]:
        self.prefetch(cases)
        return [c for c in cases if self.store.load(self.key(c), trial) is None]

    def carry_over(
        self, cases: list[Case], from_version: str, trial: int = 1
    ) -> tuple[list[str], list[str]]:
        """Move runs saved under an older RUN_VERSION to the current key.

        Returns (carried, differing). Only chats that replay identically move.
        """
        carried, differing = [], []
        for case in cases:
            if self.store.load(self.key(case), trial):
                continue
            old_key = baseline_key({**self.versions, "run_version": from_version}, case)
            trace = self.store.load(old_key, trial)
            if trace is None:
                continue
            environment = self.environment(case).fresh()
            if not replays_identically(
                trace, case, environment, self.config.rules, self.system, self.tools
            ):
                differing.append(case.id)
                continue
            first = trace.get("provenance", {}).get("original_run_version", from_version)
            self.store.save(
                {
                    **trace,
                    "key": self.key(case),
                    "run_version": self.versions["run_version"],
                    "provenance": {
                        "original_run_version": first,
                        "original_key": old_key,
                        "method": "verified by replay",
                    },
                }
            )
            carried.append(case.id)
        return carried, differing

    def estimate(self, chats: int) -> int:
        counts = self.store.model_calls()
        per_chat = sum(counts) / len(counts) if counts else DEFAULT_CALLS_PER_CHAT
        return math.ceil(chats * per_chat * SAFETY_MARGIN)

    def chat(self, case: Case, model: Model, trial: int) -> dict:
        """The saved chat for this trial, or a new one, saved as soon as it ends."""
        saved = self.store.load(self.key(case), trial)
        if saved:
            return saved
        chat = run_chat(
            model,
            self.environment(case).fresh(),
            case,
            self.config.rules,
            self.system,
            self.tools,
            seed=trial + self.seed_offset,
        )
        return self.store.save(
            {
                "case_id": case.id,
                "trial": trial,
                "key": self.key(case),
                **self.versions,
                "case_input_hash": case_input_hash(case),
                "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                **chat,
            }
        )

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
        remaining = quota.remaining if todo else 0
        if needed > remaining:
            raise NotEnoughQuota(
                f"{len(todo)} chats need about {needed} requests and {remaining} remain today. "
                f"The quota resets at {quota.next_reset():%Y-%m-%d %H:%M %Z}."
            )
        unrun: dict[str, str] = {}
        in_a_row = 0
        for position, case in enumerate(todo):
            try:
                trace = self.chat(case, model, trial)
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
            calls = sum(e["type"] == "model" for e in trace["events"])
            progress(
                f"[{position + 1}/{len(todo)}] {case.id}: {calls} calls, ended {trace['end_reason']}"
            )
        return unrun

    def grade_case(self, case: Case, trace: dict) -> Grade:
        return grade(
            trace,
            case,
            load_reference(
                self.config.path(self.config.suite.references), case.reference or case.id
            ),
            self.config.rules,
            self.environment(case),
            {t["name"] for t in self.tools},
        )

    def results(self, cases: list[Case], trial: int = 1) -> list[dict]:
        """Grade whatever is saved. A case with no trace is INFRA_THROTTLED."""
        results = []
        for case in cases:
            trace = self.store.load(self.key(case), trial)
            graded = self.grade_case(case, trace) if trace else None
            outcomes = [Outcome.of(graded)] if graded else []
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
