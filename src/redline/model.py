"""What the agent loop needs from a model."""

from dataclasses import dataclass, field
from typing import Protocol


class ProviderError(Exception):
    """A quota or provider problem: the chat is INFRA_THROTTLED, not a fail."""


class QuotaExhausted(ProviderError):
    """The daily quota is used up."""


class FatalProviderError(Exception):
    """A setup problem that would break every chat, such as a bad key."""


@dataclass
class ModelResponse:
    parts: list[dict]
    usage: dict = field(default_factory=dict)
    finish_reason: str = "STOP"
    latency_s: float = 0.0


class Model(Protocol):
    def generate(
        self, system: str, contents: list[dict], tools: list[dict], seed: int
    ) -> ModelResponse: ...
