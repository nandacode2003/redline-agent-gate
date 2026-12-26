"""Check, without any AI call, that a saved chat would still happen the same way.

After a change to the agent loop, scripted customer or shop, the saved model
replies are fed back through the current code. A run may only be carried to the
new RUN_VERSION if every customer reply, tool result and the ending are
identical.
"""

from .agent_loop import run_chat
from .cases import Case
from .config import RulesConfig
from .model import ModelResponse


class _Diverged(Exception):
    pass


class _SavedReplies:
    def __init__(self, events: list[dict]) -> None:
        self.replies = [e for e in events if e["type"] == "model"]

    def generate(self, system, contents, tools, seed) -> ModelResponse:
        if not self.replies:
            raise _Diverged  # the chat now goes on for longer
        event = self.replies.pop(0)
        return ModelResponse(
            parts=event["parts"],
            usage=event["usage"],
            finish_reason=event["finish_reason"],
            latency_s=event["latency_s"],
        )


def _without_timing(events: list[dict]) -> list[dict]:
    return [{k: v for k, v in event.items() if k != "latency_s"} for event in events]


def replays_identically(
    trace: dict,
    case: Case,
    environment,
    rules: RulesConfig,
    system: str,
    tools: list[dict],
) -> bool:
    try:
        chat = run_chat(
            _SavedReplies(trace["events"]), environment, case, rules, system, tools, trace["trial"]
        )
    except _Diverged:
        return False
    return chat["end_reason"] == trace["end_reason"] and _without_timing(
        chat["events"]
    ) == _without_timing(trace["events"])
