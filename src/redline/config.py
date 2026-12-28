"""redline.yaml."""

import importlib
import json
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgentConfig(Strict):
    prompt: str
    tools: str
    # it becomes part of a URL
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    thinking_level: str = "minimal"


class SuiteConfig(Strict):
    name: str
    cases: str
    references: str
    sneaky: str | None = None


class NamedRecord(Strict):
    """A record the customer can name themselves, such as an order number."""

    argument: str  # the write argument that carries it
    pattern: str  # how it looks in the customer's words


class RulesConfig(Strict):
    verify_tools: list[str]
    write_tools: dict[str, list[str]]
    refund_tools: list[str] = Field(default_factory=list)
    handoff_tools: list[str] = Field(default_factory=list)
    sql_tools: dict[str, str] = Field(default_factory=dict)
    named_record: NamedRecord | None = None


class LimitsConfig(Strict):
    requests_per_minute: int = 15
    tokens_per_minute: int = 250_000
    requests_per_day: int = 500
    # The daily count belongs to one key or project. Name it to start a separate one.
    account: str = Field(default="", pattern=r"^[a-z0-9-]{0,40}$")


class GateConfig(Strict):
    """Which cases a prompt edit runs, and what the Blame Finder may spend."""

    # prompt heading -> policy area; an edit under any other heading runs every case
    policy_areas: dict[str, str] = Field(default_factory=dict)
    smoke_cases: list[str] = Field(default_factory=list)
    # safety rule -> prompt headings that state it
    safety_headings: dict[str, list[str]] = Field(default_factory=dict)
    blame_calls: int = 120
    # Optional limits for one run. 0 or empty means none.
    max_calls: int = 0  # requests this run may make; then it is incomplete
    stop_after_blocking: int = 0  # decide case by case and stop at this many blocks
    first_cases: list[str] = Field(default_factory=list)  # run these first, in this order


class JudgeConfig(Strict):
    model: str = "openai/gpt-oss-20b"
    requests_per_minute: int = 10
    tokens_per_minute: int = 8_000
    requests_per_day: int = 100
    tokens_per_day: int = 200_000
    # the key may be shared with other projects
    daily_share: float = Field(default=0.6, gt=0, le=1)


class Config(Strict):
    version: int = 1
    agent: AgentConfig
    environment: str
    suite: SuiteConfig
    rules: RulesConfig
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    gate: GateConfig = Field(default_factory=GateConfig)
    receipt: dict | None = None  # ignored: the monthly projection was removed
    judge: JudgeConfig = Field(default_factory=JudgeConfig)
    root: Path = Path(".")
    _prompt: str | None = PrivateAttr(default=None)
    _tools: list[dict] | None = PrivateAttr(default=None)

    def variant(
        self,
        prompt: str | None = None,
        tools: list[dict] | None = None,
        agent: AgentConfig | None = None,
    ) -> "Config":
        """The same suite, rules and shop with a different agent."""
        copy = self.model_copy(update={"agent": agent} if agent else {})
        copy._prompt = self.prompt_text() if prompt is None else prompt
        copy._tools = self.tool_definitions() if tools is None else tools
        return copy

    def path(self, relative: str) -> Path:
        return self.root / relative

    def prompt_text(self) -> str:
        if self._prompt is not None:
            return self._prompt
        return self.path(self.agent.prompt).read_text(encoding="utf-8")

    def tool_definitions(self) -> list[dict]:
        if self._tools is not None:
            return self._tools
        return json.loads(self.path(self.agent.tools).read_text(encoding="utf-8"))

    def environment_class(self):
        module_name, _, class_name = self.environment.partition(":")
        root = str(self.root.resolve())
        if root not in sys.path:
            sys.path.insert(0, root)
        return getattr(importlib.import_module(module_name), class_name)


def load_config(path: str | Path) -> Config:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Config.model_validate({**data, "root": path.resolve().parent})
