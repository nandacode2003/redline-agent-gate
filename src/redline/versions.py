"""The two versions a gate compares, and the edits between them."""

import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from .config import AgentConfig, Config
from .edits import Edit, PromptDiff
from .hashing import version_hashes


class BadPullRequest(Exception):
    """The agent files in the PR cannot be read."""


def _inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise BadPullRequest(f"{relative} points outside the repository")
    return path


def load_pr_agent(base: Config, pr_root: Path) -> Config:
    """The PR's prompt, tools and model on the base branch's suite and rules.

    These three are read as data. Nothing else in the PR is read or run.
    """
    try:
        data = yaml.safe_load(_inside(pr_root, "redline.yaml").read_text(encoding="utf-8"))
        agent = AgentConfig.model_validate(data["agent"])
        prompt = _inside(pr_root, agent.prompt).read_text(encoding="utf-8")
        tools = json.loads(_inside(pr_root, agent.tools).read_text(encoding="utf-8"))
        if not isinstance(tools, list) or not all(isinstance(t, dict) and "name" in t for t in tools):
            raise BadPullRequest(f"{agent.tools} is not a list of tool definitions")
    except (OSError, UnicodeDecodeError, KeyError, TypeError) as error:
        raise BadPullRequest(f"the agent files could not be read ({type(error).__name__})") from None
    except (yaml.YAMLError, ValidationError, json.JSONDecodeError) as error:
        raise BadPullRequest(f"the agent files are not valid ({type(error).__name__})") from None
    return base.variant(prompt=prompt, tools=tools, agent=agent)


@dataclass
class Change:
    """Every edit between two versions, any subset of which can be applied."""

    old: Config
    new: Config

    def __post_init__(self) -> None:
        self.diff = PromptDiff(self.old.prompt_text(), self.new.prompt_text())
        before, after = version_hashes(self.old), version_hashes(self.new)
        self.any = before != after
        self.edits: list[Edit] = list(self.diff.edits)
        if before["tools_hash"] != after["tools_hash"]:
            self._add("tools", "the old tool definitions", "the new tool definitions")
        if before["model"] != after["model"]:
            self._add("model", before["model"], after["model"])

    def _add(self, part: str, old: str, new: str) -> None:
        self.edits.append(Edit(len(self.edits) + 1, old, new, "", part))

    def apply(self, numbers) -> Config:
        chosen = {e.number for e in self.edits if e.number in set(numbers)}
        parts = {e.part for e in self.edits if e.number in chosen}
        return self.old.variant(
            prompt=self.diff.apply({e.number for e in self.diff.edits} & chosen),
            tools=(self.new if "tools" in parts else self.old).tool_definitions(),
            agent=(self.new if "model" in parts else self.old).agent,
        )

    def about(self, rule: str) -> list[Edit]:
        """Edits to the sentences that state a safety rule."""
        headings = self.old.gate.safety_headings.get(rule, [])
        return [e for e in self.edits if e.part == "prompt" and e.heading in headings]
