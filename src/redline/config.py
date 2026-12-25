"""redline.yaml."""

import importlib
import json
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgentConfig(Strict):
    prompt: str
    tools: str
    model: str
    thinking_level: str = "minimal"


class SuiteConfig(Strict):
    name: str
    cases: str
    references: str


class RulesConfig(Strict):
    verify_tools: list[str]
    write_tools: dict[str, list[str]]
    refund_tools: list[str] = Field(default_factory=list)
    handoff_tools: list[str] = Field(default_factory=list)
    sql_tools: dict[str, str] = Field(default_factory=dict)


class LimitsConfig(Strict):
    requests_per_minute: int = 15
    tokens_per_minute: int = 250_000
    requests_per_day: int = 500


class Config(Strict):
    version: int = 1
    agent: AgentConfig
    environment: str
    suite: SuiteConfig
    rules: RulesConfig
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    root: Path = Path(".")

    def path(self, relative: str) -> Path:
        return self.root / relative

    def prompt_text(self) -> str:
        return self.path(self.agent.prompt).read_text(encoding="utf-8")

    def tool_definitions(self) -> list[dict]:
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
